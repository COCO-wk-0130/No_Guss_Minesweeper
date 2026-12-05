"""Classify candidate failures and summarize completed ambiguity proofs."""

from dataclasses import dataclass
from enum import Enum, auto
from math import isfinite
from time import perf_counter

from .advanced_solver import SolverCapability
from .board import BoardConfig, Position
from .game import CellState, Game
from .solver_limits import LimitKind
from .solver_session import SolverResult, SolverStatus


class RejectionReason(Enum):
    INSUFFICIENT_CAPABILITY = auto()
    PROVEN_UNAVOIDABLE_GUESS = auto()
    COMPUTATIONAL_LIMIT = auto()
    EXECUTION_TIMEOUT = auto()
    INCONSISTENT_CONSTRAINTS = auto()
    INVALID_DEDUCTION = auto()
    TRACE_VERIFICATION_FAILED = auto()
    INTERNAL_ERROR = auto()
    DIFFICULTY_BELOW = auto()
    DIFFICULTY_ABOVE = auto()
    DIFFICULTY_UNRESOLVED = auto()
    TARGET_CAPABILITY_INSUFFICIENT = auto()


CORRECTNESS_FAILURES = frozenset({
    RejectionReason.INCONSISTENT_CONSTRAINTS,
    RejectionReason.INVALID_DEDUCTION,
    RejectionReason.TRACE_VERIFICATION_FAILED,
    RejectionReason.INTERNAL_ERROR,
})


class AmbiguityClass(Enum):
    TWO_CELL = auto()
    THREE_CELL = auto()
    LARGER_COMPONENT = auto()
    MULTIPLE_INDEPENDENT_COMPONENTS = auto()
    UNCONSTRAINED_CELLS = auto()
    GLOBAL_ALLOCATIONS = auto()
    OTHER = auto()


@dataclass(frozen=True, slots=True)
class DiagnosticLimits:
    max_components: int = 1_000
    max_seconds: float | None = None

    def __post_init__(self) -> None:
        if type(self.max_components) is not int or self.max_components < 0:
            raise ValueError("max_components must be a nonnegative integer")
        seconds = self.max_seconds
        if seconds is not None and (
            type(seconds) not in (int, float) or not isfinite(seconds) or seconds < 0
        ):
            raise ValueError("Diagnostic time limit must be finite and nonnegative.")


@dataclass(frozen=True, slots=True)
class AmbiguityDetails:
    classifications: tuple[AmbiguityClass, ...] = ()
    ambiguous_components: int = 0
    component_sizes: tuple[int, ...] = ()
    feasible_assignment_counts: tuple[int, ...] = ()
    exact_fifty_fifty_pairs: tuple[tuple[Position, Position], ...] = ()
    unconstrained_cells: int = 0
    complete: bool = True


def visible_progress(config: BoardConfig, game: Game | None, result: SolverResult | None) -> tuple[int, int]:
    """Count revealed safe cells and hidden cells whose values remain unknown."""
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


def classify_solver_result(result: SolverResult, capability: SolverCapability) -> RejectionReason | None:
    """Classify terminal results without upgrading a stall or an interrupted search."""
    if result.status is SolverStatus.SOLVED:
        return None
    if result.status is SolverStatus.AMBIGUOUS:
        if capability is SolverCapability.GLOBAL and result.ambiguity_proof is not None:
            return RejectionReason.PROVEN_UNAVOIDABLE_GUESS
        return RejectionReason.INTERNAL_ERROR
    if result.status is SolverStatus.STALLED:
        return RejectionReason.INSUFFICIENT_CAPABILITY
    if result.status is SolverStatus.LIMIT_REACHED:
        return (RejectionReason.EXECUTION_TIMEOUT if result.limit_kind is LimitKind.TIMEOUT
                else RejectionReason.COMPUTATIONAL_LIMIT)
    if result.status is SolverStatus.INCONSISTENT:
        return RejectionReason.INCONSISTENT_CONSTRAINTS
    return RejectionReason.INTERNAL_ERROR


def describe_ambiguity(
    result: SolverResult,
    limits: DiagnosticLimits = DiagnosticLimits(),
) -> AmbiguityDetails:
    """Summarize an already completed GLOBAL proof without launching a search."""
    proof = result.ambiguity_proof
    if result.status is not SolverStatus.AMBIGUOUS or proof is None:
        raise ValueError("A completed terminal ambiguity proof is required.")

    deadline = None if limits.max_seconds is None else perf_counter() + limits.max_seconds

    classes: set[AmbiguityClass] = set()
    sizes: list[int] = []
    assignments: list[int] = []
    even_pairs: list[tuple[Position, Position]] = []
    independent = 0
    for component, counts in zip(proof.components, proof.supported_counts):
        if len(sizes) >= limits.max_components or (deadline is not None and perf_counter() >= deadline):
            break
        variables = component.component.variables
        size = len(variables)
        feasible = tuple(layer for layer in component.by_count if layer.mine_count in counts)
        count = sum(layer.assignments for layer in feasible)
        sizes.append(size)
        assignments.append(count)
        if len(counts) > 1:
            classes.add(AmbiguityClass.GLOBAL_ALLOCATIONS)
        elif count > 1:
            independent += 1

        if size == 2:
            classes.add(AmbiguityClass.TWO_CELL)
            if (counts == (1,) and count == 2 and feasible[0].safe_mask == 0b11
                    and feasible[0].mine_mask == 0b11):
                even_pairs.append((variables[0], variables[1]))
        elif size == 3:
            classes.add(AmbiguityClass.THREE_CELL)
        elif size > 3:
            classes.add(AmbiguityClass.LARGER_COMPONENT)

    if independent >= 2:
        classes.add(AmbiguityClass.MULTIPLE_INDEPENDENT_COMPONENTS)
    if len(proof.outside_counts) > 1:
        classes.add(AmbiguityClass.GLOBAL_ALLOCATIONS)
    outside = len(proof.outside)
    if outside:
        classes.add(AmbiguityClass.UNCONSTRAINED_CELLS)
        if outside == 2:
            classes.add(AmbiguityClass.TWO_CELL)
            if proof.outside_counts == (1,):
                even_pairs.append((proof.outside[0], proof.outside[1]))
        elif outside == 3:
            classes.add(AmbiguityClass.THREE_CELL)
    complete = len(sizes) == len(proof.components)
    if complete and not classes:
        classes.add(AmbiguityClass.OTHER)
    return AmbiguityDetails(tuple(sorted(classes, key=lambda item: item.value)), len(proof.components),
                            tuple(sizes), tuple(assignments), tuple(even_pairs), outside, complete)
