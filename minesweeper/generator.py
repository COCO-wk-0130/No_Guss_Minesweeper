"""Generate fixed layouts and accept only a replayable logical solution."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from enum import Enum, auto
from math import isfinite
from random import Random
from time import perf_counter

from .advanced_solver import SolverCapability
from .board import Board, BoardConfig, Position
from .candidate_placement import PlacementStrategy, construct_candidate
from .difficulty import CapabilityOutcome, Difficulty, DifficultyStatus, _evaluate_for_target, evaluate_difficulty
from .game import Game, GameState
from .generation_diagnostics import (
    CORRECTNESS_FAILURES, AmbiguityDetails, DiagnosticLimits, RejectionReason,
    classify_solver_result, describe_ambiguity, visible_progress,
)
from .global_constraints import GlobalProof
from .solution_trace import SolutionTrace, TraceVerificationError, invalid_solver_output, verify_trace
from .solver_limits import CancellationRequested, LimitKind, LimitReached, SolverLimits, check_cancellation
from .solver_session import SolverResult, SolverStatus, solve


class GenerationStatus(Enum):
    ACCEPTED = auto()
    ATTEMPT_LIMIT = auto()
    EXECUTION_TIMEOUT = auto()
    CORRECTNESS_FAILURE = auto()
    CANCELLED = auto()


class EvaluationPolicy(str, Enum):
    TARGET_AWARE = "target_aware"
    FULL = "full"


@dataclass(frozen=True, slots=True)
class GenerationOptions:
    capability: SolverCapability = SolverCapability.GLOBAL
    max_attempts: int = 100
    max_seconds: float | None = 5.0
    solver_limits: SolverLimits = SolverLimits()
    detailed_diagnostics: bool = False
    diagnostic_limits: DiagnosticLimits = DiagnosticLimits()
    verification_limits: SolverLimits = SolverLimits()
    difficulty: Difficulty = Difficulty.ANY
    evaluation_policy: EvaluationPolicy | None = None
    placement_strategy: PlacementStrategy = PlacementStrategy.UNIFORM

    def __post_init__(self) -> None:
        object.__setattr__(self, "capability", SolverCapability(self.capability))
        object.__setattr__(self, "difficulty", Difficulty(self.difficulty))
        if self.evaluation_policy is not None:
            object.__setattr__(self, "evaluation_policy", EvaluationPolicy(self.evaluation_policy))
        object.__setattr__(self, "placement_strategy", PlacementStrategy(self.placement_strategy))
        if self.placement_strategy is not PlacementStrategy.UNIFORM and self.difficulty is not Difficulty.EASY:
            raise ValueError("Clustered placement is an experimental option for EASY.")
        if self.difficulty is not Difficulty.ANY and self.capability is not SolverCapability.GLOBAL:
            raise ValueError("A capability override can only be used with ANY difficulty.")
        if type(self.max_attempts) is not int or self.max_attempts < 1:
            raise ValueError("max_attempts must be a positive integer")
        seconds = self.max_seconds
        if seconds is not None and (
            type(seconds) not in (int, float) or not isfinite(seconds) or seconds < 0
        ):
            raise ValueError("Generation time limit must be finite and nonnegative.")

    @property
    def effective_evaluation_policy(self) -> EvaluationPolicy:
        """Detailed diagnostic callers keep full classification unless explicitly overridden."""
        if self.evaluation_policy is not None:
            return self.evaluation_policy
        return EvaluationPolicy.FULL if self.detailed_diagnostics else EvaluationPolicy.TARGET_AWARE


@dataclass(frozen=True, slots=True)
class CandidateRecord:
    config: BoardConfig
    master_seed: int
    candidate_seed: int
    first_click: Position
    attempt: int
    capability: SolverCapability
    solver_status: SolverStatus | None
    rejection: RejectionReason | None
    detail: str | None
    revealed_safe_cells: int | None
    unresolved_cells: int | None
    solver_seconds: float
    verification_seconds: float
    ambiguity: AmbiguityDetails | None = None
    diagnostic_seconds: float = 0.0
    diagnostic_error: str | None = None
    requested_difficulty: Difficulty = Difficulty.ANY
    evaluated_difficulty: Difficulty | None = None
    upper_difficulty_bound: SolverCapability | None = None
    difficulty_status: DifficultyStatus | None = None
    difficulty_outcomes: tuple[CapabilityOutcome, ...] = ()
    difficulty_evaluation_seconds: float = 0.0
    evaluation_policy: EvaluationPolicy | None = None
    placement_strategy: PlacementStrategy = PlacementStrategy.UNIFORM
    construction_seconds: float = 0.0

    @property
    def proven_unavoidable_guess(self) -> bool:
        return self.rejection is RejectionReason.PROVEN_UNAVOIDABLE_GUESS

    @property
    def safe_revealed_percentage(self) -> float | None:
        if self.revealed_safe_cells is None:
            return None
        total_safe = self.config.rows * self.config.columns - self.config.mine_count
        return self.revealed_safe_cells * 100 / total_safe


@dataclass(frozen=True, slots=True)
class AcceptedBoard:
    game: Game
    candidate_seed: int
    trace: SolutionTrace
    initial_flags: frozenset[Position] = frozenset()
    difficulty: Difficulty | None = None
    placement_strategy: PlacementStrategy = PlacementStrategy.UNIFORM


@dataclass(frozen=True, slots=True)
class GenerationResult:
    status: GenerationStatus
    accepted: AcceptedBoard | None
    candidates: tuple[CandidateRecord, ...]
    generation_seconds: float
    diagnostic_seconds: float


@dataclass(frozen=True, slots=True)
class _Attempt:
    record: CandidateRecord
    accepted: AcceptedBoard | None
    ambiguity_proof: GlobalProof | None


def _check_deadline(deadline: float | None, cancelled: Callable[[], bool] | None) -> None:
    check_cancellation(cancelled)
    if deadline is not None and perf_counter() >= deadline:
        raise LimitReached("Generation deadline reached before acceptance.", LimitKind.TIMEOUT)


def _try_candidate(
    config: BoardConfig,
    first_click: Position,
    master_seed: int,
    candidate_seed: int,
    attempt: int,
    options: GenerationOptions,
    deadline: float | None,
    initial_flags: frozenset[Position],
) -> _Attempt:
    game = result = accepted = None
    evaluation = None
    policy = None
    capability = options.capability
    reason = detail = None
    solver_seconds = verification_seconds = construction_seconds = 0.0
    cancelled = options.solver_limits.cancelled
    try:
        check_cancellation(cancelled)
        construction_started = perf_counter()
        try:
            if options.placement_strategy is PlacementStrategy.UNIFORM:
                layout = Board.generate(config, first_click, Random(candidate_seed))
            else:
                layout = construct_candidate(
                    config, first_click, candidate_seed, options.placement_strategy,
                    checkpoint=lambda: _check_deadline(deadline, cancelled),
                )
        finally:
            construction_seconds = perf_counter() - construction_started
        _check_deadline(deadline, cancelled)
        if options.difficulty is Difficulty.ANY:
            game = Game.from_layout(layout, first_click, initial_flags=initial_flags)
            _check_deadline(deadline, cancelled)
            started = perf_counter()
            try:
                result = solve(game, capability, limits=options.solver_limits.within_deadline(deadline, started))
            finally:
                solver_seconds = perf_counter() - started

            reason = classify_solver_result(result, capability)
            detail = result.limit or result.contradiction
            if invalid_solver_output(layout, game, result):
                reason = RejectionReason.INVALID_DEDUCTION
                detail = "The solver's claims or actions disagree with the fixed layout."
        else:
            policy = options.effective_evaluation_policy
            requested = options.difficulty.capability
            assert requested is not None
            if policy is EvaluationPolicy.TARGET_AWARE and requested < SolverCapability.GLOBAL:
                evaluation = _evaluate_for_target(
                    layout, first_click, requested, initial_flags=initial_flags, limits=options.solver_limits,
                    deadline=deadline, clock=perf_counter,
                )
            else:
                evaluation = evaluate_difficulty(
                    layout, first_click, initial_flags=initial_flags, limits=options.solver_limits,
                    deadline=deadline, verify_solution=False, collect_metrics=False, _clock=perf_counter,
                )
            result, reason, detail = evaluation.result, evaluation.rejection, evaluation.detail
            solver_seconds = evaluation.solver_seconds
            if evaluation.outcomes:
                capability = evaluation.outcomes[-1].capability
            if reason is None:
                minimum = evaluation.minimum_capability
                if minimum is None:
                    raise RuntimeError("Difficulty evaluation produced no exact classification.")
                if minimum != requested:
                    reason = RejectionReason.DIFFICULTY_BELOW if minimum < requested else RejectionReason.DIFFICULTY_ABOVE
                    detail = f"Candidate is {evaluation.difficulty.value}. Requested {options.difficulty.value}."
        if reason is None:
            _check_deadline(deadline, cancelled)
            if result is None or (game is not None and game.state is not GameState.WON):
                raise TraceVerificationError("The solver reported a win before revealing all safe cells.")
            started = perf_counter()
            try:
                verify_trace(layout, first_click, result.rounds, capability,
                             limits=options.verification_limits.within_deadline(deadline, started),
                             initial_flags=initial_flags)
            finally:
                verification_seconds = perf_counter() - started
            _check_deadline(deadline, cancelled)
            player_game = Game.from_layout(layout, first_click, initial_flags=initial_flags)
            _check_deadline(deadline, cancelled)
            accepted = AcceptedBoard(player_game, candidate_seed, result.rounds, initial_flags,
                                     evaluation.difficulty if evaluation is not None else None,
                                     options.placement_strategy)

    except CancellationRequested:
        raise
    except TraceVerificationError as error:
        reason, detail = RejectionReason.TRACE_VERIFICATION_FAILED, str(error)
    except LimitReached as error:
        reason = (RejectionReason.EXECUTION_TIMEOUT if error.kind is LimitKind.TIMEOUT
                  else RejectionReason.COMPUTATIONAL_LIMIT)
        detail = str(error)
    except Exception as error:
        # The candidate boundary converts unexpected implementation failures into a failed request.
        reason, detail = RejectionReason.INTERNAL_ERROR, f"{type(error).__name__}: {error}"

    try:
        revealed, unresolved = (visible_progress(config, game, result) if evaluation is None
                                else (evaluation.revealed_safe_cells, evaluation.unresolved_cells))
    except Exception as error:
        reason, detail = RejectionReason.INTERNAL_ERROR, f"{type(error).__name__}: {error}"
        accepted = None
        revealed, unresolved = None, None

    if accepted is not None and deadline is not None and perf_counter() >= deadline:
        reason, detail = RejectionReason.EXECUTION_TIMEOUT, "Generation deadline reached before returning the board."
        accepted = None

    record = CandidateRecord(
        config, master_seed, candidate_seed, first_click, attempt, capability,
        result.status if result is not None else None, reason, detail,
        revealed, unresolved, solver_seconds, verification_seconds,
        requested_difficulty=options.difficulty,
        evaluated_difficulty=evaluation.difficulty if evaluation is not None else None,
        upper_difficulty_bound=evaluation.upper_bound if evaluation is not None else None,
        difficulty_status=evaluation.status if evaluation is not None else None,
        difficulty_outcomes=evaluation.outcomes if evaluation is not None else (),
        difficulty_evaluation_seconds=evaluation.classification_seconds if evaluation is not None else 0.0,
        evaluation_policy=policy,
        placement_strategy=options.placement_strategy,
        construction_seconds=construction_seconds,
    )
    proof = (result.ambiguity_proof if reason is RejectionReason.PROVEN_UNAVOIDABLE_GUESS
             and result is not None else None)
    return _Attempt(record, accepted, proof)


def generate(
    config: BoardConfig,
    first_click: Position,
    master_seed: int,
    *,
    options: GenerationOptions = GenerationOptions(),
    initial_flags: Iterable[Position] = (),
    cancelled: Callable[[], bool] | None = None,
    on_attempt: Callable[[int], None] | None = None,
) -> GenerationResult:
    """Try bounded seeded candidates and return a fresh game only after proof replay."""
    config.validate_position(first_click)
    if type(master_seed) is not int:
        raise TypeError("master_seed must be an integer")
    flags = frozenset(initial_flags)
    for position in flags:
        config.validate_position(position)
    if first_click in flags:
        raise ValueError("The starting cell cannot be flagged.")
    started = perf_counter()
    deadline = None if options.max_seconds is None else started + options.max_seconds
    if cancelled is not None:
        options = replace(options, solver_limits=replace(options.solver_limits, cancelled=cancelled),
                          verification_limits=replace(options.verification_limits, cancelled=cancelled))
    seeds = Random(master_seed)
    records: list[CandidateRecord] = []
    pending: list[tuple[int, GlobalProof]] = []
    accepted = None
    status = GenerationStatus.ATTEMPT_LIMIT
    for attempt in range(1, options.max_attempts + 1):
        if cancelled is not None and cancelled():
            status = GenerationStatus.CANCELLED
            break
        if deadline is not None and perf_counter() >= deadline:
            status = GenerationStatus.EXECUTION_TIMEOUT
            break
        candidate_seed = master_seed if attempt == 1 else seeds.getrandbits(64)
        if on_attempt is not None:
            on_attempt(attempt)
        try:
            evaluation = _try_candidate(config, first_click, master_seed, candidate_seed, attempt, options, deadline, flags)
        except CancellationRequested:
            status = GenerationStatus.CANCELLED
            break
        if options.detailed_diagnostics and evaluation.ambiguity_proof is not None:
            pending.append((len(records), evaluation.ambiguity_proof))
        records.append(evaluation.record)
        if evaluation.accepted is not None:
            status, accepted = GenerationStatus.ACCEPTED, evaluation.accepted
            break
        if evaluation.record.rejection in CORRECTNESS_FAILURES:
            status = GenerationStatus.CORRECTNESS_FAILURE
            break
        if deadline is not None and perf_counter() >= deadline:
            status = GenerationStatus.EXECUTION_TIMEOUT
            break

    generation_seconds = perf_counter() - started
    # Diagnose only after generation so reporting cannot change selection or use its deadline.
    for index, proof in pending:
        if cancelled is not None and cancelled():
            break
        diagnostic_start = perf_counter()
        try:
            details = describe_ambiguity(
                SolverResult(SolverStatus.AMBIGUOUS, ambiguity_proof=proof), options.diagnostic_limits
            )
            records[index] = replace(records[index], ambiguity=details,
                                     diagnostic_seconds=perf_counter() - diagnostic_start)
        except Exception as error:
            records[index] = replace(records[index], diagnostic_error=f"{type(error).__name__}: {error}",
                                     diagnostic_seconds=perf_counter() - diagnostic_start)
    if cancelled is not None and cancelled():
        status, accepted = GenerationStatus.CANCELLED, None
    return GenerationResult(status, accepted, tuple(records), generation_seconds,
                            sum(record.diagnostic_seconds for record in records))
