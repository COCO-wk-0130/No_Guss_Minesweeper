"""A single cooperative generation worker with no dependency on Tk."""

from collections.abc import Callable
from dataclasses import dataclass
from queue import Empty, SimpleQueue
from threading import Event, Thread

from ..board import BoardConfig, Position
from ..generator import GenerationOptions, GenerationResult, generate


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


WorkerMessage = GenerationProgress | GenerationFinished


class GenerationWorker:
    def __init__(self, generate_board: Callable[..., GenerationResult] = generate, *, defer_start: bool = False) -> None:
        self._generate = generate_board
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
        if self._closed or self.busy:
            return False
        signal = self._signal = Event()
        self._pending = Thread(target=self._run, args=(request, signal), name="minesweeper-generator")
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
