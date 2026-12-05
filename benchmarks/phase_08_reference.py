"""Small-board oracles and exhaustive engine checks for Phase 8 validation."""

from collections import defaultdict, deque
from collections.abc import Iterator, Mapping
from itertools import combinations, product
from random import Random

from minesweeper import Board, BoardConfig, CellState, Game, GameState, Position


def coordinates(rows: int, columns: int) -> tuple[Position, ...]:
    return tuple(product(range(rows), range(columns)))


def adjacent(first: Position, second: Position) -> bool:
    return max(abs(first[0] - second[0]), abs(first[1] - second[1])) == 1


def consistent_layouts(
    cells: tuple[Position, ...], total: int, clues: Mapping[Position, int],
    confirmed: frozenset[Position] = frozenset(),
) -> list[frozenset[Position]]:
    """Enumerate complete mine layouts and test the original clues directly."""
    hidden = set(cells) - clues.keys() - confirmed
    remaining = total - len(confirmed)
    if not 0 <= remaining <= len(hidden) or set(clues) & confirmed:
        return []
    layouts = []
    for extra in combinations(sorted(hidden), remaining):
        mines = confirmed.union(extra)
        if all(sum(adjacent(clue, cell) for cell in mines) == count for clue, count in clues.items()):
            layouts.append(mines)
    return layouts


def forced_values(
    unknown: frozenset[Position], layouts: list[frozenset[Position]],
) -> tuple[frozenset[Position], frozenset[Position]]:
    if not layouts:
        raise ValueError("No feasible layout establishes a forced value.")
    possible_mines = frozenset.union(*layouts)
    always_mines = frozenset.intersection(*layouts)
    return unknown - possible_mines, unknown & always_mines


def clue_states(
    rows: int, columns: int, *, include_confirmations: bool = False,
) -> Iterator[tuple[int, dict[Position, int], frozenset[Position], list[frozenset[Position]]]]:
    """Group all layouts by the exact visible clue state they can produce."""
    cells = coordinates(rows, columns)
    states = defaultdict(list)
    for marks in product(range(4 if include_confirmations else 3), repeat=len(cells)):
        mines = frozenset(cell for cell, mark in zip(cells, marks) if mark >= 2)
        if len(mines) == len(cells):
            continue
        confirmed = frozenset(cell for cell, mark in zip(cells, marks) if mark == 3)
        visible = tuple((cell, sum(adjacent(cell, mine) for mine in mines))
                        for cell, mark in zip(cells, marks) if mark == 1)
        states[len(mines), visible, confirmed].append(mines)
    for (count, visible, confirmed), layouts in states.items():
        yield count, dict(visible), confirmed, layouts


def flood(
    first: Position, clues: Mapping[Position, int], flags: frozenset[Position],
) -> frozenset[Position]:
    if first in flags:
        return frozenset()
    reached = {first}
    queue = deque([first])
    while queue:
        cell = queue.popleft()
        if clues[cell] == 0:
            for neighbor in clues:
                if neighbor not in reached and neighbor not in flags and adjacent(cell, neighbor):
                    reached.add(neighbor)
                    queue.append(neighbor)
    return frozenset(reached)


def engine_sweep() -> dict[str, int]:
    """Replay the Phase 1 matrix plus an independently chosen blocked flood."""
    counts = {"layouts_and_wins": 0, "losses": 0, "blocked_floods": 0}
    for rows, columns in product(range(1, 5), repeat=2):
        cells = coordinates(rows, columns)
        for count, first, seed in product(range(len(cells)), cells, (0, 1, 17, -73)):
            context = rows, columns, count, first, seed
            config = BoardConfig(rows, columns, count)
            layout = Board.generate(config, first, Random(seed))
            mines = layout.mines
            preferred = frozenset(cell for cell in cells if cell == first or adjacent(first, cell))
            protected = preferred if len(cells) - len(preferred) >= count else {first}
            assert len(mines) == count and mines <= set(cells) and mines.isdisjoint(protected), context
            clues = {cell: sum(adjacent(cell, mine) for mine in mines) for cell in cells if cell not in mines}
            game = Game(config, seed=seed)
            revealed = game.reveal(first)
            assert revealed == flood(first, clues, frozenset()), context
            for cell in cells:
                state = game.cell_at(cell)
                if cell in revealed:
                    assert state.state is CellState.REVEALED and state.adjacent_mines == clues[cell], context
                else:
                    assert state.state is CellState.HIDDEN and state.adjacent_mines is None, context
            restarted = game.restart()
            assert restarted._board is game._board and restarted.opening == game.opening, context
            assert all(restarted.cell_at(cell) == game.cell_at(cell) for cell in cells), context
            if mines and game.state is GameState.ACTIVE:
                victim = min(mines)
                assert restarted.reveal(victim) == {victim} and restarted.state is GameState.LOST, context
                assert restarted.cell_at(victim).state is CellState.EXPLODED, context
                assert not restarted.reveal(first) and not restarted.flag(victim), context
                counts["losses"] += 1
            for cell, clue in clues.items():
                game.reveal(cell)
                assert game.cell_at(cell).adjacent_mines == clue, context
            assert game.state is GameState.WON, context
            counts["layouts_and_wins"] += 1
            blocked = next((cell for cell in sorted(revealed) if cell != first), None)
            if blocked is not None:
                flagged = Game(config, seed=seed)
                assert flagged.flag(blocked), context
                assert flagged.reveal(first) == flood(first, clues, frozenset({blocked})), context
                assert flagged.cell_at(blocked).state is CellState.FLAGGED, context
                counts["blocked_floods"] += 1
    return counts
