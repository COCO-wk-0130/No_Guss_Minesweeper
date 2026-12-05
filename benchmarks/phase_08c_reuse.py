"""Benchmark-only audit of identical opening views and ordered capability prefixes."""

import argparse
from pathlib import Path
from random import Random
from time import perf_counter
from unittest.mock import patch

from benchmarks import phase_08a as baseline
from minesweeper import Board
from minesweeper import difficulty, solver_session
from minesweeper.solver_limits import SolverLimits


def audit(layout, first, flags, limits, *, reuse):
    opening = None
    captures = reused = 0
    capture_seconds = 0.0
    traces = []
    capture_visible = solver_session.view_from_game
    solve = solver_session.solve

    def session(game, capability, *, limits):
        initial_read = True

        def capture(current, confirmed=()):
            nonlocal opening, initial_read, captures, reused, capture_seconds
            if not initial_read:
                return capture_visible(current, confirmed)
            initial_read = False
            assert current is game and not confirmed
            if reuse and opening is not None:
                reused += 1
                return opening
            began = perf_counter()
            view = capture_visible(current, confirmed)
            capture_seconds += perf_counter() - began
            captures += 1
            assert opening is None or opening == view
            opening = view
            return view

        with patch.object(solver_session, "view_from_game", capture):
            result = solve(game, capability, limits=limits)
        traces.append((capability, result.status, result.rounds))
        return result

    began = perf_counter()
    with patch.object(difficulty, "solve", session):
        result = difficulty.evaluate_difficulty(layout, first, initial_flags=flags, limits=limits,
                                                verify_solution=False, collect_metrics=False)
    elapsed = perf_counter() - began
    common_prefix = 0
    comparable_rounds = 0
    transitions = []
    for weaker, stronger in zip(traces, traces[1:]):
        comparable_rounds += min(len(weaker[2]), len(stronger[2]))
        for left, right in zip(weaker[2], stronger[2]):
            if left != right:
                break
            common_prefix += 1
        transitions.append(f"{weaker[0].name}/{weaker[1].name}>{stronger[0].name}/{stronger[1].name}")
    return (result, tuple(traces)), dict(
        status=result.status.name, difficulty=result.difficulty.name if result.difficulty else "",
        capability_runs=len(traces), opening_captures=captures, opening_reuses=reused,
        common_prefix_rounds=common_prefix, comparable_rounds=comparable_rounds,
        transitions=";".join(transitions), evaluation_ms=elapsed * 1_000, capture_ms=capture_seconds * 1_000,
    )


def run(output: Path):
    corpus = []
    for sample in baseline.standard_samples(solver=True):
        rng = Random(sample.seed)
        layout = Board.generate(sample.config, sample.first, rng)
        flag = (sample.config.rows - 1, sample.config.columns - 1)
        corpus.append((sample.sample_id, layout, sample.first, frozenset({flag})))
    rows = []
    for repeat, order in enumerate(((False, True), (True, False)), 1):
        for policy, limits in (("default", SolverLimits()), ("subset_cutoff", SolverLimits(max_subset_checks=0))):
            results = {}
            for reuse in order:
                for sample_id, layout, first, flags in corpus:
                    proof, statistics = audit(layout, first, flags, limits, reuse=reuse)
                    key = sample_id, policy
                    if key in results:
                        assert proof == results[key], (sample_id, policy)
                    else:
                        results[key] = proof
                    rows.append(dict(sample_id=sample_id, policy=policy, repeat=repeat,
                                     opening_reuse=int(reuse), **statistics))
    output.mkdir(parents=True, exist_ok=True)
    baseline.write_csv(output / "reuse.csv", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args().output)
