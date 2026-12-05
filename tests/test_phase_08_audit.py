"""Exercise the reusable baseline oracles against production entry points."""

from dataclasses import replace
from random import Random

import pytest

from benchmarks.phase_08_audit import alternate_play, exact_state_sweep
from benchmarks.phase_08_reference import consistent_layouts, coordinates, engine_sweep, forced_values
from minesweeper import Board, BoardConfig, Game
from minesweeper.advanced_solver import SolverCapability, analyze
from minesweeper.generation_diagnostics import describe_ambiguity
from minesweeper.hints import HintOptions, HintStatus, find_hint
from minesweeper.proof_checker import ProofChecker, ProofError
from minesweeper.solver import Deduction, DeductionTechnique, SolverView
from minesweeper.solver_limits import SolverLimits
from minesweeper.solver_session import SolverResult, SolverStatus, solve


def line_view(columns, mines, clues, flags=()):
    cells = frozenset(coordinates(1, columns))
    return SolverView(BoardConfig(1, columns, mines), clues, cells - clues.keys(), frozenset(flags))


def test_reusable_phase_one_engine_sweep_restores_the_original_matrix():
    counts = engine_sweep()
    assert counts == {"layouts_and_wins": 3600, "losses": 2362, "blocked_floods": 2060}


@pytest.mark.parametrize("rows,columns,confirmed,positions", [
    (2, 3, True, 1830),
    (3, 3, False, 10479),
])
def test_exhaustive_full_global_forced_sets_and_verified_batches(rows, columns, confirmed, positions):
    report = exact_state_sweep(rows, columns, confirmations=confirmed)
    assert report["complete_global"] == positions
    assert report["ambiguous"] + report["proof_batches"] == positions
    assert report["forced_safe"] and report["forced_mines"]


def test_exact_reference_distinguishes_contradiction_cutoff_and_ambiguity():
    contradiction = line_view(8, 1, {(0, 1): 1, (0, 6): 1})
    ambiguous = line_view(6, 2, {(0, 1): 1, (0, 4): 1})
    assert not consistent_layouts(coordinates(1, 8), 1, contradiction.revealed)
    assert analyze(contradiction).result.contradiction
    layouts = consistent_layouts(coordinates(1, 6), 2, ambiguous.revealed)
    assert len(layouts) == 4 and forced_values(ambiguous.hidden, layouts) == (frozenset(), frozenset())
    stopped = analyze(ambiguous, limits=SolverLimits(max_search_nodes=1))
    assert stopped.limit and stopped.ambiguity_proof is None and not stopped.ambiguous
    assert find_hint(ambiguous, HintOptions(inference=SolverLimits(max_search_nodes=1))).status is HintStatus.LIMIT_REACHED
    complete = analyze(ambiguous)
    proof = complete.ambiguity_proof
    ProofChecker(SolverLimits()).verify_ambiguity(ambiguous, proof)
    details = describe_ambiguity(SolverResult(SolverStatus.AMBIGUOUS, ambiguity_proof=proof))
    assert len(details.exact_fifty_fifty_pairs) == 2
    for pair in details.exact_fifty_fifty_pairs:
        assert [sum(cell in layout for layout in layouts) for cell in pair] == [2, 2]


def test_a_true_but_unsupported_global_claim_fails_independent_verification():
    view = line_view(3, 1, {(0, 1): 1})
    layouts = consistent_layouts(coordinates(1, 3), 1, view.revealed)
    target = (0, 0)
    assert any(target in layout for layout in layouts) and any(target not in layout for layout in layouts)
    proof = analyze(view).ambiguity_proof
    forged = Deduction(DeductionTechnique.GLOBAL, None, None, (), tuple(sorted(view.hidden)), 1,
                       (target,), (), "True on one of two layouts.", proof)
    with pytest.raises(ProofError, match="feasible opposite"):
        ProofChecker(SolverLimits()).verify_batch(view, (forged,), SolverCapability.GLOBAL)


def test_wrong_and_collectively_impossible_flags_match_visible_reference():
    view = line_view(6, 2, {(0, 1): 1, (0, 3): 1}, ((0, 0), (0, 5)))
    layouts = consistent_layouts(coordinates(1, 6), 2, view.revealed)
    assert all(any(flag in layout for layout in layouts) for flag in view.flags)
    assert not any(view.flags <= layout for layout in layouts)
    result = find_hint(view)
    assert result.status is HintStatus.CONTRADICTORY_ASSUMPTIONS and result.hint is None
    for flag in view.flags:
        single = replace(view, flags=frozenset({flag}))
        assert not ProofChecker(SolverLimits()).flags_contradict(single)


def test_verified_expert_can_follow_a_different_safe_path_with_a_wrong_flag():
    config, first = BoardConfig(5, 5, 5), (2, 2)
    layout = Board.generate(config, first, Random(31))
    initial = Game.from_layout(layout, first)
    trace = solve(initial.restart(), SolverCapability.GLOBAL)
    assert trace.status is SolverStatus.SOLVED
    result = alternate_play(layout, first, initial_flags=frozenset({(0, 2)}))
    first_trace_reveal = next(min(record.safe_cells) for record in trace.deductions if record.safe_cells)
    assert result["outcome"] == "WON" and result["removed_flags"] == 1
    assert result["actions"][0] != first_trace_reveal
