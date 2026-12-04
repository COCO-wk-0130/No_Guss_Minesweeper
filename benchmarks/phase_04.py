"""Benchmark candidate rejection, request outcomes, and ambiguity diagnostics."""

import argparse
import csv
import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from random import Random
from statistics import fmean
from time import perf_counter

from benchmarks.phase_02 import CONFIGURATIONS, SEEDS
from minesweeper import Board, BoardConfig, CellState, Game, GameState, Position
from minesweeper.generation_diagnostics import CORRECTNESS_FAILURES, AmbiguityClass, RejectionReason
from minesweeper.generator import AcceptedBoard, CandidateRecord, GenerationOptions, GenerationResult, generate
from minesweeper.solution_trace import verify_trace
from minesweeper.solver_session import view_from_game

LABELS = ("beginner", "intermediate", "expert")
CsvRow = dict[str, str | int | float | bool | None]


@dataclass(frozen=True, slots=True)
class RequestMeasurement:
    label: str
    config: BoardConfig
    master_seed: int
    first_click: Position
    result: GenerationResult
    audit_seconds: float
    audit_error: str | None


def audit_board(
    accepted: AcceptedBoard, config: BoardConfig, first_click: Position, options: GenerationOptions,
) -> None:
    """Reconstruct the seeded layout and exercise the returned, disposable player game."""
    layout = Board.generate(config, first_click, Random(accepted.candidate_seed))
    expected_start = Game.from_layout(layout, first_click, initial_flags=accepted.initial_flags)
    if view_from_game(accepted.game) != view_from_game(expected_start):
        raise ValueError("The returned game does not match the seeded starting view.")
    verify_trace(layout, first_click, accepted.trace, options.capability, limits=options.verification_limits,
                 initial_flags=accepted.initial_flags)
    for batch in accepted.trace:
        for cell in sorted({cell for deduction in batch for cell in deduction.safe_cells}):
            if accepted.game.cell_at(cell).state is CellState.FLAGGED:
                accepted.game.unflag(cell)
            accepted.game.reveal(cell)
    if accepted.game.state is not GameState.WON:
        raise ValueError("The trace did not win on the returned player game.")
    if view_from_game(accepted.game).hidden != layout.mines:
        raise ValueError("The returned player's fixed layout differs from the reconstructed candidate.")


def measure_request(
    label: str, config: BoardConfig, seed: int, start: Position, options: GenerationOptions,
) -> RequestMeasurement:
    """Run one request and audit its output outside generation timings."""
    result = generate(config, start, seed, options=options)
    audit_error = None
    audit_seconds = 0.0
    if result.accepted is not None:
        began = perf_counter()
        try:
            audit_board(result.accepted, config, start, options)
        except Exception as error:
            audit_error = f"{type(error).__name__}: {error}"
        audit_seconds = perf_counter() - began
    return RequestMeasurement(label, config, seed, start, result, audit_seconds, audit_error)


def candidate_row(label: str, record: CandidateRecord) -> CsvRow:
    details = record.ambiguity
    return {
        "configuration": label,
        "rows": record.config.rows,
        "columns": record.config.columns,
        "mine_count": record.config.mine_count,
        "master_seed": record.master_seed,
        "candidate_seed": record.candidate_seed,
        "first_row": record.first_click[0],
        "first_column": record.first_click[1],
        "attempt": record.attempt,
        "capability": record.capability.name,
        "solver_status": record.solver_status.name if record.solver_status is not None else "NOT_RUN",
        "rejection_reason": record.rejection.name if record.rejection is not None else "",
        "rejection_detail": record.detail,
        "proven_unavoidable_guess": record.proven_unavoidable_guess,
        "ambiguity_classifications": json.dumps([item.name for item in details.classifications]) if details else None,
        "revealed_safe_cells": record.revealed_safe_cells,
        "safe_revealed_percentage": record.safe_revealed_percentage,
        "unresolved_cells": record.unresolved_cells,
        "ambiguous_components": details.ambiguous_components if details else None,
        "ambiguous_component_sizes": json.dumps(details.component_sizes) if details else None,
        "feasible_assignment_counts": json.dumps(details.feasible_assignment_counts) if details else None,
        "exact_fifty_fifty_pairs": json.dumps(details.exact_fifty_fifty_pairs) if details else None,
        "unconstrained_cells": details.unconstrained_cells if details else None,
        "diagnostics_complete": details.complete if details else None,
        "solver_seconds": round(record.solver_seconds, 9),
        "verification_seconds": round(record.verification_seconds, 9),
        "diagnostic_seconds": round(record.diagnostic_seconds, 9),
        "diagnostic_error": record.diagnostic_error,
    }


def request_row(measurement: RequestMeasurement) -> CsvRow:
    result = measurement.result
    return {
        "configuration": measurement.label,
        "rows": measurement.config.rows,
        "columns": measurement.config.columns,
        "mine_count": measurement.config.mine_count,
        "master_seed": measurement.master_seed,
        "first_row": measurement.first_click[0],
        "first_column": measurement.first_click[1],
        "request_status": result.status.name,
        "attempts": len(result.candidates),
        "accepted_candidate_seed": result.accepted.candidate_seed if result.accepted else None,
        "generation_seconds": round(result.generation_seconds, 9),
        "diagnostic_seconds": round(result.diagnostic_seconds, 9),
        "accepted_board_audit_seconds": round(measurement.audit_seconds, 9),
        "accepted_board_audit_error": measurement.audit_error,
    }


def rate(count: int, total: int) -> float | None:
    return count / total if total else None


def average(values: Sequence[int | float]) -> float | None:
    return fmean(values) if values else None


def summarize(label: str, requests: Sequence[RequestMeasurement]) -> CsvRow:
    """Keep candidate rates, request rates, and ambiguity frequencies on separate denominators."""
    candidates = [candidate for request in requests for candidate in request.result.candidates]
    rejected = [candidate for candidate in candidates if candidate.rejection is not None]
    ambiguous = [candidate for candidate in rejected if candidate.proven_unavoidable_guess]
    described = [candidate.ambiguity for candidate in ambiguous
                 if candidate.ambiguity is not None and candidate.ambiguity.complete]
    reasons = Counter(candidate.rejection for candidate in rejected)
    classes = Counter(kind for detail in described for kind in detail.classifications)
    exact = sum(bool(detail.exact_fifty_fifty_pairs) for detail in described)
    resource_limited = reasons[RejectionReason.COMPUTATIONAL_LIMIT] + reasons[RejectionReason.EXECUTION_TIMEOUT]
    correctness_failures = sum(reasons[reason] for reason in CORRECTNESS_FAILURES)
    failed_requests = sum(request.result.accepted is None for request in requests)
    generation_seconds = sum(request.result.generation_seconds for request in requests)
    diagnostic_seconds = sum(request.result.diagnostic_seconds for request in requests)
    return {
        "configuration": label,
        "requests": len(requests),
        "failed_requests": failed_requests,
        "request_failure_rate": rate(failed_requests, len(requests)),
        "candidates": len(candidates),
        "rejected_candidates": len(rejected),
        "candidate_rejection_rate": rate(len(rejected), len(candidates)),
        "proven_forced_guesses": len(ambiguous),
        "proven_forced_guess_rate": rate(len(ambiguous), len(candidates)),
        "complete_ambiguity_descriptions": len(described),
        "exact_fifty_fifty_candidates": exact,
        "exact_fifty_fifty_frequency": rate(exact, len(described)),
        **{f"{kind.name.lower()}_count": classes[kind] for kind in AmbiguityClass},
        **{f"{kind.name.lower()}_frequency": rate(classes[kind], len(described)) for kind in AmbiguityClass},
        "mean_completion_percentage_at_ambiguity": average([
            value for candidate in ambiguous if (value := candidate.safe_revealed_percentage) is not None
        ]),
        "mean_unresolved_cells_at_candidate_failure": average([
            candidate.unresolved_cells for candidate in rejected if candidate.unresolved_cells is not None
        ]),
        **{f"{reason.name.lower()}_rejections": reasons[reason] for reason in RejectionReason},
        "resource_limit_failure_rate": rate(resource_limited, len(candidates)),
        "internal_correctness_failure_rate": rate(correctness_failures, len(candidates)),
        "generation_seconds": generation_seconds,
        "diagnostic_seconds": diagnostic_seconds,
        "diagnostic_overhead_fraction": diagnostic_seconds / generation_seconds if generation_seconds else None,
        "diagnostic_errors": sum(candidate.diagnostic_error is not None for candidate in candidates),
        "invalid_accepted_boards": sum(request.audit_error is not None for request in requests),
    }


def _write_csv(path: Path, rows: Sequence[CsvRow]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("benchmarks"))
    parser.add_argument("--max-attempts", type=int, default=12)
    parser.add_argument("--core-only", action="store_true")
    args = parser.parse_args(argv)
    try:
        options = GenerationOptions(max_attempts=args.max_attempts, max_seconds=None,
                                    detailed_diagnostics=not args.core_only)
    except ValueError as error:
        parser.error(str(error))

    groups = {
        label: [measure_request(label, config, seed, (config.rows // 2, config.columns // 2), options)
                for seed in SEEDS]
        for label, config in zip(LABELS, CONFIGURATIONS)
    }
    requests = [item for group in groups.values() for item in group]
    candidates = [candidate_row(item.label, record) for item in requests for record in item.result.candidates]
    summary = [summarize(label, group) for label, group in groups.items()] + [summarize("all", requests)]
    suffix = "_core" if args.core_only else ""
    args.output_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(args.output_dir / f"phase_04_candidates{suffix}.csv", candidates)
    _write_csv(args.output_dir / f"phase_04_requests{suffix}.csv", [request_row(item) for item in requests])
    _write_csv(args.output_dir / f"phase_04_summary{suffix}.csv", summary)

    totals = summary[-1]
    print(f"Recorded {len(candidates)} candidates across {len(requests)} requests.")
    print(f"Proven unavoidable guesses {totals['proven_forced_guesses']}. "
          f"Invalid accepted boards {totals['invalid_accepted_boards']}.")
    return int(bool(totals["invalid_accepted_boards"] or totals["internal_correctness_failure_rate"]
                    or totals["diagnostic_errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
