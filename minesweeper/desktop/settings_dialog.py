"""Tk settings form for game choices and desktop preferences."""

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from ..board import BoardConfig, BoardPreset
from ..difficulty import Difficulty
from .settings import Mode, Settings, ThemeName


PRESETS = {preset.name.title(): preset for preset in BoardPreset}
SIZES = (*PRESETS, "Custom")
DIFFICULTIES = tuple(level.value.title() for level in Difficulty)


def size_label(config: BoardConfig) -> str:
    return next((label for label, preset in PRESETS.items() if preset.config == config), "Custom")


class SettingsDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, settings: Settings, custom: BoardConfig,
                 apply: Callable[[Settings], None], choose_custom: bool = False) -> None:
        super().__init__(master)
        self.title("Game Settings")
        self.transient(master)
        self.resizable(False, False)
        self._apply = apply
        self._size = tk.StringVar(self, value="Custom" if choose_custom else size_label(settings.config))
        self._mode = tk.StringVar(self, value=settings.mode.value)
        self._difficulty = tk.StringVar(self, value=settings.difficulty.value.title())
        self._theme = tk.StringVar(self, value=settings.theme.value)
        self._statistics = tk.BooleanVar(self, value=settings.collect_statistics)
        self._entries: dict[str, ttk.Entry] = {}
        self._custom = {"Rows": str(custom.rows), "Columns": str(custom.columns), "Mines": str(custom.mine_count)}
        self._previous_size = self._size.get()

        form = ttk.Frame(self, padding=18)
        form.grid(sticky="nsew")
        self._combo(form, "Board size", 0, self._size, SIZES).bind("<<ComboboxSelected>>", self._change_size)
        for index, (label, value) in enumerate(self._custom.items(), start=1):
            self._entry(form, label, index, value)
        self._combo(form, "Game mode", 4, self._mode, tuple(mode.value for mode in Mode)).bind(
            "<<ComboboxSelected>>", self._change_mode)
        self._difficulty_combo = self._combo(form, "Logical difficulty", 5, self._difficulty, DIFFICULTIES)
        self._combo(form, "Theme", 6, self._theme, tuple(theme.value for theme in ThemeName))
        self._entry(form, "Cell size (optional)", 7, "" if settings.cell_size is None else str(settings.cell_size))
        self._entry(form, "Seed (optional)", 8, "" if settings.seed is None else str(settings.seed))
        self._entry(form, "Generation attempts", 9, str(settings.max_attempts))
        self._entry(form, "Generation seconds", 10, str(settings.max_seconds))
        ttk.Checkbutton(form, text="Show local end-of-game statistics", variable=self._statistics).grid(
            row=11, column=0, columnspan=2, sticky="w", pady=(8, 4))
        self._error = tk.StringVar(self)
        ttk.Label(form, textvariable=self._error, style="Error.TLabel", wraplength=335).grid(
            row=12, column=0, columnspan=2, sticky="w", pady=(2, 6))
        buttons = ttk.Frame(form)
        buttons.grid(row=13, column=0, columnspan=2, sticky="e")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="Apply", style="Accent.TButton", command=self._save).pack(side="left")

        self._change_size()
        self._change_mode()
        self.bind("<Escape>", lambda _: self.destroy())
        self.bind("<Return>", lambda _: self._save())
        self.wait_visibility()
        self.grab_set()
        if choose_custom:
            self._entries["Rows"].focus_set()
            self._entries["Rows"].selection_range(0, tk.END)

    def _combo(self, parent: ttk.Frame, label: str, row: int, variable: tk.StringVar,
               values: tuple[str, ...]) -> ttk.Combobox:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=3)
        combo = ttk.Combobox(parent, width=18, state="readonly", textvariable=variable, values=values)
        combo.grid(row=row, column=1, sticky="ew", pady=3)
        return combo

    def _entry(self, parent: ttk.Frame, label: str, row: int, value: str) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=3)
        entry = ttk.Entry(parent, width=20)
        entry.grid(row=row, column=1, sticky="ew", pady=3)
        entry.insert(0, value)
        self._entries[label] = entry

    def _change_size(self, event: tk.Event | None = None) -> None:
        selection = self._size.get()
        if self._previous_size == "Custom":
            self._custom = {key: self._entries[key].get() for key in self._custom}
        settings = PRESETS[selection].config if selection != "Custom" else None
        values = (settings.rows, settings.columns, settings.mine_count) if settings else tuple(self._custom.values())
        for label, value in zip(self._custom, values):
            entry = self._entries[label]
            entry.configure(state="normal")
            entry.delete(0, tk.END)
            entry.insert(0, str(value))
            if settings is not None:
                entry.configure(state="disabled")
        self._previous_size = selection

    def _change_mode(self, event: tk.Event | None = None) -> None:
        traditional = self._mode.get() == Mode.TRADITIONAL.value
        if traditional:
            self._difficulty.set(DIFFICULTIES[0])
        self._difficulty_combo.configure(state="disabled" if traditional else "readonly")

    def _save(self) -> None:
        def number(label: str) -> int:
            try:
                return int(self._entries[label].get())
            except ValueError as error:
                raise ValueError(f"{label} must be an integer.") from error

        try:
            seed = self._entries["Seed (optional)"].get().strip()
            config = BoardConfig(number("Rows"), number("Columns"), number("Mines"))
            settings = Settings(
                config=config, mode=Mode(self._mode.get()), theme=ThemeName(self._theme.get()),
                difficulty=Difficulty(self._difficulty.get().lower()), seed=number("Seed (optional)") if seed else None,
                max_attempts=number("Generation attempts"), max_seconds=float(self._entries["Generation seconds"].get()),
                cell_size=number("Cell size (optional)") if self._entries["Cell size (optional)"].get().strip() else None,
                collect_statistics=self._statistics.get(),
            )
        except (TypeError, ValueError) as error:
            self._error.set(str(error))
            return
        apply = self._apply
        self.destroy()
        apply(settings)

    def destroy(self) -> None:
        super().destroy()
        self._entries.clear()
        self._difficulty_combo = None
        self._apply = None
