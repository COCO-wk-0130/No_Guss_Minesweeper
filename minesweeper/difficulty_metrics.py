"""Measurements of the proof batches exposed by the current solving policy."""

from collections import Counter
from dataclasses import dataclass

from .board import Position
from .constraints import Constraint
from .solver import DeductionTechnique
from .solver_session import SolverResult, SolverStatus


@dataclass(frozen=True, slots=True)
class DifficultyMetrics:
    deduction_rounds: int
    proof_records: int
    deductions_by_technique: tuple[tuple[DeductionTechnique, int], ...]
    distinct_safe_claims: int
    distinct_mine_claims: int
    advanced_deductions: int
    advanced_ratio: float
    max_component_size: int
    max_subset_depth: int
    csp_deductions: int
    global_deductions: int
    safe_choices_by_round: tuple[int, ...]
    mine_choices_by_round: tuple[int, ...]
    forced_moves_by_round: tuple[int, ...]
    single_forced_move_rounds: int
    single_safe_choice_rounds: int
    mine_only_rounds: int
    search_nodes: int
    feasible_assignments_examined: int
    components_evaluated: int
    completed_components: int


def _derivation_depth(root: Constraint, depths: dict[int, int]) -> int:
    pending = [(root, False)]
    while pending:
        equation, visited = pending.pop()
        key = id(equation)
        if key in depths:
            continue
        if equation.parents is None:
            depths[key] = 0
        elif visited:
            depths[key] = 1 + max(depths[id(parent)] for parent in equation.parents)
        else:
            pending.append((equation, True))
            pending.extend((parent, False) for parent in equation.parents)
    return depths[id(root)]


def measure_trace(result: SolverResult) -> DifficultyMetrics:
    """Count proof records separately from distinct cell-value claims."""
    counts: Counter[DeductionTechnique] = Counter()
    all_safe: set[Position] = set()
    all_mines: set[Position] = set()
    safe_choices, mine_choices = [], []
    depths: dict[int, int] = {}
    max_depth = 0
    for batch in result.rounds:
        safe = {cell for proof in batch for cell in proof.safe_cells}
        mines = {cell for proof in batch for cell in proof.mine_cells}
        safe_choices.append(len(safe))
        mine_choices.append(len(mines))
        all_safe.update(safe)
        all_mines.update(mines)
        for proof in batch:
            counts[proof.technique] += 1
            if proof.technique is DeductionTechnique.SUBSET and isinstance(proof.evidence, Constraint):
                max_depth = max(max_depth, _derivation_depth(proof.evidence, depths))

    if result.status in (SolverStatus.STALLED, SolverStatus.AMBIGUOUS):
        safe_choices.append(0)
        mine_choices.append(0)
    forced = tuple(safe + mines for safe, mines in zip(safe_choices, mine_choices))
    total = sum(counts.values())
    csp, global_count = counts[DeductionTechnique.CSP], counts[DeductionTechnique.GLOBAL]
    advanced = counts[DeductionTechnique.SUBSET] + csp + global_count
    components = result.component_results
    return DifficultyMetrics(
        deduction_rounds=len(result.rounds), proof_records=total,
        deductions_by_technique=tuple((technique, counts[technique]) for technique in DeductionTechnique),
        distinct_safe_claims=len(all_safe), distinct_mine_claims=len(all_mines),
        advanced_deductions=advanced, advanced_ratio=advanced / total if total else 0.0,
        max_component_size=max((len(item.component.variables) for item in components), default=0),
        max_subset_depth=max_depth, csp_deductions=csp, global_deductions=global_count,
        safe_choices_by_round=tuple(safe_choices), mine_choices_by_round=tuple(mine_choices),
        forced_moves_by_round=forced, single_forced_move_rounds=forced.count(1),
        single_safe_choice_rounds=safe_choices.count(1),
        mine_only_rounds=sum(safe == 0 and mines > 0 for safe, mines in zip(safe_choices, mine_choices)),
        search_nodes=sum(item.nodes for item in components),
        feasible_assignments_examined=sum(item.assignments_examined for item in components),
        components_evaluated=len(components), completed_components=sum(item.completed for item in components),
    )
