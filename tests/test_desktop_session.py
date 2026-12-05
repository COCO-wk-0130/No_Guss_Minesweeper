from dataclasses import replace
from threading import Event
from time import monotonic, sleep

import pytest

from minesweeper import Board, BoardConfig, BoardPreset, CellState, Game, GameState
from minesweeper.desktop.session import AppState, GameSession
from minesweeper.desktop.settings import Mode, Settings, ThemeName, difficulty_notice
from minesweeper.desktop.worker import GenerationFinished, GenerationProgress, GenerationWorker
from minesweeper.difficulty import Difficulty
from minesweeper.generator import GenerationOptions, GenerationResult, GenerationStatus, generate


class FakeWorker:
    def __init__(self):
        self.requests = []
        self.messages = []
        self.cancellations = 0
        self.closed = False
        self.blocked = False

    def submit(self, request):
        if self.blocked:
            return False
        self.requests.append(request)
        return True

    def poll(self):
        messages, self.messages = self.messages, []
        return messages

    def cancel(self):
        self.cancellations += 1

    def close(self):
        self.closed = True


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def finish_request(worker):
    request = worker.requests[-1]
    result = generate(request.config, request.first_click, request.seed, options=request.options,
                      initial_flags=request.flags)
    assert result.status is GenerationStatus.ACCEPTED
    worker.messages.append(GenerationFinished(request.request_id, result=result))
    return result.accepted


def test_chord_opens_unflagged_neighbors_and_wins_with_correct_flags():
    layout = Board(BoardConfig(3, 3, 2), frozenset({(0, 0), (0, 1)}))
    game = Game.from_layout(layout, (1, 1))
    assert not game.chord((1, 1))
    assert game.display_cell_at((0, 0)).state is CellState.HIDDEN
    assert game.flag((0, 0)) and game.flag((0, 1))
    assert game.chord((1, 1)) == set(layout.config.positions()) - layout.mines - {(1, 1)}
    assert game.state is GameState.WON and not game.unflag((0, 0))
    assert game.display_cell_at((0, 0)).state is CellState.FLAGGED


def test_incorrect_chord_flags_can_lose_and_terminal_overlay_indicates_errors():
    layout = Board(BoardConfig(3, 3, 2), frozenset({(0, 0), (0, 1)}))
    game = Game.from_layout(layout, (1, 1), initial_flags={(2, 0)})
    assert game.display_cell_at((2, 0)).state is CellState.FLAGGED
    assert game.flag((2, 1))
    assert game.chord((1, 1)) == {(0, 0)} and game.state is GameState.LOST
    assert game.display_cell_at((0, 0)).state is CellState.EXPLODED
    assert game.display_cell_at((0, 1)).state is CellState.MINE
    assert game.cell_at((0, 1)).state is CellState.HIDDEN
    assert game.display_cell_at((2, 0)).state is CellState.WRONG_FLAG
    assert not game.chord((1, 1)) and not game.reveal((2, 2)) and not game.unflag((2, 0))
    restarted = game.restart()
    assert restarted._board is layout and restarted.opening == game.opening
    assert restarted.state is GameState.ACTIVE and restarted.flags_placed == 1
    assert restarted.display_cell_at((0, 1)).state is CellState.HIDDEN
    assert restarted.cell_at((2, 1)).state is CellState.HIDDEN


def test_chord_on_zero_reapplies_opening_after_a_flag_is_removed():
    layout = Board(BoardConfig(1, 2, 0), frozenset())
    game = Game.from_layout(layout, (0, 0), initial_flags={(0, 1)})
    assert not game.chord((0, 0))
    assert game.unflag((0, 1))
    assert game.chord((0, 0)) == {(0, 1)} and game.state is GameState.WON


def test_verified_state_progress_duplicate_guard_and_immediate_win():
    worker = FakeWorker()
    clock = Clock()
    session = GameSession(worker, Settings(config=BoardConfig(1, 1, 0), difficulty=Difficulty.EASY), clock=clock)
    assert session.state is AppState.READY and not session.verified and not session.restart()
    assert session.toggle_flag((0, 0)) and session.remaining_mines == -1
    session.reveal((0, 0))
    assert not worker.requests
    assert session.toggle_flag((0, 0))
    session.reveal((0, 0))
    session.reveal((0, 0))
    assert not session.toggle_flag((0, 0)) and not session.restart()
    assert len(worker.requests) == 1 and session.state is AppState.GENERATING
    request = worker.requests[0]
    worker.messages.append(GenerationProgress(request.request_id, 3))
    clock.now = 8
    assert not session.poll() and session.attempt == 3 and session.generation_elapsed == 8
    assert session.elapsed == 0 and not session.verified
    accepted = finish_request(worker)
    assert session.poll() and session.game is accepted.game and session.verified
    assert session.verified_difficulty is Difficulty.EASY and session.state is AppState.WON
    assert session.elapsed == 0 and session.layout_seed == accepted.candidate_seed


def test_verified_restart_preserves_layout_and_initial_flags_and_resets_time():
    worker = FakeWorker()
    clock = Clock()
    session = GameSession(worker, Settings(config=BoardConfig(1, 2, 0), seed=12), clock=clock)
    session.toggle_flag((0, 1))
    session.reveal((0, 0))
    accepted = finish_request(worker)
    clock.now = 40
    assert session.poll() and session.verified and session.verified_difficulty is None
    assert session.state is AppState.PLAYING and session.elapsed == 0
    clock.now = 48
    assert session.toggle_flag((0, 1)) and session.reveal((0, 1)) == {(0, 1)}
    clock.now = 53
    assert session.elapsed == 8 and session.state is AppState.WON
    assert session.restart() and session.game is not accepted.game
    assert session.game._board is accepted.game._board
    assert session.game.opening == accepted.game.opening
    assert session.game.cell_at((0, 1)).state is CellState.FLAGGED
    assert session.game.cell_at((0, 0)).state is CellState.REVEALED
    assert session.elapsed == 0 and session.verified and session.state is AppState.PLAYING
    session.new_game()
    assert session.state is AppState.READY and session.game.opening is None
    assert not session.verified and session.layout_seed is None and session.elapsed == 0


def test_traditional_time_counter_and_optional_statistics(monkeypatch):
    config = BoardConfig(2, 2, 2)
    layout = Board(config, frozenset({(0, 1), (1, 1)}))
    monkeypatch.setattr(Board, "generate", staticmethod(lambda *args: layout))
    clock, worker = Clock(), FakeWorker()
    session = GameSession(worker, Settings(config=config, mode=Mode.TRADITIONAL, collect_statistics=True), clock=clock)
    clock.now = 30
    assert session.reveal((0, 0)) == {(0, 0)} and session.elapsed == 0
    assert session.toggle_flag((0, 1)) and session.toggle_flag((1, 1)) and session.remaining_mines == 0
    clock.now = 34
    assert session.reveal((0, 0)) == {(1, 0)}
    clock.now = 70
    assert session.elapsed == 4 and session.state is AppState.WON and not session.verified
    assert session.statistics.reveal_actions == 2 and session.statistics.flags == 2
    assert not worker.requests
    session.configure(replace(session.settings, theme=ThemeName.DARK, collect_statistics=False))
    assert session.state is AppState.WON and session.statistics is None


@pytest.mark.parametrize("status,message", [
    (GenerationStatus.ATTEMPT_LIMIT, "Attempt limit"),
    (GenerationStatus.EXECUTION_TIMEOUT, "timed out"),
    (GenerationStatus.CORRECTNESS_FAILURE, "verification failed"),
    (GenerationStatus.CANCELLED, "cancelled"),
    (None, "Unexpected generation error"),
])
def test_generation_failure_preserves_requested_settings_and_retry(status, message):
    settings = Settings(config=BoardPreset.LARGE.config, difficulty=Difficulty.EXPERT, seed=19)
    worker = FakeWorker()
    session = GameSession(worker, settings)
    session.toggle_flag((0, 0))
    session.reveal((7, 14))
    request = worker.requests[-1]
    worker.messages.append(GenerationFinished(
        request.request_id, result=GenerationResult(status, None, (), 1, 0) if status else None,
        error=None if status else "RuntimeError",
    ))
    assert not session.poll() and message in session.status
    assert session.state is AppState.READY and session.settings == settings and not session.verified
    assert session.game.cell_at((0, 0)).state is CellState.FLAGGED
    session.reveal((7, 14))
    assert worker.requests[-1].seed != request.seed
    assert worker.requests[-1].options.difficulty is Difficulty.EXPERT


def test_stale_replies_cannot_publish_after_cancel_new_game_or_shutdown():
    worker = FakeWorker()
    session = GameSession(worker, Settings(config=BoardConfig(1, 1, 0)))
    session.reveal((0, 0))
    finish_request(worker)
    assert session.cancel_generation() and worker.cancellations == 1
    cancelled_id = worker.requests[-1].request_id
    worker.blocked = True
    session.reveal((0, 0))
    assert "stopping" in session.status and session.state is AppState.READY
    worker.blocked = False
    session.new_game()
    session.reveal((0, 0))
    assert worker.requests[-1].request_id > cancelled_id
    worker.messages += [GenerationFinished(cancelled_id, error="Delayed error")]
    assert not session.poll() and session.state is AppState.GENERATING and not session.verified
    assert session.status.startswith("Verifying")
    finish_request(worker)
    session.close()
    assert worker.closed and not session.poll() and not session.verified
    assert not session.reveal((0, 0))


def test_malformed_acceptance_never_enters_verified_play():
    worker = FakeWorker()
    settings = Settings(config=BoardConfig(1, 2, 0), difficulty=Difficulty.EASY)
    session = GameSession(worker, settings)
    session.reveal((0, 0))
    other_start = generate(settings.config, (0, 1), 19)
    worker.messages.append(GenerationFinished(worker.requests[-1].request_id, result=other_start))
    assert not session.poll() and session.state is AppState.READY and not session.verified


@pytest.mark.parametrize("updates", [
    {"config": BoardConfig(49, 1, 0)}, {"config": BoardConfig(1, 65, 0)},
    {"mode": Mode.TRADITIONAL, "difficulty": Difficulty.EASY}, {"max_attempts": 0},
    {"max_seconds": float("nan")}, {"cell_size": 17}, {"seed": True},
])
def test_desktop_settings_validation(updates):
    with pytest.raises(ValueError):
        Settings(**updates)


def test_large_difficulty_notices_do_not_remove_choices():
    settings = Settings(config=BoardPreset.LARGE.config)
    assert not difficulty_notice(settings)
    assert "rare" in difficulty_notice(replace(settings, difficulty=Difficulty.EASY))
    assert "budget" in difficulty_notice(replace(settings, difficulty=Difficulty.NORMAL))
    assert "budget" in difficulty_notice(replace(settings, difficulty=Difficulty.EXPERT))
    assert "seconds" in difficulty_notice(replace(settings, difficulty=Difficulty.HARD))


def test_thread_shutdown_requests_cancellation_without_starting_a_second_worker():
    started, stopped = Event(), Event()

    def fake_generate(config, first_click, seed, *, options, initial_flags, cancelled, on_attempt):
        started.set()
        on_attempt(1)
        deadline = monotonic() + 2
        while not cancelled() and monotonic() < deadline:
            sleep(0.001)
        assert cancelled()
        stopped.set()
        return GenerationResult(GenerationStatus.CANCELLED, None, (), 0, 0)

    worker = GenerationWorker(fake_generate)
    session = GameSession(worker)
    session.reveal((0, 0))
    assert started.wait(2) and worker.busy
    assert not worker.submit(session._request)
    session.close()
    assert stopped.wait(2)
    deadline = monotonic() + 2
    while worker.busy and monotonic() < deadline:
        sleep(0.001)
    assert not worker.busy and not session.poll() and not session.verified


def test_cancelling_a_queued_worker_before_dispatch_avoids_starting_it():
    def unexpected(*args, **kwargs):
        pytest.fail("A cancelled queued request started generation")

    worker = GenerationWorker(unexpected, defer_start=True)
    session = GameSession(worker)
    session.reveal((0, 0))
    assert worker.busy and session.state is AppState.GENERATING
    assert session.cancel_generation()
    worker.dispatch()
    assert not worker.busy and session.state is AppState.READY and not session.poll()
    session.close()


def test_generation_cancellation_at_attempt_and_independent_verification(monkeypatch):
    signal = Event()
    config = BoardConfig(1, 1, 0)
    first = generate(config, (0, 0), 1, cancelled=signal.is_set, on_attempt=lambda _: signal.set())
    assert first.status is GenerationStatus.CANCELLED and first.accepted is None
    signal.clear()
    from minesweeper import generator
    real_verify = generator.verify_trace

    def cancel_inside_verification(*args, **kwargs):
        signal.set()
        return real_verify(*args, **kwargs)

    monkeypatch.setattr(generator, "verify_trace", cancel_inside_verification)
    second = generate(config, (0, 0), 1, options=GenerationOptions(difficulty=Difficulty.EASY),
                      cancelled=signal.is_set)
    assert second.status is GenerationStatus.CANCELLED and second.accepted is None
