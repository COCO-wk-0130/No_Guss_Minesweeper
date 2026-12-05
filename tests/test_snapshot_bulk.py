from dataclasses import replace

import pytest

from minesweeper import Board, BoardConfig, Cell, CellState, Game, GameState
from minesweeper.advanced_solver import analyze
from minesweeper.proof_checker import ProofChecker
from minesweeper.solver import SolverView
from minesweeper.solver_limits import CancellationRequested, SolverLimits
from minesweeper.solver_session import solve, view_from_game


def individual_snapshot(game, confirmed=()):
    cells = {position: game.cell_at(position) for position in game.config.positions()}
    revealed = {pos: cell.adjacent_mines for pos, cell in cells.items() if cell.state is CellState.REVEALED}
    hidden = frozenset(cells).difference(revealed)
    flags = frozenset(pos for pos, cell in cells.items() if cell.state is CellState.FLAGGED)
    return SolverView(game.config, revealed, hidden, flags, frozenset(confirmed))


def test_flood_flag_chord_and_restart_snapshots_match_individual_reads():
    layout = Board(BoardConfig(1, 5, 1), frozenset({(0, 0)}))
    game = Game.from_layout(layout, (0, 2), initial_flags={(0, 3)})
    start = view_from_game(game)
    assert start == individual_snapshot(game)
    assert tuple(start.revealed) == ((0, 1), (0, 2))
    assert start.flags == {(0, 3)} and start.hidden == {(0, 0), (0, 3), (0, 4)}
    assert game.unflag((0, 3))
    assert view_from_game(game) == individual_snapshot(game)
    assert game.chord((0, 2)) == {(0, 3), (0, 4)}
    assert game.state is GameState.WON and view_from_game(game) == individual_snapshot(game)
    assert start.flags == {(0, 3)} and (0, 4) not in start.revealed
    restarted = game.restart()
    assert restarted._board is layout and view_from_game(restarted) == start


def test_snapshot_reads_clues_only_for_revealed_cells(monkeypatch):
    layout = Board(BoardConfig(2, 4, 2), frozenset({(0, 0), (0, 3)}))
    game = Game.from_layout(layout, (0, 1))
    expected = individual_snapshot(game)
    positions = []
    adjacent_mines = Board.adjacent_mines

    def record(self, cell):
        positions.append(cell)
        return adjacent_mines(self, cell)

    monkeypatch.setattr(Board, "adjacent_mines", record)
    assert view_from_game(game) == expected
    assert positions == list(expected.revealed)


def test_confirmed_mines_and_player_flags_are_separate_and_detached():
    layout = Board(BoardConfig(1, 4, 1), frozenset({(0, 0)}))
    game = Game.from_layout(layout, (0, 1), initial_flags={(0, 2)})
    confirmations = set()
    first = view_from_game(game, confirmations)
    confirmations.add((0, 0))
    second = view_from_game(game, confirmations)
    assert second == individual_snapshot(game, confirmations)
    assert second == replace(first, confirmed_mines=frozenset({(0, 0)}))
    assert not first.confirmed_mines and second.flags == {(0, 2)}
    confirmations.clear()
    with pytest.raises(TypeError):
        second.revealed[(0, 1)] = 0
    assert second.confirmed_mines == {(0, 0)}


def test_same_visible_state_on_different_layouts_produces_identical_snapshots():
    configs = BoardConfig(1, 4, 1)
    games = [Game.from_layout(Board(configs, frozenset({(0, index)})), (0, 1), initial_flags={(0, 0)})
             for index in (0, 2)]
    assert games[0]._board != games[1]._board
    assert view_from_game(games[0]) == view_from_game(games[1])
    assert games[0].unflag((0, 0))
    assert view_from_game(games[0]) != view_from_game(games[1])


def test_ready_games_do_not_share_flags_and_lost_games_cannot_expose_a_clue():
    config = BoardConfig(1, 4, 1)
    ready = Game(config)
    ready.flag((0, 3))
    assert view_from_game(ready) == individual_snapshot(ready)
    assert not view_from_game(Game(config)).flags
    lost = Game.from_layout(Board(config, frozenset({(0, 0)})), (0, 1))
    lost.reveal((0, 0))
    assert lost.state is GameState.LOST
    with pytest.raises(ValueError, match="exploded cell"):
        view_from_game(lost)


def test_alternate_cell_reader_preserves_its_visibility_contract(monkeypatch):
    game = Game(BoardConfig(1, 3, 1))
    original = game.cell_at
    monkeypatch.setattr(game, "cell_at", lambda cell: Cell(CellState.REVEALED, 1)
                        if cell == (0, 1) else original(cell))
    assert view_from_game(game) == individual_snapshot(game)
    assert dict(view_from_game(game).revealed) == {(0, 1): 1}


def test_cancelled_or_failed_capture_cannot_contaminate_a_later_snapshot():
    game = Game.from_layout(Board(BoardConfig(1, 3, 1), frozenset({(0, 0)})), (0, 1))
    initial = view_from_game(game)
    with pytest.raises(TypeError, match="integer"):
        view_from_game(game, {(True, 0)})
    with pytest.raises(CancellationRequested):
        solve(game, limits=SolverLimits(cancelled=lambda: True))
    assert view_from_game(game) == initial


def test_independent_ambiguity_checker_does_not_read_production_geometry(monkeypatch):
    game = Game.from_layout(Board(BoardConfig(1, 3, 1), frozenset({(0, 0)})), (0, 1))
    view = view_from_game(game)
    proof = analyze(view).ambiguity_proof
    assert proof is not None

    def tripwire(*_):
        pytest.fail("independent checker read production geometry")

    monkeypatch.setattr(BoardConfig, "neighbors", tripwire)
    monkeypatch.setattr(BoardConfig, "neighbor_positions", tripwire, raising=False)
    ProofChecker(SolverLimits()).verify_ambiguity(view, proof)
