"""Bounded hint selection and independent verification from a visible snapshot."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum, auto
from time import perf_counter

from .advanced_solver import SolverCapability, _analyze_round
from .constraint_search import ComponentProof
from .constraints import Constraint
from .global_constraints import GlobalProof
from .proof_checker import ProofChecker, ProofError
from .solver import Deduction, DeductionTechnique, SolverView, _validate_view
from .solver_limits import CancellationRequested, LimitReached, SolverLimits, WorkBudget, check_cancellation


class HintStatus(Enum):
    HINT_AVAILABLE = auto()
    PROVEN_INCORRECT_FLAG = auto()
    CONTRADICTORY_ASSUMPTIONS = auto()
    PROVEN_AMBIGUITY = auto()
    LIMIT_REACHED = auto()
    NO_SUPPORTED_DEDUCTION = auto()
    NOT_AVAILABLE = auto()
    CANCELLED = auto()
    INTERNAL_ERROR = auto()


@dataclass(frozen=True, slots=True)
class HintOptions:
    capability: SolverCapability = SolverCapability.GLOBAL
    inference: SolverLimits = SolverLimits(max_seconds=0.30)
    verification: SolverLimits = SolverLimits(max_seconds=0.15)
    flags: SolverLimits = SolverLimits(max_seconds=0.025, max_search_nodes=4_000, max_global_work=8_000)
    max_mine_steps: int = 4  # Prerequisite rounds, with up to four compatible BASIC proofs per round.

    def __post_init__(self) -> None:
        object.__setattr__(self, "capability", SolverCapability(self.capability))
        if type(self.max_mine_steps) is not int or self.max_mine_steps < 0:
            raise ValueError("max_mine_steps must be a nonnegative integer")


def technique_for(record: Deduction) -> SolverCapability:
    if record.technique in (DeductionTechnique.GUARANTEED_SAFE, DeductionTechnique.GUARANTEED_MINES):
        return SolverCapability.BASIC
    return SolverCapability[record.technique.name]


@dataclass(frozen=True, slots=True)
class VerifiedHint:
    """A verified sequence of mine confirmations followed by a selected deduction."""

    steps: tuple[Deduction, ...]

    @property
    def deduction(self) -> Deduction:
        return self.steps[-1]

    @property
    def technique(self) -> SolverCapability:
        return technique_for(self.deduction)


@dataclass(frozen=True, slots=True)
class HintResult:
    status: HintStatus
    hint: VerifiedHint | None = None
    detail: str = ""
    inference_seconds: float = 0.0
    verification_seconds: float = 0.0
    flag_seconds: float = 0.0
    elapsed_seconds: float = 0.0
    contradictory_flags: bool | None = None
    proven_ambiguity: bool = False
    flag_audit_limited: bool = False


def _visible_only(view: SolverView) -> SolverView:
    if type(view) is not SolverView:
        raise TypeError("Hints require a SolverView.")
    if view.confirmed_mines:
        return replace(view, confirmed_mines=frozenset())
    return view


def _verify_step(
    checker: ProofChecker, view: SolverView, record: Deduction, capability: SolverCapability,
) -> SolverView:
    _, mined = checker.verify_batch(view, (record,), capability)
    if mined:
        return replace(view, confirmed_mines=view.confirmed_mines | mined)
    return view


def verify_hint(
    view: SolverView, steps: tuple[Deduction, ...], capability: SolverCapability = SolverCapability.GLOBAL,
    *, limits: SolverLimits = SolverLimits(),
) -> VerifiedHint:
    """Verify a partial sequence without replaying reveals or reading a layout."""
    view = _visible_only(view)
    capability = SolverCapability(capability)
    error = _validate_view(view)
    if error or not view.revealed or not steps:
        raise ProofError(error or "Hint verification requires open clues and a proof.")
    checker = ProofChecker(limits)
    for index, record in enumerate(steps):
        if index < len(steps) - 1 and record.safe_cells:
            raise ProofError("A prerequisite must be a mine confirmation without simulated reveals.")
        view = _verify_step(checker, view, record, capability)
    checker.budget.check_time()
    return VerifiedHint(steps)


def _proof_size(record: Deduction) -> int:
    evidence = record.evidence
    if isinstance(evidence, Constraint):
        pending = [evidence]
        seen: set[int] = set()
        while pending:
            equation = pending.pop()
            if id(equation) in seen:
                continue
            seen.add(id(equation))
            if equation.parents is not None:
                pending.extend(equation.parents)
        return len(seen)
    if isinstance(evidence, ComponentProof):
        return len(evidence.component.constraints)
    if isinstance(evidence, GlobalProof):
        return sum(len(item.component.constraints) for item in evidence.components)
    return 1


def _select(view: SolverView, deductions: tuple[Deduction, ...]) -> Deduction:
    return min(deductions, key=lambda item: (
        technique_for(item),
        not bool(view.flags.intersection(item.safe_cells)),
        not bool(item.safe_cells or set(item.mine_cells) - view.flags),
        _proof_size(item), len(item.unresolved),
        item.source if item.source is not None else (-1, -1),
        item.unresolved, item.safe_cells, item.mine_cells,
    ))


def _prerequisite_batch(record: Deduction, deductions: tuple[Deduction, ...]) -> tuple[Deduction, ...]:
    """Group disjoint BASIC equations whose premises stay valid in sequence."""
    if record.technique is not DeductionTechnique.GUARANTEED_MINES:
        return (record,)
    selected = [record]
    claimed = set(record.mine_cells)
    for candidate in sorted(deductions, key=lambda item: (-len(item.mine_cells), item.source or (0, 0))):
        if (candidate.technique is DeductionTechnique.GUARANTEED_MINES
                and candidate.mine_cells == candidate.unresolved and claimed.isdisjoint(candidate.mine_cells)):
            selected.append(candidate)
            claimed.update(candidate.mine_cells)
            if len(selected) == 4:
                break
    return tuple(selected)


def _explanation_steps(steps: list[Deduction]) -> tuple[Deduction, ...]:
    """Keep the transitive clue premises when the whole explanation uses BASIC."""
    if any(technique_for(step) is not SolverCapability.BASIC for step in steps):
        return tuple(steps)
    required = set(steps[-1].confirmed_mines)
    selected = [steps[-1]]
    for step in reversed(steps[:-1]):
        if required.intersection(step.mine_cells):
            selected.append(step)
            required.update(step.confirmed_mines)
    return tuple(reversed(selected))


def _with_cancellation(limits: SolverLimits, cancelled: Callable[[], bool] | None) -> SolverLimits:
    if cancelled is None:
        return limits
    original = limits.cancelled
    if original is None:
        return replace(limits, cancelled=cancelled)
    return replace(limits, cancelled=lambda: cancelled() or original())


def find_hint(
    view: SolverView, options: HintOptions = HintOptions(), *,
    cancelled: Callable[[], bool] | None = None, clock: Callable[[], float] = perf_counter,
) -> HintResult:
    """Find and verify one proof. Player flags enter only the separate assumption audit."""
    view = _visible_only(view)
    started = clock()
    inference = verification = flag_time = 0.0
    flag_conflict = None
    flag_audit_limited = False
    ambiguous = False
    steps: list[Deduction] = []
    record = None

    def finish(status: HintStatus, detail: str = "", hint: VerifiedHint | None = None) -> HintResult:
        proven_ambiguity = ambiguous and status in (HintStatus.PROVEN_AMBIGUITY, HintStatus.CONTRADICTORY_ASSUMPTIONS)
        return HintResult(status, hint, detail, inference, verification, flag_time,
                          clock() - started, flag_conflict, proven_ambiguity, flag_audit_limited)

    budget = WorkBudget(_with_cancellation(options.inference, cancelled))
    verification_limits = _with_cancellation(options.verification, cancelled)
    current = view
    try:
        check_cancellation(budget.limits.cancelled)
        if error := _validate_view(view):
            return finish(HintStatus.INTERNAL_ERROR, error)
        if not view.revealed or len(view.hidden) == view.config.mine_count:
            return finish(HintStatus.NOT_AVAILABLE)
        # Verification and inference have separate time and work budgets.
        checker = ProofChecker(replace(verification_limits, max_seconds=None))
        for index in range(options.max_mine_steps + 1):
            now = clock()
            # Give the next round the remaining inference time, retaining the work counters.
            budget.deadline = (None if options.inference.max_seconds is None
                               else perf_counter() + max(0.0, options.inference.max_seconds - inference))
            try:
                round_result = _analyze_round(current, options.capability, budget)
                if round_result.result.deductions:
                    record = _select(current, round_result.result.deductions)
            finally:
                inference += clock() - now
            if round_result.result.contradiction:
                return finish(HintStatus.INTERNAL_ERROR, round_result.result.contradiction)
            if round_result.limit or not round_result.result.deductions:
                if steps:
                    steps = steps[:1]
                    break
                if round_result.limit:
                    return finish(HintStatus.LIMIT_REACHED, round_result.limit)
                if round_result.ambiguity_proof is None:
                    break
            now = clock()
            checker.budget.deadline = (
                None if verification_limits.max_seconds is None
                else perf_counter() + max(0.0, verification_limits.max_seconds - verification)
            )
            try:
                if round_result.ambiguity_proof is not None:
                    if options.capability is not SolverCapability.GLOBAL:
                        raise ProofError("Ambiguity requires GLOBAL analysis.")
                    checker.verify_ambiguity(current, round_result.ambiguity_proof)
                    ambiguous = True
                else:
                    assert record is not None
                    actionable = bool(record.safe_cells or set(record.mine_cells) - view.flags)
                    batch = ((record,) if actionable or index == options.max_mine_steps
                             else _prerequisite_batch(record, round_result.result.deductions))
                    _, mined = checker.verify_batch(current, batch, options.capability)
                    checker.budget.check_time()
                    if mined:
                        current = replace(current, confirmed_mines=current.confirmed_mines | mined)
                    steps.extend(batch)
                checker.budget.check_time()
            except LimitReached:
                if not steps:
                    raise
                steps = steps[:1]
                break
            finally:
                verification += clock() - now
            if (ambiguous or record.safe_cells
                    or set(record.mine_cells) - view.flags or index == options.max_mine_steps):
                break

        if steps and view.flags.intersection(steps[-1].safe_cells):
            flag_conflict = True
            return finish(HintStatus.PROVEN_INCORRECT_FLAG, hint=VerifiedHint(_explanation_steps(steps)))
        if view.flags:
            now = clock()
            try:
                flag_conflict = ProofChecker(_with_cancellation(options.flags, cancelled)).flags_contradict(view)
            except LimitReached:
                flag_audit_limited = True
            finally:
                flag_time = clock() - now
        check_cancellation(cancelled)
        if flag_conflict:
            return finish(HintStatus.CONTRADICTORY_ASSUMPTIONS)
        if steps:
            return finish(HintStatus.HINT_AVAILABLE, hint=VerifiedHint(_explanation_steps(steps)))
        return finish(HintStatus.PROVEN_AMBIGUITY if ambiguous else HintStatus.NO_SUPPORTED_DEDUCTION)
    except CancellationRequested:
        return finish(HintStatus.CANCELLED)
    except LimitReached as error:
        return finish(HintStatus.LIMIT_REACHED, f"Verification stopped. {error}")
    except Exception as error:
        return finish(HintStatus.INTERNAL_ERROR, f"{type(error).__name__}: {error}")
