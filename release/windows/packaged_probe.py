"""Exercise real Tk gameplay in source and in a separate frozen QA bundle."""

import argparse
import gc
import hashlib
import json
import sys
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from threading import Event
from time import perf_counter, sleep

from minesweeper import BoardConfig, BoardPreset, CellState
from minesweeper.desktop.app import Application
from minesweeper.desktop.session import AppState
from minesweeper.desktop.settings import Mode, Settings, ThemeName
from minesweeper.desktop.worker import GenerationWorker
from minesweeper.difficulty import Difficulty, evaluate_difficulty
from minesweeper.generator import GenerationStatus, generate
from minesweeper.hint_presentation import HintLevel
from minesweeper.hints import verify_hint
from minesweeper.solution_trace import verify_trace
from minesweeper.solver_session import view_from_game


def wait(root, condition, seconds=8):
    deadline = perf_counter() + seconds
    while not condition():
        assert perf_counter() < deadline, "Tk operation timed out"
        root.update()
        sleep(.002)
    root.update()


def click_cell(app, position, button=1):
    canvas = app.board.canvas
    app.board._scroll_to(position)
    app.root.update_idletasks()
    x, y = app.board._anchor(position)
    x -= canvas.canvasx(0)
    y -= canvas.canvasy(0)
    half = app.board._step / 2
    assert 0 <= x + half < canvas.winfo_width() and 0 <= y + half < canvas.winfo_height(), position
    canvas.event_generate(f"<Button-{button}>", x=round(x + half), y=round(y + half))
    app.root.update()


def capture(root, target, name):
    if target is None:
        return
    from PIL import ImageGrab

    root.update_idletasks()
    root.lift()
    root.update()
    sleep(.08)
    x, y = root.winfo_rootx(), root.winfo_rooty()
    ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save(target / f"phase_09_{name}.png")


def digest(value):
    return hashlib.sha256(repr(value).encode("utf-8")).hexdigest()


def check_certificate(result, settings, cell, game):
    accepted = result.accepted
    layout = accepted.game._board
    assert layout == game._board and layout.config == settings.config
    assert len(layout.mines) == settings.config.mine_count
    assert cell not in layout.mines and game.opening.position == cell
    near = {p for p in settings.config.positions() if max(abs(p[0] - cell[0]), abs(p[1] - cell[1])) <= 1}
    if settings.config.rows * settings.config.columns - len(near) >= layout.config.mine_count:
        assert layout.mines.isdisjoint(near)
    assert accepted.placement_strategy.value == "uniform"
    verify_trace(layout, cell, accepted.trace, initial_flags=accepted.initial_flags)
    if settings.difficulty is not Difficulty.ANY:
        exact = evaluate_difficulty(layout, cell, collect_metrics=False)
        assert exact.verified and exact.difficulty is settings.difficulty
    return dict(seed=accepted.candidate_seed, layout=digest(sorted(layout.mines)), proof=digest(accepted.trace))


def probe(screenshots=None):
    root = tk.Tk()
    root.geometry("+80+70")
    entered, release = Event(), Event()
    controlled = False
    results, expected, timings = [], {}, {}

    def observed(*args, **kwargs):
        if controlled:
            original = kwargs["on_attempt"]

            def hold(attempt):
                original(attempt)
                entered.set()
                assert release.wait(6), "QA worker gate expired"

            kwargs["on_attempt"] = hold
        result = generate(*args, **kwargs)
        results.append(result)
        return result

    worker = GenerationWorker(observed, defer_start=True)
    app = Application(root, worker=worker)
    try:
        root.update()
        root.geometry("+80+70")
        assert root.winfo_ismapped()
        runtime = dict(python=sys.version.split()[0], tcl=root.tk.call("info", "patchlevel"),
                       tk=root.tk.call("package", "present", "Tk"), frozen=bool(getattr(sys, "frozen", False)))
        if runtime["frozen"]:
            bundle = Path(sys._MEIPASS).resolve()
            for variable in ("tcl_library", "tk_library"):
                assert Path(str(root.tk.globalgetvar(variable))).resolve().is_relative_to(bundle)
        for preset, tier, seed in (
            (BoardPreset.SMALL, Difficulty.ANY, 0), (BoardPreset.MEDIUM, Difficulty.ANY, 0),
            (BoardPreset.LARGE, Difficulty.ANY, 0), (BoardPreset.LARGE, Difficulty.EXPERT, 2),
        ):
            label = f"{preset.name}_{tier.name}"
            settings = Settings(config=preset.config, seed=seed, difficulty=tier)
            if preset is BoardPreset.LARGE:
                settings = replace(settings, theme=ThemeName.DARK)
                root.geometry("1110x800+80+70")
            app._apply(settings)
            root.update()
            cell = (preset.config.rows // 2, preset.config.columns // 2)
            started = perf_counter()
            click_cell(app, cell)
            wait(root, lambda: app.session.state is not AppState.GENERATING)
            timings[f"{label}_generation_ms"] = (perf_counter() - started) * 1000
            assert app.session.verified and results[-1].status is GenerationStatus.ACCEPTED, app.session.status
            game = app.session.game
            visible = view_from_game(game)
            expected[label] = check_certificate(results[-1], settings, cell, game)
            assert all(app.session.game.display_cell_at(p).state is not CellState.MINE for p in game.config.positions())
            if label == "SMALL_ANY":
                capture(root, screenshots, "small_verified_light")
                started = perf_counter()
                app.hint_button.invoke()
                wait(root, lambda: app.session.hints.pending is None)
                timings["hint_to_tk_ms"] = (perf_counter() - started) * 1000
                hint = app.session.hints._finish.result.hint
                assert verify_hint(visible, hint.steps) == hint
                assert game._board.mines.isdisjoint(hint.deduction.safe_cells)
                assert set(hint.deduction.mine_cells) <= game._board.mines
                expected["hint"] = digest(hint.steps)
                for level in HintLevel:
                    assert app.session.hints.presentation.level is level
                    assert app.session.hints._finish.result.hint is hint
                    capture(root, screenshots, f"hint_{level.name.lower()}")
                    if level is not HintLevel.ANSWER:
                        app.hint_button.invoke()
                assert view_from_game(game) == visible
                app.dismiss_hint_button.invoke()
            if label == "LARGE_EXPERT" and screenshots is not None:
                capture(root, screenshots, "large_verified_dark")
                root.tk.call("ttk::combobox::Post", str(app.difficulty_combo))
                capture(root, screenshots, "difficulty_selection")
                root.tk.call("ttk::combobox::Unpost", str(app.difficulty_combo))
                root.update()
            app.restart_button.invoke()
            assert app.session.game._board is game._board and view_from_game(app.session.game) == visible

        app._apply(Settings(config=BoardConfig(36, 50, 100), mode=Mode.TRADITIONAL, seed=0))
        root.update()
        click_cell(app, (10, 10))
        assert app.session.state is AppState.PLAYING and not app.session.verified, (app.session.state, app.session.status)
        assert app.board.canvas.xview()[1] < 1
        app.board.canvas.xview_moveto(.5)
        assert app.board.canvas.xview()[0] > 0
        app._apply(replace(app.session.settings, theme=ThemeName.DARK))
        assert app.session.settings.theme is ThemeName.DARK
        expected["traditional_custom"] = digest(sorted(app.session.game._board.mines))

        app._apply(Settings(config=BoardConfig(1, 3, 1), seed=0, max_attempts=1))
        root.update()
        click_cell(app, (0, 1))
        wait(root, lambda: app.session.state is not AppState.GENERATING)
        assert results[-1].status is GenerationStatus.ATTEMPT_LIMIT and not app.session.verified
        assert app.session.game.opening is None
        click_cell(app, (0, 0))
        wait(root, lambda: app.session.state is not AppState.GENERATING)
        assert app.session.state is AppState.WON and app.session.verified
        expected["failure_retry"] = ["ATTEMPT_LIMIT", "WON"]

        for close in (False, True):
            controlled = True
            release.clear()
            entered.clear()
            app._apply(Settings(config=BoardPreset.LARGE.config, difficulty=Difficulty.EXPERT, seed=2))
            app._new_game()
            root.update()
            click_cell(app, (8, 15))
            wait(root, entered.is_set)
            started = perf_counter()
            if close:
                app.close()
            else:
                app.cancel_button.invoke()
            release.set()
            worker._thread.join(6)
            timings["shutdown_ms" if close else "cancel_ms"] = (perf_counter() - started) * 1000
            assert not worker.busy and results[-1].status is GenerationStatus.CANCELLED
            assert not app.session.verified and app.session.game.opening is None
            controlled = False
        expected["worker_cancel_and_close"] = True
        return dict(runtime=runtime, outcomes=expected, timings=timings)
    finally:
        release.set()
        app.close()
        gc.collect()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        assert not getattr(sys, "frozen", False), "Screenshot capture runs on the development host."
        args.screenshots.mkdir(parents=True, exist_ok=True)
    print(json.dumps(probe(args.screenshots), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
