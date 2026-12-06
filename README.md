# No-Guess Minesweeper

**[Play Online](https://coco-wk-0130.github.io/No_Guss_Minesweeper/)** · [Run the Python reference](#run-from-source)

No-Guess Minesweeper is a game for players who want to solve Minesweeper by deduction. Every successfully generated verified board has a complete independently checked logical solution from its specified starting state. You can complete it without guessing by using correct deductions.

Incorrect moves or flags can still cause a loss. Generation can exhaust its attempt or time budget. A failed request leaves the board ready to retry and never substitutes an unverified layout. Traditional mode uses random placement and may require guessing.

![Small verified board in the light theme with the final hint level visible](reports/screenshots/phase_09_hint_answer.png)

## Play in a browser

The Web Demo is a public testing version for desktop browsers. On startup the browser downloads Pyodide from jsDelivr and starts the game in a Web Worker. Players only need a browser and an internet connection for startup.

- **Verified No-Guess** independently replays a complete logical solution before accepting a board. **Traditional** offers first-click safety and can require guessing.
- Choose Small (9 × 9, 10 mines), Medium (16 × 16, 40 mines), or Large (16 × 30, 99 mines). Verified mode supports Any, Easy, Normal, Hard, and Expert. Exact tiers can reach the five-second or 100-attempt generation budget. Retry or choose Any for a more reliable start.
- Left-click to reveal and right-click to place or remove a flag. To chord, left-click a revealed number when the adjacent flag count matches it. **Restart** replays the same opening, and **New Game** waits for your next first reveal.

For feedback, include your browser version, game settings, and steps to reproduce. [Report a bug on GitHub Issues](https://github.com/COCO-wk-0130/No_Guss_Minesweeper/issues) · [Web Demo guide](web/README.md)

## Python reference

The Python source is available for desktop and terminal play. It will serve as the reference for the future Godot and GDScript version. [Run from source](#run-from-source) · [Godot roadmap](ROADMAP.md#future-godot-migration)

## Windows portable build

The Windows x64 package includes Python and Tcl/Tk and asks for license acceptance on first launch. Public binary distribution is pending resolution of the Microsoft runtime agreement requirements. [Windows packaging and verification](reports/WINDOWS_V1_2_0_RELEASE_REPORT.md)

## Play on the desktop

- **Reveal** with a left-click. Right-click to flag or unflag. Left-click or middle-click an open clue to reveal its covered neighbors when the adjacent flag count matches. Incorrect flags may cause a loss.
- **Keyboard** Tab to the board, move with the arrow keys, and press Enter or Space to reveal or chord. Press `F` to toggle a flag.
- **New Game** clears the board. **Restart Board** returns to the saved layout, original reveal, and original flags. The timer starts again from zero.
- **Board**, **Difficulty**, and **Mode** are separate choices. Traditional mode uses random placement, and Any selects a verified board without requesting an exact category.
- **Settings** supports custom dimensions and mine count, light and dark themes, a seed, cell size, generation limits, and optional on-screen play statistics. The desktop allows up to 48 rows and 64 columns. A blank cell-size setting uses automatic sizing, and larger grids scroll.

The first reveal starts background generation in no-guess mode. Defaults are 100 attempts and five seconds. Cancel at any time, or choose a cell again after a failure. The original selection and flags remain in place. After acceptance, the interface shows the layout seed. The play timer starts when the accepted board appears and stops on a win or loss. The mine counter subtracts player flags from the total. [Phase 6 report](reports/PHASE_06_REPORT.md) · [Desktop acceptance checklist](reports/PHASE_06_GUI_CHECKLIST.md)

### Ask for a hint

After the first reveal, select **Hint** or press `H`. Keep using the same control to advance through three levels.

1. **Highlight** outlines the clues and marks the surrounding area with a dotted border.
2. **Explain Hint** describes the relationship between the clues and the hidden cells.
3. **Show Answer** marks verified safe cells with **✓** and verified mines with **×**. Unflag a safe cell before revealing it.

Select **Dismiss Hint** or press Escape to close the panel. Reveals, flag changes, restarts, and new games clear the current hint. You still choose which cells to reveal or flag. Hints start from the clues you can see and the board's total mine count. Ordinary flags are treated as assumptions until a proof confirms their values.

Traditional mode can reach a position with no guaranteed move. The hint panel distinguishes that result from a search or verification that reaches its limit. Optional statistics show requests, verified hints, levels viewed, techniques, and local computation time for the current game. [Phase 7 report](reports/PHASE_07_REPORT.md)

When a flag can be proved correct, Hint checks whether that fact helps identify a new action. An answer that only confirms existing flags says so, and a proved safe flag is marked for you to remove. If the separate flag consistency check runs out of work, the panel reports it as unresolved. [Phase 8D report](reports/PHASE_08D_GUI_OPTIMIZATION_REPORT.md)

See a [Large verified board in Dark](reports/screenshots/phase_09_large_verified_dark.png), the [difficulty selector](reports/screenshots/phase_09_difficulty_selection.png), and the [Highlight](reports/screenshots/phase_09_hint_highlight.png) and [Explain](reports/screenshots/phase_09_hint_explain.png) levels. These are captures of the running application.

## Run from source

Install Python 3.10 or later with Tkinter for the desktop. The game uses the Python standard library. Clone the tagged source or extract the source archive from GitHub.

```sh
git clone --branch v1.0.0 https://github.com/COCO-wk-0130/No_Guss_Minesweeper.git
cd No_Guss_Minesweeper
python -m minesweeper.desktop
```

If Tk fails to initialize, run `python -m tkinter` to check your interpreter's Tcl/Tk installation. Use `python3` in these commands if that is how your system names Python. The terminal game runs without Tkinter.

## Play in the terminal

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

Exact requests stop when the requested capability conclusively stalls below GLOBAL. A candidate rejected at that point has no full difficulty or ambiguity classification. For complete diagnostics, use `GenerationOptions(evaluation_policy=EvaluationPolicy.FULL, detailed_diagnostics=True)`, with `EvaluationPolicy` from `minesweeper.generator`.

Uniform placement is the default. For an opt-in EASY experiment, pass `placement_strategy=PlacementStrategy.CLUSTERED_V1` in `GenerationOptions`, using `PlacementStrategy` from `minesweeper.candidate_placement`. In the Large-board holdout it often opened almost all safe cells immediately. The accepted board's `placement_strategy`, `candidate_seed`, configuration, and starting coordinate reproduce its layout through `construct_candidate`. [Phase 8C report](reports/PHASE_08C_GENERATION_OPTIMIZATION_REPORT.md)

## Validation and known limitations

The source release was checked on Windows 11 with Python 3.13.15 and mapped Tk windows. Earlier Windows source validation also covered Python 3.10.21 and 3.15.0. The desktop remains unverified here on other operating systems. [Source release validation](reports/PHASE_09_SOURCE_REPORT.md) · [Phase 8E validation](reports/PHASE_08E_VALIDATION_REPORT.md)

The default five-second, 100-attempt budget completed all 900 ANY holdout requests. Large EASY accepted 4 of 60 requests, Large EXPERT accepted 45 of 60, and Small HARD accepted 55 of 60. These are sample results. Custom boards can behave differently. Choose ANY for a more reliable verified start or retry the exact tier. Long generation can delay UI callbacks, and some advanced hints have long explanations. Logical difficulty describes the minimum sufficient supported solver capability. Human difficulty ratings remain unvalidated. [Consolidated Phase 8 results](reports/PHASE_08_REPORT.md)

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
- [`minesweeper/desktop/`](minesweeper/desktop/) contains the Tk interface, desktop game controller, and generation worker.
- [`tests/`](tests/) contains engine, CLI, and desktop tests. Tk window tests skip if a graphical environment is unavailable.

The [roadmap](ROADMAP.md) covers the logical solver, verified board generation, and desktop interface. The [Phase 1 report](reports/PHASE_01_REPORT.md) records implementation decisions and test results.

Project source is licensed under MIT. [License](LICENSE) · [Changelog](CHANGELOG.md)
