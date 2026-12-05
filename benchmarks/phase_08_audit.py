"""Compare the solver, proof checker, and real gameplay against separate oracles."""

from dataclasses import asdict
from time import perf_counter

from benchmarks.phase_08_reference import clue_states, coordinates, forced_values
from minesweeper import Board, Game, GameState, Position
from minesweeper.advanced_solver import SolverCapability, analyze
from minesweeper.board import BoardConfig
from minesweeper.constraint_search import search_component, split_components
from minesweeper.constraints import constraints_from_view
from minesweeper.generation_diagnostics import DiagnosticLimits, describe_ambiguity
from minesweeper.global_constraints import reconcile
from minesweeper.hints import HintOptions, HintStatus, find_hint, verify_hint
from minesweeper.proof_checker import ProofChecker
from minesweeper.solver import SolverView
from minesweeper.solver_limits import SolverLimits, WorkBudget
from minesweeper.solver_session import SolverResult, SolverStatus, view_from_game


class AuditFailure(RuntimeError):
    def __init__(self, detail: str, view: SolverView, evidence=None) -> None:
        super().__init__(detail)
        self.snapshot = {
            "config": asdict(view.config), "revealed": sorted(view.revealed.items()),
            "confirmed_mines": sorted(view.confirmed_mines), "flags": sorted(view.flags),
            "hidden": sorted(view.hidden), "evidence": repr(evidence),
        }


def require(condition: bool, message: str, view: SolverView, evidence=None) -> None:
    if not condition:
        raise AuditFailure(message, view, evidence)


def exact_state_sweep(rows: int, columns: int, *, confirmations: bool = False) -> dict:
    """Compare every forced variable, including those skipped by round escalation."""
    started = perf_counter()
    cells = frozenset(coordinates(rows, columns))
    report = dict(rows=rows, columns=columns, confirmations=int(confirmations), layout_state_pairs=0,
                  positions=0, forced_safe=0, forced_mines=0, ambiguous=0,
                  fifty_fifty_pairs=0, proof_batches=0, complete_global=0)
    for count, clues, confirmed, layouts in clue_states(rows, columns, include_confirmations=confirmations):
        report["layout_state_pairs"] += len(layouts)
        if not clues or len(cells) - len(clues) == count:
            continue
        report["positions"] += 1
        view = SolverView(BoardConfig(rows, columns, count), clues, cells - clues.keys(), confirmed_mines=confirmed)
        unresolved = view.hidden - confirmed
        expected_safe, expected_mines = forced_values(unresolved, layouts)
        report["forced_safe"] += len(expected_safe)
        report["forced_mines"] += len(expected_mines)

        budget = WorkBudget(SolverLimits())
        components = tuple(search_component(item, budget)
                           for item in split_components(constraints_from_view(view)))
        proof = reconcile(components, unresolved, count - len(confirmed), budget)
        safe, mines = proof.forced_cells()
        require(set(safe) == expected_safe and set(mines) == expected_mines,
                "Exact GLOBAL forced-set completeness mismatch.", view, proof)
        report["complete_global"] += 1

        observed = analyze(view)
        require(not observed.limit and not observed.result.contradiction,
                "A small feasible view was stopped or rejected.", view, observed)
        checker = ProofChecker(SolverLimits())
        if expected_safe or expected_mines:
            require(bool(observed.result.deductions) and not observed.ambiguous,
                    "A feasible view with forced values returned no move.", view, observed)
            actual_safe, actual_mines = checker.verify_batch(view, observed.result.deductions, SolverCapability.GLOBAL)
            require(actual_safe <= expected_safe and actual_mines <= expected_mines,
                    "A verified batch claimed a value with a feasible opposite.", view, observed)
            report["proof_batches"] += 1
        else:
            require(observed.ambiguous and observed.ambiguity_proof is not None,
                    "A complete GLOBAL round did not establish ambiguity.", view, observed)
            checker.verify_ambiguity(view, observed.ambiguity_proof)
            result = SolverResult(SolverStatus.AMBIGUOUS, ambiguity_proof=observed.ambiguity_proof)
            details = describe_ambiguity(result)
            report["ambiguous"] += 1
            for left, right in details.exact_fifty_fifty_pairs:
                left_only = sum(left in layout and right not in layout for layout in layouts)
                right_only = sum(right in layout and left not in layout for layout in layouts)
                require(2 * left_only == 2 * right_only == len(layouts),
                        "An exact 50/50 label has unequal or nonexclusive outcomes.", view, details)
                report["fifty_fifty_pairs"] += 1
    report["seconds"] = perf_counter() - started
    return report


def check_hint_on_layout(view: SolverView, layout: Board, result) -> None:
    if result.hint is None:
        return
    verify_hint(view, result.hint.steps)
    for record in result.hint.steps:
        require(layout.mines.isdisjoint(record.safe_cells) and set(record.mine_cells) <= layout.mines,
                "A verified hint disagrees with the layout.", view, record)


def alternate_play(
    layout: Board, opening: Position, *, initial_flags: frozenset[Position] = frozenset(),
) -> dict:
    """Play one reverse-order reveal per round using fresh visible-state proofs."""
    started = perf_counter()
    game = Game.from_layout(layout, opening, initial_flags=initial_flags)
    start_view = view_from_game(game)
    total_safe = len(start_view.revealed) + len(start_view.hidden) - layout.config.mine_count
    late_at = total_safe - (total_safe - len(start_view.revealed)) * 0.20
    confirmed: set[Position] = set()
    actions: list[Position] = []
    hint = None
    removed_flags = 0
    rounds = 0
    status = "WON"
    while game.state is GameState.ACTIVE:
        view = view_from_game(game, confirmed)
        if hint is None and len(view.revealed) >= late_at:
            options = HintOptions(inference=SolverLimits(), verification=SolverLimits(),
                                  flags=SolverLimits(max_search_nodes=4_000, max_global_work=8_000))
            hint = find_hint(view, options)
            check_hint_on_layout(view, layout, hint)
            require(not hint.proven_ambiguity and hint.status is not HintStatus.INTERNAL_ERROR,
                    "Unexpected late hint outcome on a verified board.", view, hint)

        result = analyze(view)
        if result.limit:
            status = "LIMIT_REACHED"
            break
        require(not result.ambiguous and bool(result.result.deductions) and not result.result.contradiction,
                "Complete inference stalled or contradicted a verified board during alternate play.", view, result)
        safe, mined = ProofChecker(SolverLimits()).verify_batch(view, result.result.deductions, SolverCapability.GLOBAL)
        for cell in sorted(mined):
            game.flag(cell)
        confirmed.update(mined)
        if safe:
            choice = max(safe)
            removed_flags += int(game.unflag(choice))
            opened = game.reveal(choice)
            require(bool(opened) and game.state is not GameState.LOST,
                    "Alternate path could not safely apply a verified deduction.", view, result)
            actions.append(choice)
        rounds += 1
        require(rounds <= layout.config.rows * layout.config.columns,
                "Alternate play did not make bounded progress.", view, result)
    restarted = game.restart()
    require(restarted._board is layout and view_from_game(restarted) == start_view,
            "Restart changed the layout or opening view.", start_view)
    return {
        "outcome": status, "rounds": rounds, "actions": actions, "removed_flags": removed_flags,
        "late_hint": hint.status.name if hint else "",
        "late_technique": hint.hint.technique.name if hint and hint.hint else "",
        "seconds": perf_counter() - started,
    }
