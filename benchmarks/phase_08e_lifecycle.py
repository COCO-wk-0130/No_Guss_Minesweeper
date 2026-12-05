"""Exercise controlled worker races and long-running headless and mapped sessions."""

import argparse
import gc
import platform
import threading
import tkinter as tk
import tracemalloc
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from benchmarks.phase_08a import write_csv
from benchmarks.phase_08b import windows_working_set
from benchmarks.phase_08d_gui import mapped_root, measure_job, scenarios
from minesweeper import Board, BoardConfig, Game
from minesweeper import board as geometry
from minesweeper.desktop.app import Application
from minesweeper.desktop.session import AppState, GameSession
from minesweeper.desktop.settings import Mode, Settings, ThemeName
from minesweeper.desktop.worker import GenerationWorker
from minesweeper.generator import generate
from minesweeper.hints import find_hint, verify_hint
from minesweeper.solution_trace import verify_trace
from minesweeper.solver_session import view_from_game


def join_worker(worker):
    if worker._thread is not None:
        worker._thread.join(6)
    assert not worker.busy


def sample_memory(scope, cycle):
    gc.collect()
    retained, peak = tracemalloc.get_traced_memory()
    rss, rss_peak = windows_working_set() if platform.system() == "Windows" else (None, None)
    cache = geometry._neighbor_table.cache_info()
    return dict(scope=scope, cycle=cycle, traced_retained=retained, traced_peak=peak, working_set=rss,
                peak_working_set=rss_peak, cache_size=cache.currsize, cache_hits=cache.hits,
                cache_misses=cache.misses, cache_maxsize=cache.maxsize)


def headless_cycles(count):
    settings = Settings(seed=80_563)
    worker = GenerationWorker(defer_start=True)
    session = GameSession(worker, settings)
    samples = [sample_memory("headless", 0)]
    accepted = 0
    for index in range(1, count + 1):
        theme = ThemeName.DARK if index % 2 else ThemeName.LIGHT
        session.configure(replace(session.settings, theme=theme))
        session.new_game()
        assert session.state is AppState.READY and session.game.opening is None
        session.reveal((4, 4))
        worker.dispatch()
        join_worker(worker)
        assert session.poll() and session.verified
        accepted += 1
        game = session.game
        assert session.restart() and session.game._board is game._board
        assert view_from_game(session.game) == view_from_game(game)
        if index % 60 == 0 or index == count:
            samples.append(sample_memory("headless", index))
    session.close()
    join_worker(worker)
    return dict(scope="headless", cycles=count, restarts=count, new_games=count, accepted=accepted,
                canvas_reuse_checks=0), samples, []


def mapped_cycles(count, steady=0):
    root = mapped_root()
    app = Application(root, Settings(BoardConfig(36, 50, 100), mode=Mode.TRADITIONAL, seed=0))
    samples, scrolls = [], []
    try:
        root.update()
        samples.append(sample_memory("mapped", 0))
        for index in range(1, count + steady + 1):
            if index <= count and index % 5 == 1:
                size = BoardConfig(36 + index % 12, 50 + index % 15, 100)
                theme = ThemeName.DARK if index % 2 else ThemeName.LIGHT
                app._apply(replace(app.session.settings, config=size, theme=theme))
            app._reveal((10, 10))
            canvas = app.board.canvas
            items = canvas.find_all()
            layout = app.session.game._board
            app._restart()
            assert app.session.game._board is layout
            app._new_game()
            assert app.session.game._board is None
            assert items == canvas.find_all()
            root.update_idletasks()
            if index % 20 == 0 or index in (count, count + steady):
                samples.append(sample_memory("mapped", index))
        for trial in range(30):
            canvas = app.board.canvas
            left, top = 0.0, 0.0
            canvas.xview_moveto(left)
            canvas.yview_moveto(top)
            root.update_idletasks()
            began = perf_counter()
            canvas.xview_moveto(.75)
            canvas.yview_moveto(.75)
            root.update_idletasks()
            elapsed = (perf_counter() - began) * 1_000
            assert canvas.xview()[0] > left and canvas.yview()[0] > top
            scrolls.append(dict(trial=trial, rows=app.session.settings.config.rows,
                                columns=app.session.settings.config.columns, milliseconds=elapsed))
    finally:
        app.close()
    full_count = count + steady
    return dict(scope="mapped", cycles=full_count, restarts=full_count, new_games=full_count, accepted=0,
                canvas_reuse_checks=full_count), samples, scrolls


def exercise_race(scope, mode, index):
    entered, release = threading.Event(), threading.Event()
    settings = Settings(seed=11)

    def block():
        entered.set()
        assert release.wait(6), mode

    def controlled_generate(*args, **kwargs):
        if mode == "during_verification":
            def verification(*verify_args, **verify_kwargs):
                block()
                return verify_trace(*verify_args, **verify_kwargs)

            with patch("minesweeper.generator.verify_trace", verification):
                return generate(*args, **kwargs)
        if mode == "delayed_success":
            block()
            return generate(*args, **dict(kwargs, cancelled=None))
        if mode == "delayed_error":
            block()
            raise ValueError("Controlled worker error")
        attempt = kwargs["on_attempt"]

        def after_candidate_starts(number):
            attempt(number)
            block()

        return generate(*args, **dict(kwargs, on_attempt=after_candidate_starts))

    def controlled_hint(view, options, *, cancelled):
        block()
        return find_hint(view, options, cancelled=cancelled)

    worker = GenerationWorker(controlled_generate, infer_hint=controlled_hint, defer_start=True)
    app = Application(mapped_root(), settings, worker=worker) if scope == "mapped" else None
    session = app.session if app else GameSession(worker, settings)
    hint = mode.startswith("hint_")
    app_closed = False
    try:
        if app:
            app.root.update()
        if hint:
            layout = Board(BoardConfig(3, 3, 2), frozenset({(0, 0), (0, 1)}))
            session.configure(Settings(config=layout.config, mode=Mode.TRADITIONAL))
            session.game = Game.from_layout(layout, (1, 1))
            session._start_play()
            if mode == "hint_chord":
                for cell in sorted(layout.mines):
                    session.toggle_flag(cell)
            if app:
                app._redraw()
                app._refresh()
                app._hint_action()
            else:
                assert session.request_hint()
            assert not session.request_hint()
        else:
            reveal = app._reveal if app else session.reveal
            reveal((4, 4))
            reveal((3, 3))
        if mode != "before_dispatch":
            if app:
                app.root.update()
            else:
                worker.dispatch()
            assert entered.wait(6), mode
        if mode == "hint_restart":
            assert session.restart()
        elif mode == "hint_flag":
            assert session.toggle_flag((2, 2))
        elif mode == "hint_chord":
            assert session.reveal((1, 1)) and session.state is AppState.WON
        elif mode in ("shutdown", "hint_shutdown"):
            if app:
                app.close()
                app_closed = True
            else:
                session.close()
        elif mode in ("delayed_success", "delayed_error"):
            session.new_game()
        else:
            assert session.cancel_generation()
        before, game_before, visible = session.state, session.game, view_from_game(session.game)
        release.set()
        join_worker(worker)
        assert not session.poll()
        assert session.game is game_before and view_from_game(session.game) == visible
        assert session.state is before and not session.verified and session.hints.presentation is None
        if app and not app_closed:
            app._refresh()
            app.root.update_idletasks()
            assert not app.board.canvas.find_withtag("hint")
        return dict(scope=scope, cycle=index, mode=mode, entered=entered.is_set(), stale_published=0,
                    unhandled_exceptions=0, worker_remaining=0)
    finally:
        release.set()
        if app and not app_closed:
            app.close()
        elif app is None:
            session.close()
        join_worker(worker)


def retry_audit():
    size = BoardConfig(1, 3, 1)
    worker = GenerationWorker(defer_start=True)
    session = GameSession(worker, Settings(size, seed=0, max_attempts=1))
    try:
        session.reveal((0, 1))
        worker.dispatch()
        join_worker(worker)
        assert not session.poll() and session.state is AppState.READY and "limit" in session.status
        session.reveal((0, 0))
        worker.dispatch()
        join_worker(worker)
        assert session.poll() and session.verified and session.state is AppState.WON
    finally:
        session.close()
        join_worker(worker)
    return dict(scope="headless", controlled_failed_requests=1, verified_retries=1)


def hint_memory_rows():
    result = generate(Settings().config, (4, 4), 0)
    game = result.accepted.game
    view = view_from_game(game)
    known = find_hint(view).hint
    assert verify_hint(view, known.steps) == known
    yield sample_memory("hint", 0)
    for index in range(1, 301):
        result = find_hint(view)
        assert result.hint == known
        if index % 50 == 0:
            assert view_from_game(game) == view
            yield sample_memory("hint", index)


def gui_control(output):
    jobs = [item for item in scenarios() if item[0] in ("small_any", "close_generation")]
    samples = []
    for trial in range(12):
        for name, settings, fixture, action in (jobs if trial % 2 == 0 else jobs[::-1]):
            result, _ = measure_job(name, settings, fixture, action, trial)
            samples.append(result)
    write_csv(output / "gui_control.csv", samples)


def native_churn(variant, count):
    settings = Settings(BoardConfig(36, 50, 100), mode=Mode.TRADITIONAL, seed=0)
    alternative = (replace(settings, config=BoardConfig(48, 64, 100)) if variant == "shape"
                   else replace(settings, theme=ThemeName.DARK))
    root = mapped_root()
    app = Application(root, settings)
    try:
        root.update()
        max_cells = 0
        for index in range(count + 1):
            app._apply(alternative if index % 2 else settings)
            root.update_idletasks()
            config = app.session.settings.config
            max_cells = max(max_cells, config.rows * config.columns)
            pool = getattr(app.board, "_tile_pool", None)
            expected = max_cells if pool is not None else config.rows * config.columns
            assert len(app.board.canvas.find_all()) == 3 * expected + 1
            if index % 50 == 0 or index == count:
                yield sample_memory(f"native_{variant}", index)
    finally:
        app.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=("headless", "mapped", "control", "native", "primitive"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cycles", type=int)
    parser.add_argument("--steady-cycles", type=int, default=0)
    parser.add_argument("--native-variable", choices=("shape", "theme"), default="shape")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.scope == "control":
        gui_control(args.output)
        return
    if args.scope == "native":
        write_csv(args.output / f"native_{args.native_variable}.csv",
                  native_churn(args.native_variable, args.cycles or 300))
        return
    if args.scope == "primitive":
        write_csv(args.output / "native_isolation.csv", primitive_churn())
        return
    errors = []
    with patch("threading.excepthook", errors.append):
        tracemalloc.start()
        try:
            if args.scope == "headless":
                summary, samples, scrolls = headless_cycles(args.cycles or 420)
                tracemalloc.reset_peak()
                write_csv(args.output / "hint_memory.csv", hint_memory_rows())
            else:
                summary, samples, scrolls = mapped_cycles(args.cycles or 80, args.steady_cycles)
        finally:
            tracemalloc.stop()
        modes = ("before_dispatch", "shutdown", "delayed_success", "delayed_error", "during_verification",
                 "generation_cancel", "hint_restart", "hint_flag", "hint_chord", "hint_shutdown")
        races = [exercise_race(args.scope, mode, index) for index, mode in enumerate(
            modes * (10 if args.scope == "headless" else 2), 1)]
        assert not errors and not any(item.name == "minesweeper-worker" for item in threading.enumerate())
        if args.scope == "headless":
            write_csv(args.output / "retry.csv", [retry_audit()])
    write_csv(args.output / f"{args.scope}_cycles.csv", [summary])
    write_csv(args.output / f"{args.scope}_memory.csv", samples)
    write_csv(args.output / f"{args.scope}_races.csv", races)
    write_csv(args.output / "custom_scroll.csv", scrolls)


def primitive_churn():
    """Isolate Tk item creation, independent of the game and its shape cache."""
    root = mapped_root()
    root.geometry("900x700")
    try:
        for mode in ("delete", "destroy"):
            canvas = tk.Canvas(root)
            canvas.pack(fill="both", expand=True)
            root.update()
            for trial in range(161):
                if mode == "delete":
                    canvas.delete("all")
                else:
                    canvas.destroy()
                    canvas = tk.Canvas(root)
                    canvas.pack(fill="both", expand=True)
                for index in range((1_800, 3_072)[trial % 2]):
                    x, y = index % 64 * 27, index // 64 * 27
                    canvas.create_rectangle(x, y, x + 25, y + 25, fill="#ffffff")
                    canvas.create_line(x + 2, y + 2, x + 22, y + 2, fill="#ffffff")
                    canvas.create_text(x + 12, y + 12, fill="#111111")
                root.update_idletasks()
                if trial % 40 == 0:
                    rss, peak = windows_working_set()
                    yield dict(mode=mode, trial=trial, working_set=rss, peak=peak)
            canvas.destroy()
    finally:
        root.destroy()


if __name__ == "__main__":
    main()
