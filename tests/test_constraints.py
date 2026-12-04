import pytest

from minesweeper import BoardConfig
from minesweeper.constraints import (
    ClueEvidence, Constraint, ConstraintConflict, constraints_from_view, normalize_constraints,
)
from minesweeper.solver import SolverView
from minesweeper.solver_limits import LimitReached, SolverLimits, WorkBudget
from minesweeper.subset import derive_subsets


A, B, C, D, E = ((0, column) for column in range(5))


def test_constraints_normalize_variables_and_merge_duplicate_clue_sources():
    first = ClueEvidence((1, 1), 1, ())
    second = ClueEvidence((1, 2), 2, (C,))
    equations = normalize_constraints([
        Constraint((B, A, B), 1, (second,)), Constraint((A, B), 1, (first,)), Constraint((), 0),
    ])
    assert equations == (Constraint((A, B), 1, (first, second)),)


@pytest.mark.parametrize("variables,count", [((A,), -1), ((A,), 2), ((), 1), ((A,), True)])
def test_invalid_binary_equations_are_rejected(variables, count):
    with pytest.raises(ConstraintConflict):
        Constraint(variables, count)


@pytest.mark.parametrize("cell", [(-1, 1), (1,), (0, False)])
def test_invalid_variable_pairs_are_rejected(cell):
    with pytest.raises(ValueError, match="coordinate pairs"):
        Constraint((cell,), 0)


def test_different_counts_on_the_same_variables_are_contradictory():
    with pytest.raises(ConstraintConflict, match="Different mine counts"):
        normalize_constraints([Constraint((B, A), 1), Constraint((A, B), 2)])


def test_visible_clues_subtract_confirmations_but_include_ordinary_flags():
    view = SolverView(BoardConfig(1, 4, 1), {B: 1}, frozenset({A, C, D}),
                      flags=frozenset({C}), confirmed_mines=frozenset({A}))
    assert constraints_from_view(view) == (Constraint((C,), 0, (ClueEvidence(B, 1, (A,)),)),)


@pytest.mark.parametrize("count,residual", [(1, 0), (3, 2)])
def test_subset_subtraction_proves_safe_and_mined_cells(count, residual):
    smaller, larger = Constraint((A, B), 1), Constraint((A, B, C, D), count)
    result = derive_subsets((smaller, larger), WorkBudget(SolverLimits()))
    assert result == (Constraint((C, D), residual, parents=(larger, smaller)),)


def test_subsets_simplify_later_equations_and_deduplicate_in_stable_order():
    smaller, larger, last = Constraint((A, B), 1), Constraint((A, B, C, D), 2), Constraint((C, D, E), 1)
    equations = (last, larger, smaller, smaller)
    result = derive_subsets(equations, WorkBudget(SolverLimits()))
    assert result == derive_subsets(equations[::-1], WorkBudget(SolverLimits()))
    residual = result[0]
    assert residual == Constraint((C, D), 1, parents=(larger, smaller))
    assert result[1] == Constraint((E,), 0, parents=(last, residual))


def test_partial_overlap_and_equal_sets_cannot_be_subtracted():
    first, second = Constraint((A, B), 1), Constraint((B, C), 1)
    assert derive_subsets((first, second), WorkBudget(SolverLimits())) == ()
    for other in first, second:
        with pytest.raises(ValueError, match="strict subset"):
            first.subtract(other)


def test_subset_detects_impossible_count_and_conflicting_residual():
    with pytest.raises(ConstraintConflict, match="cannot have"):
        derive_subsets((Constraint((A, B), 2), Constraint((A, B, C), 1)), WorkBudget(SolverLimits()))
    with pytest.raises(ConstraintConflict, match="Different mine counts"):
        derive_subsets((Constraint((A, B), 1), Constraint((A, B, C), 1), Constraint((C,), 1)),
                       WorkBudget(SolverLimits()))


def test_subset_work_limit_stops_closure_without_returning_partial_results():
    with pytest.raises(LimitReached, match="Subset comparison limit"):
        derive_subsets((Constraint((A, B), 1), Constraint((A, B, C), 1)),
                       WorkBudget(SolverLimits(max_subset_checks=0)))
