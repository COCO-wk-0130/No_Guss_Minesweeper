"""Benchmark fixed candidate difficulty and bounded requests for exact levels."""

import argparse
import json
from collections import Counter, defaultdict
from collections.abc import Sequence
from math import ceil
from pathlib import Path
from random import Random
from statistics import fmean, median
from time import perf_counter

from benchmarks.phase_04 import (
    CsvRow, RequestMeasurement, _write_csv, candidate_row, measure_request, rate, request_row, summarize,
)
from benchmarks.phase_04_generation import starts
from minesweeper import Board, BoardConfig, BoardPreset, Game, GameState, Position
from minesweeper.advanced_solver import SolverCapability
from minesweeper.difficulty import CapabilityOutcome, Difficulty, DifficultyStatus, evaluate_difficulty
from minesweeper.generation_diagnostics import CORRECTNESS_FAILURES, RejectionReason
from minesweeper.generator import GenerationOptions
from minesweeper.solution_trace import verify_trace
from minesweeper.solver_session import SolverStatus, solve


LEVELS = tuple(level for level in Difficulty if level is not Difficulty.ANY)
CALIBRATION_METRICS = (
    "deduction_rounds", "rounds_per_100_safe_cells", "proof_records", "distinct_cell_claims",
    "claims_per_100_safe_cells", "advanced_ratio", "max_component_size", "max_subset_depth",
    "single_forced_move_ratio", "single_safe_choice_ratio", "initial_reveal_ratio", "search_nodes",
)


def _outcomes(outcomes: Sequence[CapabilityOutcome]) -> str:
    return json.dumps([{
        "capability": item.capability.name, "status": item.status.name,
        "rounds": item.deduction_rounds, "nodes": item.search_nodes,
        "limit_kind": item.limit_kind.name if item.limit_kind is not None else None,
    } for item in outcomes], separators=(",", ":"))


def _latency(values: Sequence[float], name: str) -> CsvRow:
    ordered = sorted(values)
    return {
        f"mean_{name}": fmean(ordered), f"median_{name}": median(ordered),
        f"p95_{name}": ordered[ceil(0.95 * len(ordered)) - 1], f"max_{name}": ordered[-1],
    }


def evaluate_candidate(preset: BoardPreset, start_name: str, start: Position, seed: int, cohort: str) -> CsvRow:
    config = preset.config
    layout = Board.generate(config, start, Random(seed))
    result = evaluate_difficulty(layout, start)
    metrics = result.metrics
    if metrics is None:
        raise RuntimeError(f"Missing metrics for {preset.name} {start_name} seed {seed}. {result.detail}")
    safe_cells = config.rows * config.columns - config.mine_count
    claims = metrics.distinct_safe_claims + metrics.distinct_mine_claims
    return {
        "preset": preset.name.lower(), "rows": config.rows, "columns": config.columns, "mines": config.mine_count,
        "mine_density": result.mine_density, "cohort": cohort, "seed": seed, "start_policy": start_name,
        "first_row": start[0], "first_column": start[1], "status": result.status.name,
        "difficulty": result.difficulty.value if result.difficulty is not None else None,
        "upper_bound": result.upper_bound.name if result.upper_bound is not None else None,
        "solver_status": result.result.status.name, "rejection_reason": result.rejection.name if result.rejection else None,
        "verified": result.verified, "capability_outcomes": _outcomes(result.outcomes),
        "computational_limit": any(run.status is SolverStatus.LIMIT_REACHED for run in result.outcomes),
        "initial_revealed_cells": result.initial_revealed_cells, "initial_reveal_ratio": result.initial_reveal_ratio,
        "final_revealed_safe_cells": result.revealed_safe_cells, "unresolved_cells": result.unresolved_cells,
        "deduction_rounds": metrics.deduction_rounds, "rounds_per_100_safe_cells": 100 * metrics.deduction_rounds / safe_cells,
        "proof_records": metrics.proof_records,
        **{f"{method.name.lower()}_records": count for method, count in metrics.deductions_by_technique},
        "distinct_safe_claims": metrics.distinct_safe_claims, "distinct_mine_claims": metrics.distinct_mine_claims,
        "distinct_cell_claims": claims, "claims_per_100_safe_cells": 100 * claims / safe_cells,
        "advanced_deductions": metrics.advanced_deductions, "advanced_ratio": metrics.advanced_ratio,
        "max_component_size": metrics.max_component_size, "max_subset_depth": metrics.max_subset_depth,
        "forced_moves_by_round": json.dumps(metrics.forced_moves_by_round),
        "safe_choices_by_round": json.dumps(metrics.safe_choices_by_round),
        "mine_choices_by_round": json.dumps(metrics.mine_choices_by_round),
        "single_forced_move_rounds": metrics.single_forced_move_rounds,
        "single_safe_choice_rounds": metrics.single_safe_choice_rounds, "mine_only_rounds": metrics.mine_only_rounds,
        "single_forced_move_ratio": rate(metrics.single_forced_move_rounds, metrics.deduction_rounds),
        "single_safe_choice_ratio": rate(metrics.single_safe_choice_rounds, metrics.deduction_rounds),
        "search_nodes": metrics.search_nodes, "feasible_assignments_examined": metrics.feasible_assignments_examined,
        "components_evaluated": metrics.components_evaluated, "completed_components": metrics.completed_components,
        "classification_seconds": result.classification_seconds, "solver_seconds": result.solver_seconds,
        "verification_seconds": result.verification_seconds, "metrics_seconds": result.metrics_seconds,
        "evaluation_seconds": result.classification_seconds + result.verification_seconds,
    }


def _distribution_summary(rows: Sequence[CsvRow]) -> CsvRow:
    count = len(rows)
    levels = Counter(row["difficulty"] for row in rows)
    statuses = Counter(row["status"] for row in rows)
    ambiguous = statuses[DifficultyStatus.PROVEN_AMBIGUOUS.name]
    limited = sum(bool(row["computational_limit"]) or row["status"] == DifficultyStatus.UNCLASSIFIED_LIMIT.name
                  for row in rows)
    unclassified = count - ambiguous - statuses[DifficultyStatus.CONFIRMED.name]
    return {
        "candidates": count, **{level.value: levels[level.value] for level in LEVELS},
        **{f"{level.value}_frequency": levels[level.value] / count for level in LEVELS},
        "proven_ambiguous": ambiguous, "proven_ambiguous_frequency": ambiguous / count,
        "computational_limit": limited, "computational_limit_frequency": limited / count,
        "unclassified": unclassified, "unclassified_frequency": unclassified / count,
        **_latency([float(row["evaluation_seconds"]) for row in rows], "evaluation_seconds"),
    }


def _calibration(rows: Sequence[CsvRow]) -> list[CsvRow]:
    groups: dict[tuple[str, str], list[CsvRow]] = defaultdict(list)
    for row in rows:
        if row["difficulty"] is not None:
            groups[str(row["preset"]), str(row["difficulty"])].append(row)
            groups["all", str(row["difficulty"])].append(row)
    results = []
    for (preset, level), group in sorted(groups.items()):
        for key in CALIBRATION_METRICS:
            values = sorted(float(row[key]) for row in group if row[key] is not None)
            if values:
                results.append({"preset": preset, "difficulty": level, "metric": key, "count": len(values),
                                "minimum": values[0], "p10": values[ceil(0.1 * len(values)) - 1],
                                "median": median(values), "p90": values[ceil(0.9 * len(values)) - 1],
                                "maximum": values[-1]})
    return results


def distribution(output: Path, matched_count: int, independent_count: int) -> bool:
    rows = []
    group_rows = []
    for preset in BoardPreset:
        for start_name, start in starts(preset.config):
            for cohort, seeds in (("matched", range(matched_count)), ("independent", range(1000, 1000 + independent_count))):
                group = [evaluate_candidate(preset, start_name, start, seed, cohort) for seed in seeds]
                rows.extend(group)
                group_rows.append({"preset": preset.name.lower(), "start_policy": start_name, "cohort": cohort,
                                   **_distribution_summary(group)})
            print(f"Distribution {preset.name.lower()} {start_name}. {matched_count + independent_count} candidates.", flush=True)
    _write_csv(output / "phase_05_distribution.csv", rows)
    _write_csv(output / "phase_05_distribution_summary.csv", group_rows)
    _write_csv(output / "phase_05_calibration.csv", _calibration(rows))
    return any(row["rejection_reason"] in {reason.name for reason in CORRECTNESS_FAILURES} for row in rows)


def audit_minimum(request: RequestMeasurement, options: GenerationOptions) -> str | None:
    """Check the reported tier with direct fresh solves instead of the evaluator."""
    accepted = request.result.accepted
    if accepted is None:
        return None
    if accepted.difficulty is not options.difficulty:
        return "Accepted tier differs from the request."
    layout = Board.generate(request.config, request.first_click, Random(accepted.candidate_seed))
    try:
        for capability in SolverCapability:
            game = Game.from_layout(layout, request.first_click, initial_flags=accepted.initial_flags)
            result = solve(game, capability, limits=options.solver_limits)
            if capability == options.difficulty.capability:
                if result.status is not SolverStatus.SOLVED or game.state is not GameState.WON:
                    return f"Requested capability finished as {result.status.name}."
                verify_trace(layout, request.first_click, accepted.trace, capability,
                             limits=options.verification_limits, initial_flags=accepted.initial_flags)
                return None
            if result.status is not SolverStatus.STALLED:
                return f"Weaker {capability.name} finished as {result.status.name}."
    except Exception as error:
        return f"{type(error).__name__}: {error}"
    return "Missing requested capability."


def generation(output: Path, count: int, pilot_count: int, work_only: bool, max_attempts: int,
               first_seed: int = 0) -> bool:
    groups: dict[tuple[BoardPreset, Difficulty], list[RequestMeasurement]] = defaultdict(list)
    candidate_rows, request_rows, summaries = [], [], []
    incorrect: Counter[tuple[BoardPreset, Difficulty]] = Counter()
    for sample, seeds in (("pilot", range(first_seed, first_seed + pilot_count)),
                          ("expansion", range(first_seed + pilot_count, first_seed + count))):
        if not seeds:
            continue
        for preset in BoardPreset:
            for level in LEVELS:
                options = GenerationOptions(difficulty=level, max_attempts=max_attempts,
                                            max_seconds=None if work_only else 5.0, detailed_diagnostics=True)
                group = []
                for seed in seeds:
                    start_name, start = starts(preset.config)[seed % 3]
                    request = measure_request(preset.name.lower(), preset.config, seed, start, options)
                    group.append(request)
                    result = request.result
                    accepted = result.accepted
                    began = perf_counter()
                    audit_error = audit_minimum(request, options)
                    difficulty_audit_seconds = perf_counter() - began if accepted is not None else 0.0
                    incorrect[preset, level] += int(audit_error is not None)
                    metadata = {"sample": sample, "requested_difficulty": level.value, "start_policy": start_name}
                    request_rows.append({
                        **metadata, **request_row(request),
                        "accepted_difficulty": accepted.difficulty.value if accepted and accepted.difficulty else None,
                        "difficulty_evaluation_seconds": sum(c.difficulty_evaluation_seconds for c in result.candidates),
                        "verification_seconds": sum(c.verification_seconds for c in result.candidates),
                        "difficulty_audit_seconds": difficulty_audit_seconds, "difficulty_audit_error": audit_error,
                    })
                    for candidate in result.candidates:
                        candidate_rows.append({
                            **metadata, **candidate_row(preset.name.lower(), candidate),
                            "evaluated_difficulty": candidate.evaluated_difficulty.value if candidate.evaluated_difficulty else None,
                            "upper_bound": candidate.upper_difficulty_bound.name if candidate.upper_difficulty_bound else None,
                            "difficulty_status": candidate.difficulty_status.name if candidate.difficulty_status else None,
                            "difficulty_evaluation_seconds": candidate.difficulty_evaluation_seconds,
                            "capability_outcomes": _outcomes(candidate.difficulty_outcomes),
                        })
                groups[preset, level].extend(group)
                print(f"{sample} {preset.name.lower()} {level.value}. "
                      f"{sum(item.result.accepted is not None for item in group)}/{len(group)} accepted.", flush=True)

    for (preset, level), group in groups.items():
        base = summarize(preset.name.lower(), group)
        candidates = [item for request in group for item in request.result.candidates]
        successes = sum(request.result.accepted is not None for request in group)
        outcomes = Counter(item.rejection for item in candidates)
        attempts = [len(request.result.candidates) for request in group]
        summaries.append({
            "requested_difficulty": level.value, "work_only": work_only, "max_attempts": max_attempts,
            **base, "successful_requests": successes, "success_rate": successes / len(group),
            "candidate_acceptance_rate": rate(successes, len(candidates)),
            "difficulty_mismatch_rate": rate(outcomes[RejectionReason.DIFFICULTY_ABOVE]
                                             + outcomes[RejectionReason.DIFFICULTY_BELOW], len(candidates)),
            "computational_limit_rate": rate(outcomes[RejectionReason.COMPUTATIONAL_LIMIT]
                                             + outcomes[RejectionReason.DIFFICULTY_UNRESOLVED], len(candidates)),
            "candidate_timeout_rate": rate(outcomes[RejectionReason.EXECUTION_TIMEOUT], len(candidates)),
            "request_timeouts": sum(request.result.status.name == "EXECUTION_TIMEOUT" for request in group),
            **_latency([request.result.generation_seconds for request in group], "generation_seconds"),
            "mean_attempts": fmean(attempts), "max_attempts_observed": max(attempts),
            "difficulty_evaluation_seconds": sum(item.difficulty_evaluation_seconds for item in candidates),
            "solver_seconds": sum(item.solver_seconds for item in candidates),
            "verification_seconds": sum(item.verification_seconds for item in candidates),
            "incorrect_accepted_difficulties": incorrect[preset, level],
        })
    _write_csv(output / "phase_05_generation_requests.csv", request_rows)
    _write_csv(output / "phase_05_generation_candidates.csv", candidate_rows)
    _write_csv(output / "phase_05_generation_summary.csv", summaries)
    return any(row["invalid_accepted_boards"] or row["incorrect_accepted_difficulties"]
               or row["internal_correctness_failure_rate"] or row["diagnostic_errors"] for row in summaries)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("all", "distribution", "generation"), default="all")
    parser.add_argument("--output-dir", type=Path, default=Path("benchmarks"))
    parser.add_argument("--matched-seeds", type=int, default=100)
    parser.add_argument("--independent-seeds", type=int, default=20)
    parser.add_argument("--generation-seeds", type=int, default=8)
    parser.add_argument("--generation-seed-start", type=int, default=0)
    parser.add_argument("--pilot-count", type=int, default=3)
    parser.add_argument("--max-attempts", type=int, default=100)
    parser.add_argument("--work-only", action="store_true", help="disable the request timeout in generation")
    args = parser.parse_args(argv)
    if min(args.matched_seeds, args.independent_seeds, args.pilot_count, args.max_attempts) < 1:
        parser.error("Seed counts and maximum attempts must be positive.")
    if args.generation_seeds < args.pilot_count:
        parser.error("Generation seed count must cover the pilot.")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    invalid = False
    if args.suite in ("all", "distribution"):
        invalid |= distribution(args.output_dir, args.matched_seeds, args.independent_seeds)
    if args.suite in ("all", "generation"):
        invalid |= generation(args.output_dir, args.generation_seeds, args.pilot_count, args.work_only,
                              args.max_attempts, args.generation_seed_start)
    return int(invalid)


if __name__ == "__main__":
    raise SystemExit(main())
