from concurrent.futures import ThreadPoolExecutor
from random import Random

import pytest

from benchmarks.phase_08_reference import adjacent, coordinates
from minesweeper import Board, BoardConfig
from minesweeper.board import _GEOMETRY_CACHE_SIZE, _neighbor_table


@pytest.mark.parametrize("rows,columns", [(9, 9), (16, 16), (16, 30), (6, 11), (1, 1), (1, 79), (79, 1), (48, 64)])
def test_every_cached_neighbors_tuple_matches_reference_in_order(rows, columns):
    config = BoardConfig(rows, columns, 0)
    cells = coordinates(rows, columns)
    for cell in cells:
        expected = tuple(other for other in cells if adjacent(cell, other))
        assert config.neighbor_positions(cell) == expected
        assert tuple(config.neighbors(cell)) == expected


def test_geometry_is_shared_by_dimensions_and_is_immutable():
    first = Board.generate(BoardConfig(4, 6, 4), (0, 0), Random(3))
    second = Board.generate(BoardConfig(4, 6, 7), (0, 0), Random(4))
    assert first.mines != second.mines
    left = first.config.neighbor_positions((1, 2))
    assert left is second.config.neighbor_positions((1, 2))
    assert left is not BoardConfig(6, 4, 4).neighbor_positions((1, 2))
    with pytest.raises(TypeError):
        left[0][0] = 10
    with pytest.raises(TypeError):
        left[0] = (0, 0)


def test_cache_is_bounded_after_custom_shape_churn():
    _neighbor_table.cache_clear()
    config = BoardConfig(5, 5, 0)
    first = config.neighbor_positions((2, 2))
    for width in range(46, 46 + _GEOMETRY_CACHE_SIZE + 1):
        BoardConfig(48, width, 0).neighbor_positions((0, 0))
    assert _neighbor_table.cache_info().currsize == _GEOMETRY_CACHE_SIZE
    later = config.neighbor_positions((2, 2))
    assert later == first and later is not first


def test_extreme_width_and_height_bypass_the_table():
    original = _neighbor_table.cache_info()
    columns = BoardConfig(1, 10**9, 0)
    rows = BoardConfig(10**9, 1, 0)
    assert columns.neighbor_positions((0, 0)) == ((0, 1),)
    assert rows.neighbor_positions((10**9 - 1, 0)) == ((10**9 - 2, 0),)
    assert _neighbor_table.cache_info() == original


def test_concurrent_cold_access_produces_identical_ordered_neighbors():
    _neighbor_table.cache_clear()
    config = BoardConfig(32, 36, 40)
    center = (17, 18)
    expected = tuple(other for other in coordinates(32, 36) if adjacent(center, other))
    with ThreadPoolExecutor(max_workers=6) as workers:
        results = tuple(workers.map(config.neighbor_positions, [center] * 30))
    assert all(result == expected for result in results)
    assert _neighbor_table.cache_info().currsize == 1


def test_rejected_position_does_not_create_or_poison_a_geometry_entry():
    _neighbor_table.cache_clear()
    config = BoardConfig(7, 9, 0)
    with pytest.raises(ValueError):
        tuple(config.neighbors((-1, 0)))
    with pytest.raises(TypeError):
        config.neighbor_positions((True, 1))
    assert _neighbor_table.cache_info().currsize == 0
    assert config.neighbor_positions((0, 0)) == ((0, 1), (1, 0), (1, 1))
