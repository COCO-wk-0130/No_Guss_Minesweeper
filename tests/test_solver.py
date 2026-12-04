from dataclasses import FrozenInstanceError
from itertools import combinations, product

import pytest

from minesweeper import BoardConfig
from minesweeper.solver import DeductionTechnique, SolverView, deduce


def make_view(config, revealed, *, hidden=None, flags=(), confirmed=()):
    if hidden is None:
        hidden = set(config.positions()) - revealed.keys()
    return SolverView(config, revealed, frozenset(hidden), frozenset(flags), frozenset(confirmed))


def test_view_copies_its_inputs_and_cannot_be_modified():
    revealed = {(0, 0): 1}
    hidden = {(0, 1), (0, 2)}
    flags = {(0, 2)}
    confirmed = {(0, 1)}
    view = SolverView(BoardConfig(1, 3, 1), revealed, hidden, flags, confirmed)

    revealed[(0, 0)] = 0
    hidden.clear()
    flags.clear()
    confirmed.clear()
    assert view.revealed == {(0, 0): 1}
    assert view.hidden == {(0, 1), (0, 2)}
    assert view.flags == {(0, 2)}
    assert view.confirmed_mines == {(0, 1)}
    with pytest.raises(TypeError):
        view.revealed[(0, 0)] = 0
    with pytest.raises(FrozenInstanceError):
        view.flags = frozenset()


def test_corner_clue_proves_all_three_neighbors_are_mines():
    view = make_view(BoardConfig(2, 2, 3), {(0, 0): 3})
    result = deduce(view)

    assert result.contradiction is None
    record, = result.deductions
    assert record.technique is DeductionTechnique.GUARANTEED_MINES
    assert record.source == (0, 0)
    assert record.clue == record.remaining_mines == 3
    assert record.confirmed_mines == record.safe_cells == ()
    assert record.unresolved == record.mine_cells == ((0, 1), (1, 0), (1, 1))
    assert record.explanation
    with pytest.raises(FrozenInstanceError):
        record.clue = 0


def test_confirmed_mine_makes_a_flagged_neighbor_safe():
    config = BoardConfig(1, 4, 1)
    revealed = {(0, 2): 1}
    flags = {(0, 3)}
    assert deduce(make_view(config, revealed, flags=flags)).deductions == ()

    view = make_view(config, revealed, flags=flags, confirmed={(0, 1)})
    record, = deduce(view).deductions
    assert record.technique is DeductionTechnique.GUARANTEED_SAFE
    assert record.source == (0, 2)
    assert record.clue == 1 and record.remaining_mines == 0
    assert record.confirmed_mines == ((0, 1),)
    assert record.unresolved == record.safe_cells == ((0, 3),)
    assert record.mine_cells == ()


def test_two_rules_fire_in_row_major_order_independently_of_input_order():
    config = BoardConfig(1, 6, 2)
    result = deduce(make_view(config, {(0, 3): 0, (0, 0): 1}, flags={(0, 2)}))
    reordered = deduce(make_view(config, {(0, 0): 1, (0, 3): 0}))

    assert result == reordered
    assert [record.source for record in result.deductions] == [(0, 0), (0, 3)]
    assert result.mine_cells == {(0, 1)}
    assert result.safe_cells == {(0, 2), (0, 4)}


def test_duplicate_proofs_retain_sources_and_share_one_target():
    result = deduce(make_view(BoardConfig(1, 3, 1), {(0, 2): 1, (0, 0): 1}))
    assert [record.source for record in result.deductions] == [(0, 0), (0, 2)]
    assert result.mine_cells == {(0, 1)}


def test_empty_unresolved_sets_yield_no_deductions():
    config = BoardConfig(1, 3, 1)
    view = make_view(config, {(0, 0): 0, (0, 1): 1}, confirmed={(0, 2)})
    result = deduce(view)
    assert result.contradiction is None
    assert result.deductions == ()


def test_no_clues_yield_no_deductions_even_when_total_would_reveal_all_cells():
    result = deduce(make_view(BoardConfig(2, 2, 0), {}, flags={(0, 0)}))
    assert result.contradiction is None
    assert result.deductions == ()


def test_global_mine_count_never_drives_a_deduction():
    # All mines are accounted for by the clue, leaving (0, 3) safe globally.
    view = make_view(BoardConfig(1, 4, 1), {(0, 1): 1})
    result = deduce(view)
    assert result.contradiction is None
    assert result.deductions == ()


@pytest.mark.parametrize("clue", [True, 1.0, "1"])
def test_malformed_clue_types_are_rejected_at_construction(clue):
    with pytest.raises(TypeError, match="clues must be integers"):
        make_view(BoardConfig(1, 2, 1), {(0, 0): clue})


@pytest.mark.parametrize("position", [(0,), (0, False), (0, 0.0)])
def test_malformed_coordinates_are_rejected_at_construction(position):
    with pytest.raises(TypeError, match="pairs of integers"):
        make_view(BoardConfig(1, 2, 1), {position: 1})


@pytest.mark.parametrize(
    ("view", "reason"),
    [
        (make_view(BoardConfig(1, 3, 1), {(-1, 0): 1}), "outside the board"),
        (make_view(BoardConfig(1, 3, 1), {}, flags={(0, 3)}), "outside the board"),
        (make_view(BoardConfig(1, 3, 1), {}, confirmed={(1, 0)}), "outside the board"),
        (make_view(BoardConfig(1, 3, 1), {}, hidden={(0, 3)}), "outside the board"),
        (make_view(BoardConfig(1, 3, 1), {(0, 0): -1}), "Invalid clue"),
        (make_view(BoardConfig(1, 3, 1), {(0, 0): 2}), "Invalid clue"),
        (
            make_view(BoardConfig(1, 3, 1), {(0, 0): 1}, confirmed={(0, 0)}),
            "also a confirmed mine",
        ),
        (make_view(BoardConfig(1, 3, 1), {(0, 0): 1}, hidden={(0, 0)}), "both revealed and hidden"),
        (make_view(BoardConfig(1, 3, 1), {}, hidden={(0, 0)}), "must cover the board"),
        (make_view(BoardConfig(1, 3, 1), {(0, 0): 1}, flags={(0, 0)}), "must be on hidden cells"),
        (make_view(BoardConfig(1, 3, 1), {}, confirmed={(0, 0), (0, 1)}), "exceed the total"),
        (make_view(BoardConfig(1, 3, 2), {(0, 0): 1, (0, 2): 1}), "too few hidden cells"),
        (make_view(BoardConfig(1, 3, 1), {(0, 0): 0}, confirmed={(0, 1)}), "requires -1 mines"),
        (make_view(BoardConfig(1, 4, 2), {(0, 0): 0, (0, 1): 2}), "requires 2 mines in 1"),
        (make_view(BoardConfig(1, 3, 1), {(0, 0): 1, (0, 1): 0}), "requires 1 mines"),
        (make_view(BoardConfig(1, 4, 1), {(0, 1): 2}), "Clue at (0, 1) conflicts with"),
        (make_view(BoardConfig(1, 5, 1), {(0, 0): 1, (0, 4): 1}), "Deductions conflict"),
        (make_view(BoardConfig(1, 5, 2), {(0, 0): 0, (0, 2): 2}), "both safe and mined"),
    ],
)
def test_inconsistent_views_never_return_actionable_deductions(view, reason):
    result = deduce(view)
    assert result.contradiction is not None and reason in result.contradiction
    assert result.deductions == ()
    assert not result.safe_cells and not result.mine_cells


def test_deductions_are_sound_across_all_visible_states_of_two_by_three_boards():
    positions = tuple(product(range(2), range(3)))
    neighbors = {
        (row, column): {
            (r, c) for r, c in positions if max(abs(r - row), abs(c - column)) == 1
        }
        for row, column in positions
    }

    # Group all physical layouts that produce the same clues and confirmed mines.
    # Each cell is a hidden safe cell, a revealed safe cell, a hidden mine, or a confirmed mine.
    compatible = {}
    for states in product(range(4), repeat=len(positions)):
        mines = frozenset(cell for cell, state in zip(positions, states) if state >= 2)
        if len(mines) == len(positions):
            continue
        confirmed = frozenset(cell for cell, state in zip(positions, states) if state == 3)
        clues = tuple(
            (cell, len(mines & neighbors[cell]))
            for cell, state in zip(positions, states)
            if state == 1
        )
        compatible.setdefault((len(mines), clues, confirmed), set()).add(mines)

    for (count, clues, confirmed), layouts in compatible.items():
        view = make_view(BoardConfig(2, 3, count), dict(clues), confirmed=confirmed)
        result = deduce(view)
        assert result.contradiction is None
        assert all(result.safe_cells.isdisjoint(layout) for layout in layouts)
        assert all(result.mine_cells <= layout for layout in layouts)

    # These totals ensure the reference actually covers every layout and marking combination.
    assert sum(map(len, compatible.values())) == sum(
        len(tuple(combinations(positions, count))) * 2 ** len(positions)
        for count in range(len(positions))
    ) == 4032
