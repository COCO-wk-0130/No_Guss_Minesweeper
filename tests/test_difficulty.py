from random import Random

import pytest

from minesweeper import Board, BoardConfig, BoardPreset, Game
from minesweeper import difficulty, generator
from minesweeper.advanced_solver import SolverCapability
from minesweeper.difficulty import Difficulty, DifficultyStatus, evaluate_difficulty
from minesweeper.difficulty_metrics import measure_trace
from minesweeper.generation_diagnostics import RejectionReason
from minesweeper.generator import GenerationOptions, GenerationStatus, generate
from minesweeper.solution_trace import TraceVerificationError, verify_trace
from minesweeper.solver import Deduction, DeductionTechnique
from minesweeper.solver_limits import SolverLimits
from minesweeper.solver_session import SolverResult, SolverStatus, solve, view_from_game


CONFIG = BoardConfig(5, 5, 5)
START = (2, 2)
LAYOUTS = {
    Difficulty.EASY: ((0, 1), (0, 2), (1, 0), (4, 3), (4, 4)),
    Difficulty.NORMAL: ((0, 0), (0, 2), (0, 4), (2, 0), (4, 1)),
    Difficulty.HARD: ((0, 2), (0, 3), (1, 0), (1, 4), (2, 0)),
    Difficulty.EXPERT: ((0, 0), (0, 1), (1, 4), (2, 0), (4, 1)),
}


def board_at(level):
    return Board(CONFIG, frozenset(LAYOUTS[level]))


def use_layouts(monkeypatch, seed, *levels):
    rng = Random(seed)
    seeds = [seed] + [rng.getrandbits(64) for _ in levels[1:]]
    by_state = {Random(value).getstate(): board_at(level) for value, level in zip(seeds, levels)}
    monkeypatch.setattr(Board, "generate", staticmethod(lambda config, first, rng: by_state[rng.getstate()]))
    return seeds


@pytest.mark.parametrize("level", tuple(LAYOUTS))
def test_first_sufficient_capability_is_confirmed_and_independently_verified(level):
    layout = board_at(level)
    evaluation = evaluate_difficulty(layout, START)
    assert evaluation == evaluate_difficulty(layout, START)
    assert evaluation.status is DifficultyStatus.CONFIRMED and evaluation.verified
    assert evaluation.difficulty is level and evaluation.minimum_capability is level.capability
    assert tuple(run.capability for run in evaluation.outcomes) == tuple(
        cap for cap in SolverCapability if cap <= level.capability
    )
    assert all(run.status is SolverStatus.STALLED for run in evaluation.outcomes[:-1])
    assert evaluation.outcomes[-1].status is SolverStatus.SOLVED
    assert evaluation.mine_density == 0.2 and 0 < evaluation.initial_reveal_ratio <= 1
    assert evaluation.metrics.deduction_rounds == len(evaluation.result.rounds)
    assert len(evaluation.metrics.forced_moves_by_round) == len(evaluation.result.rounds)


def test_stronger_capability_can_solve_an_easy_board_without_changing_its_classification():
    layout = board_at(Difficulty.EASY)
    assert solve(Game.from_layout(layout, START), SolverCapability.GLOBAL).status is SolverStatus.SOLVED
    result = evaluate_difficulty(layout, START)
    assert result.difficulty is Difficulty.EASY and len(result.outcomes) == 1


def test_weaker_work_limit_preserves_a_verified_upper_bound_without_an_exact_label():
    result = evaluate_difficulty(board_at(Difficulty.HARD), START, limits=SolverLimits(max_subset_checks=0))
    assert result.status is DifficultyStatus.UNCLASSIFIED_LIMIT and result.verified
    assert result.rejection is RejectionReason.DIFFICULTY_UNRESOLVED
    assert result.difficulty is result.minimum_capability is None
    assert result.upper_bound is SolverCapability.CSP
    assert [run.status for run in result.outcomes] == [
        SolverStatus.STALLED, SolverStatus.LIMIT_REACHED, SolverStatus.SOLVED,
    ]


def test_unresolved_and_proven_ambiguity_remain_separate():
    layout = Board(BoardConfig(1, 3, 1), frozenset({(0, 2)}))
    exact = evaluate_difficulty(layout, (0, 1), initial_flags={(0, 0)})
    limited = evaluate_difficulty(layout, (0, 1), limits=SolverLimits(max_search_nodes=0))
    assert exact.status is DifficultyStatus.PROVEN_AMBIGUOUS
    assert exact.result.ambiguity_proof is not None and exact.metrics.forced_moves_by_round == (0,)
    assert limited.status is DifficultyStatus.UNCLASSIFIED_LIMIT
    assert limited.rejection is RejectionReason.COMPUTATIONAL_LIMIT
    assert limited.upper_bound is None and limited.result.ambiguity_proof is None


def test_targeted_generation_retains_proven_guess_and_exact_fifty_fifty_diagnostics():
    result = generate(BoardConfig(1, 3, 1), (0, 1), 3, options=GenerationOptions(
        difficulty=Difficulty.EXPERT, max_attempts=1, detailed_diagnostics=True,
    ))
    record, = result.candidates
    assert result.accepted is None and record.proven_unavoidable_guess
    assert record.difficulty_status is DifficultyStatus.PROVEN_AMBIGUOUS
    assert record.ambiguity.exact_fifty_fifty_pairs == (((0, 0), (0, 2)),)


def test_invalid_and_inconsistent_starts_do_not_get_difficulty_labels(monkeypatch):
    layout = board_at(Difficulty.HARD)
    mined_start = evaluate_difficulty(layout, (0, 2))
    assert mined_start.status is DifficultyStatus.INVALID and not mined_start.outcomes
    monkeypatch.setattr(difficulty, "solve", lambda *a, **kw: SolverResult(
        SolverStatus.INCONSISTENT, contradiction="inconsistent test input",
    ))
    inconsistent = evaluate_difficulty(layout, START)
    assert inconsistent.status is DifficultyStatus.INVALID and inconsistent.difficulty is None
    assert inconsistent.rejection is RejectionReason.INCONSISTENT_CONSTRAINTS


def test_evaluation_preserves_layout_and_player_flags_and_depends_on_the_start():
    layout = board_at(Difficulty.HARD)
    original_mines = layout.mines
    flags = {(2, 3)}
    player = Game.from_layout(layout, START, initial_flags=flags)
    before = view_from_game(player)
    flagged = evaluate_difficulty(layout, START, initial_flags=flags)
    alternate = evaluate_difficulty(layout, (0, 0))
    assert flagged.initial_flags == before.flags
    assert flagged.initial_revealed_cells == len(before.revealed)
    assert alternate.status is DifficultyStatus.PROVEN_AMBIGUOUS
    assert view_from_game(player) == before and layout.mines is original_mines


@pytest.mark.parametrize("config,mines", [
    (BoardConfig(1, 1, 0), frozenset()),
    (BoardConfig(1, 5, 0), frozenset()),
    (BoardConfig(2, 2, 3), frozenset({(0, 1), (1, 0), (1, 1)})),
])
def test_trivial_small_narrow_dense_and_zero_mine_boards_are_easy(config, mines):
    evaluation = evaluate_difficulty(Board(config, mines), (0, 0))
    assert evaluation.difficulty is Difficulty.EASY and evaluation.metrics.deduction_rounds == 0
    assert evaluation.initial_reveal_ratio == 1 and evaluation.verified


def test_physical_presets_do_not_encode_logical_difficulty():
    assert [preset.config for preset in BoardPreset] == [
        BoardConfig(9, 9, 10), BoardConfig(16, 16, 40), BoardConfig(16, 30, 99),
    ]
    assert len({evaluate_difficulty(board_at(level), START).difficulty for level in LAYOUTS}) == 4


def test_proof_record_counts_and_unique_cell_choices_have_different_units():
    first = Deduction(DeductionTechnique.GUARANTEED_SAFE, (0, 0), 0, (), ((0, 1),), 0, ((0, 1),), (), "")
    second = Deduction(DeductionTechnique.GUARANTEED_SAFE, (0, 2), 0, (), ((0, 1),), 0, ((0, 1),), (), "")
    measurement = measure_trace(SolverResult(SolverStatus.STALLED, ((first, second),)))
    assert measurement.proof_records == 2 and measurement.distinct_safe_claims == 1
    assert measurement.forced_moves_by_round == (1, 0)
    assert measurement.single_forced_move_rounds == measurement.single_safe_choice_rounds == 1


def test_mismatch_retries_and_selection_reuses_its_trace_for_independent_verification(monkeypatch):
    seeds = use_layouts(monkeypatch, 17, Difficulty.EASY, Difficulty.EXPERT, Difficulty.HARD)
    checked = []
    def monitor(layout, start, trace, capability, **kwargs):
        checked.append((layout, capability))
        return verify_trace(layout, start, trace, capability, **kwargs)

    monkeypatch.setattr(generator, "verify_trace", monitor)
    options = GenerationOptions(difficulty=Difficulty.HARD, max_seconds=None, max_attempts=3)
    first = generate(CONFIG, START, 17, options=options)
    second = generate(CONFIG, START, 17, options=options)
    assert first.status is second.status is GenerationStatus.ACCEPTED
    assert [item.candidate_seed for item in first.candidates] == seeds
    assert [item.rejection for item in first.candidates] == [
        RejectionReason.DIFFICULTY_BELOW, RejectionReason.DIFFICULTY_ABOVE, None,
    ]
    assert first.accepted.difficulty is second.accepted.difficulty is Difficulty.HARD
    assert first.accepted.trace == second.accepted.trace
    assert checked == [(board_at(Difficulty.HARD), SolverCapability.CSP)] * 2
    assert view_from_game(first.accepted.game) == view_from_game(Game.from_layout(board_at(Difficulty.HARD), START))


def test_attempt_exhaustion_never_falls_back_to_another_difficulty(monkeypatch):
    use_layouts(monkeypatch, 17, Difficulty.EASY, Difficulty.EXPERT)
    result = generate(CONFIG, START, 17, options=GenerationOptions(difficulty=Difficulty.HARD, max_attempts=2))
    assert result.status is GenerationStatus.ATTEMPT_LIMIT and result.accepted is None
    assert {record.rejection for record in result.candidates} == {
        RejectionReason.DIFFICULTY_BELOW, RejectionReason.DIFFICULTY_ABOVE,
    }


def test_uncertain_upper_bound_never_qualifies_as_a_requested_exact_match(monkeypatch):
    use_layouts(monkeypatch, 1, Difficulty.HARD)
    options = GenerationOptions(difficulty=Difficulty.HARD, max_attempts=1,
                                solver_limits=SolverLimits(max_subset_checks=0))
    result = generate(CONFIG, START, 1, options=options)
    record, = result.candidates
    assert result.accepted is None and result.status is GenerationStatus.ATTEMPT_LIMIT
    assert record.rejection is RejectionReason.DIFFICULTY_UNRESOLVED
    assert record.evaluated_difficulty is None and record.upper_difficulty_bound is SolverCapability.CSP


@pytest.mark.parametrize("late_stage", tuple(SolverCapability))
def test_request_deadline_covers_all_capabilities_without_restarting(monkeypatch, late_stage):
    use_layouts(monkeypatch, 1, Difficulty.EXPERT)
    clock = 0.0
    budgets = []

    def timed(game, capability, *, limits):
        nonlocal clock
        budgets.append((capability, limits.max_seconds))
        result = solve(game, capability, limits=limits)
        clock = 5.0 if late_stage is capability else clock + 1.0
        return result

    monkeypatch.setattr(generator, "perf_counter", lambda: clock)
    monkeypatch.setattr(difficulty, "solve", timed)
    result = generate(CONFIG, START, 1, options=GenerationOptions(difficulty=Difficulty.EXPERT))
    assert result.status is GenerationStatus.EXECUTION_TIMEOUT and result.accepted is None
    assert [limit for _, limit in budgets] == [5.0 - n for n in range(late_stage)]
    assert result.candidates[0].rejection is RejectionReason.EXECUTION_TIMEOUT


def test_independent_verification_is_required_after_selection_and_for_public_evaluation(monkeypatch):
    use_layouts(monkeypatch, 1, Difficulty.EASY)
    def fail(*args, **kwargs):
        raise TraceVerificationError("forced verification failure")

    monkeypatch.setattr(difficulty, "verify_trace", fail)
    monkeypatch.setattr(generator, "verify_trace", fail)
    evaluation = evaluate_difficulty(board_at(Difficulty.EASY), START)
    assert evaluation.status is DifficultyStatus.VERIFICATION_FAILED and evaluation.difficulty is None
    result = generate(CONFIG, START, 1, options=GenerationOptions(difficulty=Difficulty.EASY))
    assert result.status is GenerationStatus.CORRECTNESS_FAILURE and result.accepted is None
    assert result.candidates[0].rejection is RejectionReason.TRACE_VERIFICATION_FAILED


def test_any_mode_does_not_evaluate_logical_difficulty(monkeypatch):
    use_layouts(monkeypatch, 1, Difficulty.EASY)
    def unexpected(*args, **kwargs):
        pytest.fail("ANY must not classify the candidate")
    monkeypatch.setattr(generator, "evaluate_difficulty", unexpected)
    result = generate(CONFIG, START, 1)
    assert result.status is GenerationStatus.ACCEPTED and result.accepted.difficulty is None
    assert not result.candidates[0].difficulty_outcomes
