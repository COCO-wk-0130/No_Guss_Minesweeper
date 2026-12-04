import pytest

from minesweeper.constraint_search import search_component, split_components
from minesweeper.constraints import Constraint
from minesweeper.solver_limits import SolverLimits, WorkBudget


A, B, C, D, E = ((0, column) for column in range(5))


def evaluate(*equations, limits=SolverLimits()):
    component, = split_components(equations)
    return search_component(component, WorkBudget(limits))


def test_split_components_connects_transitive_neighbors_and_separates_islands():
    equations = Constraint((A, B), 1), Constraint((D, E), 1), Constraint((B, C), 1)
    left, right = split_components(equations)
    assert left.variables == (A, B, C) and left.constraints == (equations[0], equations[2])
    assert right.variables == (D, E) and right.constraints == (equations[1],)
    assert split_components(()) == ()


def test_propagation_finds_a_unique_assignment_without_branching():
    result = evaluate(Constraint((A, B), 1), Constraint((B, C), 1), Constraint((A, C), 0))
    assert result.completed and result.assignments_examined == result.nodes == 1
    assert result.proof.forced_cells() == ((A, C), (B,))


def test_multiple_assignments_can_force_a_variable_and_have_correct_masks():
    result = evaluate(Constraint((A, B), 1), Constraint((A, B, C), 1))
    assert result.completed and result.assignments_examined == 2
    assert result.proof.forced_cells() == ((C,), ())
    layer, = result.proof.by_count
    assert (layer.mine_count, layer.assignments, layer.safe_mask, layer.mine_mask) == (1, 2, 0b111, 0b011)


def test_exact_search_aggregates_feasible_values_conditioned_on_mine_count():
    equations = Constraint((A, B), 1), Constraint((B, C), 1)
    result = evaluate(*equations)
    assert result == evaluate(*equations)
    assert result.proof.forced_cells() == ((), ())
    assert tuple(layer.mine_count for layer in result.proof.by_count) == (1, 2)
    assert result.proof.forced_cells((1,)) == ((A, C), (B,))
    assert result.proof.forced_cells((2,)) == ((B,), (A, C))


def test_exhausted_contradictory_component_has_zero_assignments():
    result = evaluate(Constraint((A, B), 1), Constraint((B, C), 1), Constraint((A, C), 1))
    assert result.completed and not result.proof.by_count
    assert result.nodes == 3 and result.assignments_examined == 0


@pytest.mark.parametrize("limits,assignments", [
    (SolverLimits(max_component_size=1), 0),
    (SolverLimits(max_search_nodes=2), 1),
    (SolverLimits(max_seconds=0), 0),
])
def test_incomplete_search_hides_all_partial_value_information(limits, assignments):
    result = evaluate(Constraint((A, B), 1), limits=limits)
    assert not result.completed and result.proof is None and result.limit
    assert result.assignments_examined == assignments
