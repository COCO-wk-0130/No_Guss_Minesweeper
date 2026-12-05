"""With a mapped Tk display, exercise the actual Canvas and event loop."""

from dataclasses import replace
from time import monotonic, sleep

import pytest

tk = pytest.importorskip("tkinter")

from minesweeper import BoardConfig, BoardPreset, Cell, CellState
from minesweeper.desktop.app import Application
from minesweeper.desktop.board_view import board_position, cell_visual
from minesweeper.desktop.session import AppState
from minesweeper.desktop.settings import Mode, Settings, ThemeName
from minesweeper.desktop.theme import DARK, LIGHT
from minesweeper.difficulty import Difficulty


def test_board_coordinates_and_snapshot_glyphs_without_a_display():
    config = BoardConfig(2, 3, 1)
    assert board_position(10, 15, (10, 15), 24, config) == (0, 0)
    assert board_position(81.9, 62.9, (10, 15), 24, config) == (1, 2)
    assert board_position(82, 62, (10, 15), 24, config) is None
    assert board_position(9.9, 15, (10, 15), 24, config) is None
    for palette in (LIGHT, DARK):
        hidden = cell_visual(Cell(CellState.HIDDEN), palette)
        opened = cell_visual(Cell(CellState.REVEALED), palette)
        assert hidden[1] == opened[1] == "" and hidden[3] and not opened[3]
        assert cell_visual(Cell(CellState.FLAGGED), palette)[1] == "⚑"
        assert cell_visual(Cell(CellState.WRONG_FLAG), palette)[1] == "×"
        assert cell_visual(Cell(CellState.MINE), palette)[1] == "●"
        assert len({cell_visual(Cell(CellState.REVEALED, number), palette)[2] for number in range(1, 9)}) == 8


@pytest.fixture
def tk_root():
    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"Tcl/Tk graphical environment unavailable: {error}")
    yield root
    try:
        if root.winfo_exists():
            root.destroy()
    except tk.TclError:
        pass


def click(app, cell, button=1):
    canvas = app.board.canvas
    x, y = app.board._anchor(cell)
    middle = app.board._step / 2
    canvas.event_generate(f"<Button-{button}>", x=round(x + middle - canvas.canvasx(0)),
                          y=round(y + middle - canvas.canvasy(0)))
    app.root.update()


def wait_for_generation(app):
    deadline = monotonic() + 6
    while app.session.state is AppState.GENERATING and monotonic() < deadline:
        app.root.update()
        sleep(0.004)


@pytest.mark.parametrize("preset", tuple(BoardPreset))
def test_mapped_window_plays_a_verified_board_from_each_preset(tk_root, preset):
    app = Application(tk_root, Settings(config=preset.config, seed=0))
    try:
        tk_root.update()
        assert tk_root.winfo_ismapped()
        assert app.session.state is AppState.READY and app._badge.get() == "No-guess"
        config = preset.config
        clicked = (config.rows // 2, config.columns // 2)
        click(app, clicked)
        wait_for_generation(app)
        assert app.session.verified, app.session.status
        assert app.session.game.opening.position == clicked
        assert app._badge.get() == "Verified no-guess"
        assert app.session.game.cell_at(clicked).state is CellState.REVEALED
        assert len(app.board._items) == config.rows * config.columns
        assert not any(app.board.canvas.itemcget(parts[2], "text") in ("●", "✹")
                       for parts in app.board._items.values())
    finally:
        app.close()


def test_mapped_window_settings_theme_scaling_flag_and_restart(tk_root):
    tk_root.tk.call("tk", "scaling", 2.0)
    app = Application(tk_root, Settings(config=BoardConfig(1, 2, 0), seed=10, difficulty=Difficulty.EASY))
    try:
        tk_root.update()
        assert app.board._step >= 44
        click(app, (0, 1), button=3)
        assert app.session.remaining_mines == -1
        click(app, (0, 0))
        wait_for_generation(app)
        assert app.session.state is AppState.PLAYING and app.session.verified
        click(app, (0, 1), button=3)
        click(app, (0, 0))
        assert app.session.state is AppState.WON and app._status.get() == "You won!"
        app.restart_button.invoke()
        assert app.session.state is AppState.PLAYING
        assert app.session.game.cell_at((0, 1)).state is CellState.FLAGGED

        app.settings_button.invoke()
        dialog = app._dialog
        dialog._theme.set(ThemeName.DARK.value)
        dialog._save()
        tk_root.update()
        assert app._palette is DARK and app.session.verified
        assert app.board.canvas.cget("background") == DARK.board

        app._apply(replace(app.session.settings, config=BoardPreset.LARGE.config, mode=Mode.TRADITIONAL,
                           difficulty=Difficulty.ANY))
        tk_root.geometry("980x750")
        tk_root.update()
        assert str(app.difficulty_combo.cget("state")) == "disabled"
        assert app.board.canvas.xview()[1] < 1
        app.board.canvas.xview_moveto(1)
        tk_root.update()
        assert app.board.canvas.xview()[0] > 0
        assert "Verified" not in app._badge.get()
    finally:
        app.close()


def test_repeated_settings_can_be_closed_before_a_live_generation_request(tk_root):
    app = Application(tk_root, Settings(config=BoardConfig(1, 1, 0)))
    try:
        tk_root.update()
        for _ in range(4):
            app.settings_button.invoke()
            app._dialog._save()
            tk_root.update()
        click(app, (0, 0))
        wait_for_generation(app)
        assert app.session.state is AppState.WON and app.session.verified
    finally:
        app.close()
