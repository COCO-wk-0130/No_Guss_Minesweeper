"""A terminal interface that uses only the public gameplay API."""

import argparse
from collections.abc import Sequence
from random import Random

from .board import BoardConfig, Position
from .difficulty import Difficulty
from .game import CellState, Game, GameState
from .generator import GenerationOptions, GenerationStatus, generate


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
    parser = argparse.ArgumentParser(description="Play No-Guess Minesweeper.")
    parser.add_argument("--rows", type=int, default=9)
    parser.add_argument("--columns", type=int, default=9)
    parser.add_argument("--mines", type=int, default=10)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--random", action="store_true", help="play with traditional random placement")
    parser.add_argument("--difficulty", choices=[level.value for level in Difficulty], default=Difficulty.ANY.value,
                        help="logical difficulty for verified generation")
    parser.add_argument("--max-attempts", type=int, default=100, help="verified generation attempt limit")
    parser.add_argument("--generation-seconds", type=float, default=5.0, help="verified generation time limit")
    options = parser.parse_args(argv)
    difficulty = Difficulty(options.difficulty)
    if options.random and difficulty is not Difficulty.ANY:
        parser.error("--random requires --difficulty any.")
    try:
        config = BoardConfig(options.rows, options.columns, options.mines)
        generation = GenerationOptions(max_attempts=options.max_attempts, max_seconds=options.generation_seconds,
                                       difficulty=difficulty)
    except ValueError as error:
        parser.error(str(error))

    game = Game(config, seed=options.seed)
    retries = Random(options.seed)
    request_seed = options.seed if options.seed is not None else retries.getrandbits(64)
    failures = {
        GenerationStatus.ATTEMPT_LIMIT: "Reached the attempt limit.",
        GenerationStatus.EXECUTION_TIMEOUT: "Reached the generation time limit.",
        GenerationStatus.CORRECTNESS_FAILURE: "Generation could not verify the candidate.",
        GenerationStatus.CANCELLED: "Generation was cancelled.",
    }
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
        if command not in ("reveal", "flag", "unflag"):
            print("Enter reveal, flag, unflag, or quit.")
            continue
        try:
            position = _parse_position(arguments)
            config.validate_position(position)
        except ValueError as error:
            print(f"Invalid move ({error}).")
            continue
        if (command == "reveal" and game.state is GameState.READY and not options.random
                and game.cell_at(position).state is not CellState.FLAGGED):
            flags = (cell for cell in config.positions() if game.cell_at(cell).state is CellState.FLAGGED)
            result = generate(config, position, request_seed, options=generation, initial_flags=flags)
            if result.accepted is None:
                label = "verified" if difficulty is Difficulty.ANY else f"verified {difficulty.value}"
                print(f"No {label} board was generated. {failures[result.status]} Use reveal to retry.")
                request_seed = retries.getrandbits(64)
                continue
            game = result.accepted.game
        else:
            getattr(game, command)(position)
        print(_render_board(game))

    print("You won!" if game.state is GameState.WON else "You hit a mine.")
    return 0
