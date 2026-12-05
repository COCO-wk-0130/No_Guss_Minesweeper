"""Check trace claims from visible clues without invoking the production solver."""

from collections import defaultdict
from dataclasses import dataclass, replace

from .advanced_solver import SolverCapability
from .board import Position
from .constraint_search import ComponentProof
from .constraints import Constraint
from .global_constraints import GlobalProof
from .solver import Deduction, DeductionTechnique, SolverView
from .solver_limits import LimitReached, SolverLimits, WorkBudget


class ProofError(ValueError):
    """The available evidence does not prove a recorded conclusion."""


Equation = tuple[frozenset[Position], int]
Layers = dict[int, tuple[int, int, int]]


def _clue(view: SolverView, source: Position, number: int) -> tuple[tuple[Position, ...], Equation]:
    if source not in view.revealed or view.revealed[source] != number:
        raise ProofError("The source does not match an open clue.")
    row, column = source
    adjacent = {(row + dr, column + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc}
    confirmed = tuple(sorted(adjacent & view.confirmed_mines))
    cells = frozenset((adjacent & view.hidden) - view.confirmed_mines)
    remaining = number - len(confirmed)
    if not 0 <= remaining <= len(cells):
        raise ProofError("The reconstructed clue equation is inconsistent.")
    return confirmed, (cells, remaining)


def _binary_values(equation: Equation) -> tuple[frozenset[Position], frozenset[Position]]:
    cells, mines = equation
    return (cells if mines == 0 else frozenset(), cells if mines == len(cells) else frozenset())


@dataclass(frozen=True, slots=True)
class _Component:
    cells: tuple[Position, ...]
    equations: frozenset[Equation]


def _frontier(view: SolverView, budget: WorkBudget) -> tuple[_Component, ...]:
    """Rebuild equations and group their variables using union-find."""
    parent: dict[Position, Position] = {}

    def root(cell: Position) -> Position:
        while parent[cell] != cell:
            parent[cell] = parent[parent[cell]]
            cell = parent[cell]
        return cell

    equations = set()
    for source, number in view.revealed.items():
        budget.check_time()
        _, equation = _clue(view, source, number)
        if not equation[0]:
            continue
        equations.add(equation)
        cells = sorted(equation[0])
        for cell in cells:
            parent.setdefault(cell, cell)
        for cell in cells[1:]:
            parent[root(cell)] = root(cells[0])

    groups: dict[Position, list[Position]] = defaultdict(list)
    for cell in sorted(parent):
        groups[root(cell)].append(cell)
    by_group: dict[Position, set[Equation]] = defaultdict(set)
    for equation in equations:
        by_group[root(min(equation[0]))].add(equation)
    return tuple(sorted((_Component(tuple(cells), frozenset(by_group[key]))
                         for key, cells in groups.items()), key=lambda component: component.cells))


def _enumerate(component: _Component, budget: WorkBudget) -> Layers:
    """Independently enumerate compatible values by substituting bit sets into equations."""
    size = len(component.cells)
    if size > budget.limits.max_component_size:
        raise LimitReached("Verification component size limit reached.")
    bits = {cell: 1 << index for index, cell in enumerate(component.cells)}
    equations = sorted((sum(bits[cell] for cell in cells), count) for cells, count in component.equations)
    full = (1 << size) - 1
    pending = [(0, 0)]
    layers: Layers = {}
    while pending:
        budget.visit_node()
        safe, mined = pending.pop()
        while True:
            budget.check_time()
            previous = safe | mined
            choice = 0
            for mask, total in equations:
                missing = mask & ~(safe | mined)
                required = total - (mask & mined).bit_count()
                count = missing.bit_count()
                if not 0 <= required <= count:
                    break
                if required == 0:
                    safe |= missing
                elif required == count:
                    mined |= missing
                elif not choice or count < choice.bit_count():
                    choice = missing
            else:
                assigned = safe | mined
                if assigned != previous:
                    continue
                if assigned == full:
                    count = mined.bit_count()
                    zeros, ones, assignments = layers.get(count, (0, 0, 0))
                    layers[count] = (zeros | safe, ones | mined, assignments + 1)
                else:
                    branch = choice or (full & ~assigned)
                    variable = branch & -branch
                    pending.append((safe, mined | variable))
                    pending.append((safe | variable, mined))
                break
            # At least one equation cannot hold after the current substitutions.
            break
    return layers


def _sums(counts: tuple[tuple[int, ...], ...], total: int, budget: WorkBudget) -> int:
    """Record attainable sums as bits through count-by-count shifts."""
    mask = (1 << (total + 1)) - 1
    sums = 1
    for options in counts:
        budget.spend_global(len(options))
        combined = 0
        for option in options:
            if option <= total:
                combined |= sums << option
        sums = combined & mask
    return sums


def _within(sums: int, lower: int, upper: int) -> bool:
    if upper < 0:
        return False
    return bool((sums & ((1 << (upper + 1)) - 1)) >> max(lower, 0))


class ProofChecker:
    """Track work across a trace and verify each batch before replay mutates anything."""

    def __init__(self, limits: SolverLimits) -> None:
        self.budget = WorkBudget(limits)
        self.subset_steps = 0

    def _constraint(self, view: SolverView, root: Constraint, checked: set[int]) -> None:
        # Production evidence is a DAG. Check each parent before its residual.
        pending = [(root, False)]
        active: set[int] = set()
        while pending:
            self.budget.check_time()
            equation, parents_checked = pending.pop()
            key = id(equation)
            if key in checked:
                continue
            if not parents_checked:
                if key in active:
                    raise ProofError("The provenance contains a cycle.")
                if self.subset_steps >= self.budget.limits.max_subset_checks:
                    raise LimitReached("Verification subset evidence limit reached.")
                self.subset_steps += 1
                if equation.parents is not None:
                    active.add(key)
                    pending.append((equation, True))
                    pending.extend((parent, False) for parent in equation.parents)
                    continue
            variables = frozenset(equation.variables)
            if equation.parents is None:
                if not equation.clues:
                    raise ProofError("An original equation has no source clue.")
                for evidence in equation.clues:
                    confirmed, visible = _clue(view, evidence.source, evidence.clue)
                    if confirmed != evidence.confirmed_mines or visible != (variables, equation.mine_count):
                        raise ProofError("A parent equation does not match its source clue.")
            else:
                larger, smaller = equation.parents
                large, small = frozenset(larger.variables), frozenset(smaller.variables)
                if not (small < large and large - small == variables
                        and larger.mine_count - smaller.mine_count == equation.mine_count):
                    raise ProofError("The residual is not the difference of its strict subset parents.")
                active.remove(key)
            checked.add(key)

    def _check_component(
        self, view: SolverView, evidence: ComponentProof, component: _Component, layers: Layers,
    ) -> None:
        equations = frozenset((frozenset(item.variables), item.mine_count)
                              for item in evidence.component.constraints)
        stored = {item.mine_count: (item.safe_mask, item.mine_mask, item.assignments)
                  for item in evidence.by_count}
        if (component.cells != evidence.component.variables or component.equations != equations
                or stored != layers or len(evidence.by_count) != len(layers)):
            raise ProofError("The stored component evidence disagrees with independent feasibility.")
        for item in evidence.component.constraints:
            if item.parents is not None or not item.clues:
                raise ProofError("A component equation must come from visible clues.")
            for clue in item.clues:
                self.budget.check_time()
                confirmed, reconstructed = _clue(view, clue.source, clue.clue)
                if confirmed != clue.confirmed_mines or reconstructed != (frozenset(item.variables), item.mine_count):
                    raise ProofError("A component equation does not match its clue evidence.")

    def verify_ambiguity(self, view: SolverView, evidence: GlobalProof) -> None:
        """Check that the global proof is complete, feasible, and contains no forced cell."""
        safe, mined = _ExactCheck(view, self).global_forced(evidence)
        if safe or mined or not (view.hidden - view.confirmed_mines):
            raise ProofError("The visible state does not establish unavoidable ambiguity.")

    def flags_contradict(self, view: SolverView) -> bool:
        """Test whether every player flag could be a mine in one feasible layout."""
        assumed = view.confirmed_mines | view.flags
        total = view.config.mine_count - len(assumed)
        if not assumed <= view.hidden or total < 0:
            return True
        try:
            components = _frontier(replace(view, confirmed_mines=assumed), self.budget)
        except ProofError:
            return True
        counts = tuple(tuple(_enumerate(component, self.budget)) for component in components)
        outside = len(view.hidden) - len(assumed) - sum(len(item.cells) for item in components)
        return not _within(_sums(counts, total, self.budget), total - outside, total)

    def verify_batch(
        self, view: SolverView, batch: tuple[Deduction, ...], capability: SolverCapability,
    ) -> tuple[set[Position], set[Position]]:
        """Prove each conclusion and return independently checked reveal and mine targets."""
        unresolved = view.hidden - view.confirmed_mines
        safe: set[Position] = set()
        mined: set[Position] = set()
        checked: set[int] = set()
        exact = None
        for record in batch:
            self.budget.check_time()
            zeros, ones = frozenset(record.safe_cells), frozenset(record.mine_cells)
            if not (zeros or ones) or not (zeros | ones) <= unresolved:
                raise ProofError("The conclusion must target unresolved cells.")

            technique = record.technique
            if technique in (DeductionTechnique.GUARANTEED_SAFE, DeductionTechnique.GUARANTEED_MINES):
                if record.source is None or record.clue is None:
                    raise ProofError("A basic deduction needs a visible clue.")
                confirmed, equation = _clue(view, record.source, record.clue)
                if (confirmed != record.confirmed_mines
                        or equation != (frozenset(record.unresolved), record.remaining_mines)
                        or (technique is DeductionTechnique.GUARANTEED_SAFE and ones)
                        or (technique is DeductionTechnique.GUARANTEED_MINES and zeros)):
                    raise ProofError("The basic deduction does not match the clue's inputs and rule.")
                forced = _binary_values(equation)
            elif technique is DeductionTechnique.SUBSET and capability >= SolverCapability.SUBSET:
                evidence = record.evidence
                if not isinstance(evidence, Constraint) or evidence.parents is None:
                    raise ProofError("A subset deduction needs two verified parent equations.")
                self._constraint(view, evidence, checked)
                equation = (frozenset(evidence.variables), evidence.mine_count)
                if equation != (frozenset(record.unresolved), record.remaining_mines):
                    raise ProofError("The subset conclusion does not match its residual equation.")
                forced = _binary_values(equation)
            elif (technique is DeductionTechnique.CSP and capability >= SolverCapability.CSP
                  or technique is DeductionTechnique.GLOBAL and capability is SolverCapability.GLOBAL):
                if exact is None:
                    exact = _ExactCheck(view, self)
                forced = exact.forced(record)
            else:
                raise ProofError("The selected capability does not permit this proof technique.")

            if not zeros <= forced[0] or not ones <= forced[1]:
                raise ProofError("An asserted value has a feasible opposite or lacks supporting evidence.")
            safe.update(zeros)
            mined.update(ones)
        if safe & mined:
            raise ProofError("The batch asserts conflicting values.")
        if (len(safe) > len(view.hidden) - view.config.mine_count
                or len(mined) > view.config.mine_count - len(view.confirmed_mines)):
            raise ProofError("The checked conclusions conflict with the total mine count.")
        return safe, mined


class _ExactCheck:
    def __init__(self, view: SolverView, checker: ProofChecker) -> None:
        self.view = view
        self.checker = checker
        self.budget = checker.budget
        components = _frontier(view, self.budget)
        self.components = {component.cells: component for component in components}
        self.layers: dict[tuple[Position, ...], Layers] = {}

    def _layers(self, cells: tuple[Position, ...]) -> Layers:
        if cells not in self.components:
            raise ProofError("The cited cells do not form a visible frontier component.")
        if cells not in self.layers:
            self.layers[cells] = _enumerate(self.components[cells], self.budget)
        layers = self.layers[cells]
        if not layers:
            raise ProofError("The cited component has no feasible witness.")
        return layers

    @staticmethod
    def _forced(cells: tuple[Position, ...], layers: Layers, allowed: tuple[int, ...]) -> tuple[set[Position], set[Position]]:
        safe = mined = 0
        for count in allowed:
            zero_support, one_support, _ = layers[count]
            safe |= zero_support
            mined |= one_support
        return ({cell for i, cell in enumerate(cells) if (safe & ~mined) & (1 << i)},
                {cell for i, cell in enumerate(cells) if (mined & ~safe) & (1 << i)})

    def forced(self, record: Deduction) -> tuple[set[Position], set[Position]]:
        proof = record.evidence
        if record.technique is DeductionTechnique.CSP:
            if not isinstance(proof, ComponentProof):
                raise ProofError("A CSP deduction needs component evidence.")
            cells = proof.component.variables
            layers = self._layers(cells)
            self.checker._check_component(self.view, proof, self.components[cells], layers)
            return self._forced(cells, layers, tuple(layers))

        if not isinstance(proof, GlobalProof):
            raise ProofError("A GLOBAL deduction needs allocation evidence.")
        return self.global_forced(proof)

    def global_forced(self, proof: GlobalProof) -> tuple[set[Position], set[Position]]:
        components = tuple(self.components)
        if tuple(item.component.variables for item in proof.components) != components:
            raise ProofError("The global evidence does not cover the visible frontier.")
        counts = []
        for item, cells in zip(proof.components, components):
            layers = self._layers(cells)
            self.checker._check_component(self.view, item, self.components[cells], layers)
            counts.append(tuple(sorted(layers)))

        frontier = {cell for cells in components for cell in cells}
        outside = tuple(sorted(self.view.hidden - self.view.confirmed_mines - frontier))
        total = self.view.config.mine_count - len(self.view.confirmed_mines)
        if (outside != proof.outside or total != proof.remaining_mines
                or not 0 <= total <= len(self.view.hidden - self.view.confirmed_mines)):
            raise ProofError("The global evidence does not match the visible mine budget.")
        possible = _sums(tuple(counts), total, self.budget)
        self.budget.spend_global(min(total, len(outside)) + 1)
        outside_counts = tuple(count for count in range(min(total, len(outside)) + 1)
                               if possible & (1 << (total - count)))
        if not outside_counts or outside_counts != proof.outside_counts:
            raise ProofError("The outside allocation has no witness or disagrees with the evidence.")

        safe: set[Position] = set()
        mined: set[Position] = set()
        supported = []
        for index, cells in enumerate(components):
            other = _sums(tuple(counts[:index] + counts[index + 1:]), total, self.budget)
            self.budget.spend_global(len(counts[index]))
            allowed = tuple(count for count in counts[index]
                            if _within(other, total - count - len(outside), total - count))
            supported.append(allowed)
            zeros, ones = self._forced(cells, self.layers[cells], allowed)
            safe.update(zeros)
            mined.update(ones)
        if tuple(supported) != proof.supported_counts:
            raise ProofError("Independent global allocations disagree with the evidence.")
        if outside_counts == (0,):
            safe.update(outside)
        elif outside_counts == (len(outside),):
            mined.update(outside)
        return safe, mined
