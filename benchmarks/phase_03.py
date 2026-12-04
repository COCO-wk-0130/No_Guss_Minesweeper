"""Evaluate all four solver capabilities on identical seeded layouts."""

import argparse
import csv
from collections.abc import Sequence
from pathlib import Path
from random import Random
from time import perf_counter

from benchmarks.phase_02 import CONFIGURATIONS, SEEDS
from minesweeper import Board, BoardConfig, Game, Position
from minesweeper.advanced_solver import SolverCapability
from minesweeper.solver import DeductionTechnique
from minesweeper.solver_session import SolverStatus, solve


def evaluate_layout(config: BoardConfig, seed: int, start: Position) -> list[dict[str, int | float | str]]:
    ground_truth = Board.generate(config, start, Random(seed))
    rows: list[dict[str, int | float | str]] = []
    for capability in SolverCapability:
        game = Game(config, seed=seed)
        game.reveal(start)
        started = perf_counter()
        result = solve(game, capability)
        elapsed = perf_counter() - started

        safe = {cell for record in result.deductions for cell in record.safe_cells}
        mined = {cell for record in result.deductions for cell in record.mine_cells}
        counts_by_technique = {
            technique.name.lower(): len({
                cell for record in result.deductions if record.technique is technique
                for cell in (*record.safe_cells, *record.mine_cells)
            }) for technique in DeductionTechnique
        }
        invalid = len(safe & ground_truth.mines) + len(mined - ground_truth.mines)
        components = result.component_results
        previous = rows[-1]["status"] if rows else result.status.name
        rows.append({
            "rows": config.rows,
            "columns": config.columns,
            "mine_count": config.mine_count,
            "seed": seed,
            "first_row": start[0],
            "first_column": start[1],
            "capability": capability.name,
            "status": result.status.name,
            "basic_status": rows[0]["status"] if rows else result.status.name,
            "previous_capability_status": previous,
            "solver_seconds": round(elapsed, 9),
            "safe_cell_deductions": len(safe),
            "confirmed_mine_deductions": len(mined),
            **counts_by_technique,
            "search_nodes": sum(item.nodes for item in components),
            "maximum_component_size": max((len(item.component.variables) for item in components), default=0),
            "feasible_assignments_examined": sum(item.assignments_examined for item in components),
            "invalid_deductions": invalid,
            "limit": result.limit or "",
        })
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exploratory", action="store_true", help="use seeds 100–119 at the corner or edge")
    parser.add_argument("--output", type=Path)
    options = parser.parse_args(argv)
    if options.exploratory:
        name = "exploratory"
        cases = ((config, seed, (0, 0 if seed % 2 == 0 else config.columns // 2))
                 for config in CONFIGURATIONS for seed in range(100, 120))
    else:
        name = "matched"
        cases = ((config, seed, (config.rows // 2, config.columns // 2))
                 for config in CONFIGURATIONS for seed in SEEDS)

    output = options.output or Path(f"benchmarks/phase_03_{name}.csv")
    rows = [row for config, seed, start in cases for row in evaluate_layout(config, seed, start)]
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    invalid = sum(int(row["invalid_deductions"]) for row in rows)
    unexpected = sum(row["status"] in (SolverStatus.INCONSISTENT.name, SolverStatus.NOT_STARTED.name)
                     for row in rows)
    print(f"Wrote {len(rows)} {name} runs to {output}.")
    print(f"Invalid deductions {invalid}. Unexpected outcomes {unexpected}.")
    return int(bool(invalid or unexpected))


if __name__ == "__main__":
    raise SystemExit(main())
