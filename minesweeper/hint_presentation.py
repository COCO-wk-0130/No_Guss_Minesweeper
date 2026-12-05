"""Render independently verified evidence as three progressive hint levels."""

from dataclasses import dataclass
from enum import IntEnum

from .advanced_solver import SolverCapability
from .board import Position
from .constraint_search import ComponentProof
from .constraints import Constraint
from .global_constraints import GlobalProof
from .hints import VerifiedHint, technique_for
from .solver import Deduction, SolverView


class HintLevel(IntEnum):
    HIGHLIGHT = 1
    EXPLAIN = 2
    ANSWER = 3


@dataclass(frozen=True, slots=True)
class HintPresentation:
    level: HintLevel
    text: str
    clues: frozenset[Position]
    area: frozenset[Position]
    safe: frozenset[Position] = frozenset()
    mines: frozenset[Position] = frozenset()


def _coordinate(cell: Position) -> str:
    return f"({cell[0] + 1}, {cell[1] + 1})"


def _coordinates(cells: tuple[Position, ...]) -> str:
    return ", ".join(map(_coordinate, cells))


def _count(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _equations(root: Constraint) -> list[Constraint]:
    """Order the distinct subset equations with supporting groups first."""
    result = []
    pending = [(root, False)]
    seen: set[int] = set()
    while pending:
        equation, ready = pending.pop()
        if id(equation) in seen:
            continue
        if ready or equation.parents is None:
            seen.add(id(equation))
            result.append(equation)
        else:
            larger, smaller = equation.parents
            pending.extend(((equation, True), (larger, False), (smaller, False)))
    return result


def _region(record: Deduction) -> tuple[set[Position], set[Position]]:
    evidence = record.evidence
    outside = ()
    if technique_for(record) is SolverCapability.BASIC:
        assert record.source is not None
        return {record.source}, set(record.unresolved) | set(record.confirmed_mines)
    if isinstance(evidence, Constraint):
        equations = _equations(evidence)
    elif isinstance(evidence, ComponentProof):
        equations = evidence.component.constraints
    elif isinstance(evidence, GlobalProof):
        equations = tuple(item for component in evidence.components for item in component.component.constraints)
        outside = evidence.outside
    else:
        raise ValueError("The deduction has no displayable evidence.")
    clues = {clue.source for equation in equations for clue in equation.clues}
    confirmed = {cell for equation in equations for clue in equation.clues for cell in clue.confirmed_mines}
    return clues, confirmed | set(outside) | {cell for equation in equations for cell in equation.variables}


def _subset_text(evidence: Constraint, answer: bool) -> str:
    assert evidence.parents is not None
    larger, smaller = evidence.parents
    intro = (f"One clue group covers {_count(len(larger.variables), 'cell')} and needs "
             f"{_count(larger.mine_count, 'mine')}. It contains the whole smaller group of "
             f"{_count(len(smaller.variables), 'cell')}, which needs {_count(smaller.mine_count, 'mine')}. "
             f"Subtract the shared group and its mines. That leaves {_count(evidence.mine_count, 'mine')} "
             f"for {_count(len(evidence.variables), 'cell')}.")
    if larger.parents is None and smaller.parents is None:
        large_clue, small_clue = larger.clues[0], smaller.clues[0]
        intro = (f"Compare the clue at {_coordinate(large_clue.source)} with the clue at "
                 f"{_coordinate(small_clue.source)}. " + intro)
    if not answer:
        return intro

    equations = _equations(evidence)
    numbers = {id(equation): index for index, equation in enumerate(equations, 1)}
    lines = []
    for equation in equations:
        number = numbers[id(equation)]
        if equation.parents is None:
            clue = equation.clues[0]
            source = f"Clue {clue.clue} at {_coordinate(clue.source)}"
            if clue.confirmed_mines:
                source += f" after counting {_count(len(clue.confirmed_mines), 'confirmed mine')}"
        else:
            large, small = equation.parents
            source = f"Group {numbers[id(large)]} minus group {numbers[id(small)]}"
        lines.append(f"Group {number}. {source} leaves {_count(equation.mine_count, 'mine')} "
                     f"among {_coordinates(equation.variables)}.")
    return intro + "\n" + "\n".join(lines)


def _global_text(evidence: GlobalProof, record: Deduction, answer: bool) -> str:
    text = (f"There are {_count(evidence.remaining_mines, 'mine')} left after counting any proven mines. "
            f"The numbered clues form {_count(len(evidence.components), 'independent region')}. "
            "Each region allows certain mine totals, and cells away from the clues can use only "
            "the mines left over after those regions are counted.")
    if not answer:
        return text + " Compare the possible regional totals with the whole-board total to rule out alternatives."

    targets = set(record.safe_cells) | set(record.mine_cells)
    details = []
    for component, counts in zip(evidence.components, evidence.supported_counts):
        cells = component.component.variables
        if targets.intersection(cells):
            local = ", ".join(str(layer.mine_count) for layer in component.by_count)
            supported = ", ".join(map(str, counts))
            details.append(f"The region containing {_coordinate(cells[0])} locally "
                           f"allows mine totals of {local}. The whole board allows {supported}.")
            safe_mask = sum(1 << i for i, cell in enumerate(cells) if cell in record.safe_cells)
            mine_mask = sum(1 << i for i, cell in enumerate(cells) if cell in record.mine_cells)
            opposite = ", ".join(str(layer.mine_count) for layer in component.by_count
                                 if layer.mine_mask & safe_mask or layer.safe_mask & mine_mask)
            if opposite:
                details.append(f"The marked cells can take an opposite value only at local totals of {opposite}.")
    if targets.intersection(evidence.outside):
        details.append(f"The cells away from the clues must share {_count(evidence.outside_counts[0], 'mine')} "
                       f"among {_count(len(evidence.outside), 'cell')}.")
    return " ".join((text, *details, "The opposite of each marked value would require a regional assignment "
                                     "that cannot be combined with the other regions to meet the total."))


def _explain(record: Deduction, answer: bool) -> str:
    evidence = record.evidence
    if technique_for(record) is SolverCapability.BASIC:
        assert record.source is not None and record.clue is not None and record.remaining_mines is not None
        text = (f"The {record.clue} clue at {_coordinate(record.source)} needs {_count(record.clue, 'mine')} "
                f"next to it. It already has {_count(len(record.confirmed_mines), 'confirmed mine')} "
                f"next to it, leaving {_count(record.remaining_mines, 'mine')} "
                f"for {_count(len(record.unresolved), 'hidden neighbor')}.")
        if answer:
            text += (" An extra mine would exceed the clue, so the remaining neighbors are safe."
                     if record.safe_cells else
                     " Every remaining neighbor must be a mine to reach the clue's count.")
        return text
    if isinstance(evidence, Constraint):
        text = _subset_text(evidence, answer)
        if answer:
            text += ("\nThe residual needs zero mines, so its cells are safe." if record.safe_cells else
                     "\nThe residual needs a mine in every remaining cell.")
        return text
    if isinstance(evidence, ComponentProof):
        arrangements = sum(layer.assignments for layer in evidence.by_count)
        text = (f"The marked clues constrain the same group of {_count(len(evidence.component.variables), 'hidden cell')}. "
                f"Checking them together gives {_count(arrangements, 'feasible arrangement')}.")
        if answer:
            counts = ", ".join(f"{_count(layer.assignments, 'arrangement')} with "
                               f"{_count(layer.mine_count, 'mine')}" for layer in evidence.by_count)
            return (text + f" The feasible totals give {counts}. "
                    "Changing any marked target to the opposite value leaves zero arrangements "
                    "that satisfy all the marked clues.")
        return text + " Look for a cell whose value agrees across every allowed arrangement."
    if isinstance(evidence, GlobalProof):
        return _global_text(evidence, record, answer)
    raise ValueError("The deduction has no displayable evidence.")


def present_hint(view: SolverView, hint: VerifiedHint, level: HintLevel) -> HintPresentation:
    """Reveal only the evidence and conclusions appropriate to the requested level."""
    clues: set[Position] = set()
    area: set[Position] = set()
    for record in hint.steps:
        sources, cells = _region(record)
        clues.update(sources)
        area.update(cells)
    if level is HintLevel.HIGHLIGHT:
        text = ("Look at the outlined clues and the dotted cells around them."
                if clues else "Look at the dotted area and the board’s total mine count.")
        return HintPresentation(level, text, frozenset(clues), frozenset(area))

    answer = level is HintLevel.ANSWER
    paragraphs = []
    compact = len(hint.steps) > 3
    for index, record in enumerate(hint.steps, 1):
        technique = technique_for(record)
        prerequisite = index < len(hint.steps)
        if compact and prerequisite and technique is SolverCapability.BASIC:
            assert record.source is not None and record.remaining_mines is not None
            paragraph = (f"BASIC. Clue {record.clue} at {_coordinate(record.source)} still needs "
                         f"{_count(record.remaining_mines, 'mine')} in its "
                         f"{_count(len(record.unresolved), 'unresolved neighbor')}.")
            if answer and record.confirmed_mines:
                paragraph += f" This accounts for the mines at {_coordinates(record.confirmed_mines)}."
        else:
            paragraph = f"{technique.name}. {_explain(record, answer)}"
        if answer and prerequisite:
            paragraph += f" This confirms mines at {_coordinates(record.mine_cells)}."
        paragraphs.append(paragraph)
    if not answer:
        return HintPresentation(level, "\n\n".join(paragraphs), frozenset(clues), frozenset(area))

    safe = frozenset(hint.deduction.safe_cells)
    mines = frozenset(cell for record in hint.steps for cell in record.mine_cells)
    guidance = []
    if safe:
        guidance.append("The ✓ marks safe cells.")
    if safe & view.flags:
        guidance.append("A flagged cell marked ✓ is safe. Remove its flag before revealing it.")
    if mines:
        guidance.append("The × marks confirmed mines.")
    if mines and not safe and mines <= view.flags:
        guidance.append("This confirms an existing flag. The search found no new move to show.")
    return HintPresentation(level, "\n\n".join((" ".join(guidance), *paragraphs)), frozenset(clues),
                            frozenset(area), safe, mines)
