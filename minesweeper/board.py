"""Board geometry and immutable mine layouts."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import Enum
from functools import lru_cache
from random import Random

Position = tuple[int, int]
_GEOMETRY_CACHE_SIZE = 8
_GEOMETRY_MAX_CELLS = 48 * 64


def _adjacent_positions(rows: int, columns: int, row: int, column: int) -> Iterator[Position]:
    for neighbor_row in range(max(0, row - 1), min(rows, row + 2)):
        for neighbor_column in range(max(0, column - 1), min(columns, column + 2)):
            if neighbor_row != row or neighbor_column != column:
                yield neighbor_row, neighbor_column


@lru_cache(maxsize=_GEOMETRY_CACHE_SIZE)
def _neighbor_table(rows: int, columns: int) -> tuple[tuple[Position, ...], ...]:
    """Build a row-major immutable table with shared coordinate tuples."""
    coordinates = tuple(tuple((row, column) for column in range(columns)) for row in range(rows))
    return tuple(
        tuple(coordinates[r][c] for r, c in _adjacent_positions(rows, columns, row, column))
        for row in range(rows)
        for column in range(columns)
    )


@dataclass(frozen=True, slots=True)
class BoardConfig:
    """Dimensions and mine count for a rectangular board with a safe square."""

    rows: int
    columns: int
    mine_count: int

    def __post_init__(self) -> None:
        for name in ("rows", "columns", "mine_count"):
            if type(getattr(self, name)) is not int:
                raise TypeError(f"{name} must be an integer")
        if self.rows < 1 or self.columns < 1:
            raise ValueError("rows and columns must be positive")
        if not 0 <= self.mine_count < self.rows * self.columns:
            raise ValueError(
                "mine count must be between zero and the number of cells minus one"
            )

    def validate_position(self, position: Position) -> None:
        """Raise if the position is malformed or outside the board."""
        if (
            not isinstance(position, tuple)
            or len(position) != 2
            or any(type(coordinate) is not int for coordinate in position)
        ):
            raise TypeError(
                "position must be a pair of integer row and column coordinates"
            )
        row, column = position
        if not (0 <= row < self.rows and 0 <= column < self.columns):
            raise ValueError("position is outside the board")

    def positions(self) -> Iterator[Position]:
        """Yield all positions in row-major order, starting at (0, 0)."""
        for row in range(self.rows):
            for column in range(self.columns):
                yield row, column

    def neighbors(self, position: Position) -> Iterator[Position]:
        """Yield the in-bounds positions touching a cell, including diagonals."""
        yield from self.neighbor_positions(position)

    def neighbor_positions(self, position: Position) -> tuple[Position, ...]:
        """Return immutable neighbors in row-major order for a valid cell."""
        self.validate_position(position)
        row, column = position
        if self.rows * self.columns <= _GEOMETRY_MAX_CELLS:
            return _neighbor_table(self.rows, self.columns)[row * self.columns + column]
        return tuple(_adjacent_positions(self.rows, self.columns, row, column))


@dataclass(frozen=True, slots=True)
class Board:
    """Ground-truth layout owned by the engine once the first cell is revealed."""

    config: BoardConfig
    mines: frozenset[Position]
    _adjacent_counts: tuple[tuple[int, ...], ...] = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        mines = frozenset(self.mines)
        if len(mines) != self.config.mine_count:
            raise ValueError("layout mine count must match the board configuration")

        counts = [[0] * self.config.columns for _ in range(self.config.rows)]
        for mine in mines:
            for row, column in self.config.neighbors(mine):
                counts[row][column] += 1

        object.__setattr__(self, "mines", mines)
        object.__setattr__(self, "_adjacent_counts", tuple(tuple(row) for row in counts))

    @classmethod
    def generate(cls, config: BoardConfig, first_click: Position, rng: Random) -> "Board":
        """Place mines uniformly among cells outside the first-click protection area."""
        protected = _protected_start(config, first_click)
        candidates = [position for position in config.positions() if position not in protected]
        return cls(config, frozenset(rng.sample(candidates, config.mine_count)))

    def adjacent_mines(self, position: Position) -> int:
        """Return the number of neighboring mines, excluding the cell itself."""
        self.config.validate_position(position)
        row, column = position
        return self._adjacent_counts[row][column]


def _protected_start(config: BoardConfig, first_click: Position) -> set[Position]:
    protected = set(config.neighbors(first_click))
    protected.add(first_click)
    if config.rows * config.columns - len(protected) < config.mine_count:
        return {first_click}
    return protected


class BoardPreset(Enum):
    """Standard physical configurations. Custom boards use BoardConfig directly."""

    SMALL = BoardConfig(9, 9, 10)
    MEDIUM = BoardConfig(16, 16, 40)
    LARGE = BoardConfig(16, 30, 99)

    @property
    def config(self) -> BoardConfig:
        return self.value
