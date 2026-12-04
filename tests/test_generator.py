from dataclasses import replace
from random import Random

import pytest

from benchmarks.phase_04 import measure_request, summarize
from minesweeper import Board, BoardConfig, Game, GameState
from minesweeper import generator
from minesweeper.advanced_solver import SolverCapability
from minesweeper.generation_diagnostics import RejectionReason
from minesweeper.generator import GenerationOptions, GenerationStatus, generate
from minesweeper.solution_trace import TraceVerificationError, verify_trace
from minesweeper.solver import Deduction, DeductionTechnique
from minesweeper.solver_limits import SolverLimits
from minesweeper.solver_session import SolverResult, SolverStatus, solve, view_from_game


CONFIG = BoardConfig(9, 9, 10)
START = (4, 4)
SMALL = BoardConfig(5, 5, 5)
SMALL_START = (2, 2)
AMBIGUOUS_LAYOUT = frozenset({(0, 1), (0, 4), (3, 0), (4, 1), (4, 2)})
SOLVABLE_LAYOUT = frozenset({(0, 1), (0, 2), (1, 0), (4, 3), (4, 4)})


@pytest.fixture
def fixed_retry(monkeypatch):
    master_state = Random(1).getstate()

    def generate_layout(config, first_click, rng):
        assert config == SMALL and first_click == SMALL_START
        return Board(config, AMBIGUOUS_LAYOUT if rng.getstate() == master_state else SOLVABLE_LAYOUT)

    monkeypatch.setattr(Board, "generate", staticmethod(generate_layout))


def test_retry_is_seeded_and_accepted_player_gets_only_the_original_start(fixed_retry):
    core = generate(SMALL, SMALL_START, 1, options=GenerationOptions(max_attempts=4))
    detailed = generate(SMALL, SMALL_START, 1, options=GenerationOptions(max_attempts=4, detailed_diagnostics=True))
    assert core.status is detailed.status is GenerationStatus.ACCEPTED
    assert [record.candidate_seed for record in core.candidates] == [1, Random(1).getrandbits(64)]
    assert [(record.candidate_seed, record.rejection) for record in core.candidates] == [
        (record.candidate_seed, record.rejection) for record in detailed.candidates
    ]
    assert core.candidates[0].proven_unavoidable_guess and core.candidates[0].ambiguity is None
    assert core.diagnostic_seconds == 0
    assert detailed.candidates[0].ambiguity is not None and detailed.diagnostic_seconds > 0
    assert core.accepted.trace == detailed.accepted.trace
    seed = core.accepted.candidate_seed
    layout = Board.generate(SMALL, SMALL_START, Random(seed))
    assert core.accepted.game.state is GameState.ACTIVE
    assert view_from_game(core.accepted.game) == view_from_game(Game.from_layout(layout, SMALL_START))
    assert core.candidates[-1].revealed_safe_cells == 20
    assert core.candidates[-1].safe_revealed_percentage == 100
    verify_trace(layout, SMALL_START, core.accepted.trace)


def test_attempt_limit_never_returns_an_ambiguous_layout():
    result = generate(BoardConfig(1, 3, 1), (0, 1), 5,
                      options=GenerationOptions(max_attempts=3, detailed_diagnostics=True))
    assert result.status is GenerationStatus.ATTEMPT_LIMIT and result.accepted is None
    assert len(result.candidates) == 3
    for record in result.candidates:
        assert record.rejection is RejectionReason.PROVEN_UNAVOIDABLE_GUESS
        assert record.solver_status is SolverStatus.AMBIGUOUS and record.proven_unavoidable_guess
        assert record.revealed_safe_cells == 1 and record.safe_revealed_percentage == 50
        assert record.unresolved_cells == 2


@pytest.mark.parametrize("options,reason,status", [
    (GenerationOptions(max_attempts=1, capability=SolverCapability.CSP),
     RejectionReason.INSUFFICIENT_CAPABILITY, SolverStatus.STALLED),
    (GenerationOptions(max_attempts=1, solver_limits=SolverLimits(max_search_nodes=2)),
     RejectionReason.COMPUTATIONAL_LIMIT, SolverStatus.LIMIT_REACHED),
    (GenerationOptions(max_attempts=1, solver_limits=SolverLimits(max_seconds=0)),
     RejectionReason.EXECUTION_TIMEOUT, SolverStatus.LIMIT_REACHED),
])
def test_capability_work_limit_and_timeout_are_distinct_from_proven_ambiguity(options, reason, status):
    result = generate(BoardConfig(1, 3, 1), (0, 1), 0, options=options)
    assert result.accepted is None
    record, = result.candidates
    assert record.rejection is reason and record.solver_status is status
    assert not record.proven_unavoidable_guess and record.ambiguity is None


def test_request_timeout_can_end_without_any_candidate():
    result = generate(CONFIG, START, 0, options=GenerationOptions(max_seconds=0))
    assert result.status is GenerationStatus.EXECUTION_TIMEOUT
    assert result.accepted is None and result.candidates == ()


def test_trace_verifier_rejects_missing_and_tampered_batches():
    layout = Board(SMALL, SOLVABLE_LAYOUT)
    result = solve(Game.from_layout(layout, SMALL_START), SolverCapability.GLOBAL)
    assert result.status is SolverStatus.SOLVED and result.rounds
    with pytest.raises(TraceVerificationError, match="before all safe cells"):
        verify_trace(layout, SMALL_START, ())
    first, *remaining = result.rounds
    altered = (replace(first[0], clue=777), *first[1:])
    with pytest.raises(TraceVerificationError, match="visible-state proof"):
        verify_trace(layout, SMALL_START, (altered, *remaining))
    edited_text = (replace(first[0], explanation="Same proof, different wording."), *first[1:])
    verify_trace(layout, SMALL_START, (edited_text, *remaining))


def test_empty_trace_is_accepted_only_if_start_already_wins():
    result = generate(BoardConfig(1, 1, 0), (0, 0), 34)
    assert result.status is GenerationStatus.ACCEPTED
    assert result.accepted.trace == () and result.accepted.game.state is GameState.WON


@pytest.mark.parametrize("solver_result,reason", [
    (SolverResult(SolverStatus.INCONSISTENT, contradiction="bad equation"),
     RejectionReason.INCONSISTENT_CONSTRAINTS),
    (SolverResult(SolverStatus.SOLVED), RejectionReason.TRACE_VERIFICATION_FAILED),
    (SolverResult(SolverStatus.NOT_STARTED), RejectionReason.INTERNAL_ERROR),
])
def test_correctness_failures_stop_instead_of_retrying(monkeypatch, solver_result, reason):
    monkeypatch.setattr(generator, "solve", lambda *args, **kwargs: solver_result)
    result = generate(BoardConfig(1, 3, 1), (0, 1), 0)
    assert result.status is GenerationStatus.CORRECTNESS_FAILURE and result.accepted is None
    record, = result.candidates
    assert record.rejection is reason and record.solver_status is solver_result.status


def test_ground_truth_audit_detects_an_invalid_deduction(monkeypatch):
    config, start, seed = BoardConfig(1, 3, 1), (0, 1), 0
    mine, = Board.generate(config, start, Random(seed)).mines
    wrong = Deduction(DeductionTechnique.GUARANTEED_SAFE, start, 1, (), (mine,), 0,
                      (mine,), (), "fabricated proof")
    monkeypatch.setattr(generator, "solve", lambda *args, **kwargs: SolverResult(
        SolverStatus.STALLED, rounds=((wrong,),),
    ))
    result = generate(config, start, seed)
    assert result.status is GenerationStatus.CORRECTNESS_FAILURE and result.accepted is None
    assert result.candidates[0].rejection is RejectionReason.INVALID_DEDUCTION


def test_unexpected_error_is_reported_without_a_fabricated_solver_status(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("solver broke")

    monkeypatch.setattr(generator, "solve", fail)
    result = generate(CONFIG, START, 0)
    record, = result.candidates
    assert result.status is GenerationStatus.CORRECTNESS_FAILURE
    assert record.rejection is RejectionReason.INTERNAL_ERROR and record.solver_status is None
    assert record.detail == "RuntimeError: solver broke"


def test_reporting_failure_does_not_change_candidate_acceptance(monkeypatch, fixed_retry):
    def fail(*args, **kwargs):
        raise RuntimeError("diagnostics broke")

    monkeypatch.setattr(generator, "describe_ambiguity", fail)
    result = generate(SMALL, SMALL_START, 1, options=GenerationOptions(max_attempts=4, detailed_diagnostics=True))
    assert result.status is GenerationStatus.ACCEPTED
    assert result.candidates[0].proven_unavoidable_guess
    assert result.candidates[0].diagnostic_error == "RuntimeError: diagnostics broke"


def test_a_solver_win_is_rejected_if_the_trace_verifier_fails(monkeypatch):
    def fail(*args, **kwargs):
        raise TraceVerificationError("The round could not be replayed.")

    monkeypatch.setattr(generator, "verify_trace", fail)
    result = generate(BoardConfig(1, 1, 0), (0, 0), 0)
    record, = result.candidates
    assert result.status is GenerationStatus.CORRECTNESS_FAILURE and result.accepted is None
    assert record.rejection is RejectionReason.TRACE_VERIFICATION_FAILED
    assert record.solver_status is SolverStatus.SOLVED


def test_benchmark_keeps_candidate_and_request_rates_separate():
    requests = [
        measure_request("test", BoardConfig(1, 3, 1), 0, (0, 1),
                        GenerationOptions(max_attempts=3, detailed_diagnostics=True)),
        measure_request("test", BoardConfig(1, 1, 0), 0, (0, 0), GenerationOptions()),
        measure_request("test", BoardConfig(1, 1, 0), 0, (0, 0), GenerationOptions(max_seconds=0)),
    ]
    summary = summarize("test", requests)
    assert summary["candidate_rejection_rate"] == summary["proven_forced_guess_rate"] == 3 / 4
    assert summary["request_failure_rate"] == 2 / 3
    assert summary["two_cell_frequency"] == summary["exact_fifty_fifty_frequency"] == 1
    assert summary["mean_completion_percentage_at_ambiguity"] == 50
    assert summary["mean_unresolved_cells_at_candidate_failure"] == 2
    assert summary["invalid_accepted_boards"] == 0


@pytest.mark.parametrize("kwargs", [{"max_attempts": 0}, {"max_seconds": -1}])
def test_invalid_generation_limits_are_rejected(kwargs):
    with pytest.raises(ValueError):
        GenerationOptions(**kwargs)


def test_verifier_work_budget_is_separate_from_the_solver(monkeypatch):
    layout = Board(SMALL, frozenset({(0, 0), (0, 2), (0, 4), (2, 0), (4, 1)}))
    monkeypatch.setattr(Board, "generate", staticmethod(lambda *args: layout))
    options = GenerationOptions(max_attempts=1, verification_limits=SolverLimits(max_subset_checks=0))
    outcome = generate(SMALL, SMALL_START, 0, options=options)
    record, = outcome.candidates
    assert record.solver_status is SolverStatus.SOLVED and outcome.accepted is None
    assert record.rejection is RejectionReason.COMPUTATIONAL_LIMIT
    assert record.detail and "Verification subset evidence" in record.detail


@pytest.mark.parametrize("late_stage", ["placement", "solver", "verification"])
def test_total_deadline_includes_each_acceptance_stage(monkeypatch, late_stage):
    clock = 0.0
    events = []

    def instrument(name, operation):
        def run(*args, **kwargs):
            nonlocal clock
            events.append(name)
            value = operation(*args, **kwargs)
            if name == late_stage:
                clock = 5.0
            return value
        return run

    monkeypatch.setattr(generator, "perf_counter", lambda: clock)
    monkeypatch.setattr(Board, "generate", staticmethod(instrument("placement", Board.generate)))
    monkeypatch.setattr(generator, "solve", instrument("solver", generator.solve))
    monkeypatch.setattr(generator, "verify_trace", instrument("verification", generator.verify_trace))
    outcome = generate(BoardConfig(1, 1, 0), (0, 0), 0)
    assert outcome.status is GenerationStatus.EXECUTION_TIMEOUT and outcome.accepted is None
    record, = outcome.candidates
    assert record.rejection is RejectionReason.EXECUTION_TIMEOUT
    assert events[-1] == late_stage


def test_player_starts_with_the_same_flags_and_visible_state_used_for_verification():
    config, start, flags = BoardConfig(1, 2, 0), (0, 0), frozenset({(0, 1)})
    outcome = generate(config, start, 7, initial_flags=flags)
    accepted = outcome.accepted
    assert accepted is not None and accepted.initial_flags == flags and accepted.trace
    player_start = view_from_game(accepted.game)
    assert player_start.revealed == {(0, 0): 0} and player_start.flags == flags
    layout = Board.generate(config, start, Random(accepted.candidate_seed))
    verify_trace(layout, start, accepted.trace, initial_flags=accepted.initial_flags)
