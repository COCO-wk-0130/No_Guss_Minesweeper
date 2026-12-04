from random import Random

import pytest

from minesweeper import Board, BoardConfig, Cell, CellState, Game, GameState


@pytest.mark.parametrize("seed", [False, 1.5, "17"])
def test_game_rejects_non_integer_seeds(seed):
    with pytest.raises(TypeError, match="seed"):
        Game(BoardConfig(3, 3, 1), seed=seed)


@pytest.mark.parametrize("method", ["cell_at", "reveal", "flag", "unflag"])
@pytest.mark.parametrize(
    ("position", "error"),
    [
        ((-1, 0), ValueError),
        ((0, -1), ValueError),
        ((2, 0), ValueError),
        ((0, 3), ValueError),
        ((0,), TypeError),
        ((0, True), TypeError),
        ((0.0, 1), TypeError),
        ([0, 1], TypeError),
    ],
)
def test_invalid_positions_do_not_change_the_game(method, position, error):
    config = BoardConfig(2, 3, 1)
    game = Game(config, seed=16)

    with pytest.raises(error):
        getattr(game, method)(position)

    assert game.state is GameState.READY
    assert game.flags_placed == 0
    assert all(game.cell_at(cell) == Cell(CellState.HIDDEN) for cell in config.positions())


def test_only_the_first_successful_reveal_generates_a_board(monkeypatch):
    config = BoardConfig(3, 3, 7)
    generate = Board.generate
    generated = []

    def record_generation(config, first_click, rng):
        board = generate(config, first_click, rng)
        generated.append((first_click, board))
        return board

    monkeypatch.setattr(Board, "generate", staticmethod(record_generation))
    game = Game(config, seed=21)
    assert game.state is GameState.READY
    assert game.cell_at((0, 0)) == Cell(CellState.HIDDEN)
    assert game.flag((0, 0))
    assert game.reveal((0, 0)) == frozenset()
    assert generated == []
    assert game.state is GameState.READY

    assert game.reveal((1, 1)) == {(1, 1)}
    assert game.state is GameState.ACTIVE
    assert game.cell_at((1, 1)) == Cell(CellState.REVEALED, 7)
    assert game.reveal((1, 1)) == frozenset()
    assert game.unflag((0, 0))
    assert len(generated) == 1
    click, board = generated[0]
    assert click == (1, 1)

    remaining_safe = (set(config.positions()) - board.mines - {click}).pop()
    assert game.reveal(remaining_safe) == {remaining_safe}
    assert game.state is GameState.WON
    assert len(generated) == 1


def test_flags_are_idempotent_and_block_direct_reveals_and_flood_fill():
    config = BoardConfig(3, 4, 3)
    game = Game(config, seed=3)
    flagged_safe = (0, 0)

    assert not game.unflag(flagged_safe)
    assert game.flag(flagged_safe)
    assert not game.flag(flagged_safe)
    assert game.flags_placed == 1
    assert game.cell_at(flagged_safe) == Cell(CellState.FLAGGED)
    assert game.reveal(flagged_safe) == frozenset()

    # The protected area fills the first three columns, forcing mines into the last column.
    safe = {(row, column) for row in range(3) for column in range(3)}
    assert game.reveal((1, 1)) == safe - {flagged_safe}
    assert game.state is GameState.ACTIVE
    assert game.cell_at(flagged_safe) == Cell(CellState.FLAGGED)
    assert game.cell_at((1, 2)) == Cell(CellState.REVEALED, 3)
    assert game.cell_at((1, 3)) == Cell(CellState.HIDDEN)
    assert not game.flag((1, 1))
    assert game.reveal(flagged_safe) == frozenset()

    assert game.unflag(flagged_safe)
    assert not game.unflag(flagged_safe)
    assert game.flags_placed == 0
    assert game.cell_at(flagged_safe) == Cell(CellState.HIDDEN)
    assert game.reveal((1, 1)) == frozenset()
    assert game.reveal(flagged_safe) == {flagged_safe}
    assert game.state is GameState.WON


def test_flood_fill_stops_at_numbered_cells(monkeypatch):
    config = BoardConfig(1, 7, 1)
    layout = Board(config, frozenset({(0, 3)}))
    monkeypatch.setattr(Board, "generate", staticmethod(lambda config, first_click, rng: layout))
    game = Game(config)

    assert game.reveal((0, 0)) == {(0, 0), (0, 1), (0, 2)}
    assert game.cell_at((0, 2)) == Cell(CellState.REVEALED, 1)
    assert game.cell_at((0, 4)) == Cell(CellState.HIDDEN)
    assert game.cell_at((0, 5)) == Cell(CellState.HIDDEN)
    assert game.reveal((0, 6)) == {(0, 4), (0, 5), (0, 6)}
    assert game.state is GameState.WON


@pytest.mark.parametrize("size", [1, 50])
def test_an_empty_board_floods_and_wins_on_the_first_reveal(size):
    config = BoardConfig(size, size, 0)
    game = Game(config)

    assert game.reveal((0, 0)) == set(config.positions())
    assert all(game.cell_at(position) == Cell(CellState.REVEALED, 0) for position in config.positions())
    assert game.state is GameState.WON


def test_flags_alone_cannot_win_and_revealing_a_mine_loses():
    config = BoardConfig(2, 2, 2)
    first_click = (0, 0)
    layout = Board.generate(config, first_click, Random(13))
    game = Game(config, seed=13)

    assert game.reveal(first_click) == {first_click}
    assert game.cell_at(first_click) == Cell(CellState.REVEALED, 2)
    for mine in layout.mines:
        assert game.flag(mine)
    assert game.flags_placed == 2
    assert game.state is GameState.ACTIVE

    hit, other_mine = sorted(layout.mines)
    assert game.cell_at(hit) == Cell(CellState.FLAGGED)
    assert game.reveal(hit) == frozenset()
    assert game.unflag(hit)
    assert game.reveal(hit) == {hit}
    assert game.cell_at(hit) == Cell(CellState.EXPLODED)
    assert game.state is GameState.LOST

    last_safe = (set(config.positions()) - layout.mines - {first_click}).pop()
    assert game.reveal(hit) == frozenset()
    assert game.reveal(last_safe) == frozenset()
    assert not game.flag(last_safe)
    assert not game.unflag(other_mine)
    assert game.cell_at(last_safe) == Cell(CellState.HIDDEN)
    assert game.cell_at(other_mine) == Cell(CellState.FLAGGED)
    assert game.flags_placed == 1
    assert game.state is GameState.LOST


def test_first_click_on_the_only_safe_square_wins_and_freezes_the_game():
    game = Game(BoardConfig(3, 3, 8), seed=34)
    assert game.flag((0, 0))
    assert game.reveal((1, 1)) == {(1, 1)}
    assert game.cell_at((1, 1)) == Cell(CellState.REVEALED, 8)
    assert game.state is GameState.WON

    assert game.reveal((2, 2)) == frozenset()
    assert game.reveal((1, 1)) == frozenset()
    assert not game.flag((2, 2))
    assert not game.unflag((0, 0))
    assert game.flags_placed == 1
    assert game.cell_at((2, 2)) == Cell(CellState.HIDDEN)
    assert game.cell_at((0, 0)) == Cell(CellState.FLAGGED)
    assert game.state is GameState.WON


def test_seed_reproduces_the_game_with_or_without_prior_flag_operations():
    config = BoardConfig(5, 7, 10)
    first_click = (2, 3)
    seed = -217
    game = Game(config, seed=seed)
    other_game = Game(config, seed=seed)
    assert other_game.flag(first_click)
    assert other_game.reveal(first_click) == frozenset()
    assert other_game.unflag(first_click)

    assert game.reveal(first_click) == other_game.reveal(first_click)
    expected_layout = Board.generate(config, first_click, Random(seed))
    for position in config.positions():
        if position not in expected_layout.mines:
            assert game.reveal(position) == other_game.reveal(position)
        assert game.cell_at(position) == other_game.cell_at(position)
    assert game.state is other_game.state is GameState.WON
