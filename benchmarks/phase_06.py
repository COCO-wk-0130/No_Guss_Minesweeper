"""Measure mapped Tk rendering, verified generation, and cooperative cancellation."""

import argparse
import csv
import gc
import tkinter as tk
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter

from minesweeper import BoardConfig, BoardPreset, Game
from minesweeper.desktop.app import Application
from minesweeper.desktop.board_view import BoardView
from minesweeper.desktop.session import AppState
from minesweeper.desktop.settings import Settings
from minesweeper.desktop.theme import LIGHT
from minesweeper.desktop.worker import GenerationWorker
from minesweeper.difficulty import Difficulty


def milliseconds(started: float) -> float:
    return (perf_counter() - started) * 1000


def center(config: BoardConfig) -> tuple[int, int]:
    return config.rows // 2, config.columns // 2


def render_times(config: BoardConfig) -> dict[str, float]:
    root = tk.Tk()
    root.geometry("1100x760")
    view = BoardView(root, lambda _: None, lambda _: None, root.winfo_fpixels("1i") / 96)
    view.pack(fill="both", expand=True)
    root.update()
    output: dict[str, float] = {}
    size = Settings(config=config).tile_size

    def measure(name, operation):
        started = perf_counter()
        operation()
        root.update_idletasks()
        output[name] = milliseconds(started)

    try:
        game = Game(config)
        measure("initial board", lambda: view.show(game, LIGHT, size))
        measure("full redraw", lambda: view.show(game, LIGHT, size))
        game.flag((0, 0))
        measure("single update", lambda: view.draw_cells(game, ((0, 0),)))
        empty = Game(BoardConfig(config.rows, config.columns, 0))
        view.show(empty, LIGHT, size)
        root.update_idletasks()
        changed = empty.reveal(center(config))
        assert len(changed) == config.rows * config.columns
        measure("whole-board flood render", lambda: view.draw_cells(empty, changed))
        return output
    finally:
        root.destroy()


def generation_times(settings: Settings, *, cancel: bool = False) -> dict[str, list[float]]:
    # Each trial opens a new interpreter. Collect completed trial closures on the Tk thread.
    gc.collect()
    root = tk.Tk()
    worker = GenerationWorker(defer_start=True)
    app = Application(root, settings, worker=worker)
    root.update()
    started = previous = perf_counter()
    cancel_started = None
    meters: dict[str, list[float]] = {"20 ms heartbeat interval": []}
    scheduled: dict[str, str] = {}

    def schedule(label, delay, action):
        def run():
            scheduled.pop(label, None)
            action()
        scheduled[label] = root.after(delay, run)

    def heartbeat() -> None:
        nonlocal previous
        if app.session.state is AppState.GENERATING:
            meters["20 ms heartbeat interval"].append(milliseconds(previous))
            previous = perf_counter()
            schedule("heartbeat", 20, heartbeat)

    def cancel_now() -> None:
        nonlocal cancel_started
        if app.session.state is AppState.GENERATING:
            cancel_started = perf_counter()
            meters["100 ms cancel callback offset"] = [(cancel_started - started) * 1000]
            app._cancel()
            meters["cancel to READY"] = [milliseconds(cancel_started)]

    def watch() -> None:
        if cancel_started is not None and not worker.busy:
            meters["cancel to worker exit"] = [milliseconds(cancel_started)]
            root.quit()
        elif not cancel and app.session.state is not AppState.GENERATING:
            meters["generation to UI result"] = [milliseconds(started)]
            meters["verified generation core"] = [app.session.generation_seconds * 1000]
            root.quit()
        else:
            schedule("watch", 5, watch)

    try:
        app._reveal(center(settings.config))
        meters["input to generating status"] = [milliseconds(started)]
        schedule("heartbeat", 20, heartbeat)
        schedule("watch", 5, watch)
        schedule("watchdog", 8000, root.quit)
        if cancel:
            schedule("cancel", 100, cancel_now)
        root.mainloop()
        if cancel:
            assert "cancel to worker exit" in meters and app.session.state is AppState.READY
            assert app.session.game.opening is None and not app.session.verified
        else:
            assert "generation to UI result" in meters and app.session.verified, app.session.status
        return meters
    finally:
        for job in scheduled.values():
            root.after_cancel(job)
        app.close()
        heartbeat = watch = None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=7)
    parser.add_argument("--output", type=Path, default=Path("benchmarks/phase_06_performance.csv"))
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be positive")
    rows: list[dict[str, str | int | float]] = []

    def add(preset: str, metric: str, trial: int, values: list[float]) -> None:
        rows.extend({"preset": preset, "metric": metric, "trial": trial, "milliseconds": value} for value in values)

    for trial in range(args.samples):
        started = perf_counter()
        root = tk.Tk()
        application = Application(root)
        root.update()
        add("small", "startup to first frame", trial, [milliseconds(started)])
        application.close()
        for preset in BoardPreset:
            for metric, time in render_times(preset.config).items():
                add(preset.name.lower(), metric, trial, [time])

    # Use the Phase 4 center policy and fixed seeds with known completed first candidates.
    for trial in range(args.samples):
        for preset in BoardPreset:
            settings = Settings(config=preset.config, seed=0)
            for metric, values in generation_times(settings).items():
                add(preset.name.lower(), metric, trial, values)
        settings = Settings(config=BoardPreset.LARGE.config, difficulty=Difficulty.EASY, seed=0)
        for metric, values in generation_times(settings, cancel=True).items():
            add("large cancellation", metric, trial, values)

    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    groups: dict[tuple[str, str], list[float]] = {}
    for row in rows:
        groups.setdefault((str(row["preset"]), str(row["metric"])), []).append(float(row["milliseconds"]))
    for (preset, metric), group in groups.items():
        ordered = sorted(group)
        print(f"{preset:18} {metric:28} n={len(group):3} median={median(group):7.3f} ms "
              f"p95={ordered[ceil(0.95 * len(group)) - 1]:7.3f} ms max={ordered[-1]:7.3f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
