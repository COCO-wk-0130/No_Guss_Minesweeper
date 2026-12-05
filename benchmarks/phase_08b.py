"""Measure a Phase 8B source configuration against the fixed Phase 8A workload."""

import argparse
import csv
import gc
import hashlib
import os
import platform
import subprocess
import tracemalloc
from dataclasses import replace
from pathlib import Path
from random import Random
from time import perf_counter

from benchmarks import phase_08a as baseline
from benchmarks.phase_08_profile import profile_suite
from minesweeper import Board, BoardConfig, BoardPreset, Game
from minesweeper import board as board_module
from minesweeper.advanced_solver import SolverCapability
from minesweeper.generator import AcceptedBoard
from minesweeper.hints import HintOptions
from minesweeper.solution_trace import verify_trace
from minesweeper.solver_session import SolverStatus, solve


MATCH_KEYS = {
    "engine_sweep": ("layouts_and_wins",),
    "reference": ("rows", "columns", "confirmations"),
    "solver": ("sample_id", "capability"),
    "generation": ("request_id",),
    "candidates": ("request_id", "attempt"),
    "hints": ("sample_id",),
    "paths": ("request_id",),
}


def compare(reference: Path, observed: Path, *, shared_fields: bool = False):
    for name, keys in MATCH_KEYS.items():
        left, right = (read_rows(directory / f"{name}.csv", keys) for directory in (reference, observed))
        unique = left.keys() ^ right.keys()
        changed = []
        for key in sorted(left.keys() & right.keys()):
            first, second = left[key], right[key]
            columns = first.keys() & second.keys() if shared_fields else first.keys() | second.keys()
            if any(first.get(column) != second.get(column) for column in columns):
                changed.append(key)
        yield dict(file=f"{name}.csv", expected_rows=len(left), observed_rows=len(right),
                   unmatched_rows=len(unique), changed_rows=len(changed),
                   first_difference=repr(min(unique)) if unique else (repr(changed[0]) if changed else ""))


def read_rows(path: Path, keys):
    with path.open(encoding="utf-8", newline="") as stream:
        result = {}
        for row in csv.DictReader(stream):
            if path.name in ("generation.csv", "candidates.csv") and row["request_id"].startswith("default/"):
                continue
            key = tuple(row[name] for name in keys)
            if key in result:
                raise ValueError(f"Duplicate benchmark key {key} in {path}")
            result[key] = {name: value for name, value in row.items()
                           if not name.endswith("_ms") and name != "seconds"}
        return result


def geometry_rows():
    cache = getattr(board_module, "_neighbor_table", None)
    configs = [preset.config for preset in BoardPreset]
    configs.extend((BoardConfig(1, 79, 0), BoardConfig(48, 64, 0), BoardConfig(1, 100_000, 0)))
    for config in configs:
        if cache is not None:
            cache.cache_clear()
        if config.rows * config.columns > 3072:
            positions = ((0, 0), (0, config.columns // 2), (0, config.columns - 1))
        else:
            positions = tuple(config.positions())
        started = perf_counter()
        cold = tuple(config.neighbors(positions[0]))
        cold_ms = 1000 * (perf_counter() - started)
        started = perf_counter()
        visits = 0
        for _ in range(20):
            for cell in positions:
                visits += len(tuple(config.neighbors(cell)))
        warm_ms = 1000 * (perf_counter() - started)
        stats = cache.cache_info() if cache is not None else None

        if cache is not None:
            cache.cache_clear()
        gc.collect()
        tracemalloc.start()
        try:
            assert tuple(config.neighbors(positions[0])) == cold
            retained, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        yield dict(rows=config.rows, columns=config.columns, queries=20 * len(positions),
                   visited_neighbors=visits, cold_ms=cold_ms, warm_ms=warm_ms,
                   cache_hits=stats.hits if stats else 0, cache_misses=stats.misses if stats else 0,
                   shapes=stats.currsize if stats else 0, retained_bytes=retained, peak_bytes=peak)
    if cache is not None:
        cache.cache_clear()


def cache_lifecycle_rows():
    cache = getattr(board_module, "_neighbor_table", None)
    config = BoardPreset.LARGE.config
    first = (config.rows // 2, config.columns // 2)
    for workload in ("repeated_layout_generation", "desktop_shape_churn"):
        if cache is not None:
            cache.cache_clear()
        gc.collect()
        tracemalloc.start()
        try:
            if workload == "repeated_layout_generation":
                for seed in range(64):
                    Board.generate(config, first, Random(seed))
            else:
                for columns in range(50, 65):
                    tuple(BoardConfig(48, columns, 0).neighbors((1, 1)))
            retained, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        stats = cache.cache_info() if cache is not None else None
        yield dict(workload=workload, retained_bytes=retained, peak_bytes=peak,
                   hits=stats.hits if stats else 0, misses=stats.misses if stats else 0,
                   cached_shapes=stats.currsize if stats else 0)
    if cache is not None:
        cache.cache_clear()


def hints(output, *, work_only: bool = False):
    cases = (*((case, "phase_07") for case in baseline.hint_cases()),
             *((case, "holdout") for case in baseline.holdout_hint_cases()))
    options = HintOptions()
    if work_only:
        options = replace(options, inference=replace(options.inference, max_seconds=None),
                          verification=replace(options.verification, max_seconds=None),
                          flags=replace(options.flags, max_seconds=None))
    filename = "hints_work.csv" if work_only else "hints.csv"
    baseline.write_csv(output / filename, (row for case, cohort in cases
                                          for row in baseline.hint_rows(case, cohort, detailed=True, options=options)))


def replay_paths():
    """Replay the same accepted board and deliberately misplaced flag from Phase 8A."""
    with (baseline.HERE / "phase_08a" / "paths.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            config = BoardConfig(int(row["rows"]), int(row["columns"]), int(row["mines"]))
            first = int(row["row"]), int(row["column"])
            candidate_seed = int(row["candidate_seed"])
            layout = Board.generate(config, first, Random(candidate_seed))
            game = Game.from_layout(layout, first)
            run = solve(game.restart(), SolverCapability.GLOBAL, limits=baseline.LIMITS)
            assert run.status is SolverStatus.SOLVED and baseline.layout_id(layout) == row["layout_id"]
            verify_trace(layout, first, run.rounds, limits=baseline.LIMITS)
            sample = baseline.Sample(row["configuration"], config, row["start"], first, int(row["seed"]), row["cohort"])
            accepted = AcceptedBoard(game, candidate_seed, run.rounds)
            yield baseline.path_row(sample, layout, accepted, row["request_id"])


def source_digest():
    package = Path(board_module.__file__).resolve().parent
    digest = hashlib.sha256()
    for source in sorted(package.rglob("*.py")):
        digest.update(source.relative_to(package).as_posix().encode("utf-8"))
        digest.update(source.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def windows_working_set() -> tuple[int, int]:
    command = (f'$sampledProcess=Get-Process -Id {os.getpid()}; '
               '"$($sampledProcess.WorkingSet64),$($sampledProcess.PeakWorkingSet64)"')
    output = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                                     text=True)
    current, peak = output.strip().split(",")
    return int(current), int(peak)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--suite",
                        choices=("audit", "repeat", "work", "large", "operational", "profile", "geometry", "paths",
                                 "hint-work", "process-memory"),
                        default="audit")
    args = parser.parse_args()
    if args.suite == "process-memory" and os.name != "nt":
        parser.error("The process-memory suite uses Windows working-set counters.")
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    write = baseline.write_csv
    write(output / f"metadata_{args.suite}.csv", [
        dict(variant=args.variant, suite=args.suite, source_sha256=source_digest(), python=platform.python_version(),
             platform=platform.platform(), hash_seed=os.environ.get("PYTHONHASHSEED", "")),
    ])
    if args.suite == "audit":
        baseline.reference_suite(output)
    if args.suite in ("audit", "paths"):
        write(output / "paths.csv", replay_paths())
    if args.suite in ("audit", "repeat"):
        write(output / "solver.csv", baseline.solver_rows(detailed=True))
        hints(output)
    if args.suite == "hint-work":
        hints(output, work_only=True)
    if args.suite in ("audit", "work", "large", "operational"):
        samples = None
        if args.suite == "large":
            samples = tuple(sample for sample in baseline.standard_samples()
                            if sample.configuration == "large" and sample.start == "center")
        budget = "default" if args.suite == "operational" else "work"
        requests, candidates, paths = baseline.generation_rows((budget,), True, detailed=True, samples=samples)
        write(output / "generation.csv", requests)
        write(output / "candidates.csv", candidates)
        write(output / "paths.csv", paths)
    if args.suite == "profile":
        profile_suite(output, write)
    if args.suite == "process-memory":
        before, _ = windows_working_set()
        profile_suite(output, lambda *_: None)
        after, peak = windows_working_set()
        write(output / "process_memory.csv", [
            dict(variant=args.variant, workload="profile driver", initial_working_set_bytes=before,
                 final_working_set_bytes=after, peak_working_set_bytes=peak),
        ])
    if args.suite == "geometry":
        write(output / "geometry.csv", geometry_rows())
        write(output / "cache_lifecycle.csv", cache_lifecycle_rows())


if __name__ == "__main__":
    main()
