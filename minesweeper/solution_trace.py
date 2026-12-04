"""Verify a solution certificate from its selected starting reveal."""

from dataclasses import replace

from .advanced_solver import SolverCapability, _analyze_round
from .board import Board, Position
from .game import CellState, Game, GameState
from .solver import Deduction
from .solver_limits import LimitKind, LimitReached, SolverLimits, WorkBudget
from .solver_session import view_from_game

SolutionTrace = tuple[tuple[Deduction, ...], ...]


class TraceVerificationError(ValueError):
    """A certificate cannot be replayed as a complete logical solution."""


def invalid_claim_count(layout: Board, trace: SolutionTrace) -> int:
    """Audit recorded conclusions against the fixed layout, outside inference."""
    safe = {cell for batch in trace for record in batch for cell in record.safe_cells}
    mined = {cell for batch in trace for record in batch for cell in record.mine_cells}
    invalid = len(safe & layout.mines) + len(mined - layout.mines)
    for cell in safe:
        try:
            layout.config.validate_position(cell)
        except (TypeError, ValueError):
            invalid += 1
    return invalid


def verify_trace(
    layout: Board,
    first_click: Position,
    trace: SolutionTrace,
    capability: SolverCapability = SolverCapability.GLOBAL,
    *,
    limits: SolverLimits = SolverLimits(),
) -> None:
    """Replay proofs against fresh visible state and require a win on the same layout."""
    budget = WorkBudget(limits)
    replay = Game.from_layout(layout, first_click)
    confirmed: set[Position] = set()
    if invalid_claim_count(layout, trace):
        raise TraceVerificationError("The trace contains a claim that disagrees with the layout.")

    for index, batch in enumerate(trace, start=1):
        budget.check_time()
        if replay.state is not GameState.ACTIVE or not batch:
            raise TraceVerificationError(f"Round {index} is empty or follows a terminal state.")
        view = view_from_game(replay, confirmed)
        analysis = _analyze_round(view, SolverCapability(capability), budget)
        if analysis.limit is not None:
            raise LimitReached(analysis.limit, analysis.limit_kind or LimitKind.WORK)
        expected = analysis.result.deductions
        if (analysis.result.contradiction or len(expected) != len(batch)
                or any(proof != replace(record, explanation=proof.explanation)
                       for proof, record in zip(expected, batch))):
            raise TraceVerificationError(f"Round {index} does not match the visible-state proof.")

        confirmed.update(analysis.result.mine_cells)
        for cell in sorted(analysis.result.safe_cells):
            if replay.cell_at(cell).state is CellState.REVEALED:
                continue
            if not replay.reveal(cell) or replay.state is GameState.LOST:
                raise TraceVerificationError(f"Round {index} failed to reveal {cell} safely.")

    budget.check_time()
    if replay.state is not GameState.WON:
        raise TraceVerificationError("The trace ends before all safe cells are revealed.")
