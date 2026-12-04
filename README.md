# No-Guess Minesweeper

No-Guess Minesweeper provides a terminal game and a Python API for generating boards that can be completed by deduction. The terminal game uses randomly placed mines. Its first reveal is safe, and later moves may require guessing.

## Play

Use Python 3.10 or later. From the project root, run the game with the default 9 × 9 board and 10 mines. Gameplay uses only the Python standard library.

```sh
python -m minesweeper
```

To choose the board dimensions, mine count, and seed, pass them on the command line.

```sh
python -m minesweeper --rows 9 --columns 12 --mines 20 --seed 17
```

Rows and columns start at **1**.

| Command | Action |
| --- | --- |
| `reveal 5 5` | Reveal row 5, column 5. Zeroes automatically open adjacent unflagged cells. |
| `flag 1 2` | Mark row 1, column 2 as a suspected mine and keep it covered. |
| `unflag 1 2` | Remove the flag so the cell can be revealed. |
| `quit` | Exit the game. |

The board uses `.` for a hidden cell, `F` for a flag, and `*` for the mine that ends the game. A number counts neighboring mines, including diagonals. Reveal every safe cell to win.

The game places mines on the first successful reveal. It protects the clicked square and its in-bounds neighbors when there is room for all the mines elsewhere. On denser boards it protects the clicked square alone. To reproduce a layout, use the same seed, dimensions, mine count, first-click coordinates, and engine and Python versions.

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

`GenerationOptions` sets attempt, time, and solver-work limits. `GenerationOptions(detailed_diagnostics=True)` summarizes proven ambiguities after candidate selection. Each result includes its terminal status and candidate records. [Phase 4 report](reports/PHASE_04_REPORT.md)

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
- [`tests/`](tests/) contains engine and CLI tests.

The [roadmap](ROADMAP.md) covers the logical solver, verified board generation, and desktop interface. The [Phase 1 report](reports/PHASE_01_REPORT.md) records implementation decisions and test results.
