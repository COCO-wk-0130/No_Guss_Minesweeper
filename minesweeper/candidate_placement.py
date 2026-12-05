"""Seeded placement strategies for unpublished layouts."""

from collections.abc import Callable
from enum import Enum
from random import Random

from .board import Board, BoardConfig, Position, _protected_start


class PlacementStrategy(str, Enum):
    UNIFORM = "uniform"
    CLUSTERED_V1 = "clustered_v1"


def construct_candidate(
    config: BoardConfig, first_click: Position, candidate_seed: int,
    strategy: PlacementStrategy = PlacementStrategy.UNIFORM, *,
    checkpoint: Callable[[], None] | None = None,
) -> Board:
    """Construct or reconstruct a layout before logical validation."""
    if type(candidate_seed) is not int:
        raise TypeError("candidate_seed must be an integer")
    strategy = PlacementStrategy(strategy)
    rng = Random(candidate_seed)
    if strategy is PlacementStrategy.UNIFORM:
        return Board.generate(config, first_click, rng)

    protected = _protected_start(config, first_click)
    if not config.mine_count:
        if checkpoint is not None:
            checkpoint()
        return Board(config, frozenset())

    eligible = []
    for index, position in enumerate(config.positions()):
        if checkpoint is not None and index % 64 == 0:
            checkpoint()
        if position not in protected:
            eligible.append(position)
    anchors = rng.sample(eligible, min(4, len(eligible)))
    ranked = []
    for index, (row, column) in enumerate(eligible):
        if checkpoint is not None and index % 64 == 0:
            checkpoint()
        # Compact randomized patches with variation along their boundaries.
        distance = min(max(abs(row - r), abs(column - c)) for r, c in anchors)
        ranked.append((2 * distance + 2.25 * rng.random(), (row, column)))
    ranked.sort()
    if checkpoint is not None:
        checkpoint()
    return Board(config, frozenset(position for _, position in ranked[:config.mine_count]))
