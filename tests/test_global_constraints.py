import pytest

from minesweeper.constraint_search import search_component, split_components
from minesweeper.constraints import Constraint, ConstraintConflict
from minesweeper.global_constraints import reconcile
from minesweeper.solver_limits import LimitReached, SolverLimits, WorkBudget


A, B, C, D, E, F, G = ((0, column) for column in range(7))
CHAIN = (Constraint((A, B), 1), Constraint((B, C), 1))


def evaluate(equations, unresolved, remaining_mines, limits=SolverLimits()):
    budget = WorkBudget(limits)
    results = tuple(search_component(component, budget) for component in split_components(equations))
    return reconcile(results, frozenset(unresolved), remaining_mines, budget)


def test_total_mine_count_forces_values_across_components():
    proof = evaluate(CHAIN + (Constraint((D, E), 1),), (A, B, C, D, E), 2)
    assert proof.supported_counts == ((1,), (1,))
    assert proof.outside_counts == (0,)
    assert proof.forced_cells() == ((A, C), (B,))


@pytest.mark.parametrize("remaining,counts,expected", [
    (1, ((1,),), ((A, C, D), (B,))),
    (3, ((2,),), ((B,), (A, C, D))),
    (2, ((1, 2),), ((), ())),
])
def test_global_reconciliation_accounts_for_unconstrained_cells(remaining, counts, expected):
    proof = evaluate(CHAIN, (A, B, C, D), remaining)
    assert proof.outside == (D,)
    assert proof.supported_counts == counts
    assert proof.outside_counts == ({1: (0,), 2: (0, 1), 3: (1,)}[remaining])
    assert proof.forced_cells() == expected


def test_multiple_feasible_global_allocations_do_not_force_a_guess():
    equations = CHAIN + (Constraint((D, E), 1), Constraint((E, F), 1))
    proof = evaluate(equations, (A, B, C, D, E, F, G), 3)
    assert proof.supported_counts == ((1, 2), (1, 2))
    assert proof.outside_counts == (0, 1)
    assert proof.forced_cells() == ((), ())


def test_zero_remaining_mines_proves_all_unconstrained_cells_safe():
    proof = evaluate((), (A, B), 0)
    assert proof.forced_cells() == ((A, B), ())


def test_globally_inconsistent_system_has_locally_feasible_components():
    with pytest.raises(ConstraintConflict, match="No feasible allocation"):
        evaluate(CHAIN + (Constraint((D, E), 1),), (A, B, C, D, E), 1)


def test_global_reasoning_skips_incomplete_component_counts():
    with pytest.raises(LimitReached, match="Search node limit"):
        evaluate(CHAIN, (A, B, C, D), 1, SolverLimits(max_search_nodes=2))


def test_global_work_limit_prevents_partial_feasibility_claims():
    with pytest.raises(LimitReached, match="Global feasibility work limit"):
        evaluate(CHAIN, (A, B, C, D), 1, SolverLimits(max_global_work=1))
