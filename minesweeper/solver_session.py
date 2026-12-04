"""Apply basic solver proofs through the game's public operations."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum, auto

from .board import Position
from .game import CellState, Game, GameState
from .solver import Deduction, SolverView, deduce


class SolverStatus(Enum):
    SOLVED = auto()
    STALLED = auto()
    INCONSISTENT = auto()
    NOT_STARTED = auto()


@dataclass(frozen=True, slots=True)
class SolverResult:
    status: SolverStatus
    rounds: tuple[tuple[Deduction, ...], ...] = ()
    confirmed_mines: frozenset[Position] = frozenset()
    contradiction: str | None = None

    @property
    def deductions(self) -> tuple[Deduction, ...]:
        return tuple(deduction for round_deductions in self.rounds for deduction in round_deductions)


def view_from_game(game: Game, confirmed_mines: Iterable[Position] = ()) -> SolverView:
    """Copy the public cell states into a view for inference."""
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


def solve(game: Game) -> SolverResult:
    """Continue from the player's first reveal until basic inference stops."""
    rounds: list[tuple[Deduction, ...]] = []
    confirmed: set[Position] = set()
    while game.state is not GameState.LOST:
        view = view_from_game(game, confirmed)
        result = deduce(view)
        if result.contradiction is not None:
            return SolverResult(
                SolverStatus.INCONSISTENT, tuple(rounds), frozenset(confirmed), result.contradiction
            )
        if not view.revealed:
            return SolverResult(SolverStatus.NOT_STARTED)
        if game.state is GameState.WON:
            return SolverResult(SolverStatus.SOLVED, tuple(rounds), frozenset(confirmed))
        if not result.deductions:
            return SolverResult(SolverStatus.STALLED, tuple(rounds), frozenset(confirmed))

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
                return SolverResult(
                    SolverStatus.INCONSISTENT,
                    tuple(rounds),
                    frozenset(confirmed),
                    f"The engine could not safely reveal the proven cell {cell}.",
                )
            revealed_this_round.update(newly_revealed)

    return SolverResult(SolverStatus.INCONSISTENT, contradiction="The game contains an exploded cell.")
