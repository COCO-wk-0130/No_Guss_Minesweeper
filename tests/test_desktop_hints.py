from dataclasses import replace
from threading import Event
from time import monotonic, sleep

import pytest

from minesweeper import Board, BoardConfig
from minesweeper.desktop.session import AppState, GameSession
from minesweeper.desktop.settings import Mode, Settings, ThemeName
from minesweeper.desktop.worker import GenerationWorker, HintFinished
from minesweeper.hint_presentation import HintLevel
from minesweeper.hints import HintStatus, find_hint
from minesweeper.solver_session import view_from_game


class FakeWorker:
    def __init__(self):
        self.generation = []
        self.hints = []
        self.replies = []
        self.cancelled = 0
        self.closed = False

    def submit(self, request):
        self.generation.append(request)
        return True

    def submit_hint(self, request):
        self.hints.append(request)
        return True

    def poll(self):
        queued, self.replies = self.replies, []
        return queued

    def cancel(self):
        self.cancelled += 1

    def close(self):
        self.closed = True

    def finish(self, request=None):
        request = request or self.hints[-1]
        result = find_hint(request.view, clock=iter(range(20)).__next__)
        self.replies.append(HintFinished(request.request_id, request.game_id, request.revision, result))


@pytest.fixture
def board(monkeypatch):
    layout = Board(BoardConfig(1, 5, 1), frozenset({(0, 1)}))
    monkeypatch.setattr(Board, "generate", staticmethod(lambda *_: layout))
    return layout


def settings(board, **kwargs):
    return Settings(config=board.config, mode=Mode.TRADITIONAL, **kwargs)


def test_hint_lifecycle_and_local_stats_with_fake_worker_and_clock(board):
    worker = FakeWorker()
    clock = iter((20.0, 30.0, 40.0)).__next__
    session = GameSession(worker, settings(board, collect_statistics=True), clock=clock)
    assert not session.request_hint() and not worker.hints
    session.reveal((0, 0))
    assert session.request_hint() and not session.request_hint()
    request = worker.hints[-1]
    assert request.view == view_from_game(session.game)
    worker.finish()
    assert not session.poll()  # A hint outcome does not replace the game.
    hints = session.hints
    assert hints.presentation.level is HintLevel.HIGHLIGHT
    assert not session.request_hint()
    first = hints.presentation
    assert hints.advance() and hints.presentation.level is HintLevel.EXPLAIN
    assert hints.advance() and hints.presentation.level is HintLevel.ANSWER
    assert len(worker.hints) == 1 and not hints.advance()
    assert hints.presentation.clues == first.clues
    assert hints.presentation.mines == {(0, 1)}
    assert request.view == view_from_game(session.game)
    hints.dismiss()
    assert hints.presentation is None and not hints.message

    assert session.request_hint()
    session.reveal((0, 1))
    assert session.state is AppState.LOST and not session.request_hint()
    worker.finish()
    session.poll()
    stats = session.statistics
    assert stats.elapsed_seconds == 10 and stats.hints.requests == 2
    assert stats.hints.successful == stats.hints.answers == stats.hints.unresolved == 1
    assert stats.hints.highest_level == 3 and stats.hints.computation_seconds == 5.0
    assert tuple(item.name for item in stats.hints.techniques) == ("BASIC",)
    assert hints.stale_results == 1 and hints.presentation is None
    assert session.restart() and not hints.statistics.requests and session.statistics is None


@pytest.mark.parametrize("change", ["flag", "reveal", "restart", "new_game", "dismiss", "close"])
def test_hint_result_is_rejected_after_visible_state_change_or_cancellation(board, change):
    worker = FakeWorker()
    session = GameSession(worker, settings(board))
    session.reveal((0, 0))
    assert session.request_hint()
    request = worker.hints[-1]
    actions = {
        "flag": lambda: session.toggle_flag((0, 1)),
        "reveal": lambda: session.reveal((0, 2)),
        "restart": session.restart,
        "new_game": session.new_game,
        "dismiss": session.hints.dismiss,
        "close": session.close,
    }
    actions[change]()
    assert worker.cancelled == 1
    if session.state is AppState.PLAYING and change != "close":
        assert session.request_hint()
        assert worker.hints[-1].request_id != request.request_id
    worker.finish(request)
    session.poll()
    assert session.hints.stale_results == 1
    assert session.hints.presentation is None
    if change in ("flag", "reveal"):
        assert request.game_id == session.hints.game_id and request.revision < session.hints.revision
    if change in ("restart", "new_game"):
        assert request.game_id < session.hints.game_id
    assert worker.closed == (change == "close")


def test_mismatched_revision_does_not_remove_a_pending_request(board):
    worker = FakeWorker()
    session = GameSession(worker, settings(board))
    session.reveal((0, 0))
    assert session.request_hint()
    request = worker.hints[-1]
    result = find_hint(request.view)
    worker.replies.extend([
        HintFinished(request.request_id, request.game_id, request.revision - 1, result),
        HintFinished(request.request_id, request.game_id - 1, request.revision, result),
    ])
    session.poll()
    assert session.hints.pending == request and session.hints.stale_results == 2
    worker.finish()
    session.poll()
    assert session.hints.presentation is not None


def test_generation_and_terminal_states_block_hint_requests():
    worker = FakeWorker()
    session = GameSession(worker, Settings(config=BoardConfig(1, 2, 0)))
    session.reveal((0, 0))
    assert session.state is AppState.GENERATING and not session.request_hint()
    assert len(worker.generation) == 1 and not worker.hints
    session.configure(replace(session.settings, mode=Mode.TRADITIONAL))
    session.reveal((0, 0))
    assert session.state is AppState.WON and not session.request_hint()


def test_live_worker_serializes_hint_and_generation_and_cancels_cooperatively(board):
    started = Event()
    stopped = Event()
    release = Event()

    def compute(view, options, *, cancelled):
        started.set()
        assert release.wait(3)
        try:
            return find_hint(view, options, cancelled=cancelled)
        finally:
            stopped.set()

    worker = GenerationWorker(infer_hint=compute)
    session = GameSession(worker, settings(board))
    session.reveal((0, 0))
    try:
        assert session.request_hint() and started.wait(3)
        session.configure(replace(session.settings, mode=Mode.NO_GUESS))
        session.reveal((0, 0))
        assert session.state is AppState.READY and "stopping" in session.status
        release.set()
        assert stopped.wait(3)
        deadline = monotonic() + 3
        while worker.busy and monotonic() < deadline:
            sleep(0.001)
        session.poll()
        assert not worker.busy and session.hints.stale_results == 1
    finally:
        release.set()
        session.close()


def test_stale_proof_remains_invisible_even_if_earlier_analysis_found_a_move(board):
    worker = FakeWorker()
    session = GameSession(worker, settings(board))
    session.reveal((0, 0))
    session.request_hint()
    worker.finish()
    assert worker.replies[0].result.status is HintStatus.HINT_AVAILABLE
    session.toggle_flag((0, 1))
    session.poll()
    assert session.hints.presentation is None and session.hints.stale_results == 1


def test_theme_change_keeps_the_same_visible_hint(board):
    worker = FakeWorker()
    session = GameSession(worker, settings(board))
    session.reveal((0, 0))
    session.request_hint()
    worker.finish()
    session.poll()
    saved = session.hints.presentation
    session.configure(replace(session.settings, theme=ThemeName.DARK))
    assert session.hints.presentation is saved
