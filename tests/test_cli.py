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
        "--random", "--rows", "2", "--columns", "2", "--mines", "2", "--seed", "1",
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


def test_default_cli_rejects_a_guess_then_retries_at_a_different_start():
    result = run_cli("--rows", "1", "--columns", "3", "--mines", "1", "--seed", "17",
                     "--max-attempts", "1", commands="reveal 1 2\nreveal 1 1\n")
    assert result.returncode == 0 and result.stderr == ""
    assert "No verified board was generated. Reached the attempt limit. Use reveal to retry." in result.stdout
    assert "\n1 0 1 .\nYou won!" in result.stdout
    assert "AMBIGUOUS" not in result.stdout and "trace" not in result.stdout


def test_default_timeout_stays_hidden_and_random_mode_works_with_the_same_limits():
    options = ("--rows", "1", "--columns", "1", "--mines", "0", "--generation-seconds", "0")
    verified = run_cli(*options, commands="reveal 1 1\nreveal 1 1\nquit\n")
    assert verified.returncode == 0 and verified.stderr == ""
    assert verified.stdout.count("Reached the generation time limit.") == 2
    assert "\n1 .\n" in verified.stdout and "\n1 0\n" not in verified.stdout
    random = run_cli("--random", *options, commands="reveal 1 1\n")
    assert random.returncode == 0 and "You won!" in random.stdout


def test_cli_has_no_layout_before_a_successful_unflagged_reveal():
    result = run_cli("--rows", "1", "--columns", "1", "--mines", "0", "--generation-seconds", "0",
                     commands="flag 1 1\nreveal 1 1\nquit\n")
    assert result.returncode == 0 and result.stderr == ""
    assert "\n1 F\n" in result.stdout
    assert "generation time limit" not in result.stdout


def test_cli_can_request_an_easy_custom_board():
    result = run_cli("--difficulty", "easy", "--rows", "1", "--columns", "1", "--mines", "0",
                     commands="reveal 1 1\n")
    assert result.returncode == 0 and result.stderr == "" and "You won!" in result.stdout


@pytest.mark.parametrize("level", ["normal", "hard", "expert"])
def test_cli_reports_requested_level_when_no_matching_board_is_found(level):
    result = run_cli("--difficulty", level, "--rows", "1", "--columns", "1", "--mines", "0", "--max-attempts", "1",
                     commands="reveal 1 1\nquit\n")
    assert result.returncode == 0 and result.stderr == ""
    assert f"No verified {level} board was generated." in result.stdout
    assert "You won!" not in result.stdout


def test_cli_rejects_traditional_random_play_with_an_exact_logical_difficulty():
    incompatible = run_cli("--random", "--difficulty", "easy")
    assert incompatible.returncode == 2 and "--random requires --difficulty any" in incompatible.stderr
    explicit_any = run_cli("--random", "--difficulty", "any", "--rows", "1", "--columns", "1", "--mines", "0",
                           commands="reveal 1 1\n")
    assert explicit_any.returncode == 0 and "You won!" in explicit_any.stdout
