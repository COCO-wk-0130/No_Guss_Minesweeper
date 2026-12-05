"""One cooperative background worker for generation and hint jobs."""

from collections.abc import Callable
from dataclasses import dataclass
from queue import Empty, SimpleQueue
from threading import Event, Thread

from ..board import BoardConfig, Position
from ..generator import GenerationOptions, GenerationResult, generate
from ..hints import HintOptions, HintResult, HintStatus, find_hint
from ..solver import SolverView


@dataclass(frozen=True, slots=True)
class GenerationRequest:
    request_id: int
    config: BoardConfig
    first_click: Position
    seed: int
    flags: frozenset[Position]
    options: GenerationOptions


@dataclass(frozen=True, slots=True)
class GenerationProgress:
    request_id: int
    attempt: int


@dataclass(frozen=True, slots=True)
class GenerationFinished:
    request_id: int
    result: GenerationResult | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class HintRequest:
    request_id: int
    game_id: int
    revision: int
    view: SolverView
    options: HintOptions


@dataclass(frozen=True, slots=True)
class HintFinished:
    request_id: int
    game_id: int
    revision: int
    result: HintResult


WorkerMessage = GenerationProgress | GenerationFinished | HintFinished


class GenerationWorker:
    def __init__(
        self, generate_board: Callable[..., GenerationResult] = generate, *,
        infer_hint: Callable[..., HintResult] = find_hint, defer_start: bool = False,
    ) -> None:
        self._generate = generate_board
        self._infer_hint = infer_hint
        self._queue: SimpleQueue[WorkerMessage] = SimpleQueue()
        self._thread: Thread | None = None
        self._pending: Thread | None = None
        self._signal: Event | None = None
        self._closed = False
        self._defer_start = defer_start

    @property
    def busy(self) -> bool:
        return self._pending is not None or (self._thread is not None and self._thread.is_alive())

    def submit(self, request: GenerationRequest) -> bool:
        return self._submit(self._run, request)

    def submit_hint(self, request: HintRequest) -> bool:
        return self._submit(self._run_hint, request)

    def _submit(self, run: Callable, request: GenerationRequest | HintRequest) -> bool:
        if self._closed or self.busy:
            return False
        signal = self._signal = Event()
        self._pending = Thread(target=run, args=(request, signal), name="minesweeper-worker")
        if not self._defer_start:
            self.dispatch()
        return True

    def dispatch(self) -> None:
        """Start a queued worker after the main thread has published its loading state."""
        pending, self._pending = self._pending, None
        if pending is not None and not self._closed:
            self._thread = pending
            pending.start()

    def _run(self, request: GenerationRequest, signal: Event) -> None:
        try:
            result = self._generate(
                request.config, request.first_click, request.seed, options=request.options,
                initial_flags=request.flags, cancelled=signal.is_set,
                on_attempt=lambda attempt: self._queue.put(GenerationProgress(request.request_id, attempt)),
            )
            self._queue.put(GenerationFinished(request.request_id, result=result))
        except Exception as error:
            self._queue.put(GenerationFinished(request.request_id, error=f"{type(error).__name__}: {error}"))

    def _run_hint(self, request: HintRequest, signal: Event) -> None:
        try:
            result = self._infer_hint(request.view, request.options, cancelled=signal.is_set)
        except Exception as error:
            result = HintResult(HintStatus.INTERNAL_ERROR, detail=f"{type(error).__name__}: {error}")
        self._queue.put(HintFinished(request.request_id, request.game_id, request.revision, result))

    def poll(self) -> list[WorkerMessage]:
        messages = []
        while True:
            try:
                messages.append(self._queue.get_nowait())
            except Empty:
                return messages

    def cancel(self) -> None:
        self._pending = None
        if self._signal is not None:
            self._signal.set()

    def close(self) -> None:
        self._closed = True
        self.cancel()
