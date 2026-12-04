"""Reconcile exhaustive component possibilities with the total mine count."""

from bisect import bisect_left
from dataclasses import dataclass

from .board import Position
from .constraint_search import ComponentProof, ComponentResult
from .constraints import ConstraintConflict
from .solver_limits import LimitKind, LimitReached, WorkBudget


@dataclass(frozen=True, slots=True)
class GlobalProof:
    components: tuple[ComponentProof, ...]
    outside: tuple[Position, ...]
    remaining_mines: int
    supported_counts: tuple[tuple[int, ...], ...]
    outside_counts: tuple[int, ...]

    def forced_cells(self) -> tuple[tuple[Position, ...], tuple[Position, ...]]:
        safe: list[Position] = []
        mined: list[Position] = []
        for component, counts in zip(self.components, self.supported_counts):
            component_safe, component_mined = component.forced_cells(counts)
            safe.extend(component_safe)
            mined.extend(component_mined)
        if self.outside_counts == (0,):
            safe.extend(self.outside)
        elif self.outside_counts == (len(self.outside),):
            mined.extend(self.outside)
        return tuple(sorted(safe)), tuple(sorted(mined))


def _combine(left: set[int], right: set[int], ceiling: int, budget: WorkBudget) -> set[int]:
    budget.spend_global(len(left) * len(right))
    return {a + b for a in left for b in right if a + b <= ceiling}


def reconcile(
    results: tuple[ComponentResult, ...],
    unresolved: frozenset[Position],
    remaining_mines: int,
    budget: WorkBudget,
) -> GlobalProof:
    """Find globally supportable component counts without enumerating joint layouts."""
    budget.check_time()
    if not 0 <= remaining_mines <= len(unresolved):
        raise ConstraintConflict("The remaining mine count exceeds the available cells.")
    components = []
    for result in results:
        if result.proof is None:
            raise LimitReached(result.limit or "Component search did not complete.",
                               result.limit_kind or LimitKind.WORK)
        if not result.proof.by_count:
            raise ConstraintConflict("A frontier component has no feasible assignments.")
        components.append(result.proof)

    frontier = {cell for proof in components for cell in proof.component.variables}
    outside = tuple(sorted(unresolved - frontier))
    counts = [{layer.mine_count for layer in proof.by_count} for proof in components]
    prefix = [{0}]
    for choices in counts:
        prefix.append(_combine(prefix[-1], choices, remaining_mines, budget))
    budget.spend_global(len(prefix[-1]))
    outside_counts = tuple(sorted(remaining_mines - used for used in prefix[-1]
                                  if 0 <= remaining_mines - used <= len(outside)))
    if not outside_counts:
        raise ConstraintConflict("No feasible allocation satisfies the total mine count.")

    suffix = [{0} for _ in range(len(counts) + 1)]
    for index in range(len(counts) - 1, -1, -1):
        suffix[index] = _combine(counts[index], suffix[index + 1], remaining_mines, budget)

    supported = []
    for index, choices in enumerate(counts):
        other_sums = sorted(_combine(prefix[index], suffix[index + 1], remaining_mines, budget))
        budget.spend_global(len(choices))
        feasible = []
        for choice in sorted(choices):
            available = remaining_mines - choice
            first = bisect_left(other_sums, available - len(outside))
            if first < len(other_sums) and other_sums[first] <= available:
                feasible.append(choice)
        supported.append(tuple(feasible))

    return GlobalProof(tuple(components), outside, remaining_mines, tuple(supported), outside_counts)
