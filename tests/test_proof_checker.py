from dataclasses import replace
from itertools import product

import pytest

from minesweeper import Board, BoardConfig, Game
from minesweeper import advanced_solver, solution_trace
from minesweeper.advanced_solver import SolverCapability, analyze
from minesweeper.proof_checker import ProofChecker, ProofError, _Component, _enumerate
from minesweeper.solution_trace import TraceVerificationError, invalid_claim_count, verify_trace
from minesweeper.solver import Deduction, DeductionTechnique, SolverView
from minesweeper.solver_limits import LimitReached, SolverLimits, WorkBudget
from minesweeper.solver_session import SolverStatus, solve


BOARD = BoardConfig(5, 5, 5)
START = (2, 2)
LAYOUTS = (
    (DeductionTechnique.SUBSET, ((0, 0), (0, 2), (0, 4), (2, 0), (4, 1))),
    (DeductionTechnique.CSP, ((0, 2), (0, 3), (1, 0), (1, 4), (2, 0))),
    (DeductionTechnique.GLOBAL, ((0, 0), (0, 1), (1, 4), (2, 0), (4, 1))),
)


def tamper_evidence(record):
    evidence = record.evidence
    if record.technique is DeductionTechnique.SUBSET:
        larger, smaller = evidence.parents
        return replace(record, evidence=replace(evidence, parents=(smaller, larger)))
    if record.technique is DeductionTechnique.CSP:
        layer, *other = evidence.by_count
        return replace(record, evidence=replace(evidence, by_count=(replace(layer, assignments=0), *other)))
    return replace(record, evidence=replace(evidence, outside_counts=()))


@pytest.mark.parametrize("technique,mines", LAYOUTS)
def test_independent_replay_verifies_evidence_without_calling_the_production_solver(monkeypatch, technique, mines):
    layout = Board(BOARD, frozenset(mines))
    result = solve(Game.from_layout(layout, START), SolverCapability.GLOBAL)
    assert result.status is SolverStatus.SOLVED

    def fail(*args, **kwargs):
        pytest.fail("the independent verifier invoked the production solver")

    monkeypatch.setattr(advanced_solver, "_analyze_round", fail)
    monkeypatch.setattr(solution_trace, "_analyze_round", fail, raising=False)
    verify_trace(layout, START, result.rounds)
    trace = list(result.rounds)
    for index, round_proofs in enumerate(trace):
        for offset, proof in enumerate(round_proofs):
            if proof.technique is technique:
                trace[index] = (*round_proofs[:offset], tamper_evidence(proof), *round_proofs[offset + 1:])
                assert invalid_claim_count(layout, tuple(trace)) == 0
                with pytest.raises(TraceVerificationError, match="visible-state proof check"):
                    verify_trace(layout, START, tuple(trace))
                return
    pytest.fail("fixture did not use the selected proof technique")


def test_a_correct_guess_from_an_ambiguous_first_reveal_is_rejected():
    layout = Board(BoardConfig(1, 3, 1), frozenset({(0, 2)}))
    guess = Deduction(DeductionTechnique.GUARANTEED_SAFE, (0, 1), 1, (), ((0, 0), (0, 2)),
                      1, ((0, 0),), (), "A correct guess cannot act as proof.")
    trace = ((guess,),)
    assert invalid_claim_count(layout, trace) == 0
    with pytest.raises(TraceVerificationError, match="feasible opposite"):
        verify_trace(layout, (0, 1), trace)


def test_csp_rejects_a_feasible_opposite_even_when_exact_summaries_are_correct():
    view = SolverView(BoardConfig(1, 3, 1), {(0, 1): 1}, frozenset({(0, 0), (0, 2)}))
    proof = analyze(view).ambiguity_proof.components[0]
    claim = Deduction(DeductionTechnique.CSP, None, None, (), proof.component.variables,
                      None, ((0, 0),), (), "Unsupported opposite.", proof)
    with pytest.raises(ProofError, match="feasible opposite"):
        ProofChecker(SolverLimits()).verify_batch(view, (claim,), SolverCapability.CSP)


def test_global_rejects_a_feasible_opposite_even_when_exact_summaries_are_correct():
    view = SolverView(BoardConfig(1, 3, 1), {(0, 1): 1}, frozenset({(0, 0), (0, 2)}))
    proof = analyze(view).ambiguity_proof
    claim = Deduction(DeductionTechnique.GLOBAL, None, None, (), ((0, 0), (0, 2)), 1,
                      ((0, 0),), (), "Unsupported opposite.", proof)
    with pytest.raises(ProofError, match="feasible opposite"):
        ProofChecker(SolverLimits()).verify_batch(view, (claim,), SolverCapability.GLOBAL)


def test_exhausted_verifier_cannot_certify_a_trace():
    layout = Board(BOARD, frozenset(LAYOUTS[1][1]))
    result = solve(Game.from_layout(layout, START), SolverCapability.CSP)
    assert result.status is SolverStatus.SOLVED
    with pytest.raises(LimitReached, match="Search node limit"):
        verify_trace(layout, START, result.rounds, SolverCapability.CSP, limits=SolverLimits(max_search_nodes=0))


def test_component_support_matches_brute_force_for_every_small_equation_system():
    cells = tuple((0, index) for index in range(4))
    groups = tuple(frozenset(cells[index] for index in indexes) for indexes in ((0, 1), (1, 2), (0, 2, 3)))
    for rhs in product(*(range(len(group) + 1) for group in groups)):
        expected = {}
        for bits in product((False, True), repeat=len(cells)):
            mines = {cell for cell, mined in zip(cells, bits) if mined}
            if any(len(mines & group) != count for group, count in zip(groups, rhs)):
                continue
            mine_total = len(mines)
            zero_mask = sum(2 ** index for index, cell in enumerate(cells) if cell not in mines)
            one_mask = sum(2 ** index for index, cell in enumerate(cells) if cell in mines)
            zeros, ones, matches = expected.get(mine_total, (0, 0, 0))
            expected[mine_total] = zeros | zero_mask, ones | one_mask, matches + 1
        assert _enumerate(_Component(cells, frozenset(zip(groups, rhs))), WorkBudget(SolverLimits())) == expected


def test_proof_checker_matches_brute_force_on_every_two_by_three_layout_and_clue_state():
    cells = tuple(product(range(2), range(3)))
    states = {}
    for markings in product(range(4), repeat=len(cells)):
        mines = frozenset(cell for cell, state in zip(cells, markings) if state >= 2)
        if len(mines) == len(cells):
            continue
        confirmed = frozenset(cell for cell, state in zip(cells, markings) if state == 3)
        clues = tuple((cell, sum(max(abs(cell[0] - mine[0]), abs(cell[1] - mine[1])) == 1
                                 for mine in mines))
                      for cell, state in zip(cells, markings) if state == 1)
        states.setdefault((len(mines), clues, confirmed), []).append(mines)
    assert sum(map(len, states.values())) == 4032
    checked = 0
    for (count, clues, confirmed), layouts in states.items():
        revealed = dict(clues)
        view = SolverView(BoardConfig(2, 3, count), revealed, frozenset(cells) - revealed.keys(),
                          confirmed_mines=confirmed)
        batch = analyze(view).result.deductions
        if batch:
            safe, mined = ProofChecker(SolverLimits()).verify_batch(view, batch, SolverCapability.GLOBAL)
            assert all(safe.isdisjoint(layout) and mined <= layout for layout in layouts)
            checked += 1
    assert checked > 0
