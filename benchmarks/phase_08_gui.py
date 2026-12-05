"""Matched Tk rendering, worker responsiveness, and shutdown measurements."""

import gc
import tkinter as tk
from time import perf_counter, sleep

from benchmarks.phase_06 import center, generation_times, render_times
from benchmarks.phase_07 import measure_case, measure_gui
from minesweeper import BoardPreset
from minesweeper.desktop.app import Application
from minesweeper.desktop.session import AppState
from minesweeper.desktop.settings import Mode, Settings
from minesweeper.desktop.worker import GenerationWorker
from minesweeper.difficulty import Difficulty


HINT_POSITIONS = {
    ("small", "easy", 0, "early", "absent"),
    ("medium", "easy", 0, "early", "absent"),
    ("large", "normal", 11103133428834002334, "early", "absent"),
    ("medium", "normal", 15921556852572072307, "before_subset", "correct"),
    ("large", "hard", 0, "before_csp", "correct"),
    ("reference", "expert", 31, "before_global", "correct"),
}
STRESS_POSITION = ("large", "hard", 0, "before_csp", "correct")


def pointer_and_shutdown(preset, *, close_with_work: bool, environment: dict) -> dict[str, float]:
    gc.collect()
    root = tk.Tk()
    worker = GenerationWorker(defer_start=True)
    config = preset.config
    settings = Settings(config=config, seed=0,
                        difficulty=Difficulty.EASY if close_with_work else Difficulty.ANY,
                        mode=Mode.NO_GUESS if close_with_work else Mode.TRADITIONAL)
    app = Application(root, settings, worker=worker)
    try:
        root.update()
        environment.update(tcl=root.tk.call("info", "patchlevel"), tk=root.tk.call("package", "present", "Tk"),
                           screen_width=root.winfo_screenwidth(), screen_height=root.winfo_screenheight(),
                           pixels_per_inch=root.winfo_fpixels("1i"))
        target = center(config)
        x, y = app.board._anchor(target)
        canvas = app.board.canvas
        half = app.board._step / 2
        started = perf_counter()
        canvas.event_generate("<Button-1>", x=round(x + half - canvas.canvasx(0)),
                              y=round(y + half - canvas.canvasy(0)))
        root.update_idletasks()
        input_render_ms = (perf_counter() - started) * 1000
        if close_with_work:
            deadline = perf_counter() + 3
            while app.session.attempt == 0 and perf_counter() < deadline:
                root.update()
                sleep(0.001)
            assert app.session.state is AppState.GENERATING and app.session.attempt > 0 and worker.busy
        else:
            assert app.session.state is AppState.PLAYING
        closing = perf_counter()
        app.close()
        window_ms = (perf_counter() - closing) * 1000
        deadline = closing + 3
        while worker.busy and perf_counter() < deadline:
            sleep(0.001)
        assert not worker.busy
        return {
            "pointer input to render": input_render_ms,
            "close to window destruction": window_ms,
            "close to worker exit": (perf_counter() - closing) * 1000,
        }
    finally:
        app.close()


def gui_suite(output, hint_cases, write_csv):
    samples = []
    hints = {}
    environment = {}

    def add(workload, configuration, trial, metric, values):
        for index, value in enumerate(values):
            samples.append(dict(workload=workload, configuration=configuration, trial=trial, metric=metric,
                                observation=index, milliseconds=value))

    for trial in range(3):
        for preset in BoardPreset:
            name = preset.name.lower()
            gc.collect()
            for metric, value in render_times(preset.config).items():
                add("render", name, trial, metric, [value])
            for metric, value in pointer_and_shutdown(preset, close_with_work=False, environment=environment).items():
                add("idle app", name, trial, metric, [value])
            for metric, values in generation_times(Settings(config=preset.config, seed=0)).items():
                add("ordinary generation", name, trial, metric, values)
        large = BoardPreset.LARGE
        settings = Settings(config=large.config, difficulty=Difficulty.EASY, seed=0)
        for metric, values in generation_times(settings, cancel=True).items():
            add("cancel generation", "large", trial, metric, values)
        for metric, value in pointer_and_shutdown(large, close_with_work=True, environment=environment).items():
            add("close during generation", "large", trial, metric, [value])

    for case in hint_cases:
        identifier = case.preset, case.difficulty, case.seed
        if not any(identifier == position[:3] for position in HINT_POSITIONS):
            continue
        for row, view in measure_case(case):
            key = (*identifier, row["stage"], row["flags"])
            if key in HINT_POSITIONS:
                hints[key] = case, view
    assert set(hints) == HINT_POSITIONS
    hint_trials = []
    for key, (case, view) in sorted(hints.items()):
        for trial in range(3):
            hint_trials.append(dict(stage=key[3], flag_variant=key[4], repeat_index=trial, **measure_gui(case, view)))
    case, view = hints[STRESS_POSITION]
    for condition in ({"stale": True}, {"repeats": 40}):
        hint_trials.append(dict(stage=STRESS_POSITION[3], flag_variant=STRESS_POSITION[4], repeat_index=0,
                                **measure_gui(case, view, **condition)))
    assert not any(row["mutation"] or row["stale_displayed"] for row in hint_trials)
    write_csv(output / "gui.csv", samples)
    write_csv(output / "gui_hints.csv", hint_trials)
    write_csv(output / "gui_environment.csv", [environment])
