"""Classify logical difficulty on isolated sessions of the same immutable board."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import Enum, auto
from time import perf_counter

from .advanced_solver import SolverCapability
from .board import Board, BoardConfig, Position
from .difficulty_metrics import DifficultyMetrics, measure_trace
from .game import Game, GameState
from .generation_diagnostics import RejectionReason, classify_solver_result, visible_progress
from .solution_trace import TraceVerificationError, invalid_solver_output, verify_trace
from .solver_limits import CancellationRequested, LimitKind, LimitReached, SolverLimits, check_cancellation
from .solver_session import SolverResult, SolverStatus, solve


class Difficulty(str, Enum):
    ANY = "any"
    EASY = "easy"
    NORMAL = "normal"
    HARD = "hard"
    EXPERT = "expert"

    @classmethod
    def for_capability(cls, capability: SolverCapability) -> "Difficulty":
        return _LEVELS[capability - 1]

    @property
    def capability(self) -> SolverCapability | None:
        return None if self is Difficulty.ANY else SolverCapability(_LEVELS.index(self) + 1)


_LEVELS = (Difficulty.EASY, Difficulty.NORMAL, Difficulty.HARD, Difficulty.EXPERT)


class DifficultyStatus(Enum):
    CONFIRMED = auto()
    UNCLASSIFIED_LIMIT = auto()
    PROVEN_AMBIGUOUS = auto()
    INVALID = auto()
    VERIFICATION_FAILED = auto()
    INTERNAL_ERROR = auto()
    TARGET_STALLED = auto()


@dataclass(frozen=True, slots=True)
class CapabilityOutcome:
    capability: SolverCapability
    status: SolverStatus
    solver_seconds: float = field(compare=False)
    deduction_rounds: int
    search_nodes: int
    limit_kind: LimitKind | None
    detail: str | None


@dataclass(frozen=True, slots=True)
class DifficultyEvaluation:
    config: BoardConfig
    first_click: Position
    initial_flags: frozenset[Position]
    status: DifficultyStatus
    upper_bound: SolverCapability | None
    outcomes: tuple[CapabilityOutcome, ...]
    initial_revealed_cells: int
    revealed_safe_cells: int
    unresolved_cells: int
    result: SolverResult | None = field(repr=False)
    metrics: DifficultyMetrics | None
    rejection: RejectionReason | None
    detail: str | None
    verified: bool
    classification_seconds: float = field(compare=False)
    verification_seconds: float = field(compare=False)
    metrics_seconds: float = field(compare=False)

    @property
    def minimum_capability(self) -> SolverCapability | None:
        return self.upper_bound if self.status is DifficultyStatus.CONFIRMED else None

    @property
    def difficulty(self) -> Difficulty | None:
        minimum = self.minimum_capability
        return None if minimum is None else Difficulty.for_capability(minimum)

    @property
    def mine_density(self) -> float:
        return self.config.mine_count / (self.config.rows * self.config.columns)

    @property
    def initial_reveal_ratio(self) -> float:
        return self.initial_revealed_cells / (self.config.rows * self.config.columns - self.config.mine_count)

    @property
    def solver_seconds(self) -> float:
        return sum(outcome.solver_seconds for outcome in self.outcomes)


def _status(reason: RejectionReason | None) -> DifficultyStatus:
    if reason is None:
        return DifficultyStatus.CONFIRMED
    if reason in (RejectionReason.COMPUTATIONAL_LIMIT, RejectionReason.EXECUTION_TIMEOUT,
                  RejectionReason.DIFFICULTY_UNRESOLVED):
        return DifficultyStatus.UNCLASSIFIED_LIMIT
    if reason is RejectionReason.TARGET_CAPABILITY_INSUFFICIENT:
        return DifficultyStatus.TARGET_STALLED
    if reason is RejectionReason.PROVEN_UNAVOIDABLE_GUESS:
        return DifficultyStatus.PROVEN_AMBIGUOUS
    if reason in (RejectionReason.INCONSISTENT_CONSTRAINTS, RejectionReason.INVALID_DEDUCTION):
        return DifficultyStatus.INVALID
    if reason is RejectionReason.TRACE_VERIFICATION_FAILED:
        return DifficultyStatus.VERIFICATION_FAILED
    return DifficultyStatus.INTERNAL_ERROR


def evaluate_difficulty(
    layout: Board,
    first_click: Position,
    *,
    initial_flags: Iterable[Position] = (),
    limits: SolverLimits = SolverLimits(),
    verification_limits: SolverLimits = SolverLimits(),
    deadline: float | None = None,
    verify_solution: bool = True,
    collect_metrics: bool = True,
    _clock: Callable[[], float] = perf_counter,
) -> DifficultyEvaluation:
    """Find the first sufficient capability and distinguish bounds from exact classifications.

    The optional deadline is absolute in the monotonic clock's units. Generation
    can defer verification until after filtering, then reuse the selected trace.
    """
    return _evaluate(layout, first_click, initial_flags=initial_flags, limits=limits,
                     verification_limits=verification_limits, deadline=deadline,
                     verify_solution=verify_solution, collect_metrics=collect_metrics, clock=_clock)


def _evaluate_for_target(
    layout: Board, first_click: Position, target: SolverCapability, *,
    initial_flags: frozenset[Position], limits: SolverLimits, deadline: float | None,
    clock: Callable[[], float],
) -> DifficultyEvaluation:
    """Run independent sessions through the requested tier and return its candidate result."""
    return _evaluate(layout, first_click, target=target, initial_flags=initial_flags, limits=limits,
                     verification_limits=SolverLimits(), deadline=deadline, verify_solution=False,
                     collect_metrics=False, clock=clock)


def _evaluate(
    layout: Board, first_click: Position, *, initial_flags: Iterable[Position], limits: SolverLimits,
    verification_limits: SolverLimits, deadline: float | None, verify_solution: bool,
    collect_metrics: bool, clock: Callable[[], float], target: SolverCapability | None = None,
) -> DifficultyEvaluation:
    started = clock()
    flags = frozenset(initial_flags)
    game = None
    result = None
    outcomes = []
    initial = 0
    upper = None
    reason, detail = None, None
    try:
        for capability in SolverCapability:
            check_cancellation(limits.cancelled)
            if deadline is not None and clock() >= deadline:
                raise LimitReached("Generation deadline reached during difficulty evaluation.", LimitKind.TIMEOUT)
            try:
                fresh = Game.from_layout(layout, first_click, initial_flags=flags)
            except ValueError as error:
                reason, detail = RejectionReason.INCONSISTENT_CONSTRAINTS, str(error)
                break
            if not outcomes:
                game = fresh
                initial, _ = visible_progress(layout.config, fresh, None)
            began = clock()
            if deadline is not None and began >= deadline:
                raise LimitReached("Generation deadline reached during difficulty evaluation.", LimitKind.TIMEOUT)
            result = solve(fresh, capability, limits=limits.within_deadline(deadline, began))
            game = fresh
            outcomes.append(CapabilityOutcome(
                capability, result.status, clock() - began, len(result.rounds),
                sum(part.nodes for part in result.component_results),
                result.limit_kind, result.limit or result.contradiction,
            ))
            reason = classify_solver_result(result, capability)
            detail = result.limit or result.contradiction
            if invalid_solver_output(layout, game, result):
                reason, detail = RejectionReason.INVALID_DEDUCTION, "Solver output disagrees with the fixed layout."
                break
            if reason is None:
                if game.state is not GameState.WON:
                    reason = RejectionReason.TRACE_VERIFICATION_FAILED
                    detail = "The solver reported a win before opening every safe cell."
                    break
                upper = capability
                if any(outcome.status is SolverStatus.LIMIT_REACHED for outcome in outcomes[:-1]):
                    reason = RejectionReason.DIFFICULTY_UNRESOLVED
                    detail = "A weaker solver did not finish within its limits."
                break
            if result.status not in (SolverStatus.STALLED, SolverStatus.LIMIT_REACHED):
                break
            if target is not None:
                if result.status is SolverStatus.LIMIT_REACHED:
                    if reason is RejectionReason.COMPUTATIONAL_LIMIT and capability < target:
                        reason = RejectionReason.DIFFICULTY_UNRESOLVED
                        detail = f"{capability.name} did not finish within its limits."
                    break
                if capability is target:
                    reason = RejectionReason.TARGET_CAPABILITY_INSUFFICIENT
                    detail = f"{capability.name} stalled. Higher capabilities were not evaluated."
                    break
        if reason is RejectionReason.INSUFFICIENT_CAPABILITY:
            reason, detail = RejectionReason.INTERNAL_ERROR, "GLOBAL stalled without proving ambiguity."
        if deadline is not None and clock() >= deadline:
            raise LimitReached("Generation deadline reached during difficulty evaluation.", LimitKind.TIMEOUT)
    except CancellationRequested:
        raise
    except LimitReached as error:
        reason = (RejectionReason.EXECUTION_TIMEOUT if error.kind is LimitKind.TIMEOUT
                  else RejectionReason.COMPUTATIONAL_LIMIT)
        detail = str(error)
    except Exception as error:
        reason, detail = RejectionReason.INTERNAL_ERROR, f"{type(error).__name__}: {error}"

    revealed, unresolved = visible_progress(layout.config, game, result)
    metrics_started = clock()
    metrics = measure_trace(result) if collect_metrics and result is not None else None
    metrics_seconds = clock() - metrics_started if metrics is not None else 0.0
    classification_seconds = clock() - started
    verified = False
    verification_seconds = 0.0
    if verify_solution and upper is not None and result is not None and reason in (
        None, RejectionReason.DIFFICULTY_UNRESOLVED,
    ):
        began = clock()
        try:
            verify_trace(layout, first_click, result.rounds, upper, initial_flags=flags,
                         limits=verification_limits.within_deadline(deadline, began))
            if deadline is not None and clock() >= deadline:
                raise LimitReached("Generation deadline reached during difficulty verification.", LimitKind.TIMEOUT)
            verified = True
        except CancellationRequested:
            raise
        except LimitReached as error:
            reason = (RejectionReason.EXECUTION_TIMEOUT if error.kind is LimitKind.TIMEOUT
                      else RejectionReason.COMPUTATIONAL_LIMIT)
            detail = str(error)
        except TraceVerificationError as error:
            reason, detail = RejectionReason.TRACE_VERIFICATION_FAILED, str(error)
            upper = None
        except Exception as error:
            reason, detail = RejectionReason.INTERNAL_ERROR, f"{type(error).__name__}: {error}"
            upper = None
        finally:
            verification_seconds = clock() - began
    return DifficultyEvaluation(layout.config, first_click, flags, _status(reason), upper, tuple(outcomes),
                                initial, revealed, unresolved, result, metrics, reason, detail, verified,
                                classification_seconds, verification_seconds, metrics_seconds)
