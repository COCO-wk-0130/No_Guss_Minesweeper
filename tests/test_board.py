from random import Random

import pytest

from minesweeper import Board, BoardConfig


@pytest.mark.parametrize("dimensions", [(1, 1, 0), (1, 5, 4), (5, 1, 0), (2, 3, 5)])
def test_config_accepts_boards_with_at_least_one_safe_cell(dimensions):
    config = BoardConfig(*dimensions)
    assert (config.rows, config.columns, config.mine_count) == dimensions


@pytest.mark.parametrize(
    "dimensions", [(0, 3, 0), (3, 0, 0), (-1, 3, 0), (3, -1, 0), (2, 3, -1), (2, 3, 6), (2, 3, 7)]
)
def test_config_rejects_invalid_dimensions_and_mine_counts(dimensions):
    with pytest.raises(ValueError):
        BoardConfig(*dimensions)


@pytest.mark.parametrize("dimensions", [(True, 3, 0), (3, 2.0, 1), (3, 3, "1"), (3, 3, False)])
def test_config_rejects_non_integer_values(dimensions):
    with pytest.raises(TypeError):
        BoardConfig(*dimensions)


def test_positions_are_zero_based_and_row_major():
    assert list(BoardConfig(2, 3, 1).positions()) == [
        (0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2)
    ]


@pytest.mark.parametrize(
    ("config", "position", "expected"),
    [
        (BoardConfig(3, 4, 0), (0, 0), {(0, 1), (1, 0), (1, 1)}),
        (BoardConfig(3, 4, 0), (0, 2), {(0, 1), (0, 3), (1, 1), (1, 2), (1, 3)}),
        (BoardConfig(3, 4, 0), (2, 3), {(1, 2), (1, 3), (2, 2)}),
        (
            BoardConfig(3, 4, 0), (1, 1),
            {(0, 0), (0, 1), (0, 2), (1, 0), (1, 2), (2, 0), (2, 1), (2, 2)},
        ),
        (BoardConfig(1, 4, 0), (0, 2), {(0, 1), (0, 3)}),
        (BoardConfig(4, 1, 0), (2, 0), {(1, 0), (3, 0)}),
        (BoardConfig(1, 1, 0), (0, 0), set()),
    ],
)
def test_neighbors_at_corners_edges_and_interior(config, position, expected):
    neighbors = list(config.neighbors(position))
    assert set(neighbors) == expected
    assert len(neighbors) == len(expected)


def test_fixed_layout_counts_diagonals_and_excludes_the_cell_itself():
    config = BoardConfig(3, 4, 4)
    board = Board(config, frozenset({(0, 0), (0, 3), (1, 2), (2, 1)}))
    assert [board.adjacent_mines(position) for position in config.positions()] == [
        0, 2, 2, 1,
        2, 3, 2, 2,
        1, 1, 2, 1,
    ]


@pytest.mark.parametrize("mines", [frozenset(), frozenset({(0, 0), (1, 1)}), frozenset({(2, 1)})])
def test_layout_rejects_the_wrong_mine_count_or_an_out_of_bounds_mine(mines):
    with pytest.raises(ValueError):
        Board(BoardConfig(2, 2, 1), mines)


@pytest.mark.parametrize("seed", [0, 21, -813])
@pytest.mark.parametrize(
    ("config", "first_click"),
    [
        (BoardConfig(4, 5, 11), (1, 1)),
        (BoardConfig(4, 5, 14), (0, 3)),
        (BoardConfig(4, 5, 16), (3, 4)),
        (BoardConfig(4, 5, 12), (1, 1)),
        (BoardConfig(3, 3, 8), (1, 1)),
        (BoardConfig(1, 5, 2), (0, 2)),
        (BoardConfig(5, 1, 2), (2, 0)),
        (BoardConfig(1, 1, 0), (0, 0)),
    ],
)
def test_generated_layout_matches_an_independent_protection_and_count_check(config, first_click, seed):
    board = Board.generate(config, first_click, Random(seed))
    positions = set(config.positions())
    starting_area = {
        (row, column)
        for row, column in positions
        if abs(row - first_click[0]) <= 1 and abs(column - first_click[1]) <= 1
    }

    assert len(board.mines) == config.mine_count
    assert board.mines <= positions
    assert first_click not in board.mines
    if len(positions - starting_area) >= config.mine_count:
        assert board.mines.isdisjoint(starting_area)
    else:
        assert board.mines & starting_area

    for row, column in positions:
        count = sum(
            max(abs(row - mine_row), abs(column - mine_column)) == 1
            for mine_row, mine_column in board.mines
        )
        assert board.adjacent_mines((row, column)) == count


def test_seeded_layouts_repeat_and_vary_across_seeds():
    config = BoardConfig(6, 7, 10)
    first_click = (2, 2)
    layouts = [Board.generate(config, first_click, Random(seed)) for seed in range(5)]
    assert layouts == [Board.generate(config, first_click, Random(seed)) for seed in range(5)]
    assert len({board.mines for board in layouts}) > 1
