import pytest

from minesweeper import BoardConfig
from minesweeper.advanced_solver import SolverCapability, analyze
from minesweeper.generation_diagnostics import (
    AmbiguityClass, DiagnosticLimits, RejectionReason, classify_solver_result, describe_ambiguity,
)
from minesweeper.solver import SolverView
from minesweeper.solver_limits import SolverLimits
from minesweeper.solver_session import SolverResult, SolverStatus


def line_view(columns, mine_count, clues):
    config = BoardConfig(1, columns, mine_count)
    revealed = {(0, column): clue for column, clue in clues.items()}
    return SolverView(config, revealed, frozenset(config.positions()) - revealed.keys())


def details(view, limits=DiagnosticLimits()):
    analysis = analyze(view)
    assert analysis.ambiguous and analysis.ambiguity_proof is not None
    return describe_ambiguity(SolverResult(SolverStatus.AMBIGUOUS, ambiguity_proof=analysis.ambiguity_proof), limits)


def test_genuine_two_cell_guess_has_equal_feasible_layout_counts():
    result = details(line_view(3, 1, {1: 1}))
    assert result.classifications == (AmbiguityClass.TWO_CELL,)
    assert result.component_sizes == (2,) and result.feasible_assignment_counts == (2,)
    assert result.exact_fifty_fifty_pairs == (((0, 0), (0, 2)),)


def test_another_clue_resolves_a_temporary_two_cell_pattern():
    # Clue 1 initially allows either neighbor to be mined. Clue 3 fixes cell 2 as safe.
    state = analyze(line_view(4, 1, {1: 1, 3: 0}))
    assert state.result.safe_cells == {(0, 2)}
    assert not state.ambiguous and state.ambiguity_proof is None


def test_multiple_feasible_arrangements_can_still_have_a_guaranteed_move():
    # The pair next to clue 1 remains ambiguous after the guaranteed move at 3.
    state = analyze(line_view(5, 1, {1: 1, 4: 0}))
    assert state.result.safe_cells == {(0, 3)}
    assert not state.ambiguous and state.ambiguity_proof is None


def test_multiple_independent_components_are_recorded_with_each_size_and_count():
    result = details(line_view(6, 2, {1: 1, 4: 1}))
    assert result.classifications == (AmbiguityClass.TWO_CELL, AmbiguityClass.MULTIPLE_INDEPENDENT_COMPONENTS)
    assert result.ambiguous_components == 2 and result.component_sizes == (2, 2)
    assert result.feasible_assignment_counts == (2, 2)
    assert result.exact_fifty_fifty_pairs == (((0, 0), (0, 2)), ((0, 3), (0, 5)))


def test_global_total_resolves_a_component_that_is_ambiguous_under_local_csp():
    view = line_view(5, 1, {1: 1, 3: 1})
    local = analyze(view, SolverCapability.CSP)
    assert not local.result.deductions and not local.ambiguous
    globally = analyze(view)
    assert globally.result.mine_cells == {(0, 2)}
    assert globally.result.safe_cells == {(0, 0), (0, 4)}
    assert not globally.ambiguous


def test_two_unconstrained_cells_with_varying_allocation_are_not_labeled_fifty_fifty():
    # The chain uses 1 or 2 mines. The two outside cells receive 1 or 0 mines,
    # so each outside cell is mined in one of three compatible layouts.
    result = details(line_view(7, 2, {1: 1, 3: 1}))
    assert set(result.classifications) == {
        AmbiguityClass.TWO_CELL, AmbiguityClass.THREE_CELL,
        AmbiguityClass.GLOBAL_ALLOCATIONS, AmbiguityClass.UNCONSTRAINED_CELLS,
    }
    assert result.component_sizes == (3,) and result.feasible_assignment_counts == (2,)
    assert result.unconstrained_cells == 2 and not result.exact_fifty_fifty_pairs


def test_larger_component_is_classified_without_probability_claims():
    config = BoardConfig(3, 3, 4)
    view = SolverView(config, {(1, 1): 4}, frozenset(config.positions()) - {(1, 1)})
    result = details(view)
    assert result.classifications == (AmbiguityClass.LARGER_COMPONENT,)
    assert result.component_sizes == (8,) and result.feasible_assignment_counts == (70,)
    assert not result.exact_fifty_fifty_pairs


@pytest.mark.parametrize("limits", [DiagnosticLimits(max_components=0), DiagnosticLimits(max_seconds=0)])
def test_diagnostic_budget_limits_details_not_the_core_proof(limits):
    result = details(line_view(6, 2, {1: 1, 4: 1}), limits)
    assert result.ambiguous_components == 2
    assert not result.complete and not result.component_sizes and not result.exact_fifty_fifty_pairs


def test_inconsistent_global_system_has_no_ambiguity_proof():
    result = analyze(line_view(8, 1, {1: 1, 6: 1}))
    assert result.result.contradiction and result.ambiguity_proof is None


def test_interrupted_component_does_not_prove_ambiguity():
    result = analyze(line_view(3, 1, {1: 1}), limits=SolverLimits(max_search_nodes=2))
    assert result.limit and result.components[0].assignments_examined == 1
    assert not result.ambiguous and result.ambiguity_proof is None


def test_generic_stalls_and_unsubstantiated_ambiguity_are_never_proven_guesses():
    assert classify_solver_result(SolverResult(SolverStatus.STALLED), SolverCapability.GLOBAL) is (
        RejectionReason.INSUFFICIENT_CAPABILITY
    )
    assert classify_solver_result(SolverResult(SolverStatus.AMBIGUOUS), SolverCapability.GLOBAL) is (
        RejectionReason.INTERNAL_ERROR
    )
    with pytest.raises(ValueError, match="completed terminal ambiguity proof"):
        describe_ambiguity(SolverResult(SolverStatus.STALLED))
