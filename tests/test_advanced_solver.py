from itertools import combinations, product

import pytest

from minesweeper import Board, BoardConfig, Cell, CellState, Game
from minesweeper.advanced_solver import SolverCapability, analyze
from minesweeper.constraint_search import ComponentProof, search_component, split_components
from minesweeper.constraints import Constraint, ConstraintConflict, constraints_from_view
from minesweeper.global_constraints import GlobalProof, reconcile
from minesweeper.solver import DeductionTechnique, SolverView, deduce
from minesweeper.solver_limits import SolverLimits, WorkBudget
from minesweeper.solver_session import SolverStatus, solve, view_from_game


def adjacent(first, second):
    return max(abs(first[0] - second[0]), abs(first[1] - second[1])) == 1


def reference_layouts(view):
    confirmed = view.confirmed_mines
    unknown = view.hidden - confirmed
    return [
        confirmed.union(extra)
        for extra in combinations(sorted(unknown), view.config.mine_count - len(confirmed))
        if all(sum(adjacent(source, cell) for cell in (*confirmed, *extra)) == clue
               for source, clue in view.revealed.items())
    ]


def check_equation(equation, view):
    if equation.parents is not None:
        larger, smaller = equation.parents
        assert set(smaller.variables) < set(larger.variables)
        assert set(equation.variables) == set(larger.variables) - set(smaller.variables)
        assert equation.mine_count == larger.mine_count - smaller.mine_count
        check_equation(larger, view)
        check_equation(smaller, view)
    else:
        assert equation.clues
        for evidence in equation.clues:
            assert evidence.clue == view.revealed[evidence.source]
            assert set(evidence.confirmed_mines) == {cell for cell in view.confirmed_mines
                                                     if adjacent(cell, evidence.source)}
            assert set(equation.variables) == {cell for cell in view.hidden - view.confirmed_mines
                                               if adjacent(cell, evidence.source)}
            assert equation.mine_count == evidence.clue - len(evidence.confirmed_mines)


def verify_trace(game, result):
    confirmed = set()
    for records in result.rounds:
        view = view_from_game(game, confirmed)
        legal = reference_layouts(view)
        assert legal
        safe = {cell for record in records for cell in record.safe_cells}
        mined = {cell for record in records for cell in record.mine_cells}
        assert all(safe.isdisjoint(layout) and mined <= layout for layout in legal)
        for record in records:
            evidence = record.evidence
            if isinstance(evidence, Constraint):
                check_equation(evidence, view)
            elif isinstance(evidence, ComponentProof):
                for equation in evidence.component.constraints:
                    check_equation(equation, view)
                assert evidence.forced_cells() == (record.safe_cells, record.mine_cells)
            elif isinstance(evidence, GlobalProof):
                for proof in evidence.components:
                    for equation in proof.component.constraints:
                        check_equation(equation, view)
                assert evidence.forced_cells() == (record.safe_cells, record.mine_cells)
        confirmed.update(mined)
        for cell in sorted(safe):
            if cell in view.flags:
                game.unflag(cell)
            game.reveal(cell)


LAYOUTS = (
    (SolverCapability.BASIC, DeductionTechnique.GUARANTEED_MINES, ((0, 1), (0, 2), (1, 0), (4, 3), (4, 4))),
    (SolverCapability.SUBSET, DeductionTechnique.SUBSET, ((0, 0), (0, 2), (0, 4), (2, 0), (4, 1))),
    (SolverCapability.CSP, DeductionTechnique.CSP, ((0, 2), (0, 3), (1, 0), (1, 4), (2, 0))),
    (SolverCapability.GLOBAL, DeductionTechnique.GLOBAL, ((0, 0), (0, 1), (1, 4), (2, 0), (4, 1))),
)


def fixed_game(monkeypatch, config, mines, start, flag=None):
    layout = Board(config, frozenset(mines))
    monkeypatch.setattr(Board, "generate", staticmethod(lambda config, first, rng: layout))
    game = Game(config)
    if flag is not None:
        game.flag(flag)
    game.reveal(start)
    return game


@pytest.mark.parametrize("capability,technique,mines", LAYOUTS)
def test_each_capability_is_needed_for_a_layout_and_its_trace_can_be_replayed(
    monkeypatch, capability, technique, mines,
):
    config = BoardConfig(5, 5, 5)

    def game():
        return fixed_game(monkeypatch, config, mines, (2, 2))

    for weaker in SolverCapability:
        if weaker < capability:
            assert solve(game(), weaker).status is SolverStatus.STALLED
    result = solve(game(), capability)
    assert result.status is SolverStatus.SOLVED
    assert result == solve(game(), capability)
    assert any(record.technique is technique for record in result.deductions)
    assert len(result.rounds) <= config.rows * config.columns
    verify_trace(game(), result)


def test_csp_restarts_basic_after_success_and_can_fall_back_from_bounded_subset_work(monkeypatch):
    game = fixed_game(monkeypatch, BoardConfig(5, 5, 5), LAYOUTS[2][2], (2, 2))
    result = solve(game, SolverCapability.CSP, limits=SolverLimits(max_subset_checks=0))
    assert result.status is SolverStatus.SOLVED
    techniques = [batch[0].technique for batch in result.rounds]
    assert techniques[techniques.index(DeductionTechnique.CSP) + 1] is DeductionTechnique.GUARANTEED_SAFE


def test_global_can_reveal_a_proven_safe_flag_and_preserve_flood_fill(monkeypatch):
    game = fixed_game(monkeypatch, BoardConfig(5, 5, 5), LAYOUTS[3][2], (2, 2), flag=(2, 3))
    assert game.cell_at((2, 3)).state is CellState.FLAGGED
    result = solve(game, SolverCapability.GLOBAL)
    assert result.status is SolverStatus.SOLVED
    assert game.cell_at((2, 3)).state is CellState.REVEALED
    assert any((2, 3) in deduction.safe_cells for deduction in result.deductions)


@pytest.mark.parametrize("capability,status,limits", [
    (SolverCapability.BASIC, SolverStatus.STALLED, SolverLimits()),
    (SolverCapability.CSP, SolverStatus.STALLED, SolverLimits()),
    (SolverCapability.GLOBAL, SolverStatus.AMBIGUOUS, SolverLimits()),
    (SolverCapability.GLOBAL, SolverStatus.LIMIT_REACHED, SolverLimits(max_search_nodes=2)),
    (SolverCapability.GLOBAL, SolverStatus.LIMIT_REACHED, SolverLimits(max_component_size=1)),
    (SolverCapability.GLOBAL, SolverStatus.LIMIT_REACHED, SolverLimits(max_global_work=0)),
    (SolverCapability.GLOBAL, SolverStatus.LIMIT_REACHED, SolverLimits(max_seconds=0)),
])
def test_ambiguous_flagged_view_distinguishes_stall_exact_ambiguity_and_limits(
    monkeypatch, capability, status, limits,
):
    results = []
    for mine in (0, 0), (0, 2):
        game = fixed_game(monkeypatch, BoardConfig(1, 3, 1), (mine,), (0, 1), flag=(0, 0))
        before = view_from_game(game)
        result = solve(game, capability, limits=limits)
        assert result.status is status
        assert bool(result.limit) == (status is SolverStatus.LIMIT_REACHED)
        assert not result.deductions
        assert view_from_game(game) == before
        results.append(result)
    assert results[0] == results[1]


def test_limit_on_subset_work_is_identified_before_any_moves():
    config = BoardConfig(1, 5, 2)
    view = SolverView(config, {(0, 1): 1, (0, 3): 1}, frozenset({(0, 0), (0, 2), (0, 4)}))
    result = analyze(view, SolverCapability.SUBSET, limits=SolverLimits(max_subset_checks=0))
    assert result.limit and "Subset" in result.limit
    assert not result.result.deductions


def test_global_inconsistent_snapshot_is_rejected_before_mutating_game(monkeypatch):
    config = BoardConfig(1, 8, 1)
    game = fixed_game(monkeypatch, config, ((0, 0),), (0, 1))
    clues = {(0, 1), (0, 6)}
    monkeypatch.setattr(game, "cell_at", lambda cell: Cell(CellState.REVEALED, 1) if cell in clues
                        else Cell(CellState.HIDDEN))
    monkeypatch.setattr(game, "reveal", lambda _: pytest.fail("unexpected reveal"))
    monkeypatch.setattr(game, "unflag", lambda _: pytest.fail("unexpected unflag"))
    result = solve(game, SolverCapability.GLOBAL)
    assert result.status is SolverStatus.INCONSISTENT
    assert result.contradiction and "No feasible allocation" in result.contradiction
    assert not result.deductions


def test_advanced_inference_rejects_live_game_and_layout_inputs():
    config = BoardConfig(1, 2, 1)
    for live in Game(config), Board(config, frozenset({(0, 0)})):
        with pytest.raises(TypeError, match="requires a SolverView"):
            analyze(live)


def exact_forced(view):
    direct = deduce(view)
    if direct.contradiction:
        raise ConstraintConflict(direct.contradiction)
    budget = WorkBudget(SolverLimits())
    components = split_components(constraints_from_view(view))
    results = tuple(search_component(component, budget) for component in components)
    proof = reconcile(results, view.hidden - view.confirmed_mines,
                      view.config.mine_count - len(view.confirmed_mines), budget)
    return tuple(map(set, proof.forced_cells()))


def test_exact_global_completeness_on_every_compatible_two_by_three_snapshot():
    cells = tuple(product(range(2), range(3)))
    states = {}
    for markings in product(range(4), repeat=len(cells)):
        mines = frozenset(cell for cell, marking in zip(cells, markings) if marking >= 2)
        if len(mines) == len(cells):
            continue
        confirmed = frozenset(cell for cell, marking in zip(cells, markings) if marking == 3)
        clues = tuple((cell, sum(adjacent(cell, mine) for mine in mines))
                      for cell, marking in zip(cells, markings) if marking == 1)
        states.setdefault((len(mines), clues, confirmed), []).append(mines)

    for (mine_count, clues, confirmed), arrangements in states.items():
        revealed = dict(clues)
        hidden = frozenset(cells) - revealed.keys()
        view = SolverView(BoardConfig(2, 3, mine_count), revealed, hidden, confirmed_mines=confirmed)
        all_mines = frozenset.intersection(*arrangements)
        any_mines = frozenset.union(*arrangements)
        assert exact_forced(view) == (hidden - any_mines, all_mines - confirmed)
        if revealed:
            for capability in SolverCapability:
                result = analyze(view, capability)
                assert not result.result.contradiction and not result.limit
                assert result.result.safe_cells <= hidden - any_mines
                assert result.result.mine_cells <= all_mines - confirmed
                if result.ambiguous:
                    assert len(arrangements) > 1
                    assert not (hidden - any_mines or all_mines - confirmed)
    assert sum(map(len, states.values())) == 4032


def test_exact_checks_agree_with_reference_on_all_thin_board_clue_combinations():
    cells = tuple(product(range(1), range(4)))
    cases = incompatible = 0
    for levels in product(range(-1, 3), repeat=len(cells)):
        revealed = {cell: clue for cell, clue in zip(cells, levels) if clue != -1}
        hidden = frozenset(cells) - revealed.keys()
        for mine_count in range(min(len(hidden) + 1, len(cells))):
            cases += 1
            view = SolverView(BoardConfig(1, 4, mine_count), revealed, hidden)
            layouts = reference_layouts(view)
            if not layouts:
                incompatible += 1
                with pytest.raises(ConstraintConflict):
                    exact_forced(view)
            else:
                assert exact_forced(view) == (hidden - frozenset.union(*layouts), frozenset.intersection(*layouts))
    assert cases == 511 and incompatible > 0
