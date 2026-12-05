from random import Random

import pytest

from benchmarks.phase_08_reference import adjacent, coordinates
from minesweeper import Board, BoardConfig, BoardPreset, GameState
from minesweeper import generator
from minesweeper.candidate_placement import PlacementStrategy, construct_candidate
from minesweeper.difficulty import Difficulty
from minesweeper.generation_diagnostics import RejectionReason
from minesweeper.generator import GenerationOptions, GenerationStatus, generate
from minesweeper.solution_trace import TraceVerificationError, verify_trace


CLUSTERED = PlacementStrategy.CLUSTERED_V1


@pytest.mark.parametrize("config,first", (
    (BoardPreset.LARGE.config, (8, 15)),
    (BoardConfig(6, 11, 17), (0, 5)),
    (BoardConfig(3, 5, 14), (1, 2)),
    (BoardConfig(1, 9, 5), (0, 4)),
    (BoardConfig(3, 8, 0), (0, 0)),
    (BoardConfig(1, 1, 0), (0, 0)),
))
def test_clustered_construction_is_reproducible_and_verifies_geometry(config, first):
    layout = construct_candidate(config, first, 17, CLUSTERED)
    assert layout == construct_candidate(config, first, 17, CLUSTERED)
    assert layout.config == config and len(layout.mines) == config.mine_count
    cells = coordinates(config.rows, config.columns)
    protected = {cell for cell in cells if cell == first or adjacent(cell, first)}
    if len(cells) - len(protected) < config.mine_count:
        protected = {first}
    assert not (layout.mines & protected)
    for cell in cells:
        assert layout.adjacent_mines(cell) == sum(adjacent(cell, mine) for mine in layout.mines)


def test_uniform_placement_remains_default_with_same_candidate_seed():
    config = BoardPreset.SMALL.config
    result = generate(config, (4, 4), 1, options=GenerationOptions(max_seconds=None))
    assert result.status is GenerationStatus.ACCEPTED
    accepted = result.accepted
    assert accepted.placement_strategy is PlacementStrategy.UNIFORM
    assert accepted.game._board == Board.generate(config, (4, 4), Random(accepted.candidate_seed))


def test_clustered_board_is_reconstructible_only_after_independent_acceptance(monkeypatch):
    config, first = BoardConfig(1, 3, 1), (0, 0)
    options = GenerationOptions(difficulty=Difficulty.EASY, placement_strategy=CLUSTERED)
    result = generate(config, first, 17, options=options)
    assert result.status is GenerationStatus.ACCEPTED
    accepted = result.accepted
    layout = construct_candidate(config, first, accepted.candidate_seed, accepted.placement_strategy)
    assert accepted.game._board == layout and accepted.game.state is GameState.WON
    assert accepted.game.restart()._board is accepted.game._board
    assert result.candidates[0].placement_strategy is accepted.placement_strategy is CLUSTERED
    verify_trace(layout, first, accepted.trace, Difficulty.EASY.capability)

    def reject(*_args, **_kwargs):
        raise TraceVerificationError("independent checker rejected the certificate")

    monkeypatch.setattr(generator, "verify_trace", reject)
    rejected = generate(config, first, 17, options=options)
    assert rejected.status is GenerationStatus.CORRECTNESS_FAILURE and rejected.accepted is None
    assert rejected.candidates[0].rejection is RejectionReason.TRACE_VERIFICATION_FAILED


def test_experimental_placement_requires_an_easy_request():
    with pytest.raises(ValueError, match="EASY"):
        GenerationOptions(placement_strategy=CLUSTERED)


def test_clustered_large_selection_replays_under_fixed_work_limits():
    config, first = BoardPreset.LARGE.config, (8, 15)
    options = GenerationOptions(difficulty=Difficulty.EASY, placement_strategy=CLUSTERED,
                                max_attempts=8, max_seconds=None)
    first_run = generate(config, first, 94_000, options=options)
    second_run = generate(config, first, 94_000, options=options)
    assert first_run.status is second_run.status is GenerationStatus.ACCEPTED
    assert len(first_run.candidates) == len(second_run.candidates) <= options.max_attempts
    assert [item.candidate_seed for item in first_run.candidates] == [
        item.candidate_seed for item in second_run.candidates
    ]
    assert first_run.accepted.trace == second_run.accepted.trace
    assert first_run.accepted.game._board == second_run.accepted.game._board
    assert all(item.placement_strategy is CLUSTERED for item in first_run.candidates)
    verify_trace(first_run.accepted.game._board, first, first_run.accepted.trace, Difficulty.EASY.capability)


@pytest.mark.parametrize("timeout", (False, True))
def test_request_interrupts_clustered_construction_before_inference(monkeypatch, timeout):
    options = GenerationOptions(difficulty=Difficulty.EASY, placement_strategy=CLUSTERED)
    real_random = Random.random
    clock = 0.0
    cancel = False
    attempts = []
    draws = 0

    def draw(self):
        nonlocal clock, cancel, draws
        draws += 1
        if timeout:
            clock = 5.0
        else:
            cancel = True
        return real_random(self)

    def reject(*_args, **_kwargs):
        pytest.fail("inference ran after construction was interrupted")

    monkeypatch.setattr(Random, "random", draw)
    monkeypatch.setattr(generator, "perf_counter", lambda: clock)
    monkeypatch.setattr(generator, "_evaluate_for_target", reject)
    result = generate(BoardPreset.LARGE.config, (8, 15), 17, options=options,
                      cancelled=lambda: cancel, on_attempt=attempts.append)
    assert result.accepted is None and attempts == [1]
    assert 0 < draws <= 64
    expected = GenerationStatus.EXECUTION_TIMEOUT if timeout else GenerationStatus.CANCELLED
    assert result.status is expected
    if timeout:
        assert result.candidates[0].rejection is RejectionReason.EXECUTION_TIMEOUT
