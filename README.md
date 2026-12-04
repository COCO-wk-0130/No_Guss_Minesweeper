# No-Guess Minesweeper

No-Guess Minesweeper provides a terminal game and a Python API for generating boards that can be completed by deduction. The default terminal mode chooses a verified board after the first reveal.

## Play

Use Python 3.10 or later. From the project root, run the game with the default 9 × 9 board and 10 mines. Gameplay uses only the Python standard library.

```sh
python -m minesweeper
```

To choose the board dimensions, mine count, and seed, pass them on the command line.

```sh
python -m minesweeper --rows 9 --columns 12 --mines 20 --seed 17
```

Use `--random` for traditional placement, where the first reveal is safe and later moves may require guessing. Verified generation defaults to 100 attempts and a five-second deadline. Adjust these with `--max-attempts` and `--generation-seconds`. If generation fails, enter another `reveal` command at the same or a different position to retry.

### Choose a logical difficulty

Verified generation defaults to `--difficulty any`. Request an exact category with `--difficulty easy`, `normal`, `hard`, or `expert`. You can combine it with custom dimensions and mine counts.

```sh
python -m minesweeper --difficulty normal --rows 16 --columns 16 --mines 40 --seed 17
```

| Logical difficulty | Minimum sufficient solver capability |
| --- | --- |
| EASY | BASIC |
| NORMAL | SUBSET |
| HARD | CSP |
| EXPERT | GLOBAL |

Small (9 × 9, 10 mines), medium (16 × 16, 40 mines), and large (16 × 30, 99 mines) are physical configurations. A board's logical category depends on what the solver needs from the chosen first reveal and initial flags. These categories describe the solver policy and have yet to be validated against human play. Rare combinations can exhaust the request budget. A retry keeps the requested level and mine count. Exact difficulty selection is available in verified mode, and `--random` requires `any`.

Rows and columns start at **1**.

| Command | Action |
| --- | --- |
| `reveal 5 5` | Reveal row 5, column 5. Zeroes automatically open adjacent unflagged cells. |
| `flag 1 2` | Mark row 1, column 2 as a suspected mine and keep it covered. |
| `unflag 1 2` | Remove the flag so the cell can be revealed. |
| `quit` | Exit the game. |

The board uses `.` for a hidden cell, `F` for a flag, and `*` for the mine that ends the game. A number counts neighboring mines, including diagonals. Reveal every safe cell to win.

The game places mines on the first successful reveal. It protects the clicked square and its in-bounds neighbors when there is room for all the mines elsewhere. On denser boards it protects the clicked square alone. Layout candidates are reproducible with the same seed, dimensions, mine count, starting coordinates, and engine and Python versions. Timing limits can affect how many candidates a request evaluates.

## Generate a verified board

The programmatic generator takes zero-based starting coordinates. It returns a fresh game with the starting reveal already applied if it finds a candidate with a verified, complete solution trace.

```python
from minesweeper import BoardConfig
from minesweeper.generator import generate

result = generate(BoardConfig(9, 9, 10), (4, 4), master_seed=17)
if result.accepted is not None:
    game = result.accepted.game
    trace = result.accepted.trace
```

`GenerationOptions` sets request attempts and time, plus separate `solver_limits` and `verification_limits`. Use `max_seconds=None` for reproducible work-only runs. `GenerationOptions(detailed_diagnostics=True)` summarizes proven ambiguities after candidate selection. Optional `initial_flags` are included in both the verified start and the player's game. [Phase 4 report](reports/PHASE_04_REPORT.md) · [Guess-situation milestone](reports/GUESS_SITUATION_DETECTION_REPORT.md)

For exact selection in Python, pass `GenerationOptions(difficulty=Difficulty.NORMAL)` to `generate`, using `Difficulty` from `minesweeper.difficulty`. The same module provides `evaluate_difficulty(layout, first_click)` for an existing `Board`. A successful stronger solve supplies an upper bound when a weaker run reaches a limit. [Phase 5 report](reports/PHASE_05_REPORT.md)

## Run the tests

Create a virtual environment and install the development requirements from the project root.

**Windows (PowerShell)**

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
& ./.venv/Scripts/python.exe -m pytest -ra
```

**macOS and Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -ra
```

## Project layout

- [`minesweeper/board.py`](minesweeper/board.py) validates board configurations, places mines, and computes adjacent counts.
- [`minesweeper/game.py`](minesweeper/game.py) manages reveals, flags, flood fill, and game outcomes.
- [`minesweeper/cli.py`](minesweeper/cli.py) runs the terminal interface through the public game API.
- [`minesweeper/generator.py`](minesweeper/generator.py) selects and verifies playable layouts.
- [`minesweeper/proof_checker.py`](minesweeper/proof_checker.py) independently checks deduction evidence against visible clues.
- [`minesweeper/difficulty.py`](minesweeper/difficulty.py) measures the minimum sufficient capability and trace metrics.
- [`tests/`](tests/) contains engine and CLI tests.

The [roadmap](ROADMAP.md) covers the logical solver, verified board generation, and desktop interface. The [Phase 1 report](reports/PHASE_01_REPORT.md) records implementation decisions and test results.
