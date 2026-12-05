"""Measure call costs and Python allocation peaks on matched, bounded samples."""

import cProfile
import pstats
import tracemalloc
from pathlib import Path

from benchmarks import phase_07
from minesweeper import Game
from minesweeper.advanced_solver import SolverCapability
from minesweeper.difficulty import Difficulty
from minesweeper.generator import GenerationOptions, generate
from minesweeper.hints import find_hint
from minesweeper.solution_trace import verify_trace
from minesweeper.solver_session import solve, view_from_game


def profile_suite(output, write_csv):
    cases = tuple(case for case in phase_07.recorded_cases() if case.difficulty == "expert" and case.start == "center")
    large = next(case for case in cases if case.preset == "large")

    def run_solver():
        for case in cases:
            solve(Game.from_layout(case.layout, case.first), SolverCapability.GLOBAL)

    def run_verifier():
        for case in cases:
            verify_trace(case.layout, case.first, case.trace)

    def run_generation():
        for difficulty in (Difficulty.EASY, Difficulty.NORMAL, Difficulty.EXPERT):
            generate(large.layout.config, large.first, large.master_seed,
                     options=GenerationOptions(max_attempts=4, max_seconds=None, difficulty=difficulty))

    hint_games = []
    for case in cases:
        for stage, game in phase_07.snapshots(case):
            if stage not in ("early", "middle", "late", "before_global"):
                continue
            view = view_from_game(game)
            replay = Game.from_layout(case.layout, case.first)
            for cell in sorted(view.revealed):
                replay.reveal(cell)
            for cell in sorted(view.flags):
                replay.flag(cell)
            assert view_from_game(replay) == view
            hint_games.append(replay)

    def run_hints():
        for game in hint_games:
            find_hint(view_from_game(game))

    rows, memory = [], []
    for workload, count, action in (("solver", len(cases), run_solver), ("verification", len(cases), run_verifier),
                                    ("generation", 3, run_generation), ("hints", len(hint_games), run_hints)):
        profiler = cProfile.Profile()
        profiler.runcall(action)
        stats = pstats.Stats(profiler)
        for (filename, line, function), (primitive, calls, own, inclusive, _) in sorted(
            stats.stats.items(), key=lambda item: item[1][3], reverse=True,
        ):
            path = Path(filename).parts
            if "minesweeper" in path:
                local = path[path.index("minesweeper"):]
                rows.append(dict(workload=workload, requests=count, path="/".join(local), line=line,
                                 function=function, calls=calls, primitive_calls=primitive, own_seconds=own,
                                 cumulative_seconds=inclusive, profile_seconds=stats.total_tt))
        tracemalloc.start()
        try:
            action()
            current, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        memory.append(dict(workload=workload, requests=count, traced_retained_bytes=current, traced_peak_bytes=peak))
    write_csv(output / "profile.csv", rows)
    write_csv(output / "memory.csv", memory)
