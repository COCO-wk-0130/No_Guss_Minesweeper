"""With a mapped Tk display, exercise the actual Canvas and event loop."""

import gc
from dataclasses import replace
from threading import Event
from time import monotonic, sleep

import pytest

tk = pytest.importorskip("tkinter")

from minesweeper import Board, BoardConfig, BoardPreset, Cell, CellState
from minesweeper.desktop.app import Application
from minesweeper.desktop.board_view import board_position, cell_visual
from minesweeper.desktop.session import AppState
from minesweeper.desktop.settings import Mode, Settings, ThemeName
from minesweeper.desktop.theme import DARK, LIGHT
from minesweeper.desktop.worker import GenerationWorker
from minesweeper.difficulty import Difficulty
from minesweeper.hint_presentation import HintLevel
from minesweeper.hints import HintOptions, HintStatus, find_hint
from minesweeper.proof_checker import ProofChecker
from minesweeper.solver_session import view_from_game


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
    # Collect callbacks left by prior roots before starting another Tcl interpreter.
    for attempt in range(3):
        gc.collect()
        try:
            root = tk.Tk()
            break
        except tk.TclError as error:
            scripts = any(name in str(error) for name in ("init.tcl", "tk.tcl", "tcl_findLibrary"))
            if attempt == 2 or not scripts:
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


def wait_for_hint(app):
    deadline = monotonic() + 3
    while app.session.hints.pending is not None and monotonic() < deadline:
        app.root.update()
        sleep(0.002)
    assert app.session.hints.pending is None


@pytest.mark.parametrize("technique,mines,flags,extra", [
    ("SUBSET", ((0, 0), (0, 2), (0, 4), (2, 0), (4, 1)), ((4, 1),), ()),
    ("CSP", ((0, 2), (0, 3), (1, 0), (1, 4), (2, 0)), ((1, 0), (1, 4), (2, 0)), ()),
    ("GLOBAL", ((0, 0), (0, 1), (1, 4), (2, 0), (4, 1)),
     ((0, 0), (0, 1), (1, 4), (4, 1)), ((0, 2), (0, 3), (0, 4), (3, 0))),
])
def test_mapped_window_displays_advanced_explanations(tk_root, monkeypatch, technique, mines, flags, extra):
    layout = Board(BoardConfig(5, 5, 5), frozenset(mines))
    monkeypatch.setattr(Board, "generate", staticmethod(lambda *_: layout))
    app = Application(tk_root, Settings(config=layout.config, mode=Mode.TRADITIONAL))
    try:
        tk_root.update()
        click(app, (2, 2))
        for cell in flags:
            click(app, cell, button=3)
        for cell in extra:
            if app.session.game.cell_at(cell).state is CellState.HIDDEN:
                click(app, cell)
        view = view_from_game(app.session.game)
        app.hint_button.invoke()
        wait_for_hint(app)
        clue_items = app.board.canvas.find_withtag("hint-clue")
        assert clue_items and not app.board.canvas.find_withtag("hint-safe")
        assert app.session.hints.presentation.level is HintLevel.HIGHLIGHT
        app.hint_button.invoke()
        assert technique in app._hint_text.get("1.0", "end")
        assert app.board.canvas.find_withtag("hint-clue") == clue_items
        assert not app.board.canvas.find_withtag("hint-safe")
        app.hint_button.invoke()
        assert app.session.hints.presentation.level is HintLevel.ANSWER
        assert app.board.canvas.find_withtag("hint-safe") or app.board.canvas.find_withtag("hint-mine")
        assert view_from_game(app.session.game) == view
        assert not app.hint_button.instate(("!disabled",))
        app.restart_button.invoke()
        tk_root.update()
        assert not app.hint_panel.winfo_ismapped() and not app.board.canvas.find_withtag("hint")
    finally:
        app.close()


def test_mapped_hint_keyboard_theme_incorrect_flag_and_dismissal(tk_root, monkeypatch):
    layout = Board(BoardConfig(1, 5, 1), frozenset({(0, 1)}))
    monkeypatch.setattr(Board, "generate", staticmethod(lambda *_: layout))
    app = Application(tk_root, Settings(config=layout.config, mode=Mode.TRADITIONAL))
    try:
        tk_root.update()
        assert app.hint_button.instate(("disabled",))
        click(app, (0, 0))
        click(app, (0, 2))
        click(app, (0, 1), button=3)
        click(app, (0, 3), button=3)
        assert app.hint_button.instate(("!disabled",))
        app.board.canvas.focus_force()
        tk_root.update()
        app.board.canvas.event_generate("<KeyPress-h>")
        wait_for_hint(app)
        assert app.session.hints.status is HintStatus.PROVEN_INCORRECT_FLAG
        assert "Remove its flag" not in app._hint_text.get("1.0", "end")
        assert not app.board.canvas.find_withtag("hint-safe") and not app.board.canvas.find_withtag("hint-mine")
        app.board.canvas.event_generate("<KeyPress-h>")
        app.board.canvas.event_generate("<KeyPress-h>")
        assert "Remove its flag" in app._hint_text.get("1.0", "end")
        assert app.session.hints.presentation.safe == {(0, 3)}
        canvas = app.board.canvas
        light_overlay = canvas.itemcget(canvas.find_withtag("hint-safe")[0], "outline")
        app._apply(replace(app.session.settings, theme=ThemeName.DARK))
        assert canvas.itemcget(canvas.find_withtag("hint-safe")[0], "outline") != light_overlay
        assert app._hint_text.cget("background") == DARK.surface
        assert app.session.game.cell_at((0, 3)).state is CellState.FLAGGED
        canvas.event_generate("<Escape>")
        tk_root.update()
        assert not canvas.find_withtag("hint") and not app.hint_panel.winfo_ismapped()
        click(app, (0, 3), button=3)
        click(app, (0, 3))
        assert app.session.state is AppState.WON and app.hint_button.instate(("disabled",))
    finally:
        app.close()


def test_mapped_traditional_board_displays_verified_ambiguity(tk_root):
    app = Application(tk_root, Settings(config=BoardConfig(1, 3, 1), seed=0, mode=Mode.TRADITIONAL))
    try:
        tk_root.update()
        click(app, (0, 1))
        app.hint_button.invoke()
        wait_for_hint(app)
        assert app.session.hints.status is HintStatus.PROVEN_AMBIGUITY
        assert "no guaranteed move" in app._hint_text.get("1.0", "end")
        assert not app.board.canvas.find_withtag("hint")
        app.dismiss_hint_button.invoke()
        tk_root.update()
        assert not app.hint_panel.winfo_ismapped()
    finally:
        app.close()


@pytest.mark.parametrize("collective", (False, True))
def test_mapped_flag_feedback_distinguishes_confirmation_and_collective_conflict(tk_root, monkeypatch, collective):
    layout = Board(BoardConfig(1, 3, 1), frozenset({(0, 1 if not collective else 0)}))
    monkeypatch.setattr(Board, "generate", staticmethod(lambda *_: layout))
    app = Application(tk_root, Settings(config=layout.config, mode=Mode.TRADITIONAL),
                      hint_options=HintOptions(max_mine_steps=0))
    try:
        tk_root.update()
        click(app, (0, 1) if collective else (0, 0))
        for cell in (((0, 0), (0, 2)) if collective else ((0, 1),)):
            click(app, cell, button=3)
        view = view_from_game(app.session.game)
        app.hint_button.invoke()
        wait_for_hint(app)
        if collective:
            assert app.session.hints.status is HintStatus.CONTRADICTORY_ASSUMPTIONS
            assert not app.board.canvas.find_withtag("hint-safe")
            assert not app.board.canvas.find_withtag("hint-mine")
        else:
            app.hint_button.invoke()
            app.hint_button.invoke()
            assert "confirms an existing flag" in app._hint_text.get("1.0", "end")
            assert app.board.canvas.find_withtag("hint-mine") and not app.board.canvas.find_withtag("hint-safe")
        assert view_from_game(app.session.game) == view
    finally:
        app.close()


@pytest.mark.parametrize("stage", ("inference", "verification"))
def test_mapped_mutation_and_window_close_cancel_live_worker(tk_root, monkeypatch, stage):
    from minesweeper import hints

    layout = Board(BoardConfig(1, 5, 1), frozenset({(0, 1)}))
    monkeypatch.setattr(Board, "generate", staticmethod(lambda *_: layout))
    started, stopped, release = Event(), Event(), Event()

    owner, name = ((hints, "_analyze_round") if stage == "inference" else (ProofChecker, "verify_batch"))
    operation = getattr(owner, name)

    def paused(*args, **kwargs):
        started.set()
        assert release.wait(3)
        return operation(*args, **kwargs)

    monkeypatch.setattr(owner, name, paused)

    def compute(view, options, *, cancelled):
        result = find_hint(view, options, cancelled=cancelled)
        assert result.status is HintStatus.CANCELLED
        stopped.set()
        return result

    worker = GenerationWorker(infer_hint=compute, defer_start=True)
    app = Application(tk_root, Settings(config=layout.config, mode=Mode.TRADITIONAL), worker=worker)
    try:
        tk_root.update()
        click(app, (0, 0))
        for close in (False, True):
            started.clear()
            stopped.clear()
            release.clear()
            app.hint_button.invoke()
            tk_root.update()
            assert started.wait(3) and "Finding" in app._hint_text.get("1.0", "end")
            if close:
                app.close()
            else:
                click(app, (0, 1), button=3)
                assert not app.hint_panel.winfo_ismapped()
            release.set()
            assert stopped.wait(3)
            deadline = monotonic() + 3
            while worker.busy and monotonic() < deadline:
                sleep(0.001)
            assert not worker.busy
            if not close:
                app.session.poll()
                assert app.session.hints.stale_results == 1
                assert not app.board.canvas.find_withtag("hint")
    finally:
        release.set()
        app.close()


def test_mapped_cancel_before_dispatch_leaves_ready_for_retry(tk_root):
    started = Event()
    from minesweeper.generator import generate

    def generate_board(*args, **kwargs):
        started.set()
        return generate(*args, **kwargs)

    worker = GenerationWorker(generate_board, defer_start=True)
    app = Application(tk_root, Settings(config=BoardConfig(1, 1, 0), seed=0), worker=worker)
    try:
        tk_root.update()
        app._reveal((0, 0))
        assert app.session.state is AppState.GENERATING and worker.busy
        app._cancel()
        tk_root.update()
        assert app.session.state is AppState.READY and not app.session.verified
        assert not started.is_set() and not worker.busy
        click(app, (0, 0))
        wait_for_generation(app)
        assert started.is_set() and app.session.verified
    finally:
        app.close()


def test_mapped_redraw_replaces_loss_tiles_on_restart_and_new_game(tk_root, monkeypatch):
    layout = Board(BoardConfig(3, 3, 2), frozenset({(0, 0), (0, 1)}))
    monkeypatch.setattr(Board, "generate", staticmethod(lambda *_: layout))
    app = Application(tk_root, Settings(config=layout.config, mode=Mode.TRADITIONAL))
    try:
        tk_root.update()
        canvas = app.board.canvas

        def text(cell):
            return canvas.itemcget(app.board._items[cell][2], "text")

        click(app, (1, 1))
        click(app, (2, 0), button=3)
        click(app, (2, 1), button=3)
        assert not text((0, 0)) and not text((0, 1)) and text((2, 0)) == "⚑"
        click(app, (1, 1))
        assert app.session.state is AppState.LOST
        assert (text((0, 0)), text((0, 1)), text((2, 0))) == ("✹", "●", "×")
        app.restart_button.invoke()
        assert not text((0, 0)) and not text((0, 1)) and text((1, 1)) == "2"
        app._new_game()
        assert all(not text(cell) for cell in layout.config.positions())
    finally:
        app.close()


def test_mapped_resize_reuses_canvas_tiles_and_clears_previous_glyphs(tk_root):
    large = BoardConfig(4, 4, 2)
    small = BoardConfig(2, 3, 1)
    app = Application(tk_root, Settings(config=large, mode=Mode.TRADITIONAL))
    try:
        tk_root.update()
        canvas = app.board.canvas
        items = set(canvas.find_all())
        click(app, (3, 3), button=3)
        assert canvas.itemcget(app.board._items[(3, 3)][2], "text") == "⚑"

        app._apply(replace(app.session.settings, config=small, theme=ThemeName.DARK))
        tk_root.update()
        assert set(canvas.find_all()) == items
        active = {item for parts in app.board._items.values() for item in parts}
        inactive = items - active - {app.board._cursor}
        assert len(active) == 3 * small.rows * small.columns
        assert all(canvas.itemcget(item, "state") == "hidden" for item in inactive)

        app._apply(replace(app.session.settings, config=large, cell_size=24))
        tk_root.update()
        assert set(canvas.find_all()) == items
        tile, _, glyph = app.board._items[(3, 3)]
        assert canvas.itemcget(tile, "state") == "normal" and canvas.itemcget(tile, "fill") == DARK.hidden
        assert canvas.itemcget(glyph, "text") == ""
        x, y = app.board._anchor((3, 3))
        assert canvas.coords(glyph) == [x + app.board._step / 2, y + app.board._step / 2]
        click(app, (3, 3), button=3)
        assert canvas.itemcget(glyph, "text") == "⚑"
    finally:
        app.close()
