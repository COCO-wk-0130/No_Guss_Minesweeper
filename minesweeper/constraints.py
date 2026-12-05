"""Immutable binary mine equations and their clue provenance."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from .board import Position

if TYPE_CHECKING:
    from .solver import SolverView


class ConstraintConflict(ValueError):
    """An equation or set of equations has no binary solution."""


@dataclass(frozen=True, slots=True, order=True)
class ClueEvidence:
    source: Position
    clue: int
    confirmed_mines: tuple[Position, ...]


@dataclass(frozen=True, slots=True)
class Constraint:
    """The sum of the distinct binary variables equals mine_count."""

    variables: tuple[Position, ...]
    mine_count: int
    clues: tuple[ClueEvidence, ...] = ()
    parents: tuple[Constraint, Constraint] | None = None

    def __post_init__(self) -> None:
        variables = tuple(self.variables)
        if any(
            type(cell) is not tuple or len(cell) != 2
            or any(type(coordinate) is not int or coordinate < 0 for coordinate in cell)
            for cell in variables
        ):
            raise ValueError("Constraint variables must be nonnegative integer coordinate pairs.")
        variables = tuple(sorted(set(variables)))
        if type(self.mine_count) is not int or not 0 <= self.mine_count <= len(variables):
            raise ConstraintConflict(f"Constraint on {variables} cannot have {self.mine_count} mines.")
        object.__setattr__(self, "variables", variables)
        object.__setattr__(self, "clues", tuple(self.clues))
        if self.parents is not None:
            object.__setattr__(self, "parents", tuple(self.parents))

    def subtract(self, subset: Constraint) -> Constraint:
        """Subtract a strict sub-equation, retaining both parents for replay."""
        variables, smaller = set(self.variables), set(subset.variables)
        if not smaller < variables:
            raise ValueError("Subtraction requires a strict subset of the variables.")
        return Constraint(
            tuple(variables - smaller), self.mine_count - subset.mine_count, parents=(self, subset)
        )


def normalize_constraints(constraints: Iterable[Constraint]) -> tuple[Constraint, ...]:
    """Merge equal equations and preserve all direct clue sources."""
    by_variables: dict[tuple[Position, ...], Constraint] = {}
    for equation in constraints:
        if not equation.variables:
            continue
        existing = by_variables.get(equation.variables)
        if existing is None:
            by_variables[equation.variables] = equation
        elif existing.mine_count != equation.mine_count:
            raise ConstraintConflict(f"Different mine counts for variables {equation.variables}.")
        elif equation.parents is None and existing.parents is None:
            clues = tuple(sorted(set(existing.clues) | set(equation.clues)))
            by_variables[equation.variables] = replace(existing, clues=clues)
    return tuple(by_variables[key] for key in sorted(by_variables))


def clue_neighbors(
    view: SolverView, source: Position,
) -> tuple[tuple[Position, ...], tuple[Position, ...], tuple[Position, ...]]:
    """Return neighbors, confirmed neighbors, and unresolved neighbors in row-major order."""
    neighbors = view.config.neighbor_positions(source)
    confirmed = tuple(cell for cell in neighbors if cell in view.confirmed_mines)
    unresolved = tuple(
        cell for cell in neighbors if cell in view.hidden and cell not in view.confirmed_mines
    )
    return neighbors, confirmed, unresolved


def constraints_from_view(view: SolverView) -> tuple[Constraint, ...]:
    """Build equations from a structurally validated visible snapshot."""
    equations = []
    for source, clue in sorted(view.revealed.items()):
        _, confirmed, unresolved = clue_neighbors(view, source)
        equations.append(Constraint(
            unresolved, clue - len(confirmed), clues=(ClueEvidence(source, clue, confirmed),)
        ))
    return normalize_constraints(equations)
