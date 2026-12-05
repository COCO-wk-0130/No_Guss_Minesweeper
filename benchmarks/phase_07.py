"""Measure hints on reproducible playable positions and in a mapped Tk window."""

import argparse
import csv
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations
from math import comb
from pathlib import Path
from random import Random
from threading import Event
from time import perf_counter, sleep

from minesweeper import Board, BoardConfig, Game, GameState
from minesweeper.advanced_solver import SolverCapability
from minesweeper.board import Position
from minesweeper.difficulty import evaluate_difficulty
from minesweeper.hint_presentation import HintLevel, present_hint
from minesweeper.hints import HintResult, HintStatus, find_hint, technique_for
from minesweeper.solution_trace import SolutionTrace
from minesweeper.solver import Deduction, SolverView
from minesweeper.solver_session import SolverStatus, solve, view_from_game


HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Case:
    layout: Board
    preset: str
    difficulty: str
    start: str
    first: Position
    seed: int
    master_seed: int
    trace: SolutionTrace


def recorded_cases() -> Iterator[Case]:
    """Use the first accepted Phase 5 record for each available combination."""
    selected = set()
    with (HERE / "phase_05_generation_requests.csv").open(encoding="utf-8", newline="") as source:
        for record in csv.DictReader(source):
            if record["request_status"] != "ACCEPTED":
                continue
            preset, difficulty, start = (record[key] for key in ("configuration", "accepted_difficulty", "start_policy"))
            key = preset, difficulty, start
            if key in selected:
                continue
            selected.add(key)
            seed, master_seed = (int(record[key]) for key in ("accepted_candidate_seed", "master_seed"))
            config = BoardConfig(*(int(record[key]) for key in ("rows", "columns", "mine_count")))
            first = int(record["first_row"]), int(record["first_column"])
            board = Board.generate(config, first, Random(seed))
            evaluation = evaluate_difficulty(board, first, collect_metrics=False)
            assert evaluation.verified and evaluation.difficulty.value == difficulty
            assert evaluation.result.status is SolverStatus.SOLVED
            yield Case(board, preset, difficulty, start, first, seed, master_seed, evaluation.result.rounds)


def traditional_cases() -> Iterator[Case]:
    """Reuse one proven-ambiguous candidate per preset, plus tiny reference positions."""
    names = {"beginner": "small", "intermediate": "medium", "expert": "large"}
    selected = set()
    with (HERE / "phase_04_candidates.csv").open(encoding="utf-8", newline="") as source:
        for record in csv.DictReader(source):
            if record["proven_unavoidable_guess"] != "True" or record["configuration"] not in names:
                continue
            preset = names[record["configuration"]]
            if preset in selected:
                continue
            selected.add(preset)
            config = BoardConfig(*(int(record[key]) for key in ("rows", "columns", "mine_count")))
            first = int(record["first_row"]), int(record["first_column"])
            seed, master_seed = (int(record[key]) for key in ("candidate_seed", "master_seed"))
            board = Board.generate(config, first, Random(seed))
            run = solve(Game.from_layout(board, first), SolverCapability.GLOBAL)
            assert run.status is SolverStatus.AMBIGUOUS
            yield Case(board, preset, "traditional", "center", first, seed, master_seed, run.rounds)

    for index in (0, 1):
        config = BoardConfig(1, 3, 1)
        first = (0, 1)
        board = Board.generate(config, first, Random(index))
        run = solve(Game.from_layout(board, first), SolverCapability.GLOBAL)
        assert run.status is SolverStatus.AMBIGUOUS
        yield Case(board, "reference", "traditional", "edge", first, index, index, run.rounds)


def global_reference_case() -> Case:
    """Keep a reachable verified example of a full GLOBAL hint in the sample."""
    first, seed = (2, 2), 31
    board = Board.generate(BoardConfig(5, 5, 5), first, Random(seed))
    evaluation = evaluate_difficulty(board, first, collect_metrics=False)
    assert evaluation.verified and evaluation.difficulty.value == "expert"
    return Case(board, "reference", "expert", "center", first, seed, seed, evaluation.result.rounds)


def snapshots(case: Case) -> Iterator[tuple[str, Game]]:
    """Replay public game actions and sample by progress and at advanced transitions."""
    game = Game.from_layout(case.layout, case.first)
    config = game.config
    total_safe = config.rows * config.columns - config.mine_count
    revealed = len(view_from_game(game).revealed)
    after_opening = total_safe - revealed
    thresholds = iter((("middle", 0.45), ("late", 0.80)))
    milestone = next(thresholds, None)
    checkpoints = set()
    if game.state is GameState.ACTIVE:
        yield "early", game
    for batch in case.trace:
        technique = technique_for(batch[0])
        if technique > SolverCapability.BASIC and technique not in checkpoints:
            checkpoints.add(technique)
            yield f"before_{technique.name.lower()}", game
        for cell in sorted({cell for item in batch for cell in item.mine_cells}):
            game.flag(cell)
        for cell in sorted({cell for item in batch for cell in item.safe_cells}):
            revealed += len(game.reveal(cell))
            while milestone and revealed >= total_safe - after_opening * (1 - milestone[1]):
                if game.state is GameState.ACTIVE:
                    yield milestone[0], game
                milestone = next(thresholds, None)
    if case.difficulty == "traditional":
        assert game.state is GameState.ACTIVE
        yield "stall", game
    else:
        assert game.state is GameState.WON


def reference(view: SolverView) -> list[frozenset[Position]] | None:
    if comb(len(view.hidden), view.config.mine_count) > 20_000:
        return None
    neighbors = {
        source: {cell for cell in view.hidden
                 if max(abs(source[0] - cell[0]), abs(source[1] - cell[1])) == 1}
        for source in view.revealed
    }
    layouts = []
    for cells in combinations(sorted(view.hidden), view.config.mine_count):
        mined = frozenset(cells)
        if all(len(mined & neighbors[source]) == number for source, number in view.revealed.items()):
            layouts.append(mined)
    return layouts


def agrees(layout: frozenset[Position], step: Deduction) -> bool:
    return layout.isdisjoint(step.safe_cells) and set(step.mine_cells) <= layout


def audit(case: Case, view: SolverView, result: HintResult, layouts: list[frozenset[Position]] | None) -> bool:
    if result.hint:
        if not all(agrees(case.layout.mines, step) for step in result.hint.steps):
            return False
        if layouts is not None and not all(agrees(layout, step) for layout in layouts for step in result.hint.steps):
            return False
    if layouts is not None:
        if case.layout.mines not in layouts:
            return False
        if result.contradictory_flags is not None:
            if result.contradictory_flags == any(view.flags <= layout for layout in layouts):
                return False
        if result.proven_ambiguity and (set.union(*(set(layout) for layout in layouts)) != view.hidden
                                       or set.intersection(*(set(layout) for layout in layouts))):
            return False
    return True


def apply_flags(game: Game, before: frozenset[Position], after: frozenset[Position]) -> None:
    for cell in sorted(before - after):
        assert game.unflag(cell)
    for cell in sorted(after - before):
        assert game.flag(cell)


def measure_case(case: Case) -> Iterator[tuple[dict, SolverView]]:
    for stage, game in snapshots(case):
        original = view_from_game(game)
        layouts = reference(original)
        correct = original.flags or frozenset({min(original.hidden & case.layout.mines)})
        incorrect = correct | {min(original.hidden - case.layout.mines)}
        current = original.flags
        for flags, positions in (("absent", frozenset()), ("correct", correct), ("incorrect", incorrect)):
            apply_flags(game, current, positions)
            current = positions
            start = perf_counter()
            view = view_from_game(game)
            result = find_hint(view)
            if result.hint:
                present_hint(view, result.hint, HintLevel.HIGHLIGHT)
            total = perf_counter() - start
            unchanged = view_from_game(game) == view
            yield {
                "configuration": case.preset, "difficulty": case.difficulty, "start": case.start,
                "first_row": case.first[0], "first_column": case.first[1], "seed": case.seed,
                "master_seed": case.master_seed, "stage": stage, "flags": flags,
                "flag_count": len(positions), "revealed": len(view.revealed), "hidden": len(view.hidden),
                "status": result.status.name, "technique": result.hint.technique.name if result.hint else "",
                "proof_steps": len(result.hint.steps) if result.hint else 0,
                "proven_ambiguity": int(result.proven_ambiguity),
                "flag_audit": "" if result.contradictory_flags is None else int(result.contradictory_flags),
                "reference_layouts": "" if layouts is None else len(layouts),
                "invalid": int(not audit(case, view, result, layouts)), "mutation": int(not unchanged),
                "inference_ms": result.inference_seconds * 1000,
                "verification_ms": result.verification_seconds * 1000, "flag_ms": result.flag_seconds * 1000,
                "end_to_end_ms": total * 1000, "detail": result.detail,
            }, view
        apply_flags(game, current, original.flags)


def measure_gui(case: Case, view: SolverView, *, stale: bool = False, repeats: int = 1) -> dict:
    """Exercise the real Tk dispatch, worker and Canvas on a replayed visible state."""
    import gc
    import tkinter as tk

    from minesweeper.desktop.app import Application
    from minesweeper.desktop.settings import Mode, Settings
    from minesweeper.desktop.worker import GenerationWorker

    # Collect old widget closures on the Tk thread before a worker can trigger GC.
    gc.collect()
    ready, release = Event(), Event()
    worker_times = []
    outcome = []

    def infer(snapshot, options, *, cancelled):
        worker_times.append(perf_counter())
        for _ in range(repeats):
            result = find_hint(snapshot, options, cancelled=cancelled)
        worker_times.append(perf_counter())
        outcome.append(result)
        ready.set()
        if stale:
            # Deliver the already computed proof only after changing the board.
            assert release.wait(3)
        return result

    worker = GenerationWorker(infer_hint=infer, defer_start=True)
    root = tk.Tk()
    settings = Settings(config=case.layout.config, mode=Mode.TRADITIONAL, seed=case.seed)
    app = Application(root, settings, worker=worker)
    heartbeats: list[float] = []
    heartbeat_job = None

    def beat():
        nonlocal heartbeat_job
        heartbeats.append(perf_counter())
        heartbeat_job = root.after(5, beat)

    try:
        root.update()
        app._reveal(case.first)
        revealed = view_from_game(app.session.game).revealed.keys()
        for cell in sorted(view.revealed):
            if cell not in revealed:
                app._reveal(cell)
                revealed = view_from_game(app.session.game).revealed.keys()
        for cell in sorted(view.flags):
            app._flag(cell)
        assert view_from_game(app.session.game) == view
        root.update()
        beat()
        started = perf_counter()
        app.hint_button.invoke()
        stale_before = app.session.hints.stale_results
        deadline = started + 3
        changed = None
        while perf_counter() < deadline:
            root.update()
            if stale and ready.is_set() and changed is None:
                changed = perf_counter()
                app._flag(min(view.hidden))
                release.set()
            if ready.is_set() and (app.session.hints.stale_results > stale_before if stale
                                   else app.session.hints.pending is None):
                break
            sleep(0.001)
        else:
            raise RuntimeError("Tk hint trial timed out.")
        completed = perf_counter()
        assert outcome[0].hint is not None
        assert (app.session.hints.presentation is None) == stale
        intervals = [1000 * (later - prior) for prior, later in zip(heartbeats, heartbeats[1:])]
        overlaps = sum(worker_times[0] <= stamp <= worker_times[1] for stamp in heartbeats)
        return {
            "trial": "stale_delivery" if stale else "repeated_advanced" if repeats > 1 else "live",
            "repeats": repeats, "configuration": case.preset,
            "difficulty": case.difficulty, "seed": case.seed, "start": case.start,
            "technique": outcome[0].hint.technique.name, "flags": len(view.flags),
            "hint_to_ui_ms": 1000 * (completed - started),
            "worker_ms": 1000 * (worker_times[1] - worker_times[0]),
            "heartbeat_count": len(heartbeats) - 1, "heartbeats_during_worker": overlaps,
            "max_heartbeat_ms": max(intervals, default=0.0),
            "stale_rejections": app.session.hints.stale_results - stale_before,
            "stale_displayed": int(stale and bool(app.board.canvas.find_withtag("hint"))),
            "mutation": int(not stale and view_from_game(app.session.game) != view),
        }
    finally:
        release.set()
        if heartbeat_job is not None:
            root.after_cancel(heartbeat_job)
        app.close()


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE)
    parser.add_argument("--gui", action="store_true", help="Also run mapped Tk trials.")
    options = parser.parse_args()
    options.output.mkdir(exist_ok=True, parents=True)
    rows = []
    available = []
    for case in (*recorded_cases(), *traditional_cases(), global_reference_case()):
        for row, view in measure_case(case):
            rows.append(row)
            if row["status"] in (HintStatus.HINT_AVAILABLE.name, HintStatus.PROVEN_INCORRECT_FLAG.name):
                available.append((row, case, view))
    write_csv(options.output / "phase_07_hints.csv", rows)
    if options.gui:
        trials = []
        for preset in ("small", "medium", "large"):
            _, case, view = next(entry for entry in available
                                 if entry[0]["configuration"] == preset and entry[0]["technique"] == "BASIC")
            trials.append(measure_gui(case, view))
        for technique in ("SUBSET", "CSP", "GLOBAL"):
            technique_cases = (entry for entry in available if entry[0]["technique"] == technique)
            slowest = sorted(technique_cases, key=lambda entry: entry[0]["end_to_end_ms"], reverse=True)[:3]
            trials.extend(measure_gui(case, view) for _, case, view in slowest)
        advanced = (entry for entry in available if entry[0]["technique"] in ("SUBSET", "CSP", "GLOBAL"))
        _, case, view = max(advanced, key=lambda entry: entry[0]["end_to_end_ms"])
        trials.append(measure_gui(case, view, repeats=40))
        trials.append(measure_gui(case, view, stale=True))
        write_csv(options.output / "phase_07_gui.csv", trials)
    print(f"{len(rows)} requests, {sum(row['invalid'] for row in rows)} invalid outcomes, "
          f"{sum(row['mutation'] for row in rows)} mutations")


if __name__ == "__main__":
    main()
