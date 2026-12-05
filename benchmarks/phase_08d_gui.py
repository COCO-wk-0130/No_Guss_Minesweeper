"""Measure mapped Tk event handling, worker handoff, rendering, and shutdown."""

import argparse
import gc
import platform
import queue
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from time import perf_counter, process_time, sleep

from benchmarks import phase_07, phase_08a
from benchmarks.phase_06 import center, render_times
from benchmarks.phase_08_gui import HINT_POSITIONS
from benchmarks.phase_08b import source_digest, windows_working_set
from minesweeper import BoardConfig, BoardPreset, Game
from minesweeper.desktop.app import Application
from minesweeper.desktop.session import AppState
from minesweeper.desktop.settings import Mode, Settings, ThemeName
from minesweeper.desktop.worker import GenerationProgress, GenerationWorker
from minesweeper.difficulty import Difficulty
from minesweeper.generator import generate
from minesweeper.hints import find_hint
from minesweeper.solver_session import view_from_game


def milliseconds(started, finished):
    return (finished - started) * 1000


def mapped_root():
    gc.collect()
    # The Windows bundled Tcl runtime sometimes fails to read a script during startup.
    for attempt in range(3):
        try:
            return tk.Tk()
        except tk.TclError:
            if attempt == 2:
                raise
            gc.collect()


class ObservedQueue(queue.SimpleQueue):
    def __init__(self, marks):
        super().__init__()
        self.marks = marks

    def put(self, item):
        if not isinstance(item, GenerationProgress):
            self.marks["enqueued"] = perf_counter()
        super().put(item)


class ObservedApp(Application):
    def __init__(self, root, settings, *, worker, marks):
        self.marks = marks
        super().__init__(root, settings, worker=worker)

    def _tick(self):
        super()._tick()
        if "dequeued" in self.marks and "adoption_end" not in self.marks:
            self.marks["adoption_end"] = perf_counter()
            self.root.after_idle(self._rendered)

    def _rendered(self):
        self.marks["rendered"] = perf_counter()
        self.root.quit()


def hint_positions():
    selected = {}
    for case in phase_08a.hint_cases():
        identifier = case.preset, case.difficulty, case.seed
        if not any(item[:3] == identifier for item in HINT_POSITIONS):
            continue
        for stage, game in phase_07.snapshots(case):
            visible = view_from_game(game)
            for variant, flags in (("absent", ()), ("correct", visible.flags)):
                key = (*identifier, stage, variant)
                if key in HINT_POSITIONS:
                    selected[key] = case, visible, flags
    assert set(selected) == HINT_POSITIONS
    return selected


def play_to_view(case, visible, flags):
    game = Game.from_layout(case.layout, case.first)
    for cell in sorted(visible.revealed):
        game.reveal(cell)
    for cell in sorted(flags):
        game.flag(cell)
    assert view_from_game(game).revealed == visible.revealed
    return game


def scenarios():
    for preset in BoardPreset:
        yield f"{preset.name.lower()}_any", Settings(config=preset.config, seed=0), None, ""
    for tier, seed in ((Difficulty.EASY, 0), (Difficulty.NORMAL, 1), (Difficulty.HARD, 0), (Difficulty.EXPERT, 2)):
        yield f"large_{tier.value}", Settings(config=BoardPreset.LARGE.config, seed=seed, difficulty=tier), None, ""
    narrow = Settings(config=BoardConfig(1, 3, 1), seed=0, max_attempts=2, difficulty=Difficulty.EXPERT)
    yield "rapid_retry", narrow, None, "retry"
    long = Settings(config=BoardPreset.LARGE.config, seed=2, difficulty=Difficulty.EXPERT)
    yield "cancel_generation", long, None, "cancel"
    yield "close_generation", long, None, "close"
    for index, (key, fixture) in enumerate(sorted(hint_positions().items())):
        case, _, _ = fixture
        settings = Settings(config=case.layout.config, seed=case.seed, mode=Mode.TRADITIONAL)
        yield f"hint_{key[0]}_{key[3]}_{index}", settings, fixture, ""


def measure_job(name, settings, fixture, action, trial, *, worker_factory=None):
    marks = {}
    intervals = []
    startup = perf_counter()
    root = mapped_root()

    def working(call, *args, **kwargs):
        marks["worker_begin"] = perf_counter()
        try:
            return call(*args, **kwargs)
        finally:
            marks["worker_end"] = perf_counter()

    if worker_factory is None:
        worker = GenerationWorker(lambda *args, **kwargs: working(generate, *args, **kwargs),
                                  infer_hint=lambda *args, **kwargs: working(find_hint, *args, **kwargs),
                                  defer_start=True)
        worker._queue = ObservedQueue(marks)
    else:
        worker = worker_factory(marks)
    app = ObservedApp(root, settings, worker=worker, marks=marks)
    root.update()
    startup_ms = milliseconds(startup, perf_counter())
    if fixture:
        app.session.game = play_to_view(*fixture)
        app.session._start_play()
        app._redraw()
        app._refresh()
        root.update()
    original_poll, original_snapshot = worker.poll, app.session.hints.request
    original_draw, original_overlay = app.board.draw_cells, app.board.show_hint
    original_submit_hint = worker.submit_hint

    def poll():
        replies = original_poll()
        if any(not isinstance(reply, GenerationProgress) for reply in replies):
            marks["dequeued"] = perf_counter()
        return replies

    def mark_snapshot(game):
        marks["snapshot_begin"] = perf_counter()
        return original_snapshot(game)

    def submitted(request):
        marks["snapshot_end"] = perf_counter()
        return original_submit_hint(request)

    def draw(call, *args, **kwargs):
        started = perf_counter()
        try:
            return call(*args, **kwargs)
        finally:
            marks["drawing_ms"] = marks.get("drawing_ms", 0.0) + milliseconds(started, perf_counter())

    worker.poll, worker.submit_hint = poll, submitted
    app.session.hints.request = mark_snapshot
    app.board.draw_cells = lambda *args: draw(original_draw, *args)
    app.board.show_hint = lambda *args, **kwargs: draw(original_overlay, *args, **kwargs)
    last_beat = 0.0
    beat_job = watchdog = action_job = None

    def beat():
        nonlocal last_beat, beat_job
        now = perf_counter()
        intervals.append(milliseconds(last_beat, now))
        last_beat = now
        beat_job = root.after(15, beat)

    def interrupt():
        nonlocal action_job
        action_job = None
        marks["cancel"] = perf_counter()
        if action == "close":
            root.quit()
        else:
            app._cancel()
            marks["cancel_status"] = perf_counter()

    def click():
        nonlocal last_beat, beat_job, action_job
        marks["input"] = last_beat = perf_counter()
        if fixture:
            app.hint_button.invoke()
        else:
            app._reveal((0, 1) if action == "retry" else center(settings.config))
        marks["pending_published"] = perf_counter()
        root.after_idle(lambda: marks.setdefault("pending_idle", perf_counter()))
        beat_job = root.after(15, beat)
        if action in ("cancel", "close"):
            action_job = root.after(80, interrupt)

    timing = {}
    cpu = process_time()
    try:
        watchdog = root.after(8500, root.quit)
        root.after(0, click)
        root.mainloop()
        assert "rendered" in marks or (action == "close" and "cancel" in marks), (name, marks)
        timing = dict(name=name, trial=trial, startup_ms=startup_ms, cpu_ms=(process_time() - cpu) * 1_000,
                      status=app.session.status if not fixture else app.session.hints.status.name,
                      hint_technique=(app.session.hints._finish.result.hint.technique.name
                                      if fixture and app.session.hints._finish.result.hint else ""),
                      canvas_ms=marks.get("drawing_ms", 0.0),
                      heartbeat_ms_requested=15)
        for field, start, stop in (
            ("input_handler_ms", "input", "pending_published"), ("pending_idle_ms", "input", "pending_idle"),
            ("snapshot_ms", "snapshot_begin", "snapshot_end"), ("dispatch_ms", "pending_published", "worker_begin"),
            ("worker_ms", "worker_begin", "worker_end"), ("enqueue_ms", "worker_end", "enqueued"),
            ("poll_delay_ms", "enqueued", "dequeued"), ("adoption_and_draw_ms", "dequeued", "adoption_end"),
            ("adoption_idle_ms", "adoption_end", "rendered"), ("input_to_display_ms", "input", "rendered"),
            ("cancel_callback_ms", "input", "cancel"), ("cancel_status_ms", "cancel", "cancel_status"),
        ):
            timing[field] = milliseconds(marks[start], marks[stop]) if start in marks and stop in marks else ""
        if action == "retry":
            assert app.session.state is AppState.READY
            root.after_cancel(beat_job)
            beat_job = None
            retry_started = perf_counter()
            app._reveal((0, 1))
            retry_watchdog = root.after(1000, root.quit)
            marks.pop("adoption_end", None)
            marks.pop("dequeued", None)
            try:
                root.mainloop()
            finally:
                root.after_cancel(retry_watchdog)
            assert "adoption_end" in marks and app.session.state is AppState.READY and not app.session.verified
            timing["retry_ms"] = milliseconds(retry_started, perf_counter())
        else:
            timing["retry_ms"] = ""
    finally:
        for job in (beat_job, watchdog, action_job):
            if job is not None:
                root.after_cancel(job)
        closing = perf_counter()
        app.close()
        timing["shutdown_ms"] = milliseconds(closing, perf_counter())
    deadline = perf_counter() + 2
    while worker.busy and perf_counter() < deadline:
        sleep(.001)
    assert not worker.busy, name
    timing["shutdown_worker_exit_ms"] = milliseconds(closing, perf_counter())
    timing["cancel_worker_exit_ms"] = (milliseconds(marks["cancel"], marks["worker_end"])
                                      if "cancel" in marks and "worker_end" in marks else "")
    return timing, intervals


def measure_idle(trial):
    root, marks = mapped_root(), {}
    app = ObservedApp(root, Settings(), worker=GenerationWorker(defer_start=True), marks=marks)
    ticks = 0
    original_poll = app.session.poll

    def poll():
        nonlocal ticks
        ticks += 1
        return original_poll()

    try:
        root.update()
        app.session.poll = poll
        root.after(750, root.quit)
        start, cpu = perf_counter(), process_time()
        root.mainloop()
        return dict(trial=trial, wall_ms=milliseconds(start, perf_counter()),
                    cpu_ms=milliseconds(cpu, process_time()), polls=ticks)
    finally:
        app.close()


def render_extra(trial):
    root = mapped_root()
    settings = Settings(config=BoardConfig(36, 50, 400), mode=Mode.TRADITIONAL, seed=0)
    app = Application(root, settings)
    try:
        root.update()
        app._reveal(center(settings.config))
        root.update()
        for name, action in (
            ("theme", lambda: app._apply(replace(settings, theme=ThemeName.DARK))),
            ("resize", lambda: root.geometry("760x575")),
            ("restart", app._restart), ("new_game", app._new_game),
        ):
            start = perf_counter()
            action()
            root.update_idletasks()
            yield dict(trial=trial, configuration="custom_36x50", operation=name,
                       milliseconds=milliseconds(start, perf_counter()))
    finally:
        app.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=6)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--idle", action="store_true")
    args = parser.parse_args()
    if args.idle:
        args.output.mkdir(parents=True, exist_ok=True)
        phase_08a.write_csv(args.output / "gui_idle.csv", [measure_idle(i) for i in range(args.trials)])
        return
    jobs, beats, renders = [], [], []
    rss_start, _ = windows_working_set() if platform.system() == "Windows" else (None, None)
    sequence = tuple(scenarios())
    root = mapped_root()
    environment = dict(platform=platform.platform(), python=platform.python_version(), source=source_digest(),
                       tk=root.tk.call("package", "present", "Tk"), tcl=root.tk.call("info", "patchlevel"),
                       screen=f"{root.winfo_screenwidth()}x{root.winfo_screenheight()}",
                       pixels_per_inch=root.winfo_fpixels("1i"))
    root.destroy()
    args.output.mkdir(parents=True, exist_ok=True)
    for trial in range(args.trials):
        order = sequence[::-1] if bool(trial % 2) ^ args.reverse else sequence
        for name, settings, fixture, action in order:
            result, intervals = measure_job(name, settings, fixture, action, trial)
            jobs.append(result)
            beats.extend(dict(name=name, trial=trial, interval_ms=value) for value in intervals)
        for preset in BoardPreset:
            gc.collect()
            renders.extend(dict(trial=trial, configuration=preset.name.lower(), operation=k, milliseconds=v)
                           for k, v in render_times(preset.config).items())
        renders.extend(render_extra(trial))
        print(f"Tk trial {trial + 1}/{args.trials}", flush=True)
    rss_end, rss_peak = windows_working_set() if platform.system() == "Windows" else (None, None)
    # Allocation samples are separate from ordinary render timings.
    import tracemalloc
    gc.collect()
    tracemalloc.start()
    list(render_extra(0))
    retained, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    write = phase_08a.write_csv
    write(args.output / "gui_jobs.csv", jobs)
    write(args.output / "gui_heartbeat.csv", beats)
    write(args.output / "gui_render.csv", renders)
    write(args.output / "gui_environment.csv", [dict(environment, trials=args.trials, rss_start=rss_start,
                                                     rss_end=rss_end, rss_peak=rss_peak,
                                                     traced_retained=retained, traced_peak=peak)])


if __name__ == "__main__":
    main()
