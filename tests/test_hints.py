from dataclasses import replace
from itertools import combinations

import pytest

from minesweeper import Board, BoardConfig, Game
from minesweeper.advanced_solver import RoundAnalysis, SolverCapability, analyze
from minesweeper.hint_presentation import HintLevel, present_hint
from minesweeper.hints import HintOptions, HintStatus, find_hint, verify_hint
from minesweeper.proof_checker import ProofError
from minesweeper.solver import DeductionResult, SolverView, deduce
from minesweeper.solver_limits import LimitReached, SolverLimits
from minesweeper.solver_session import SolverStatus, solve, view_from_game


LAYOUTS = {
    SolverCapability.SUBSET: ((0, 0), (0, 2), (0, 4), (2, 0), (4, 1)),
    SolverCapability.CSP: ((0, 2), (0, 3), (1, 0), (1, 4), (2, 0)),
    SolverCapability.GLOBAL: ((0, 0), (0, 1), (1, 4), (2, 0), (4, 1)),
}


def line(size, mines, start, *, flags=(), reveals=()):
    config = BoardConfig(1, size, len(mines))
    board = Board(config, frozenset((0, column) for column in mines))
    game = Game.from_layout(board, (0, start), initial_flags=((0, column) for column in flags))
    for column in reveals:
        game.reveal((0, column))
    return game


def feasible(view):
    """Independent exhaustive check on a small board, including the mine total."""
    return [
        frozenset(mines)
        for mines in combinations(sorted(view.hidden), view.config.mine_count)
        if all(sum(max(abs(row - mr), abs(column - mc)) == 1 for mr, mc in mines) == clue
               for (row, column), clue in view.revealed.items())
    ]


def audit(view, result):
    layouts = feasible(view)
    assert layouts
    if result.hint is not None:
        assert verify_hint(view, result.hint.steps) == result.hint
        for step in result.hint.steps:
            assert all(not set(step.safe_cells) & layout and set(step.mine_cells) <= layout for layout in layouts)
    if result.proven_ambiguity:
        assert all(any(cell in layout for layout in layouts) and any(cell not in layout for layout in layouts)
                   for cell in view.hidden)
    if result.contradictory_flags is not None:
        assert result.contradictory_flags == (not any(view.flags <= layout for layout in layouts))


def advanced_position(capability):
    layout = Board(BoardConfig(5, 5, 5), frozenset(LAYOUTS[capability]))
    game = Game.from_layout(layout, (2, 2))
    result = solve(game.restart(), capability)
    assert result.status is SolverStatus.SOLVED
    for batch in result.rounds:
        observed = find_hint(view_from_game(game))
        if observed.hint is not None and observed.hint.technique is capability:
            return game
        for deduction in batch:
            for cell in deduction.mine_cells:
                game.flag(cell)
            for cell in deduction.safe_cells:
                game.reveal(cell)
    raise AssertionError(f"No reachable {capability.name} state was found.")


@pytest.mark.parametrize("capability", tuple(LAYOUTS))
def test_advanced_hints_from_reachable_states_have_verified_explanations(capability):
    game = advanced_position(capability)
    view = view_from_game(game)
    result = find_hint(view)
    assert result.status is HintStatus.HINT_AVAILABLE and result.hint.technique is capability
    audit(view, result)
    weaker = find_hint(view, HintOptions(SolverCapability(capability - 1)))
    assert weaker.hint is None or weaker.hint.technique < capability
    levels = [present_hint(view, result.hint, item) for item in HintLevel]
    assert all(level.clues == levels[0].clues and level.area == levels[0].area for level in levels)
    assert all(not item.safe and not item.mines for item in levels[:2])
    assert capability.name not in levels[0].text
    assert capability.name in levels[1].text and capability.name in levels[2].text
    assert levels[2].safe or levels[2].mines
    assert view_from_game(game) == view


def test_basic_mine_and_safe_flag_with_verified_mine_prerequisite():
    game = line(5, [1], 0, reveals=[2])
    view = view_from_game(game)
    mine = find_hint(view)
    assert mine.hint.deduction.mine_cells == ((0, 1),)
    assert mine.hint.technique is SolverCapability.BASIC
    audit(view, mine)

    game.flag((0, 1))
    game.flag((0, 3))
    view = view_from_game(game)
    safe = find_hint(view)
    assert safe.status is HintStatus.PROVEN_INCORRECT_FLAG
    assert len(safe.hint.steps) == 2
    assert safe.hint.steps[0].mine_cells == ((0, 1),)
    assert safe.hint.deduction.confirmed_mines == ((0, 1),)
    assert safe.hint.deduction.safe_cells == ((0, 3),)
    verify_hint(view, safe.hint.steps)
    with pytest.raises(ProofError, match="inputs"):
        verify_hint(replace(view, confirmed_mines=frozenset({(0, 1)})), (safe.hint.deduction,))
    answer = present_hint(view, safe.hint, HintLevel.ANSWER)
    assert "Remove its flag" in answer.text
    assert "already has 1 confirmed mine" in answer.text
    assert answer.safe == {(0, 3)} and answer.mines == {(0, 1)}
    assert view_from_game(game) == view
    audit(view, safe)


def test_direct_basic_safe_hint():
    game = line(3, [], 0, flags=[2])
    view = view_from_game(game)
    result = find_hint(view)
    assert result.status is HintStatus.PROVEN_INCORRECT_FLAG
    assert result.hint.deduction.safe_cells == ((0, 2),)
    assert "0 mines" in present_hint(view, result.hint, HintLevel.EXPLAIN).text
    audit(view, result)


def test_batched_confirmations_unlock_a_safe_cell_and_trim_unrelated_clues():
    game = line(8, [1, 5], 0, flags=[1, 5], reveals=[7, 4])
    view = view_from_game(game)
    result = find_hint(view, HintOptions(max_mine_steps=1))
    assert result.status is HintStatus.HINT_AVAILABLE
    assert result.hint.deduction.safe_cells == ((0, 3),)
    assert [step.mine_cells for step in result.hint.steps] == [((0, 5),), ()]
    audit(view, result)
    assert view_from_game(game) == view


def test_prerequisite_verification_limit_returns_a_checked_flag_confirmation(monkeypatch):
    from minesweeper.proof_checker import ProofChecker

    game = line(8, [1, 5], 0, flags=[1, 5], reveals=[7, 4])
    view = view_from_game(game)
    original = ProofChecker.verify_batch

    def limited(self, current, batch, capability):
        if any(step.safe_cells for step in batch):
            raise LimitReached("Verification budget exhausted.")
        return original(self, current, batch, capability)

    with monkeypatch.context() as scoped:
        scoped.setattr(ProofChecker, "verify_batch", limited)
        result = find_hint(view)
    assert result.status is HintStatus.HINT_AVAILABLE
    assert len(result.hint.steps) == 1 and result.hint.deduction.mine_cells
    assert not result.hint.deduction.safe_cells
    assert "confirms an existing flag" in present_hint(view, result.hint, HintLevel.ANSWER).text
    audit(view, result)


def test_bounded_flag_audit_reports_unresolved_assumptions():
    view = view_from_game(line(3, [0], 1, flags=[0]))
    result = find_hint(view, HintOptions(flags=SolverLimits(max_seconds=0)))
    assert result.status is HintStatus.PROVEN_AMBIGUITY
    assert result.proven_ambiguity and result.contradictory_flags is None and result.flag_audit_limited


def test_multiple_choices_and_deterministic_concise_selection():
    game = line(5, [1, 3], 0, reveals=[4])
    view = view_from_game(game)
    assert len(deduce(view).deductions) == 2
    expected = find_hint(view).hint
    inverted = replace(view, revealed=dict(reversed(tuple(view.revealed.items()))))
    assert expected == find_hint(inverted).hint
    assert expected.deduction.source == (0, 0)
    assert expected.deduction.mine_cells == ((0, 1),)


def test_hidden_layout_isolation_same_view_and_no_trace(monkeypatch):
    games = [line(4, [mine], 1, flags=[0]) for mine in (0, 2)]
    views = [view_from_game(game) for game in games]
    assert views[0] == views[1]
    with monkeypatch.context() as patch:
        def forbidden(*_):
            pytest.fail("Hints must not read a game or board after snapshot capture")

        for name in ("reveal", "flag", "unflag", "display_cell_at", "cell_at", "restart"):
            patch.setattr(Game, name, forbidden)
        results = [find_hint(view) for view in views]
    assert results[0].hint == results[1].hint
    assert results[0].hint.deduction.safe_cells == ((0, 3),)
    assert all(item.contradictory_flags is False for item in results)
    audit(views[0], results[0])
    with pytest.raises(TypeError, match="SolverView"):
        find_hint(games[0])


def test_true_ambiguity_and_collective_flag_conflict_have_no_targets():
    view = view_from_game(line(3, [0], 1, flags=[0]))
    result = find_hint(view)
    assert result.status is HintStatus.PROVEN_AMBIGUITY
    assert result.proven_ambiguity and not result.hint and result.contradictory_flags is False
    audit(view, result)
    contradictory = replace(view, flags=view.hidden)
    result = find_hint(contradictory)
    assert result.status is HintStatus.CONTRADICTORY_ASSUMPTIONS
    assert result.proven_ambiguity and not result.hint
    audit(contradictory, result)


def test_flag_conflict_detected_by_combined_visible_equations():
    view = view_from_game(line(6, [2, 5], 1, reveals=[3], flags=[0, 5]))
    assert all(any(flag in layout for layout in feasible(view)) for flag in view.flags)
    result = find_hint(view, HintOptions(capability=SolverCapability.BASIC))
    assert result.status is HintStatus.CONTRADICTORY_ASSUMPTIONS
    assert not result.hint and not result.proven_ambiguity
    audit(view, result)


def test_local_uncertainty_does_not_hide_a_guaranteed_move():
    view = view_from_game(line(4, [2], 1))
    result = find_hint(view)
    assert result.status is HintStatus.HINT_AVAILABLE and not result.proven_ambiguity
    assert result.hint.technique is SolverCapability.GLOBAL
    assert result.hint.deduction.safe_cells == ((0, 3),)
    audit(view, result)


@pytest.mark.parametrize("options,status", [
    (HintOptions(capability=SolverCapability.BASIC), HintStatus.NO_SUPPORTED_DEDUCTION),
    (HintOptions(capability=SolverCapability.CSP), HintStatus.NO_SUPPORTED_DEDUCTION),
    (HintOptions(inference=SolverLimits(max_search_nodes=0)), HintStatus.LIMIT_REACHED),
    (HintOptions(verification=SolverLimits(max_search_nodes=0)), HintStatus.LIMIT_REACHED),
    (HintOptions(inference=SolverLimits(max_seconds=0)), HintStatus.LIMIT_REACHED),
])
def test_incomplete_search_does_not_prove_ambiguity(options, status):
    result = find_hint(view_from_game(line(3, [0], 1)), options)
    assert result.status is status and not result.hint and not result.proven_ambiguity


def test_verification_limit_hides_even_a_valid_conclusion():
    view = view_from_game(line(4, [0], 1))
    result = find_hint(view, HintOptions(verification=SolverLimits(max_search_nodes=0)))
    assert result.status is HintStatus.LIMIT_REACHED
    assert "Verification" in result.detail and not result.hint


def test_cancellation_and_unexpected_errors_are_structured(monkeypatch):
    view = view_from_game(line(3, [0], 1))
    assert find_hint(view, cancelled=lambda: True).status is HintStatus.CANCELLED
    original = analyze(view)
    monkeypatch.setattr("minesweeper.hints._analyze_round", lambda *_: original)
    assert find_hint(view, HintOptions(verification=SolverLimits(cancelled=lambda: True))).status is HintStatus.CANCELLED

    def crash(*_):
        raise RuntimeError("fault injection")

    monkeypatch.setattr("minesweeper.hints._analyze_round", crash)
    result = find_hint(view)
    assert result.status is HintStatus.INTERNAL_ERROR and not result.hint
    assert "fault injection" in result.detail


def test_inconsistent_and_unstarted_views():
    view = view_from_game(line(3, [0], 1))
    contradictory = replace(view, revealed={(0, 1): 2})
    assert find_hint(contradictory).status is HintStatus.INTERNAL_ERROR
    assert find_hint(view_from_game(Game(view.config))).status is HintStatus.NOT_AVAILABLE


def test_independent_checker_rejects_forged_deduction_even_when_value_matches_layout(monkeypatch):
    view = view_from_game(line(4, [0], 1))
    valid = analyze(view).result.deductions[0]
    forged = replace(valid, evidence=None)
    with pytest.raises(ProofError, match="allocation evidence"):
        verify_hint(view, (forged,))
    monkeypatch.setattr("minesweeper.hints._analyze_round",
                        lambda *_: RoundAnalysis(DeductionResult((forged,))))
    result = find_hint(view)
    assert result.status is HintStatus.INTERNAL_ERROR and not result.hint


def test_checker_rejects_an_ambiguity_claim_when_a_guaranteed_move_exists(monkeypatch):
    view = view_from_game(line(4, [0], 1))
    proof = analyze(view).result.deductions[0].evidence
    monkeypatch.setattr("minesweeper.hints._analyze_round",
                        lambda *_: RoundAnalysis(ambiguous=True, ambiguity_proof=proof))
    result = find_hint(view)
    assert result.status is HintStatus.INTERNAL_ERROR and not result.proven_ambiguity


def test_independent_checker_rejects_forged_clue_for_csp_explanation():
    game = advanced_position(SolverCapability.CSP)
    view = view_from_game(game)
    records = find_hint(view).hint.steps
    proof = records[-1].evidence
    first, *rest = proof.component.constraints
    clue = replace(first.clues[0], clue=first.clues[0].clue + 1)
    component = replace(proof.component, constraints=(replace(first, clues=(clue,)), *rest))
    forged = replace(records[-1], evidence=replace(proof, component=component))
    with pytest.raises(ProofError, match="source does not match"):
        verify_hint(view, (*records[:-1], forged))
