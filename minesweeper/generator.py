"""Generate fixed layouts and accept only a replayable logical solution."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import Enum, auto
from math import isfinite
from random import Random
from time import perf_counter

from .advanced_solver import SolverCapability
from .board import Board, BoardConfig, Position
from .game import CellState, Game, GameState
from .generation_diagnostics import (
    CORRECTNESS_FAILURES, AmbiguityDetails, DiagnosticLimits, RejectionReason,
    classify_solver_result, describe_ambiguity,
)
from .global_constraints import GlobalProof
from .solution_trace import SolutionTrace, TraceVerificationError, invalid_claim_count, verify_trace
from .solver_limits import LimitKind, LimitReached, SolverLimits
from .solver_session import SolverResult, SolverStatus, solve


class GenerationStatus(Enum):
    ACCEPTED = auto()
    ATTEMPT_LIMIT = auto()
    EXECUTION_TIMEOUT = auto()
    CORRECTNESS_FAILURE = auto()


@dataclass(frozen=True, slots=True)
class GenerationOptions:
    capability: SolverCapability = SolverCapability.GLOBAL
    max_attempts: int = 100
    max_seconds: float | None = 5.0
    solver_limits: SolverLimits = SolverLimits()
    detailed_diagnostics: bool = False
    diagnostic_limits: DiagnosticLimits = DiagnosticLimits()
    verification_limits: SolverLimits = SolverLimits()

    def __post_init__(self) -> None:
        object.__setattr__(self, "capability", SolverCapability(self.capability))
        if type(self.max_attempts) is not int or self.max_attempts < 1:
            raise ValueError("max_attempts must be a positive integer")
        seconds = self.max_seconds
        if seconds is not None and (
            type(seconds) not in (int, float) or not isfinite(seconds) or seconds < 0
        ):
            raise ValueError("Generation time limit must be finite and nonnegative.")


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


def _bounded_limits(limits: SolverLimits, deadline: float | None) -> SolverLimits:
    if deadline is None:
        return limits
    remaining = max(0.0, deadline - perf_counter())
    if limits.max_seconds is not None:
        remaining = min(remaining, limits.max_seconds)
    return replace(limits, max_seconds=remaining)


def _check_deadline(deadline: float | None) -> None:
    if deadline is not None and perf_counter() >= deadline:
        raise LimitReached("Generation deadline reached before acceptance.", LimitKind.TIMEOUT)


def _visibility(config: BoardConfig, game: Game | None, result: SolverResult | None) -> tuple[int, int]:
    if game is None:
        return 0, config.rows * config.columns
    confirmed = result.confirmed_mines if result is not None else frozenset()
    revealed = unresolved = 0
    for position in config.positions():
        state = game.cell_at(position).state
        if state is CellState.REVEALED:
            revealed += 1
        elif state in (CellState.HIDDEN, CellState.FLAGGED) and position not in confirmed:
            unresolved += 1
    return revealed, unresolved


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
    reason = detail = None
    solver_seconds = verification_seconds = 0.0
    try:
        layout = Board.generate(config, first_click, Random(candidate_seed))
        _check_deadline(deadline)
        game = Game.from_layout(layout, first_click, initial_flags=initial_flags)
        _check_deadline(deadline)
        started = perf_counter()
        try:
            result = solve(game, options.capability, limits=_bounded_limits(options.solver_limits, deadline))
        finally:
            solver_seconds = perf_counter() - started

        reason = classify_solver_result(result, options.capability)
        detail = result.limit or result.contradiction
        if (invalid_claim_count(layout, result.rounds) or result.confirmed_mines - layout.mines
                or game.state is GameState.LOST):
            reason = RejectionReason.INVALID_DEDUCTION
            detail = "The solver's claims or actions disagree with the fixed layout."
        if reason is None:
            _check_deadline(deadline)
            if game.state is not GameState.WON:
                raise TraceVerificationError("The solver reported a win before revealing all safe cells.")
            started = perf_counter()
            try:
                verify_trace(layout, first_click, result.rounds, options.capability,
                             limits=_bounded_limits(options.verification_limits, deadline),
                             initial_flags=initial_flags)
            finally:
                verification_seconds = perf_counter() - started
            _check_deadline(deadline)
            player_game = Game.from_layout(layout, first_click, initial_flags=initial_flags)
            _check_deadline(deadline)
            accepted = AcceptedBoard(player_game, candidate_seed, result.rounds, initial_flags)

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
        revealed, unresolved = _visibility(config, game, result)
    except Exception as error:
        reason, detail = RejectionReason.INTERNAL_ERROR, f"{type(error).__name__}: {error}"
        accepted = None
        revealed, unresolved = None, None

    if accepted is not None and deadline is not None and perf_counter() >= deadline:
        reason, detail = RejectionReason.EXECUTION_TIMEOUT, "Generation deadline reached before returning the board."
        accepted = None

    record = CandidateRecord(
        config, master_seed, candidate_seed, first_click, attempt, options.capability,
        result.status if result is not None else None, reason, detail,
        revealed, unresolved, solver_seconds, verification_seconds,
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
    seeds = Random(master_seed)
    records: list[CandidateRecord] = []
    pending: list[tuple[int, GlobalProof]] = []
    accepted = None
    status = GenerationStatus.ATTEMPT_LIMIT
    for attempt in range(1, options.max_attempts + 1):
        if deadline is not None and perf_counter() >= deadline:
            status = GenerationStatus.EXECUTION_TIMEOUT
            break
        candidate_seed = master_seed if attempt == 1 else seeds.getrandbits(64)
        evaluation = _try_candidate(config, first_click, master_seed, candidate_seed, attempt, options, deadline, flags)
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
    return GenerationResult(status, accepted, tuple(records), generation_seconds,
                            sum(record.diagnostic_seconds for record in records))
