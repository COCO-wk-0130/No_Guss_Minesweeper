"""Escalate from basic deductions to exact global feasibility on a visible snapshot."""

from dataclasses import dataclass
from enum import IntEnum

from .constraint_search import ComponentProof, ComponentResult, search_component, split_components
from .constraints import Constraint, ConstraintConflict, constraints_from_view
from .global_constraints import GlobalProof, reconcile
from .solver import Deduction, DeductionResult, DeductionTechnique, SolverView, _check_deductions, deduce
from .solver_limits import LimitKind, LimitReached, SolverLimits, WorkBudget
from .subset import derive_subsets


class SolverCapability(IntEnum):
    BASIC = 1
    SUBSET = 2
    CSP = 3
    GLOBAL = 4


@dataclass(frozen=True, slots=True)
class RoundAnalysis:
    result: DeductionResult = DeductionResult()
    components: tuple[ComponentResult, ...] = ()
    limit: str | None = None
    ambiguous: bool = False
    ambiguity_proof: GlobalProof | None = None
    limit_kind: LimitKind | None = None


def _subset_deductions(derived: tuple[Constraint, ...]) -> tuple[Deduction, ...]:
    deductions = []
    for equation in derived:
        if equation.mine_count == 0:
            safe, mines = equation.variables, ()
        elif equation.mine_count == len(equation.variables):
            safe, mines = (), equation.variables
        else:
            continue
        deductions.append(Deduction(
            DeductionTechnique.SUBSET, None, None, (), equation.variables, equation.mine_count,
            safe, mines, "Subtracting a subset equation fixes every remaining variable.", equation,
        ))
    return tuple(deductions)


def _component_deductions(proofs: tuple[ComponentProof, ...]) -> tuple[Deduction, ...]:
    deductions = []
    for proof in proofs:
        safe, mines = proof.forced_cells()
        if safe or mines:
            deductions.append(Deduction(
                DeductionTechnique.CSP, None, None, (), proof.component.variables, None,
                safe, mines, "Every assignment in the component agrees on these cells.", proof,
            ))
    return tuple(deductions)


def analyze(
    view: SolverView,
    capability: SolverCapability = SolverCapability.GLOBAL,
    *,
    limits: SolverLimits = SolverLimits(),
) -> RoundAnalysis:
    """Analyze one snapshot with its own limits and no engine access."""
    return _analyze_round(view, SolverCapability(capability), WorkBudget(limits))


def _analyze_round(view: SolverView, capability: SolverCapability, budget: WorkBudget) -> RoundAnalysis:
    evaluated: tuple[ComponentResult, ...] = ()
    try:
        budget.check_time()
        basic = deduce(view)
        budget.check_time()
        if basic.contradiction or capability is SolverCapability.BASIC or not view.revealed:
            return RoundAnalysis(basic)

        constraints = constraints_from_view(view)
        budget.check_time()
        if basic.deductions:
            return RoundAnalysis(basic)

        try:
            subset = _subset_deductions(derive_subsets(constraints, budget))
        except LimitReached as error:
            if capability is SolverCapability.SUBSET or error.kind is LimitKind.TIMEOUT:
                raise
            # Exhaustive search can still prove facts from the original equations.
            subset = ()
        budget.check_time()
        if subset or capability is SolverCapability.SUBSET:
            return RoundAnalysis(_check_deductions(view, subset))

        evaluated = tuple(search_component(component, budget) for component in split_components(constraints))
        proofs = tuple(item.proof for item in evaluated if item.proof is not None)
        if any(not proof.by_count for proof in proofs):
            raise ConstraintConflict("A frontier component has no feasible assignments.")
        budget.check_time()
        local = _component_deductions(proofs)
        budget.check_time()
        if local:
            return RoundAnalysis(_check_deductions(view, local), evaluated)

        for item in evaluated:
            if item.limit is not None:
                raise LimitReached(item.limit, item.limit_kind or LimitKind.WORK)
        if capability is SolverCapability.CSP:
            return RoundAnalysis(components=evaluated)

        unresolved = view.hidden - view.confirmed_mines
        remaining = view.config.mine_count - len(view.confirmed_mines)
        proof: GlobalProof = reconcile(evaluated, unresolved, remaining, budget)
        safe, mines = proof.forced_cells()
        budget.check_time()
        if not (safe or mines):
            return RoundAnalysis(components=evaluated, ambiguous=bool(unresolved),
                                 ambiguity_proof=proof if unresolved else None)
        global_deduction = Deduction(
            DeductionTechnique.GLOBAL, None, None, tuple(sorted(view.confirmed_mines)),
            tuple(sorted(unresolved)), remaining, safe, mines,
            "Every allocation compatible with the total mine count agrees on these cells.", proof,
        )
        return RoundAnalysis(_check_deductions(view, (global_deduction,)), evaluated)
    except ConstraintConflict as error:
        return RoundAnalysis(DeductionResult(contradiction=str(error)), evaluated)
    except LimitReached as error:
        return RoundAnalysis(components=evaluated, limit=str(error), limit_kind=error.kind)
