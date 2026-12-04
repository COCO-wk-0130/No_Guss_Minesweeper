"""A terminal interface that uses only the public gameplay API."""

import argparse
from collections.abc import Sequence

from .board import BoardConfig, Position
from .game import CellState, Game, GameState


def _render_board(game: Game) -> str:
    config = game.config
    width = len(str(max(config.rows, config.columns)))
    column_labels = " ".join(f"{column:>{width}}" for column in range(1, config.columns + 1))
    lines = [
        f"Mines {config.mine_count} | Flags {game.flags_placed}",
        " " * (width + 1) + column_labels,
    ]
    glyphs = {CellState.HIDDEN: ".", CellState.FLAGGED: "F", CellState.EXPLODED: "*"}
    for row in range(config.rows):
        cells = []
        for column in range(config.columns):
            cell = game.cell_at((row, column))
            glyph = str(cell.adjacent_mines) if cell.state is CellState.REVEALED else glyphs[cell.state]
            cells.append(f"{glyph:>{width}}")
        lines.append(f"{row + 1:>{width}} " + " ".join(cells))
    return "\n".join(lines)


def _parse_position(arguments: list[str]) -> Position:
    if len(arguments) != 2:
        raise ValueError("enter a row and column, starting at 1")
    try:
        return int(arguments[0]) - 1, int(arguments[1]) - 1
    except ValueError as error:
        raise ValueError("row and column must be integers") from error


def main(argv: Sequence[str] | None = None) -> int:
    """Start a terminal game and return its process exit code."""
    parser = argparse.ArgumentParser(description="Play the No-Guess Minesweeper Phase 1 engine.")
    parser.add_argument("--rows", type=int, default=9)
    parser.add_argument("--columns", type=int, default=9)
    parser.add_argument("--mines", type=int, default=10)
    parser.add_argument("--seed", type=int)
    options = parser.parse_args(argv)
    try:
        config = BoardConfig(options.rows, options.columns, options.mines)
    except ValueError as error:
        parser.error(str(error))

    game = Game(config, seed=options.seed)
    actions = {"reveal": game.reveal, "flag": game.flag, "unflag": game.unflag}
    print("Use reveal ROW COLUMN, flag ROW COLUMN, unflag ROW COLUMN, or quit.")
    print("Row and column numbers start at 1.")
    print(_render_board(game))
    while not game.state.finished:
        try:
            tokens = input("> ").lower().split()
        except EOFError:
            return 0
        except KeyboardInterrupt:
            print()
            return 130

        if not tokens:
            continue
        command, *arguments = tokens
        if command == "quit" and not arguments:
            return 0
        action = actions.get(command)
        if action is None:
            print("Enter reveal, flag, unflag, or quit.")
            continue
        try:
            action(_parse_position(arguments))
        except ValueError as error:
            print(f"Invalid move ({error}).")
            continue
        print(_render_board(game))

    print("You won!" if game.state is GameState.WON else "You hit a mine.")
    return 0
