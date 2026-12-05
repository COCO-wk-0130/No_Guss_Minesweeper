"""Desktop game lifecycle, with no widget or display dependencies."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from random import Random
from time import monotonic
from typing import Protocol

from ..board import BoardConfig, Position
from ..difficulty import Difficulty
from ..game import CellState, Game, GameState, Opening
from ..generation_diagnostics import RejectionReason
from ..generator import GenerationOptions, GenerationStatus
from ..hints import HintOptions
from .hint_session import HintSession, HintStatistics, HintWorker
from .settings import Mode, Settings
from .worker import GenerationProgress, GenerationRequest, HintFinished, WorkerMessage


class AppState(Enum):
    READY = auto()
    GENERATING = auto()
    PLAYING = auto()
    WON = auto()
    LOST = auto()


class Worker(HintWorker, Protocol):
    def submit(self, request: GenerationRequest) -> bool: ...
    def poll(self) -> list[WorkerMessage]: ...
    def cancel(self) -> None: ...
    def close(self) -> None: ...


@dataclass(frozen=True, slots=True)
class PlayStatistics:
    config: BoardConfig
    requested: Difficulty
    verified_difficulty: Difficulty | None
    elapsed_seconds: float
    reveal_actions: int
    flags: int
    outcome: AppState
    generation_seconds: float
    hints: HintStatistics


_STATES = {GameState.READY: AppState.READY, GameState.ACTIVE: AppState.PLAYING,
           GameState.WON: AppState.WON, GameState.LOST: AppState.LOST}


class GameSession:
    def __init__(
        self, worker: Worker, settings: Settings = Settings(), *,
        clock: Callable[[], float] = monotonic, hint_options: HintOptions = HintOptions(),
    ) -> None:
        self.worker = worker
        self.settings = settings
        self._clock = clock
        self._request: GenerationRequest | None = None
        self._request_number = 0
        self._closed = False
        self.hints = HintSession(worker, hint_options)
        self._reset_seeds()
        self.new_game()

    def _reset_seeds(self) -> None:
        self._random = Random(self.settings.seed)
        self._next_seed = self.settings.seed if self.settings.seed is not None else self._random.getrandbits(64)

    def _take_seed(self) -> int:
        seed = self._next_seed
        self._next_seed = self._random.getrandbits(64)
        return seed

    @property
    def state(self) -> AppState:
        return AppState.GENERATING if self._request is not None else _STATES[self.game.state]

    @property
    def remaining_mines(self) -> int:
        return self.game.config.mine_count - self.game.flags_placed

    @property
    def elapsed(self) -> float:
        if self._started is None:
            return 0.0
        return (self._clock() if self._ended is None else self._ended) - self._started

    @property
    def generation_elapsed(self) -> float:
        return self._clock() - self._generation_started if self._request is not None else 0.0

    @property
    def statistics(self) -> PlayStatistics | None:
        if not self.settings.collect_statistics or self.state not in (AppState.WON, AppState.LOST):
            return None
        return PlayStatistics(self.game.config, self.settings.difficulty, self.verified_difficulty,
                              self.elapsed, self._reveal_actions, self.game.flags_placed, self.state,
                              self.generation_seconds, self.hints.statistics)

    def request_hint(self) -> bool:
        return not self._closed and self.state is AppState.PLAYING and self.hints.request(self.game)

    def configure(self, settings: Settings) -> None:
        new_choices = settings.game_choices != self.settings.game_choices
        reset_seed = settings.seed != self.settings.seed
        self.settings = settings
        if reset_seed:
            self._reset_seeds()
        if new_choices:
            self.new_game()

    def new_game(self) -> None:
        self.cancel_generation()
        self.hints.invalidate(new_game=True)
        self._game_seed = self._take_seed()
        self.game = Game(self.settings.config, seed=self._game_seed)
        self.verified = False
        self.verified_difficulty: Difficulty | None = None
        self.layout_seed: int | None = None
        self.generation_seconds = 0.0
        self.attempt = 0
        self.status = "Choose your first cell."
        self._started: float | None = None
        self._ended: float | None = None
        self._reveal_actions = 0

    def restart(self) -> bool:
        if self._closed or self.state is AppState.GENERATING or self.game.opening is None:
            return False
        self.game = self.game.restart()
        self.hints.invalidate(new_game=True)
        self._start_play()
        return True

    def _start_play(self) -> None:
        self.hints.invalidate()
        self._reveal_actions = 1
        self._started = self._clock() if self.game.state is GameState.ACTIVE else None
        self._ended = None
        self.status = "Playing."
        self._finish_if_needed()

    def _finish_if_needed(self) -> None:
        if self.game.state.finished:
            self._ended = self._clock()
            self.status = "You won!" if self.game.state is GameState.WON else "Mine hit. Restart or start a new game."

    def reveal(self, position: Position) -> frozenset[Position]:
        if self._closed or self.state in (AppState.GENERATING, AppState.WON, AppState.LOST):
            return frozenset()
        cell = self.game.cell_at(position)
        if cell.state is CellState.FLAGGED:
            return frozenset()
        if self.state is AppState.READY:
            if self.settings.mode is Mode.NO_GUESS:
                self._submit(position)
                return frozenset()
            changed = self.game.reveal(position)
            self.layout_seed = self._game_seed
            self._start_play()
            return changed
        changed = self.game.chord(position) if cell.state is CellState.REVEALED else self.game.reveal(position)
        if changed:
            self.hints.invalidate()
            self._reveal_actions += 1
            self._finish_if_needed()
        return changed

    def toggle_flag(self, position: Position) -> bool:
        if self._closed or self.state not in (AppState.READY, AppState.PLAYING):
            return False
        if self.game.cell_at(position).state is CellState.FLAGGED:
            changed = self.game.unflag(position)
        else:
            changed = self.game.flag(position)
        if changed:
            self.hints.invalidate()
        return changed

    def _submit(self, position: Position) -> None:
        flags = frozenset(cell for cell in self.game.config.positions()
                          if self.game.cell_at(cell).state is CellState.FLAGGED)
        self._request_number += 1
        request = GenerationRequest(
            self._request_number, self.game.config, position, self._game_seed, flags,
            GenerationOptions(max_attempts=self.settings.max_attempts, max_seconds=self.settings.max_seconds,
                              difficulty=self.settings.difficulty),
        )
        started = self._clock()
        if not self.worker.submit(request):
            self.status = "Previous calculation is stopping. Try again in a moment."
            return
        self._request = request
        self._generation_started = started
        self._game_seed = self._take_seed()
        self.attempt = 0
        self.status = "Verifying board…"

    def cancel_generation(self) -> bool:
        if self._request is None:
            return False
        self._request = None
        self.worker.cancel()
        self.status = "Generation cancelled. Choose a cell to retry."
        return True

    def poll(self) -> bool:
        """Adopt a completed current request. Return whether the board was replaced."""
        replaced = False
        for message in self.worker.poll():
            if isinstance(message, HintFinished):
                self.hints.accept(message, active=not self._closed and self.state is AppState.PLAYING,
                                  verified=self.verified)
                continue
            request = self._request
            if self._closed or request is None or request.request_id != message.request_id:
                continue
            if isinstance(message, GenerationProgress):
                self.attempt = message.attempt
                continue

            self._request = None
            result = message.result
            if result is None or message.error is not None:
                self.status = "Unexpected generation error. Choose a cell to retry."
                continue
            if result.status is not GenerationStatus.ACCEPTED:
                failure = {
                    GenerationStatus.ATTEMPT_LIMIT: "Attempt limit reached.",
                    GenerationStatus.EXECUTION_TIMEOUT: "Generation timed out.",
                    GenerationStatus.CANCELLED: "Generation cancelled.",
                    GenerationStatus.CORRECTNESS_FAILURE: "Candidate verification failed.",
                }[result.status]
                if result.status is GenerationStatus.CORRECTNESS_FAILURE and result.candidates:
                    if result.candidates[-1].rejection is RejectionReason.INTERNAL_ERROR:
                        failure = "Unexpected generation error."
                self.status = f"{failure} Choose a cell to retry."
                continue

            accepted = result.accepted
            requested = request.options.difficulty
            if (accepted is None or accepted.game.config != request.config
                    or accepted.game.opening != Opening(request.first_click, request.flags)
                    or accepted.game.state not in (GameState.ACTIVE, GameState.WON)
                    or (requested is not Difficulty.ANY and accepted.difficulty is not requested)):
                self.status = "Candidate verification failed. Choose a cell to retry."
                continue
            self.game = accepted.game
            self.verified = True
            self.verified_difficulty = accepted.difficulty
            self.layout_seed = accepted.candidate_seed
            self.generation_seconds = result.generation_seconds
            self._start_play()
            replaced = True
        return replaced

    def close(self) -> None:
        self._closed = True
        self.hints.invalidate()
        self._request = None
        self.worker.close()
