"""Connected frontier components and exhaustive binary constraint search."""

from collections import defaultdict, deque
from dataclasses import dataclass, field
from time import perf_counter

from .board import Position
from .constraints import Constraint
from .solver_limits import LimitKind, LimitReached, WorkBudget


@dataclass(frozen=True, slots=True)
class Component:
    variables: tuple[Position, ...]
    constraints: tuple[Constraint, ...]


def split_components(constraints: tuple[Constraint, ...]) -> tuple[Component, ...]:
    """Find connected components of the variable-to-equation incidence graph."""
    incident: dict[Position, list[int]] = defaultdict(list)
    for index, equation in enumerate(constraints):
        for cell in equation.variables:
            incident[cell].append(index)

    seen: set[Position] = set()
    components = []
    for first in sorted(incident):
        if first in seen:
            continue
        variables = {first}
        equations: set[int] = set()
        pending = [first]
        while pending:
            for index in incident[pending.pop()]:
                if index in equations:
                    continue
                equations.add(index)
                for cell in constraints[index].variables:
                    if cell not in variables:
                        variables.add(cell)
                        pending.append(cell)
        seen.update(variables)
        components.append(Component(tuple(sorted(variables)), tuple(constraints[i] for i in sorted(equations))))
    return tuple(components)


@dataclass(frozen=True, slots=True)
class CountPossibilities:
    """Assignments at one count, with possible values encoded by variable-index bits."""

    mine_count: int
    assignments: int
    safe_mask: int
    mine_mask: int


@dataclass(frozen=True, slots=True)
class ComponentProof:
    """Exhaustive possibilities indexed by mine count and component variable order."""

    component: Component
    by_count: tuple[CountPossibilities, ...]

    def forced_cells(
        self, allowed_counts: tuple[int, ...] | None = None,
    ) -> tuple[tuple[Position, ...], tuple[Position, ...]]:
        """Find cells with exactly one possible value among the retained counts."""
        safe_mask = mine_mask = 0
        for layer in self.by_count:
            if allowed_counts is None or layer.mine_count in allowed_counts:
                safe_mask |= layer.safe_mask
                mine_mask |= layer.mine_mask

        safe = tuple(cell for i, cell in enumerate(self.component.variables)
                     if (safe_mask & ~mine_mask) & (1 << i))
        mined = tuple(cell for i, cell in enumerate(self.component.variables)
                      if (mine_mask & ~safe_mask) & (1 << i))
        return safe, mined


@dataclass(frozen=True, slots=True)
class ComponentResult:
    component: Component
    proof: ComponentProof | None
    nodes: int
    assignments_examined: int
    elapsed_seconds: float = field(compare=False)
    limit: str | None = None
    limit_kind: LimitKind | None = None

    @property
    def completed(self) -> bool:
        return self.proof is not None


def search_component(component: Component, budget: WorkBudget) -> ComponentResult:
    """Enumerate with incremental propagation and aggregate feasible binary assignments."""
    started = perf_counter()
    first_node = budget.search_nodes
    size = len(component.variables)
    if size > budget.limits.max_component_size:
        return ComponentResult(component, None, 0, 0, perf_counter() - started,
                               "Component size limit reached.", LimitKind.WORK)

    indexes = {cell: index for index, cell in enumerate(component.variables)}
    members = [tuple(indexes[cell] for cell in item.variables) for item in component.constraints]
    incident: list[list[int]] = [[] for _ in component.variables]
    for equation, variables in enumerate(members):
        for index in variables:
            incident[index].append(equation)

    order = sorted(range(size), key=lambda index: (-len(incident[index]), index))
    values = [-1] * size
    unknown = [len(variables) for variables in members]
    needed = [equation.mine_count for equation in component.constraints]
    trail: list[tuple[int, int]] = []

    def assign(index: int, value: int, dirty: deque[int]) -> None:
        values[index] = value
        trail.append((index, value))
        for equation in incident[index]:
            unknown[equation] -= 1
            needed[equation] -= value
            dirty.append(equation)

    def rewind(checkpoint: int) -> None:
        while len(trail) > checkpoint:
            index, value = trail.pop()
            values[index] = -1
            for equation in incident[index]:
                unknown[equation] += 1
                needed[equation] += value

    def propagate(dirty: deque[int]) -> bool:
        while dirty:
            budget.check_time()
            equation = dirty.popleft()
            vacancies, mines = unknown[equation], needed[equation]
            if not 0 <= mines <= vacancies:
                return False
            if vacancies and mines in (0, vacancies):
                value = int(mines == vacancies)
                for index in members[equation]:
                    if values[index] == -1:
                        assign(index, value, dirty)
        return True

    # Each frame keeps the trail prefix it branches from. DFS unwinds it before each sibling.
    pending: list[tuple[int, int | None, int]] = [(0, None, 0)]
    full_mask = (1 << size) - 1
    layers: dict[int, CountPossibilities] = {}
    assignments = 0
    try:
        while pending:
            budget.visit_node()
            checkpoint, index, value = pending.pop()
            rewind(checkpoint)
            dirty: deque[int] = deque()
            if index is None:
                dirty.extend(range(len(members)))
            else:
                assign(index, value, dirty)
            if not propagate(dirty):
                continue

            next_index = next((variable for variable in order if values[variable] == -1), None)
            if next_index is not None:
                pending.append((len(trail), next_index, 1))
                pending.append((len(trail), next_index, 0))
                continue

            mine_mask = sum(1 << variable for variable, value in trail if value)
            count = mine_mask.bit_count()
            previous = layers.get(count, CountPossibilities(count, 0, 0, 0))
            layers[count] = CountPossibilities(count, previous.assignments + 1,
                                               previous.safe_mask | (full_mask ^ mine_mask),
                                               previous.mine_mask | mine_mask)
            assignments += 1
    except LimitReached as error:
        return ComponentResult(component, None, budget.search_nodes - first_node, assignments,
                               perf_counter() - started, str(error), error.kind)

    proof = ComponentProof(component, tuple(layers[count] for count in sorted(layers)))
    return ComponentResult(component, proof, budget.search_nodes - first_node, assignments,
                           perf_counter() - started)
