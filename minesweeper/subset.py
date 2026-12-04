"""Derive more equations by subtracting strict subsets."""

from collections import defaultdict

from .board import Position
from .constraints import Constraint, ConstraintConflict, normalize_constraints
from .solver_limits import LimitReached, WorkBudget


def derive_subsets(constraints: tuple[Constraint, ...], budget: WorkBudget) -> tuple[Constraint, ...]:
    """Return the distinct new equations in deterministic derivation order."""
    pending = list(normalize_constraints(constraints))
    known = {equation.variables: equation for equation in pending}
    indexed: dict[Position, list[int]] = defaultdict(list)
    variable_sets = [frozenset(equation.variables) for equation in pending]
    derived: list[Constraint] = []
    checks = 0

    # Appended equations participate in later comparisons and can simplify supersets.
    for index, current in enumerate(pending):
        budget.check_time()
        variables = variable_sets[index]
        candidates = sorted({previous for cell in variables for previous in indexed[cell]})
        for previous in candidates:
            budget.check_time()
            if checks >= budget.limits.max_subset_checks:
                raise LimitReached("Subset comparison limit reached.")
            checks += 1
            other_variables = variable_sets[previous]
            other = pending[previous]
            if other_variables < variables:
                residual = current.subtract(other)
            elif variables < other_variables:
                residual = other.subtract(current)
            else:
                continue

            existing = known.get(residual.variables)
            if existing is None:
                known[residual.variables] = residual
                pending.append(residual)
                variable_sets.append(frozenset(residual.variables))
                derived.append(residual)
            elif existing.mine_count != residual.mine_count:
                raise ConstraintConflict(f"Different mine counts for variables {residual.variables}.")

        for cell in variables:
            indexed[cell].append(index)
    return tuple(derived)
