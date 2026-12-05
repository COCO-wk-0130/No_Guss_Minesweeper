"""Scrollable Tk Canvas board and viewport-to-cell conversion."""

import tkinter as tk
from tkinter import font, ttk

from ..board import BoardConfig, Position
from ..game import Cell, CellState, Game
from ..hint_presentation import HintPresentation
from .theme import Palette


_COVERED = Cell(CellState.HIDDEN)


def board_position(x: float, y: float, origin: tuple[int, int], step: int, config: BoardConfig) -> Position | None:
    column, row = int((x - origin[0]) // step), int((y - origin[1]) // step)
    if 0 <= row < config.rows and 0 <= column < config.columns:
        return row, column
    return None


def cell_visual(cell: Cell, palette: Palette) -> tuple[str, str, str, bool]:
    """Return tile fill, glyph, glyph color, and raised top edge."""
    if cell.state is CellState.HIDDEN:
        return palette.hidden, "", palette.text, True
    if cell.state is CellState.FLAGGED:
        return palette.hidden, "⚑", palette.flag, True
    if cell.state is CellState.WRONG_FLAG:
        return palette.loss_fill, "×", palette.loss, False
    if cell.state is CellState.EXPLODED:
        return palette.loss_fill, "✹", palette.loss, False
    if cell.state is CellState.MINE:
        return palette.revealed, "●", palette.text, False
    clue = cell.adjacent_mines or 0
    return palette.revealed, str(clue) if clue else "", palette.numbers[clue - 1] if clue else palette.text, False


class BoardView(ttk.Frame):
    def __init__(self, master: tk.Misc, on_reveal, on_flag, scale: float) -> None:
        super().__init__(master, style="Board.TFrame", padding=(1, 1, 1, 1))
        self.canvas = tk.Canvas(self, highlightthickness=2, borderwidth=0, takefocus=True)
        self._xbar = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self._ybar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=self._xbar.set, yscrollcommand=self._ybar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self._ybar.grid(row=0, column=1, sticky="ns")
        self._xbar.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self._reveal, self._flag = on_reveal, on_flag
        self._scale = scale
        self._padding = max(10, round(16 * scale))
        self._step = round(30 * scale)
        self._origin = (self._padding, self._padding)
        self._config: BoardConfig | None = None
        self._palette: Palette | None = None
        self._items: dict[Position, tuple[int, int, int]] = {}
        self._tile_pool: list[tuple[int, int, int]] = []
        self._painted: dict[Position, Cell] = {}
        self._hint_geometry: tuple[frozenset[Position], ...] | None = None
        self._selected = (0, 0)
        self._cursor: int | None = None
        self._enabled = True
        self._waiting = False
        family = font.nametofont("TkDefaultFont").actual("family")
        self._clue_font = font.Font(family=family, size=-max(14, round(self._step * 0.58)), weight="bold")
        self._symbol_font = font.Font(family="Segoe UI Symbol" if self.tk.call("tk", "windowingsystem") == "win32"
                                     else family, size=-max(14, round(self._step * 0.62)), weight="bold")
        self._hint_font = font.Font(family=family, size=-max(10, round(self._step * 0.34)), weight="bold")
        self.canvas.bind("<Configure>", lambda _: self._recenter())
        for event in ("<Button-1>", "<Button-2>"):
            self.canvas.bind(event, lambda e: self._click(e, self._reveal))
        self.canvas.bind("<Button-3>", lambda e: self._click(e, self._flag))
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Shift-MouseWheel>", lambda e: self._wheel(e, horizontal=True))
        for key, direction in (("Up", (-1, 0)), ("Down", (1, 0)), ("Left", (0, -1)), ("Right", (0, 1))):
            self.canvas.bind(f"<{key}>", lambda _, move=direction: self._move_cursor(*move))
        self.canvas.bind("<Return>", lambda _: self._activate(self._reveal))
        self.canvas.bind("<space>", lambda _: self._activate(self._reveal))
        self.canvas.bind("<Key-f>", lambda _: self._activate(self._flag))
        for event in ("<FocusIn>", "<FocusOut>"):
            self.canvas.bind(event, lambda _: self._show_cursor())

    def _click(self, event: tk.Event, action) -> str:
        if self._enabled and self._config is not None:
            position = board_position(self.canvas.canvasx(event.x), self.canvas.canvasy(event.y),
                                      self._origin, self._step, self._config)
            if position is not None:
                self._selected = position
                self.canvas.focus_set()
                self._show_cursor()
                action(position)
        return "break"

    def _activate(self, action) -> str:
        if self._enabled and self._config is not None:
            action(self._selected)
        return "break"

    def _move_cursor(self, dr: int, dc: int) -> str:
        if self._enabled and self._config is not None:
            row, column = self._selected
            self._selected = (max(0, min(row + dr, self._config.rows - 1)),
                              max(0, min(column + dc, self._config.columns - 1)))
            self._show_cursor()
            self._scroll_to(self._selected)
        return "break"

    def _scroll_to(self, cell: Position) -> None:
        x, y = self._anchor(cell)
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        left, top = self.canvas.canvasx(0), self.canvas.canvasy(0)
        assert self._config is not None
        if x < left or x + self._step > left + width:
            total = max(width, self._config.columns * self._step + 2 * self._padding)
            self.canvas.xview_moveto(max(0.0, (x - width / 2) / total))
        if y < top or y + self._step > top + height:
            total = max(height, self._config.rows * self._step + 2 * self._padding)
            self.canvas.yview_moveto(max(0.0, (y - height / 2) / total))

    def _wheel(self, event: tk.Event, horizontal: bool = False) -> str:
        amount = -1 if event.delta > 0 else 1
        if horizontal:
            self.canvas.xview_scroll(amount, "units")
        else:
            self.canvas.yview_scroll(amount, "units")
        return "break"

    def _anchor(self, cell: Position) -> tuple[int, int]:
        return self._origin[0] + cell[1] * self._step, self._origin[1] + cell[0] * self._step

    def _show_cursor(self) -> None:
        if self._cursor is None:
            return
        shown = self._enabled and self.canvas.focus_get() is self.canvas
        self.canvas.itemconfigure(self._cursor, state="normal" if shown else "hidden")
        if shown:
            x, y = self._anchor(self._selected)
            self.canvas.coords(self._cursor, x + 2, y + 2, x + self._step - 2, y + self._step - 2)

    def _recenter(self) -> None:
        if self._config is None:
            return
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        board_w, board_h = self._config.columns * self._step, self._config.rows * self._step
        content_w, content_h = board_w + 2 * self._padding, board_h + 2 * self._padding
        full_w, full_h = self.winfo_width() - 2, self.winfo_height() - 2
        horizontal = content_w > full_w
        vertical = content_h > full_h - (self._xbar.winfo_reqheight() if horizontal else 0)
        horizontal = horizontal or (vertical and content_w > full_w - self._ybar.winfo_reqwidth())
        for bar, visible in ((self._xbar, horizontal), (self._ybar, vertical)):
            if visible and not bar.winfo_manager():
                bar.grid()
            elif not visible and bar.winfo_manager():
                bar.grid_remove()
        x, y = max(self._padding, (width - board_w) // 2), max(self._padding, (height - board_h) // 2)
        if (x, y) != self._origin:
            self.canvas.move("cells", x - self._origin[0], y - self._origin[1])
            self.canvas.move("hint", x - self._origin[0], y - self._origin[1])
            self._origin = x, y
        self.canvas.configure(scrollregion=(0, 0, max(width, content_w), max(height, content_h)))
        self._show_cursor()

    def _create_grid(self, config: BoardConfig, step: int) -> None:
        self.show_hint(None)
        previous_size = len(self._items)
        self._items.clear()
        self._painted.clear()
        self._config, self._step = config, step
        self._selected = (0, 0)
        self._clue_font.configure(size=-max(13, round(step * 0.58)))
        self._symbol_font.configure(size=-max(14, round(step * 0.62)))
        self._hint_font.configure(size=-max(10, round(step * 0.34)))
        self._recenter()
        gap = max(1, round(self._scale))
        palette = self._palette
        assert palette is not None
        tile_style = dict(fill=palette.hidden, outline=palette.border)
        edge_style = dict(fill=palette.raised)
        glyph_style = dict(fill=palette.text, font=self._symbol_font)
        # Reuse native Canvas items across grid sizes. Tk can retain allocations
        # when thousands of text and shape items are repeatedly deleted and recreated.
        for index, cell in enumerate(config.positions()):
            x, y = self._anchor(cell)
            tile_coords = (x + gap, y + gap, x + step - gap, y + step - gap)
            edge_coords = (x + 2 * gap, y + 2 * gap, x + step - 2 * gap, y + 2 * gap)
            glyph_coords = (x + step / 2, y + step / 2)
            if index < len(self._tile_pool):
                items = self._tile_pool[index]
                tile, edge, glyph = items
                self.canvas.coords(tile, *tile_coords)
                self.canvas.coords(edge, *edge_coords)
                self.canvas.coords(glyph, *glyph_coords)
                self.canvas.itemconfigure(tile, state="normal", **tile_style)
                self.canvas.itemconfigure(edge, state="normal", **edge_style)
                self.canvas.itemconfigure(glyph, state="normal", text="", **glyph_style)
            else:
                items = (
                    self.canvas.create_rectangle(*tile_coords, **tile_style, tags="cells"),
                    self.canvas.create_line(*edge_coords, **edge_style, tags="cells"),
                    self.canvas.create_text(*glyph_coords, **glyph_style, tags="cells"),
                )
                self._tile_pool.append(items)
            self._items[cell] = items
            self._painted[cell] = _COVERED
        for items in self._tile_pool[len(self._items):previous_size]:
            for item in items:
                self.canvas.itemconfigure(item, state="hidden")
        if self._cursor is None:
            self._cursor = self.canvas.create_rectangle(0, 0, 0, 0, width=max(2, round(2 * self._scale)),
                                                        outline=palette.accent, state="hidden")
        self.canvas.tag_raise(self._cursor)
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)
        self._show_cursor()

    def show(self, game: Game, palette: Palette, cell_size: int) -> None:
        if self._palette != palette:
            self._palette = palette
            self._painted.clear()
            self.show_hint(None)
            self.canvas.configure(background=palette.board, highlightbackground=palette.border,
                                  highlightcolor=palette.accent)
            if self._cursor is not None:
                self.canvas.itemconfigure(self._cursor, outline=palette.accent)
        step = round(cell_size * self._scale)
        if self._config != game.config or self._step != step:
            self._create_grid(game.config, step)
        self.draw_cells(game, game.config.positions())

    def show_hint(self, hint: HintPresentation | None, *, focus: bool = False) -> None:
        if hint is None:
            if self._hint_geometry is not None:
                self.canvas.delete("hint")
                self._hint_geometry = None
            return
        geometry = hint.area, hint.clues, hint.safe, hint.mines
        if geometry != self._hint_geometry:
            self.canvas.delete("hint")
            self._draw_hint(hint)
            self._hint_geometry = geometry
        if focus and (cells_to_show := hint.safe | hint.mines or hint.clues or hint.area):
            self._scroll_to(min(cells_to_show))

    def _draw_hint(self, hint: HintPresentation) -> None:
        palette = self._palette
        assert palette is not None
        targets = hint.safe | hint.mines
        margin = max(3, round(3 * self._scale))
        for cells, tag, color, dash, symbol in (
            (hint.area - targets, "hint-area", palette.muted, (1, 3), ""),
            (hint.clues, "hint-clue", palette.text, (), ""),
            (hint.safe, "hint-safe", palette.accent, (), "✓"),
            (hint.mines, "hint-mine", palette.flag, (4, 2), "×"),
        ):
            for cell in sorted(cells):
                x, y = self._anchor(cell)
                right, bottom = x + self._step - margin, y + self._step - margin
                self.canvas.create_rectangle(x + margin, y + margin, right, bottom, outline=color,
                                             width=max(1, round(2 * self._scale)), dash=dash,
                                             tags=("hint", tag))
                if symbol:
                    self.canvas.create_text(right - 1, y + margin, text=symbol, anchor="ne", fill=color,
                                            font=self._hint_font, tags=("hint", tag))
        self.canvas.tag_raise(self._cursor)

    def draw_cells(self, game: Game, positions) -> None:
        palette = self._palette
        assert palette is not None
        for position in positions:
            cell = game.display_cell_at(position)
            if cell == self._painted.get(position):
                continue
            tile, edge, glyph = self._items[position]
            fill, text, color, raised = cell_visual(cell, palette)
            self.canvas.itemconfigure(tile, fill=fill, outline=palette.border if raised else palette.board)
            self.canvas.itemconfigure(edge, fill=palette.raised, state="normal" if raised else "hidden")
            self.canvas.itemconfigure(glyph, text=text, fill=color,
                                      font=self._clue_font if cell.state is CellState.REVEALED else self._symbol_font)
            self._painted[position] = cell

    def set_enabled(self, enabled: bool, *, waiting: bool = False) -> None:
        if self._enabled != enabled or self._waiting != waiting:
            self._enabled = enabled
            self._waiting = waiting
            self.canvas.configure(cursor="watch" if waiting else "")
            self._show_cursor()

    def disconnect(self) -> None:
        """Break widget callback ownership before Tcl is destroyed on the GUI thread."""
        self._enabled = False
        self._reveal = self._flag = None

    def destroy(self) -> None:
        self.disconnect()
        super().destroy()
        self.canvas = self._xbar = self._ybar = None
