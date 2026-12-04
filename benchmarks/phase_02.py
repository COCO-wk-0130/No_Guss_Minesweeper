"""Run the Phase 2 basic solver evaluation and save one CSV row per board."""

import argparse
import csv
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from random import Random
from time import perf_counter

from minesweeper import Board, BoardConfig, Game
from minesweeper.solver_session import SolverStatus, solve


CONFIGURATIONS = (BoardConfig(9, 9, 10), BoardConfig(16, 16, 40), BoardConfig(16, 30, 99))
SEEDS = range(100)


@dataclass(frozen=True, slots=True)
class BenchmarkRow:
    rows: int
    columns: int
    mine_count: int
    seed: int
    first_row: int
    first_column: int
    status: str
    solver_seconds: float
    safe_cell_deductions: int
    confirmed_mine_deductions: int
    invalid_deductions: int


def evaluate_board(config: BoardConfig, seed: int) -> BenchmarkRow:
    """Time one solver run and check its distinct cell claims against the layout."""
    start = (config.rows // 2, config.columns // 2)
    game = Game(config, seed=seed)
    game.reveal(start)
    before_solve = perf_counter()
    result = solve(game)
    solver_seconds = perf_counter() - before_solve

    proved_safe = {cell for deduction in result.deductions for cell in deduction.safe_cells}
    proved_mines = {cell for deduction in result.deductions for cell in deduction.mine_cells}
    layout = Board.generate(config, start, Random(seed))
    invalid = len(proved_safe & layout.mines) + len(proved_mines - layout.mines)
    return BenchmarkRow(
        rows=config.rows,
        columns=config.columns,
        mine_count=config.mine_count,
        seed=seed,
        first_row=start[0],
        first_column=start[1],
        status=result.status.name,
        solver_seconds=round(solver_seconds, 9),
        safe_cell_deductions=len(proved_safe),
        confirmed_mine_deductions=len(proved_mines),
        invalid_deductions=invalid,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the standard evaluation and flag unexpected outcomes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("benchmarks/phase_02_results.csv"))
    options = parser.parse_args(argv)

    results = [evaluate_board(config, seed) for config in CONFIGURATIONS for seed in SEEDS]
    with options.output.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(
            output, [field.name for field in fields(BenchmarkRow)], lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(asdict(row) for row in results)

    invalid = sum(row.invalid_deductions for row in results)
    expected_statuses = {SolverStatus.SOLVED.name, SolverStatus.STALLED.name}
    unexpected = sum(row.status not in expected_statuses for row in results)
    print(f"Wrote {len(results)} board results to {options.output}.")
    print(f"Invalid deductions {invalid}. Unexpected outcomes {unexpected}.")
    return int(bool(invalid or unexpected))


if __name__ == "__main__":
    raise SystemExit(main())
