from dataclasses import fields

import pytest

from minesweeper import Board, BoardConfig, Cell, CellState, Game, GameState
from minesweeper.solver import SolverView, deduce
from minesweeper.solver_session import SolverStatus, solve, view_from_game


def use_layouts(monkeypatch, config, *layouts):
    boards = iter(Board(config, frozenset(mines)) for mines in layouts)
    monkeypatch.setattr(Board, "generate", staticmethod(lambda config, first_click, rng: next(boards)))


def test_solver_leaves_an_unstarted_game_and_its_flags_alone():
    game = Game(BoardConfig(3, 3, 1), seed=8)
    game.flag((0, 0))

    result = solve(game)
    assert result.status is SolverStatus.NOT_STARTED
    assert result.rounds == result.deductions == ()
    assert not result.confirmed_mines
    assert game.state is GameState.READY
    assert game.cell_at((0, 0)) == Cell(CellState.FLAGGED)


@pytest.mark.parametrize(
    ("config", "position"),
    [(BoardConfig(1, 1, 0), (0, 0)), (BoardConfig(3, 3, 8), (1, 1))],
)
def test_already_won_games_are_solved_without_further_moves(config, position):
    game = Game(config, seed=17)
    game.reveal(position)
    assert game.state is GameState.WON

    result = solve(game)
    assert result.status is SolverStatus.SOLVED
    assert not result.rounds and result.contradiction is None


def test_solver_stalls_identically_on_indistinguishable_fifty_fifty_layouts(monkeypatch):
    config = BoardConfig(1, 3, 1)
    use_layouts(monkeypatch, config, {(0, 0)}, {(0, 2)})
    games = Game(config), Game(config)
    for game in games:
        assert game.flag((0, 0))
        assert game.reveal((0, 1)) == {(0, 1)}

    # The same flag is correct in one layout and incorrect in the other.
    first_view, second_view = map(view_from_game, games)
    assert first_view == second_view
    assert deduce(first_view) == deduce(second_view)
    first_result, second_result = map(solve, games)
    assert first_result == second_result
    assert first_result.status is SolverStatus.STALLED
    assert first_result.deductions == ()
    for game in games:
        assert game.state is GameState.ACTIVE
        assert game.cell_at((0, 0)) == Cell(CellState.FLAGGED)
        assert game.cell_at((0, 2)) == Cell(CellState.HIDDEN)


def test_view_only_contains_allowed_fields_and_visible_counts(monkeypatch):
    config = BoardConfig(1, 3, 1)
    use_layouts(monkeypatch, config, {(0, 0)})
    game = Game(config)
    game.flag((0, 0))
    game.reveal((0, 1))

    original_count = Board.adjacent_mines
    checked_cells = []

    def record_count(board, position):
        checked_cells.append(position)
        return original_count(board, position)

    monkeypatch.setattr(Board, "adjacent_mines", record_count)
    view = view_from_game(game)
    assert checked_cells == [(0, 1)]
    assert {field.name for field in fields(SolverView)} == {
        "config", "revealed", "hidden", "flags", "confirmed_mines"
    }
    assert view.revealed == {(0, 1): 1}
    assert view.hidden == {(0, 0), (0, 2)}
    assert view.flags == {(0, 0)}
    assert not view.confirmed_mines
    assert type(view.config) is BoardConfig


def test_pure_solver_rejects_engine_and_ground_truth_objects():
    config = BoardConfig(1, 3, 1)
    for engine_object in (Game(config), Board(config, frozenset({(0, 0)}))):
        with pytest.raises(TypeError, match="requires a SolverView"):
            deduce(engine_object)


def test_iterative_solver_records_mines_and_reads_flood_fill_clues(monkeypatch):
    config = BoardConfig(4, 5, 4)
    mines = {(0, 3), (1, 3), (3, 0), (3, 1)}
    use_layouts(monkeypatch, config, mines)
    game = Game(config)
    assert game.flag((0, 3))
    initial = game.reveal((0, 0))
    assert len(initial) == 9

    result = solve(game)
    assert result.status is SolverStatus.SOLVED and result.contradiction is None
    assert game.state is GameState.WON
    assert len(result.rounds) == 4
    assert len(result.rounds) <= config.rows * config.columns
    assert all(not record.safe_cells for record in result.rounds[0])
    assert result.confirmed_mines == mines
    assert any(record.source == (2, 4) for record in result.rounds[2])
    assert any(record.source == (1, 4) for record in result.rounds[3])

    proved_safe = {cell for record in result.deductions for cell in record.safe_cells}
    assert proved_safe.isdisjoint(mines)
    assert {(2, 4), (3, 4)} == set(config.positions()) - initial - proved_safe - mines
    assert game.cell_at((2, 4)).state is CellState.REVEALED
    assert game.cell_at((3, 4)).state is CellState.REVEALED
    assert game.cell_at((0, 3)) == Cell(CellState.FLAGGED)
    assert game.cell_at((1, 3)) == Cell(CellState.HIDDEN)


def test_flagged_safe_cell_is_unflagged_only_after_proof_and_revealed_once(monkeypatch):
    game = Game(BoardConfig(1, 3, 0))
    game.flag((0, 1))
    game.reveal((0, 0))
    game.reveal((0, 2))
    assert game.state is GameState.ACTIVE
    reveal = game.reveal
    calls = []

    def record_reveal(position):
        calls.append(position)
        return reveal(position)

    monkeypatch.setattr(game, "reveal", record_reveal)
    result = solve(game)
    assert result.status is SolverStatus.SOLVED
    assert len(result.deductions) == 2
    assert all(record.safe_cells == ((0, 1),) for record in result.deductions)
    assert calls == [(0, 1)]
    assert game.cell_at((0, 1)) == Cell(CellState.REVEALED, 0)


def test_contradictory_round_is_rejected_before_mutating_the_engine(monkeypatch):
    config = BoardConfig(1, 5, 2)
    use_layouts(monkeypatch, config, {(0, 1), (0, 4)})
    game = Game(config)
    game.reveal((0, 0))
    game.flag((0, 1))
    clues = {(0, 0): Cell(CellState.REVEALED, 0), (0, 2): Cell(CellState.REVEALED, 2)}
    original_cell_at = game.cell_at
    monkeypatch.setattr(game, "cell_at", lambda position: clues.get(position, original_cell_at(position)))
    monkeypatch.setattr(game, "reveal", lambda _: pytest.fail("conflicting reveal was executed"))
    monkeypatch.setattr(game, "unflag", lambda _: pytest.fail("conflicting unflag was executed"))

    result = solve(game)
    assert result.status is SolverStatus.INCONSISTENT
    assert result.contradiction is not None and "both safe and mined" in result.contradiction
    assert not result.rounds and not result.confirmed_mines
    assert game.flags_placed == 1


def test_solver_stops_if_the_engine_declines_a_proven_reveal(monkeypatch):
    game = Game(BoardConfig(1, 2, 0))
    game.flag((0, 1))
    game.reveal((0, 0))
    monkeypatch.setattr(game, "reveal", lambda _: frozenset())
    result = solve(game)
    assert result.status is SolverStatus.INCONSISTENT
    assert result.contradiction is not None and "could not safely reveal" in result.contradiction
    assert len(result.rounds) == 1


def test_loss_is_reported_as_inconsistent_and_cannot_produce_a_solver_view(monkeypatch):
    config = BoardConfig(1, 3, 1)
    use_layouts(monkeypatch, config, {(0, 2)})
    game = Game(config)
    game.reveal((0, 1))
    game.reveal((0, 2))

    assert game.state is GameState.LOST
    with pytest.raises(ValueError, match="exploded cell"):
        view_from_game(game)
    result = solve(game)
    assert result.status is SolverStatus.INCONSISTENT
    assert result.contradiction is not None and "exploded cell" in result.contradiction
    assert not result.deductions
