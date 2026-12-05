"""Main-thread coordination of hint requests, presentation, and local statistics."""

from dataclasses import dataclass
from typing import Protocol

from ..advanced_solver import SolverCapability
from ..game import Game, GameState
from ..hint_presentation import HintLevel, HintPresentation, present_hint
from ..hints import HintOptions, HintStatus, technique_for
from ..solver_session import view_from_game
from .worker import HintFinished, HintRequest


class HintWorker(Protocol):
    def submit_hint(self, request: HintRequest) -> bool: ...
    def cancel(self) -> None: ...


@dataclass(frozen=True, slots=True)
class HintStatistics:
    requests: int = 0
    successful: int = 0
    highest_level: int = 0
    answers: int = 0
    techniques: tuple[SolverCapability, ...] = ()
    computation_seconds: float = 0.0
    unresolved: int = 0


_MESSAGES = {
    HintStatus.CONTRADICTORY_ASSUMPTIONS: "The flags cannot all be mines. Review your flags.",
    HintStatus.PROVEN_AMBIGUITY: "The clues and total mine count leave no guaranteed move.",
    HintStatus.LIMIT_REACHED: "The hint search reached its limit before it could verify a move.",
    HintStatus.NO_SUPPORTED_DEDUCTION: "No deduction was found with the enabled techniques.",
    HintStatus.NOT_AVAILABLE: "Hints are available after the first reveal and while playing.",
    HintStatus.CANCELLED: "Hint cancelled.",
    HintStatus.INTERNAL_ERROR: "A hint could not be verified. You can continue playing.",
}


class HintSession:
    def __init__(self, worker: HintWorker, options: HintOptions) -> None:
        self._worker = worker
        self._options = options
        self._sequence = 0
        self.game_id = 0
        self.revision = 0
        self.pending: HintRequest | None = None
        self._visible: HintRequest | None = None
        self.presentation: HintPresentation | None = None
        self.status: HintStatus | None = None
        self.message = ""
        self._finish: HintFinished | None = None
        self.stale_results = 0
        self._reset_statistics()

    def _reset_statistics(self) -> None:
        self._requests = self._successful = self._highest = self._answers = self._unresolved = 0
        self._seconds = 0.0
        self._techniques: set[SolverCapability] = set()

    @property
    def statistics(self) -> HintStatistics:
        return HintStatistics(self._requests, self._successful, self._highest, self._answers,
                              tuple(sorted(self._techniques)), self._seconds, self._unresolved)

    def dismiss(self) -> None:
        if self.pending is not None:
            self._worker.cancel()
            self._unresolved += 1
        self.pending = self._visible = None
        self._finish = None
        self.presentation = self.status = None
        self.message = ""

    def invalidate(self, *, new_game: bool = False) -> None:
        self.dismiss()
        if new_game:
            self.game_id += 1
            self.revision = 0
            self._reset_statistics()
        else:
            self.revision += 1

    def request(self, game: Game) -> bool:
        if game.state is not GameState.ACTIVE or self.pending is not None or self.presentation is not None:
            return False
        self._sequence += 1
        request = HintRequest(self._sequence, self.game_id, self.revision, view_from_game(game), self._options)
        if not self._worker.submit_hint(request):
            self.message = "The previous calculation is stopping. Try again in a moment."
            return False
        self.pending = request
        self.status = None
        self._requests += 1
        self.message = "Finding a hint…"
        return True

    def accept(self, reply: HintFinished, *, active: bool, verified: bool) -> None:
        request = self.pending
        if (not active or request is None or reply.request_id != request.request_id
                or reply.game_id != self.game_id or reply.revision != self.revision):
            self.stale_results += 1
            return
        self.pending = None
        self._visible = request
        self._finish = reply
        self._seconds += reply.result.elapsed_seconds
        self.status = reply.result.status
        if reply.result.hint is not None:
            self._successful += 1
            self._show(HintLevel.HIGHLIGHT)
        else:
            if self.status is not HintStatus.PROVEN_AMBIGUITY:
                self._unresolved += 1
            self.message = _MESSAGES[self.status]
            if verified and reply.result.proven_ambiguity:
                self.message += " A complete check found no guaranteed move on this verified board. This is unexpected."
            self.message += self._flag_audit_note(reply)

    @staticmethod
    def _flag_audit_note(reply: HintFinished) -> str:
        return (" The flag consistency check reached its limit."
                if reply.result.flag_audit_limited else "")

    def advance(self) -> bool:
        if self.presentation is None or self.presentation.level is HintLevel.ANSWER:
            return False
        self._show(HintLevel(self.presentation.level + 1))
        return True

    def _show(self, level: HintLevel) -> None:
        assert self._visible is not None and self._finish is not None and self._finish.result.hint is not None
        hint = self._finish.result.hint
        self.presentation = present_hint(self._visible.view, hint, level)
        self.message = self.presentation.text + self._flag_audit_note(self._finish)
        self._highest = max(self._highest, level.value)
        self._answers += int(level is HintLevel.ANSWER)
        if level >= HintLevel.EXPLAIN:
            self._techniques.update(technique_for(step) for step in hint.steps)
