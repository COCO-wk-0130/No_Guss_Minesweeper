"""Tk widgets and main-thread dispatch for the desktop game."""

import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import font, messagebox, ttk

from ..difficulty import Difficulty
from ..hint_presentation import HintLevel
from ..hints import HintOptions
from ..version import APP_NAME, VERSION
from .board_view import BoardView
from .session import AppState, GameSession, Worker
from .settings import Mode, Settings, difficulty_notice
from .settings_dialog import DIFFICULTIES, PRESETS, SIZES, SettingsDialog, size_label
from .theme import apply_theme
from .worker import GenerationWorker


_HINT_POLL_MS = 8
_GENERATION_POLL_MS = 15
_IDLE_POLL_MS = 250


class Application:
    def __init__(
        self, root: tk.Tk, settings: Settings = Settings(), *,
        worker: Worker | None = None, hint_options: HintOptions = HintOptions(),
    ) -> None:
        self.root = root
        active_worker = worker if worker is not None else GenerationWorker(defer_start=True)
        self.session = GameSession(active_worker, settings, hint_options=hint_options)
        self._desktop_worker = active_worker if isinstance(active_worker, GenerationWorker) else None
        self._closing = False
        self._dialog: SettingsDialog | None = None
        self._custom = settings.config
        self._scale = root.winfo_fpixels("1i") / 96
        self._style = ttk.Style(root)
        self._palette = apply_theme(self._style, settings.theme)
        self._poll_job: str | None = None
        self._dispatch_job: str | None = None
        self._shown_text: dict[str, str] = {}
        self._control_state: tuple[AppState, Mode, bool] | None = None
        self._stats_visible = False
        self._rendered_hint = None
        self._hint_controls = None
        root.title(APP_NAME)
        if root.tk.call("tk", "windowingsystem") == "win32":
            icon = Path(__file__).with_name("app.ico")
            if icon.is_file():
                root.iconbitmap(default=str(icon))
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        width = min(self._px(900), max(1, screen_w - self._px(48)))
        height = min(self._px(696), max(1, screen_h - self._px(80)))
        root.geometry(f"{width}x{height}")
        root.minsize(min(width, self._px(650)), min(height, self._px(475)))

        default = font.nametofont("TkDefaultFont").actual()
        self._title_font = font.Font(family=default["family"], size=22, weight="bold")
        self._value_font = font.Font(family=default["family"], size=15, weight="bold")
        self._badge = tk.StringVar(root)
        self._notice = tk.StringVar(root)
        self._mine_count = tk.StringVar(root)
        self._timer = tk.StringVar(root)
        self._seed = tk.StringVar(root)
        self._status = tk.StringVar(root)
        self._stats = tk.StringVar(root)
        self._size_value = tk.StringVar(root)
        self._mode_value = tk.StringVar(root)
        self._difficulty_value = tk.StringVar(root)

        shell = ttk.Frame(root, padding=(self._px(21), self._px(15)))
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(0, weight=1)
        shell.rowconfigure(4, weight=1)

        heading = ttk.Frame(shell)
        heading.grid(row=0, column=0, sticky="ew", pady=(0, self._px(12)))
        ttk.Label(heading, text=APP_NAME, font=self._title_font).pack(side="left")
        ttk.Button(heading, text="About", command=self._about).pack(side="right", padx=(self._px(8), 0))
        ttk.Label(heading, textvariable=self._badge, style="Badge.TLabel").pack(side="right")

        toolbar = ttk.Frame(shell)
        toolbar.grid(row=1, column=0, sticky="ew")
        self.size_combo = self._selector(toolbar, "Board", self._size_value, SIZES, self._choose_size, 0)
        self.difficulty_combo = self._selector(toolbar, "Difficulty", self._difficulty_value, DIFFICULTIES,
                                               self._choose_difficulty, 1)
        self.mode_combo = self._selector(toolbar, "Mode", self._mode_value, tuple(mode.value for mode in Mode),
                                         self._choose_mode, 2)
        toolbar.columnconfigure(3, weight=1)
        actions = ttk.Frame(toolbar)
        actions.grid(row=0, column=3, sticky="se")
        self.new_button = ttk.Button(actions, text="New Game", style="Accent.TButton", command=self._new_game)
        self.new_button.pack(side="left", padx=(0, self._px(6)))
        self.restart_button = ttk.Button(actions, text="Restart Board", command=self._restart)
        self.restart_button.pack(side="left", padx=(0, self._px(6)))
        self.settings_button = ttk.Button(actions, text="Settings", command=self._settings)
        self.settings_button.pack(side="left")

        self.notice_label = ttk.Label(shell, textvariable=self._notice, style="Notice.TLabel", wraplength=width - self._px(42))
        self.notice_label.grid(row=2, column=0, sticky="w", pady=(self._px(6), 0))
        counters = ttk.Frame(shell, padding=(0, self._px(10), 0, self._px(8)))
        counters.grid(row=3, column=0, sticky="ew")
        self._counter(counters, "Mines left", self._mine_count)
        self._counter(counters, "Time", self._timer)
        self.hint_button = ttk.Button(counters, text="Hint", command=self._hint_action)
        self.hint_button.pack(side="left", padx=(self._px(2), self._px(6)))
        ttk.Label(counters, textvariable=self._seed, style="Muted.TLabel").pack(side="right")

        self.board = BoardView(shell, self._reveal, self._flag, self._scale)
        self.board.grid(row=4, column=0, sticky="nsew")

        footer = ttk.Frame(shell)
        footer.grid(row=5, column=0, sticky="ew", pady=(self._px(9), 0))
        self.status_label = ttk.Label(footer, textvariable=self._status, style="Muted.TLabel", anchor="w",
                                      wraplength=width - self._px(170))
        self.status_label.pack(side="left", fill="x", expand=True)
        self.cancel_button = ttk.Button(footer, text="Cancel Generation", command=self._cancel)
        self.stats_label = ttk.Label(shell, style="Muted.TLabel", textvariable=self._stats)
        self.stats_label.grid(row=6, column=0, sticky="w", pady=(self._px(4), 0))
        self.stats_label.grid_remove()

        self.hint_panel = ttk.Frame(shell, style="Card.TFrame", padding=self._px(7))
        self.hint_panel.grid(row=7, column=0, sticky="ew", pady=(self._px(6), 0))
        self.hint_panel.columnconfigure(0, weight=1)
        self._hint_title = ttk.Label(self.hint_panel, style="Card.TLabel")
        self._hint_title.grid(row=0, column=0, sticky="w")
        self.dismiss_hint_button = ttk.Button(self.hint_panel, text="Dismiss Hint", command=self._dismiss_hint)
        self.dismiss_hint_button.grid(row=0, column=1, columnspan=2, sticky="e")
        self._hint_text = tk.Text(self.hint_panel, height=4, width=1, wrap="word", borderwidth=0,
                                  font="TkDefaultFont", highlightthickness=1, state="disabled")
        self._hint_text.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(self._px(3), 0))
        scrollbar = ttk.Scrollbar(self.hint_panel, orient="vertical", command=self._hint_text.yview)
        scrollbar.grid(row=1, column=2, sticky="ns", pady=(self._px(3), 0))
        self._hint_text.configure(yscrollcommand=scrollbar.set)
        self._hint_text.bind("<Tab>", lambda _: self._hint_tab(False))
        self._hint_text.bind("<Shift-Tab>", lambda _: self._hint_tab(True))
        self.hint_panel.grid_remove()
        self._hint_theme()
        shell.bind("<Configure>", self._resize_labels)

        root.bind("<Key-h>", self._hint_action)
        root.bind("<Key-H>", self._hint_action)
        root.bind("<Escape>", self._dismiss_hint)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._sync_settings()
        self._redraw()
        self._tick()

    def _px(self, value: int) -> int:
        return max(1, round(value * self._scale))

    def _about(self) -> None:
        messagebox.showinfo(APP_NAME, f"Version {VERSION}\n\n"
                            "Verified and traditional Minesweeper with explainable hints.\n"
                            "See the README for controls and release information.", parent=self.root)

    def _resize_labels(self, event: tk.Event) -> None:
        self.notice_label.configure(wraplength=max(140, event.width - self._px(42)))
        self.status_label.configure(wraplength=max(140, event.width - self._px(170)))

    def _hint_tab(self, reverse: bool) -> str:
        neighbor = self._hint_text.tk_focusPrev() if reverse else self._hint_text.tk_focusNext()
        neighbor.focus_set()
        return "break"

    def _hint_theme(self) -> None:
        palette = self._palette
        self._hint_text.configure(background=palette.surface, foreground=palette.text,
                                  highlightbackground=palette.border, highlightcolor=palette.accent)

    def _selector(self, parent, label: str, variable: tk.StringVar, values: tuple[str, ...], action,
                  column: int) -> ttk.Combobox:
        field = ttk.Frame(parent)
        field.grid(row=0, column=column, sticky="w", padx=(0, self._px(10)))
        ttk.Label(field, text=label, style="Muted.TLabel").pack(anchor="w", pady=(0, self._px(2)))
        selection = ttk.Combobox(field, values=values, textvariable=variable, width=11, state="readonly")
        selection.pack(fill="x")
        selection.bind("<<ComboboxSelected>>", action)
        return selection

    def _counter(self, parent, caption: str, variable: tk.StringVar) -> None:
        card = ttk.Frame(parent, style="Card.TFrame", padding=(self._px(11), self._px(4)))
        card.pack(side="left", padx=(0, self._px(6)))
        ttk.Label(card, text=caption, style="Muted.Card.TLabel").pack(side="left", padx=(0, self._px(7)))
        ttk.Label(card, textvariable=variable, font=self._value_font, style="Card.TLabel", width=6).pack(side="left")

    def _choose_size(self, event: tk.Event | None = None) -> None:
        selection = self._size_value.get()
        if selection == "Custom":
            self._sync_settings()
            self._settings(choose_custom=True)
            return
        self._apply(replace(self.session.settings, config=PRESETS[selection].config))

    def _choose_difficulty(self, event: tk.Event | None = None) -> None:
        self._apply(replace(self.session.settings, difficulty=Difficulty(self._difficulty_value.get().lower())))

    def _choose_mode(self, event: tk.Event | None = None) -> None:
        mode = Mode(self._mode_value.get())
        difficulty = self.session.settings.difficulty if mode is Mode.NO_GUESS else Difficulty.ANY
        self._apply(replace(self.session.settings, mode=mode, difficulty=difficulty))

    def _sync_settings(self) -> None:
        settings = self.session.settings
        self._size_value.set(size_label(settings.config))
        self._difficulty_value.set(settings.difficulty.value.title())
        self._mode_value.set(settings.mode.value)
        notice = difficulty_notice(settings)
        self._notice.set(notice)
        if notice:
            self.notice_label.grid()
        else:
            self.notice_label.grid_remove()

    def _apply(self, settings: Settings) -> None:
        old = self.session.settings
        old_game = self.session.game
        self.session.configure(settings)
        if size_label(settings.config) == "Custom":
            self._custom = settings.config
        if old.theme is not settings.theme:
            self._palette = apply_theme(self._style, settings.theme)
            self._hint_theme()
        self._sync_settings()
        if old_game is not self.session.game or old.theme is not settings.theme or old.cell_size != settings.cell_size:
            self._redraw()
        self._refresh()

    def _settings(self, choose_custom: bool = False) -> None:
        if self._dialog is not None and self._dialog.winfo_exists():
            self._dialog.lift()
            return
        self._dialog = SettingsDialog(self.root, self.session.settings, self._custom, self._apply, choose_custom)

    def _redraw(self) -> None:
        self.root.configure(background=self._palette.background)
        self.board.show(self.session.game, self._palette, self.session.settings.tile_size)
        self.board.show_hint(self.session.hints.presentation)
        self._rendered_hint = self.session.hints.presentation

    def _new_game(self) -> None:
        self.session.new_game()
        self._redraw()
        self._refresh()

    def _restart(self) -> None:
        if self.session.restart():
            self._redraw()
            self._refresh()

    def _reveal(self, cell) -> None:
        was_generating = self.session.state is AppState.GENERATING
        changed = self.session.reveal(cell)
        if changed and self.session.state is AppState.LOST:
            self._redraw()
        elif changed:
            self.board.draw_cells(self.session.game, changed)
        self._refresh()
        if not was_generating and self.session.state is AppState.GENERATING:
            self._schedule_dispatch()

    def _schedule_dispatch(self) -> None:
        if self._desktop_worker is not None and self._dispatch_job is None:
            self._dispatch_job = self.root.after_idle(self._dispatch)
        if self._poll_job is not None:
            self.root.after_cancel(self._poll_job)
        self._poll_job = self.root.after(self._poll_interval(), self._tick)

    def _dispatch(self) -> None:
        self._dispatch_job = None
        if self._desktop_worker is not None:
            self._desktop_worker.dispatch()

    def _flag(self, cell) -> None:
        if self.session.toggle_flag(cell):
            self.board.draw_cells(self.session.game, (cell,))
        self._refresh()

    def _cancel(self) -> None:
        self.session.cancel_generation()
        self._refresh()

    def _hint_action(self, event: tk.Event | None = None) -> str:
        if self.session.state is AppState.PLAYING:
            hints = self.session.hints
            if hints.presentation is not None:
                hints.advance()
            elif self.session.request_hint():
                self._schedule_dispatch()
            self._refresh()
        return "break"

    def _dismiss_hint(self, event: tk.Event | None = None) -> str:
        if self.session.hints.message:
            self.session.hints.dismiss()
            self.board.canvas.focus_set()
            self._refresh()
        return "break"

    def _refresh_hint(self) -> None:
        hints = self.session.hints
        presentation = hints.presentation
        if presentation is not self._rendered_hint:
            self.board.show_hint(presentation, focus=True)
            self._rendered_hint = presentation
        level = presentation.level if presentation is not None else None
        controls = self.session.state, hints.pending is not None, level, hints.message
        if controls == self._hint_controls:
            return
        self._hint_controls = controls
        button_text = {HintLevel.HIGHLIGHT: "Explain Hint", HintLevel.EXPLAIN: "Show Answer",
                       HintLevel.ANSWER: "Hint Shown"}.get(level, "Hint")
        enabled = (self.session.state is AppState.PLAYING and hints.pending is None and level is not HintLevel.ANSWER)
        self.hint_button.configure(text=button_text, state="normal" if enabled else "disabled")
        if hints.message:
            title = {HintLevel.HIGHLIGHT: "Hint 1 of 3 · Highlight", HintLevel.EXPLAIN: "Hint 2 of 3 · Explain",
                     HintLevel.ANSWER: "Hint 3 of 3 · Answer"}.get(level, "Hint")
            self._hint_title.configure(text=title)
            self._hint_text.configure(state="normal")
            self._hint_text.delete("1.0", "end")
            self._hint_text.insert("1.0", hints.message)
            self._hint_text.configure(state="disabled")
            self.hint_panel.grid()
        else:
            self.hint_panel.grid_remove()

    def _set(self, variable: tk.StringVar, value: str) -> None:
        key = str(variable)
        if self._shown_text.get(key) != value:
            variable.set(value)
            self._shown_text[key] = value

    def _refresh(self) -> None:
        session = self.session
        state = session.state
        generating = state is AppState.GENERATING
        can_restart = not generating and session.game.opening is not None
        controls = state, session.settings.mode, can_restart
        if controls != self._control_state:
            self.board.set_enabled(state in (AppState.READY, AppState.PLAYING), waiting=generating)
            readonly = "disabled" if generating else "readonly"
            for combo in (self.size_combo, self.mode_combo):
                combo.configure(state=readonly)
            difficulty_state = "disabled" if session.settings.mode is Mode.TRADITIONAL else readonly
            self.difficulty_combo.configure(state=difficulty_state)
            self.restart_button.state(("!disabled",) if can_restart else ("disabled",))
            if generating:
                self.cancel_button.pack(side="right", padx=(self._px(6), 0))
            else:
                self.cancel_button.pack_forget()
            self._control_state = controls

        badge = "No-guess" if session.settings.mode is Mode.NO_GUESS else "Traditional · guessing possible"
        if session.verified:
            badge = "Verified no-guess"
            if session.verified_difficulty is not None:
                badge += f" · {session.verified_difficulty.value.title()}"
        self._set(self._badge, badge)
        self._set(self._mine_count, str(session.remaining_mines))
        minutes, seconds = divmod(int(session.elapsed), 60)
        self._set(self._timer, f"{minutes:02}:{seconds:02}")
        self._set(self._seed, f"Layout seed {session.layout_seed}" if session.layout_seed is not None else "")
        status = session.status
        if generating:
            if session.attempt:
                status += f"  Attempt {session.attempt}"
            status += f"  ·  {session.generation_elapsed:.1f}s"
        self._set(self._status, status)
        self._refresh_hint()
        stats = session.statistics
        if stats is not None:
            hints = stats.hints
            techniques = ", ".join(item.name for item in hints.techniques) or "none"
            self._set(self._stats, f"{stats.reveal_actions} reveal actions  ·  {stats.flags} flags  ·  "
                                   f"{stats.generation_seconds:.2f}s generation\n"
                                   f"Hints {hints.successful}/{hints.requests}  ·  Level {hints.highest_level}  ·  "
                                   f"{hints.answers} answers  ·  {hints.unresolved} unresolved  ·  "
                                   f"{hints.computation_seconds:.3f}s\n"
                                   f"Techniques {techniques}")
        if (stats is not None) != self._stats_visible:
            self._stats_visible = stats is not None
            if self._stats_visible:
                self.stats_label.grid()
            else:
                self.stats_label.grid_remove()

    def _tick(self) -> None:
        self._poll_job = None
        if self._closing:
            return
        if self.session.poll():
            self._redraw()
        self._refresh()
        self._poll_job = self.root.after(self._poll_interval(), self._tick)

    def _poll_interval(self) -> int:
        if self.session.hints.pending is not None:
            return _HINT_POLL_MS
        if self.session.state is AppState.GENERATING:
            return _GENERATION_POLL_MS
        return _IDLE_POLL_MS

    def close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self.session.close()
        if self._poll_job is not None:
            self.root.after_cancel(self._poll_job)
        if self._dispatch_job is not None:
            self.root.after_cancel(self._dispatch_job)
        self.board.disconnect()
        self._dialog = None
        self.root.destroy()
