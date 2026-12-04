"""Evaluate verified generation across board sizes, starts, and budget policies."""

import argparse
from collections.abc import Sequence
from math import ceil
from pathlib import Path
from statistics import fmean, median

from benchmarks.phase_02 import CONFIGURATIONS
from benchmarks.phase_04 import (
    LABELS, CsvRow, RequestMeasurement, _write_csv, candidate_row, measure_request, rate,
    request_row, summarize,
)
from minesweeper import BoardConfig, Position
from minesweeper.generator import GenerationOptions


def starts(config: BoardConfig) -> tuple[tuple[str, Position], ...]:
    return (("center", (config.rows // 2, config.columns // 2)),
            ("edge", (0, config.columns // 2)), ("corner", (0, 0)))


def _distribution(values: Sequence[float]) -> tuple[float, float, float, float]:
    ordered = sorted(values)
    if not ordered:
        return 0.0, 0.0, 0.0, 0.0
    return fmean(ordered), median(ordered), ordered[ceil(0.95 * len(ordered)) - 1], ordered[-1]


def _trace_size(item: RequestMeasurement) -> tuple[int, int]:
    accepted = item.result.accepted
    return (len(accepted.trace), sum(map(len, accepted.trace))) if accepted is not None else (0, 0)


def generation_summary(label: str, requests: Sequence[RequestMeasurement]) -> CsvRow:
    base = summarize(label, requests)
    attempts = [len(item.result.candidates) for item in requests]
    candidates = [candidate for item in requests for candidate in item.result.candidates]
    accepted = [item for item in requests if item.result.accepted is not None]
    mean, middle, p95, maximum = _distribution([item.result.generation_seconds for item in requests])
    solver_times = [candidate.solver_seconds for candidate in candidates if candidate.solver_status is not None]
    verification_times = [candidate.verification_seconds for candidate in candidates
                          if candidate.verification_seconds > 0]
    sizes = [_trace_size(item) for item in accepted]
    return {
        **base,
        "accepted_requests": len(accepted),
        "generation_success_rate": rate(len(accepted), len(requests)),
        "candidate_acceptance_rate": rate(len(accepted), len(candidates)),
        "mean_generation_seconds": mean,
        "median_generation_seconds": middle,
        "p95_generation_seconds": p95,
        "max_generation_seconds": maximum,
        "mean_attempts": fmean(attempts),
        "max_attempts_observed": max(attempts),
        "solver_seconds_total": sum(solver_times),
        "mean_solver_seconds_per_run": fmean(solver_times) if solver_times else None,
        "verification_seconds_total": sum(verification_times),
        "mean_verification_seconds_per_run": fmean(verification_times) if verification_times else None,
        "verification_fraction_of_generation": sum(verification_times) / float(base["generation_seconds"]),
        "mean_accepted_trace_rounds": fmean(size[0] for size in sizes) if sizes else None,
        "max_accepted_trace_rounds": max((size[0] for size in sizes), default=None),
        "mean_accepted_trace_records": fmean(size[1] for size in sizes) if sizes else None,
        "max_accepted_trace_records": max((size[1] for size in sizes), default=None),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("benchmarks"))
    parser.add_argument("--budget", choices=("default", "work-only", "both"), default="both")
    parser.add_argument("--seed-count", type=int, default=100)
    args = parser.parse_args(argv)
    if args.seed_count < 1:
        parser.error("--seed-count must be positive")

    policies = ("default", "work-only") if args.budget == "both" else (args.budget,)
    requested: list[CsvRow] = []
    candidates: list[CsvRow] = []
    summary: list[CsvRow] = []
    for policy in policies:
        options = GenerationOptions(max_seconds=5.0 if policy == "default" else None, detailed_diagnostics=True)
        for label, config in zip(LABELS, CONFIGURATIONS):
            for start_name, start in starts(config):
                group = [measure_request(label, config, seed, start, options) for seed in range(args.seed_count)]
                metadata = {"budget": policy, "start_policy": start_name, "max_attempts": options.max_attempts,
                            "deadline_seconds": options.max_seconds}
                for item in group:
                    rounds, records = _trace_size(item)
                    requested.append({**metadata, **request_row(item),
                                      "accepted_trace_rounds": rounds if item.result.accepted else None,
                                      "accepted_trace_records": records if item.result.accepted else None})
                    candidates.extend({**metadata, **candidate_row(label, record)} for record in item.result.candidates)
                row = {**metadata, **generation_summary(label, group)}
                summary.append(row)
                print(f"{policy} {label} {start_name}. {row['accepted_requests']}/{len(group)} accepted, "
                      f"{row['candidates']} candidates, {row['invalid_accepted_boards']} invalid accepted.", flush=True)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in (("requests", requested), ("candidates", candidates), ("summary", summary)):
        _write_csv(args.output_dir / f"phase_04_generation_{name}.csv", rows)
    return int(any(row["invalid_accepted_boards"] or row["internal_correctness_failure_rate"]
                   or row["diagnostic_errors"] for row in summary))


if __name__ == "__main__":
    raise SystemExit(main())
