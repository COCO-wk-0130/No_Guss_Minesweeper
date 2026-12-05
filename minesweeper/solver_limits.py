"""Deterministic work budgets and an optional deadline for solver runs."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from enum import Enum, auto
from math import isfinite
from time import perf_counter


@dataclass(frozen=True, slots=True)
class SolverLimits:
    max_subset_checks: int = 5_000
    max_component_size: int = 64
    max_search_nodes: int = 100_000
    max_global_work: int = 100_000
    max_seconds: float | None = None
    cancelled: Callable[[], bool] | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        for name in ("max_subset_checks", "max_component_size", "max_search_nodes", "max_global_work"):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} must be a nonnegative integer")
        seconds = self.max_seconds
        if seconds is not None and (
            type(seconds) not in (int, float) or not isfinite(seconds) or seconds < 0
        ):
            raise ValueError("max_seconds must be finite and nonnegative")

    def within_deadline(self, deadline: float | None, now: float) -> "SolverLimits":
        """Cap this local budget at the time left on an existing request."""
        if deadline is None:
            return self
        remaining = max(0.0, deadline - now)
        if self.max_seconds is not None:
            remaining = min(remaining, self.max_seconds)
        return replace(self, max_seconds=remaining)


class LimitKind(Enum):
    WORK = auto()
    TIMEOUT = auto()


class LimitReached(RuntimeError):
    """An evaluation stopped before completing its proof."""

    def __init__(self, message: str, kind: LimitKind = LimitKind.WORK) -> None:
        super().__init__(message)
        self.kind = kind


class CancellationRequested(RuntimeError):
    """A cooperative worker asked to stop without returning a result."""


def check_cancellation(cancelled: Callable[[], bool] | None) -> None:
    if cancelled is not None and cancelled():
        raise CancellationRequested("Generation cancelled.")


class WorkBudget:
    def __init__(self, limits: SolverLimits) -> None:
        self.limits = limits
        self.search_nodes = 0
        self.global_work = 0
        self.deadline = None if limits.max_seconds is None else perf_counter() + limits.max_seconds

    def check_time(self) -> None:
        check_cancellation(self.limits.cancelled)
        if self.deadline is not None and perf_counter() >= self.deadline:
            raise LimitReached("Solver time limit reached.", LimitKind.TIMEOUT)

    def visit_node(self) -> None:
        self.check_time()
        if self.search_nodes >= self.limits.max_search_nodes:
            raise LimitReached("Search node limit reached.")
        self.search_nodes += 1

    def spend_global(self, operations: int) -> None:
        self.check_time()
        if self.global_work + operations > self.limits.max_global_work:
            raise LimitReached("Global feasibility work limit reached.")
        self.global_work += operations
