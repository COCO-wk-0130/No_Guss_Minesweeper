"""Verify a solution certificate from its selected starting reveal."""

from collections.abc import Iterable

from .advanced_solver import SolverCapability
from .board import Board, Position
from .game import CellState, Game, GameState
from .proof_checker import ProofChecker, ProofError
from .solver import Deduction
from .solver_limits import SolverLimits
from .solver_session import SolverResult, view_from_game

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


def invalid_solver_output(layout: Board, game: Game, result: SolverResult) -> bool:
    """Audit solver claims and actions at a trusted layout boundary."""
    return bool(invalid_claim_count(layout, result.rounds) or result.confirmed_mines - layout.mines
                or game.state is GameState.LOST)


def verify_trace(
    layout: Board,
    first_click: Position,
    trace: SolutionTrace,
    capability: SolverCapability = SolverCapability.GLOBAL,
    *,
    limits: SolverLimits = SolverLimits(),
    initial_flags: Iterable[Position] = (),
) -> None:
    """Replay proofs against fresh visible state and require a win on the same layout."""
    capability = SolverCapability(capability)
    checker = ProofChecker(limits)
    replay = Game.from_layout(layout, first_click, initial_flags=initial_flags)
    confirmed: set[Position] = set()
    if invalid_claim_count(layout, trace):
        raise TraceVerificationError("The trace contains a claim that disagrees with the layout.")

    for index, batch in enumerate(trace, start=1):
        checker.budget.check_time()
        if replay.state is not GameState.ACTIVE or not batch:
            raise TraceVerificationError(f"Round {index} is empty or follows a terminal state.")
        view = view_from_game(replay, confirmed)
        try:
            safe, mined = checker.verify_batch(view, batch, capability)
        except ProofError as error:
            raise TraceVerificationError(f"Round {index} failed the visible-state proof check. {error}") from error

        confirmed.update(mined)
        for cell in sorted(safe):
            state = replay.cell_at(cell).state
            if state is CellState.REVEALED:
                continue
            if state is CellState.FLAGGED:
                replay.unflag(cell)
            if not replay.reveal(cell) or replay.state is GameState.LOST:
                raise TraceVerificationError(f"Round {index} failed to reveal {cell} safely.")

    checker.budget.check_time()
    if replay.state is not GameState.WON:
        raise TraceVerificationError("The trace ends before all safe cells are revealed.")
