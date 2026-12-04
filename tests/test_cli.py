import subprocess
import sys
from pathlib import Path
from random import Random

import pytest

from minesweeper import Board, BoardConfig


def run_cli(*arguments, commands=""):
    return subprocess.run(
        [sys.executable, "-m", "minesweeper", *arguments],
        input=commands,
        text=True,
        capture_output=True,
        cwd=Path(__file__).resolve().parents[1],
        timeout=10,
    )


def test_cli_plays_a_game_with_one_based_coordinates():
    result = run_cli(
        "--rows", "1", "--columns", "2", "--mines", "0", "--seed", "17",
        commands="\nflag 1 2\nreveal 1 1\nunflag 1 2\nREVEAL 1 2\n",
    )
    assert result.returncode == 0
    assert result.stderr == ""
    assert "Mines 0 | Flags 1" in result.stdout
    assert "\n1 0 F\n" in result.stdout
    assert "\n1 0 0\nYou won!" in result.stdout


def test_cli_reports_a_loss():
    layout = Board.generate(BoardConfig(2, 2, 2), (0, 0), Random(1))
    mine_row, mine_column = min(layout.mines)
    result = run_cli(
        "--rows", "2", "--columns", "2", "--mines", "2", "--seed", "1",
        commands=f"reveal 1 1\nreveal {mine_row + 1} {mine_column + 1}\n",
    )
    assert result.returncode == 0
    assert result.stderr == ""
    assert "*" in result.stdout
    assert "You hit a mine." in result.stdout


def test_cli_recovers_from_invalid_commands_and_coordinates():
    result = run_cli(commands="dig 1 1\nreveal 1\nflag abc 2\nunflag 0 2\nquit\n")
    assert result.returncode == 0
    assert result.stderr == ""
    assert "Enter reveal, flag, unflag, or quit." in result.stdout
    assert "Invalid move (enter a row and column" in result.stdout
    assert "Invalid move (row and column must be integers)" in result.stdout
    assert "Invalid move (position is outside the board)" in result.stdout


@pytest.mark.parametrize(
    ("arguments", "error"),
    [
        (("--rows", "0"), "rows and columns must be positive"),
        (("--mines", "81"), "mine count must be"),
    ],
)
def test_cli_rejects_invalid_configurations(arguments, error):
    result = run_cli(*arguments)
    assert result.returncode == 2
    assert error in result.stderr


def test_cli_can_exit_cleanly_at_end_of_input():
    result = run_cli()
    assert result.returncode == 0
    assert result.stderr == ""
    assert "Mines 10 | Flags 0" in result.stdout
