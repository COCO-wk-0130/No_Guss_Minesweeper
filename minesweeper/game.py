"""Minesweeper gameplay and player-visible cell snapshots."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum, auto
from random import Random

from .board import Board, BoardConfig, Position


class GameState(Enum):
    READY = auto()
    ACTIVE = auto()
    WON = auto()
    LOST = auto()

    @property
    def finished(self) -> bool:
        return self in (GameState.WON, GameState.LOST)


class CellState(Enum):
    HIDDEN = auto()
    FLAGGED = auto()
    REVEALED = auto()
    EXPLODED = auto()


@dataclass(frozen=True, slots=True)
class Cell:
    """Player-visible state of one cell at the time it was read."""

    state: CellState
    adjacent_mines: int | None = None


class Game:
    """A single game session that generates its layout on the first reveal."""

    def __init__(self, config: BoardConfig, *, seed: int | None = None) -> None:
        if seed is not None and type(seed) is not int:
            raise TypeError("seed must be an integer or None")
        self._config = config
        self._random = Random(seed)
        self._board: Board | None = None
        self._flags: set[Position] = set()
        self._revealed: set[Position] = set()
        self._state = GameState.READY

    @classmethod
    def from_layout(
        cls, board: Board, first_click: Position, *, initial_flags: Iterable[Position] = (),
    ) -> "Game":
        """Start a fresh game on a fixed layout with its specified safe cell open."""
        board.config.validate_position(first_click)
        if first_click in board.mines:
            raise ValueError("The starting cell must be safe.")
        game = cls(board.config)
        game._board = board
        game._state = GameState.ACTIVE
        for position in initial_flags:
            if position == first_click:
                raise ValueError("The starting cell cannot be flagged.")
            game.flag(position)
        game.reveal(first_click)
        return game

    @property
    def config(self) -> BoardConfig:
        return self._config

    @property
    def state(self) -> GameState:
        return self._state

    @property
    def flags_placed(self) -> int:
        return len(self._flags)

    def cell_at(self, position: Position) -> Cell:
        """Read a cell without disclosing unrevealed counts or mines."""
        self.config.validate_position(position)
        board = self._board
        if board is not None and position in self._revealed:
            if position in board.mines:
                return Cell(CellState.EXPLODED)
            return Cell(CellState.REVEALED, board.adjacent_mines(position))
        if position in self._flags:
            return Cell(CellState.FLAGGED)
        return Cell(CellState.HIDDEN)

    def flag(self, position: Position) -> bool:
        """Flag a hidden cell and return whether its state changed."""
        self.config.validate_position(position)
        if self.state.finished or position in self._revealed or position in self._flags:
            return False
        self._flags.add(position)
        return True

    def unflag(self, position: Position) -> bool:
        """Remove a flag and return whether its state changed."""
        self.config.validate_position(position)
        if self.state.finished or position not in self._flags:
            return False
        self._flags.remove(position)
        return True

    def reveal(self, position: Position) -> frozenset[Position]:
        """Reveal a cell and return all newly exposed positions."""
        self.config.validate_position(position)
        if self.state.finished or position in self._revealed or position in self._flags:
            return frozenset()

        board = self._board
        if board is None:
            board = Board.generate(self.config, position, self._random)
            self._board = board
            self._state = GameState.ACTIVE

        if position in board.mines:
            self._revealed.add(position)
            self._state = GameState.LOST
            return frozenset({position})

        newly_revealed = {position}
        pending = [position]
        while pending:
            current = pending.pop()
            if board.adjacent_mines(current) != 0:
                continue
            for neighbor in self.config.neighbors(current):
                if (
                    neighbor in self._flags
                    or neighbor in self._revealed
                    or neighbor in newly_revealed
                ):
                    continue
                newly_revealed.add(neighbor)
                pending.append(neighbor)

        self._revealed.update(newly_revealed)
        if len(self._revealed) == self.config.rows * self.config.columns - self.config.mine_count:
            self._state = GameState.WON
        return frozenset(newly_revealed)
