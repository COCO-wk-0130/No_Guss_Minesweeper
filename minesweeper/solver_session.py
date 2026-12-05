"""Apply solver proofs through the game's public operations."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum, auto

from .advanced_solver import SolverCapability, _analyze_round
from .board import Position
from .constraint_search import ComponentResult
from .game import CellState, Game, GameState
from .global_constraints import GlobalProof
from .solver import Deduction, SolverView, deduce
from .solver_limits import LimitKind, SolverLimits, WorkBudget, check_cancellation


_ENGINE_CELL_AT = Game.cell_at


class SolverStatus(Enum):
    SOLVED = auto()
    STALLED = auto()
    INCONSISTENT = auto()
    NOT_STARTED = auto()
    LIMIT_REACHED = auto()
    AMBIGUOUS = auto()


@dataclass(frozen=True, slots=True)
class SolverResult:
    status: SolverStatus
    rounds: tuple[tuple[Deduction, ...], ...] = ()
    confirmed_mines: frozenset[Position] = frozenset()
    contradiction: str | None = None
    component_results: tuple[ComponentResult, ...] = ()
    limit: str | None = None
    ambiguity_proof: GlobalProof | None = None
    limit_kind: LimitKind | None = None

    @property
    def deductions(self) -> tuple[Deduction, ...]:
        return tuple(deduction for round_deductions in self.rounds for deduction in round_deductions)


def view_from_game(game: Game, confirmed_mines: Iterable[Position] = ()) -> SolverView:
    """Copy player-visible information into an immutable, validated view."""
    if type(game) is Game and getattr(game.cell_at, "__func__", None) is _ENGINE_CELL_AT:
        config = game.config
        revealed, flags = game._visible_clues_and_flags()
        hidden = frozenset(config.positions()).difference(revealed)
        return SolverView(config, revealed, hidden, flags, frozenset(confirmed_mines))

    # Preserve the public cell-reader contract for alternate or instrumented games.
    revealed: dict[Position, int] = {}
    hidden: set[Position] = set()
    flags: set[Position] = set()
    for position in game.config.positions():
        cell = game.cell_at(position)
        if cell.state is CellState.EXPLODED:
            raise ValueError("A solver view cannot include an exploded cell.")
        if cell.state is CellState.REVEALED:
            assert cell.adjacent_mines is not None
            revealed[position] = cell.adjacent_mines
        else:
            hidden.add(position)
            if cell.state is CellState.FLAGGED:
                flags.add(position)

    return SolverView(
        game.config, revealed, frozenset(hidden), frozenset(flags), frozenset(confirmed_mines)
    )


def solve(
    game: Game,
    capability: SolverCapability = SolverCapability.BASIC,
    *,
    limits: SolverLimits = SolverLimits(),
) -> SolverResult:
    """Continue from the first reveal, restarting at basic after each successful round."""
    capability = SolverCapability(capability)
    budget = WorkBudget(limits)
    rounds: list[tuple[Deduction, ...]] = []
    confirmed: set[Position] = set()
    components: list[ComponentResult] = []

    def finish(status: SolverStatus, *, contradiction: str | None = None,
               limit: str | None = None, limit_kind: LimitKind | None = None,
               ambiguity_proof: GlobalProof | None = None) -> SolverResult:
        return SolverResult(status, tuple(rounds), frozenset(confirmed), contradiction,
                            tuple(components), limit, ambiguity_proof, limit_kind)

    while game.state is not GameState.LOST:
        check_cancellation(limits.cancelled)
        view = view_from_game(game, confirmed)
        if not view.revealed or game.state is GameState.WON:
            result = deduce(view)
            if result.contradiction is not None:
                return finish(SolverStatus.INCONSISTENT, contradiction=result.contradiction)
            return finish(SolverStatus.SOLVED if view.revealed else SolverStatus.NOT_STARTED)

        analysis = _analyze_round(view, capability, budget)
        components.extend(analysis.components)
        result = analysis.result
        if result.contradiction is not None:
            return finish(SolverStatus.INCONSISTENT, contradiction=result.contradiction)
        if analysis.limit is not None:
            return finish(SolverStatus.LIMIT_REACHED, limit=analysis.limit, limit_kind=analysis.limit_kind)
        if not result.deductions:
            return finish(SolverStatus.AMBIGUOUS if analysis.ambiguous else SolverStatus.STALLED,
                          ambiguity_proof=analysis.ambiguity_proof)

        rounds.append(result.deductions)
        confirmed.update(result.mine_cells)
        revealed_this_round: set[Position] = set()
        for cell in sorted(result.safe_cells):
            if cell in revealed_this_round:
                continue
            if cell in view.flags:
                game.unflag(cell)
            newly_revealed = game.reveal(cell)
            if not newly_revealed or game.state is GameState.LOST:
                return finish(
                    SolverStatus.INCONSISTENT,
                    contradiction=f"The engine could not safely reveal the proven cell {cell}.",
                )
            revealed_this_round.update(newly_revealed)

    return finish(SolverStatus.INCONSISTENT, contradiction="The game contains an exploded cell.")
