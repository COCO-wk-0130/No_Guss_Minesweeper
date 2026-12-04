"""Pure, single-clue deductions from player-visible Minesweeper information."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto
from itertools import chain
from types import MappingProxyType

from .board import BoardConfig, Position
from .constraint_search import ComponentProof
from .constraints import Constraint, clue_neighbors
from .global_constraints import GlobalProof


@dataclass(frozen=True, slots=True)
class SolverView:
    """A detached snapshot. Hidden cells include flags and confirmed mines."""

    config: BoardConfig
    revealed: Mapping[Position, int]
    hidden: frozenset[Position]
    flags: frozenset[Position] = frozenset()
    confirmed_mines: frozenset[Position] = frozenset()

    def __post_init__(self) -> None:
        if type(self.config) is not BoardConfig:
            raise TypeError("solver view requires a BoardConfig")

        revealed = dict(self.revealed)
        hidden = frozenset(self.hidden)
        flags = frozenset(self.flags)
        confirmed = frozenset(self.confirmed_mines)
        for position in chain(revealed, hidden, flags, confirmed):
            if (
                type(position) is not tuple
                or len(position) != 2
                or any(type(coordinate) is not int for coordinate in position)
            ):
                raise TypeError("solver positions must be pairs of integers")
        if any(type(clue) is not int for clue in revealed.values()):
            raise TypeError("revealed clues must be integers")

        object.__setattr__(self, "revealed", MappingProxyType(revealed))
        object.__setattr__(self, "hidden", hidden)
        object.__setattr__(self, "flags", flags)
        object.__setattr__(self, "confirmed_mines", confirmed)


class DeductionTechnique(Enum):
    GUARANTEED_MINES = auto()
    GUARANTEED_SAFE = auto()
    SUBSET = auto()
    CSP = auto()
    GLOBAL = auto()


@dataclass(frozen=True, slots=True)
class Deduction:
    """The structured evidence and conclusion of one proof."""

    technique: DeductionTechnique
    source: Position | None
    clue: int | None
    confirmed_mines: tuple[Position, ...]
    unresolved: tuple[Position, ...]
    remaining_mines: int | None
    safe_cells: tuple[Position, ...]
    mine_cells: tuple[Position, ...]
    explanation: str
    evidence: Constraint | ComponentProof | GlobalProof | None = None


@dataclass(frozen=True, slots=True)
class DeductionResult:
    deductions: tuple[Deduction, ...] = ()
    contradiction: str | None = None

    @property
    def safe_cells(self) -> frozenset[Position]:
        return frozenset(cell for deduction in self.deductions for cell in deduction.safe_cells)

    @property
    def mine_cells(self) -> frozenset[Position]:
        return frozenset(cell for deduction in self.deductions for cell in deduction.mine_cells)


def _validate_view(view: SolverView) -> str | None:
    config = view.config
    outside = min(
        (
            (row, column)
            for row, column in chain(view.revealed, view.hidden, view.flags, view.confirmed_mines)
            if not (0 <= row < config.rows and 0 <= column < config.columns)
        ),
        default=None,
    )
    if outside is not None:
        return f"Position {outside} is outside the board."
    if view.revealed.keys() & view.confirmed_mines:
        return "A revealed cell is also a confirmed mine."
    if view.revealed.keys() & view.hidden:
        return "A cell is both revealed and hidden."
    if len(view.revealed) + len(view.hidden) != config.rows * config.columns:
        return "Revealed and hidden cells must cover the board."
    if not view.flags <= view.hidden or not view.confirmed_mines <= view.hidden:
        return "Flags and confirmed mines must be on hidden cells."
    if len(view.confirmed_mines) > config.mine_count:
        return "Confirmed mines exceed the total mine count."
    if len(view.hidden) < config.mine_count:
        return "There are too few hidden cells for the remaining mines."
    return None


def deduce(view: SolverView) -> DeductionResult:
    """Return row-major single-clue proofs, or a contradiction with no proofs."""
    if type(view) is not SolverView:
        raise TypeError("deduce requires a SolverView")

    error = _validate_view(view)
    if error is not None:
        return DeductionResult(contradiction=error)

    deductions: list[Deduction] = []
    available_mines = view.config.mine_count - len(view.confirmed_mines)
    available_safe = len(view.hidden) - view.config.mine_count
    for source, clue in sorted(view.revealed.items()):
        neighbors, confirmed, unresolved = clue_neighbors(view, source)
        if not 0 <= clue <= len(neighbors):
            return DeductionResult(contradiction=f"Invalid clue {clue} at {source}.")
        remaining = clue - len(confirmed)
        if not 0 <= remaining <= len(unresolved):
            return DeductionResult(
                contradiction=f"Clue at {source} requires {remaining} mines in "
                f"{len(unresolved)} unresolved neighbors."
            )
        if remaining > available_mines or len(unresolved) - remaining > available_safe:
            return DeductionResult(
                contradiction=f"Clue at {source} conflicts with the total mine count."
            )
        if not unresolved:
            continue

        if remaining == 0:
            technique = DeductionTechnique.GUARANTEED_SAFE
            safe_cells, mine_cells = unresolved, ()
            explanation = f"The confirmed mines already satisfy clue {source}."
        elif remaining == len(unresolved):
            technique = DeductionTechnique.GUARANTEED_MINES
            safe_cells, mine_cells = (), unresolved
            explanation = f"Clue {source} needs a mine in every unresolved neighbor."
        else:
            continue

        deductions.append(
            Deduction(
                technique=technique,
                source=source,
                clue=clue,
                confirmed_mines=confirmed,
                unresolved=unresolved,
                remaining_mines=remaining,
                safe_cells=safe_cells,
                mine_cells=mine_cells,
                explanation=explanation,
            )
        )

    return _check_deductions(view, tuple(deductions))


def _check_deductions(view: SolverView, deductions: tuple[Deduction, ...]) -> DeductionResult:
    result = DeductionResult(deductions)
    safe_cells, mine_cells = result.safe_cells, result.mine_cells
    conflict = min(safe_cells & mine_cells, default=None)
    if conflict is not None:
        return DeductionResult(
            contradiction=f"Cell {conflict} is deduced to be both safe and mined."
        )
    if (len(safe_cells) > len(view.hidden) - view.config.mine_count
            or len(mine_cells) > view.config.mine_count - len(view.confirmed_mines)):
        return DeductionResult(contradiction="Deductions conflict with the total mine count.")
    return result
