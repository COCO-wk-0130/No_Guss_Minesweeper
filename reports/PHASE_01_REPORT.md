# Phase 01 — Core Game Engine

## 1. Objective

Deliver a GUI-independent Minesweeper engine, a playable command-line interface, and automated verification of the core rules. The workspace contained no source files, dependency configuration, or Git metadata at the start of the phase.

## 2. Implementation Summary

- Added validated board configuration, immutable board layouts, and player-visible cell snapshots.
- Added seeded mine placement after the first successful reveal, adjacent mine counts, flagging and unflagging, iterative flood fill, and win and loss detection.
- Added a terminal interface for revealing and flagging cells, setting board dimensions and mine count, and supplying an optional seed.
- Preserved all nine development phases and the engineering rules in the project roadmap.

From the project root, run the CLI with Python 3.10 or newer. Gameplay uses the Python standard library.

```powershell
python -m minesweeper --rows 9 --columns 9 --mines 10 --seed 17
```

The CLI uses one-based coordinates. Enter `reveal 5 5`, `flag 1 2`, `unflag 1 2`, or `quit`. A `.` denotes a hidden cell, `F` a flag, and `*` the mine that ended the game.

## 3. Files Created

| Path | Purpose |
| --- | --- |
| `minesweeper/board.py` | Configuration, coordinates, placement, and adjacent mine counts |
| `minesweeper/game.py` | Game lifecycle, flags, reveals, flood fill, and visible cells |
| `minesweeper/__init__.py` | Public engine imports |
| `minesweeper/cli.py`, `minesweeper/__main__.py` | Terminal interface and Python module entry point |
| `tests/test_board.py` | Geometry, configuration, placement, counts, and seed tests |
| `tests/test_game.py` | Lifecycle, reveal, flood fill, flags, terminal states, and error tests |
| `tests/test_cli.py` | End-to-end CLI tests through the Python module entry point |
| `pyproject.toml`, `requirements-dev.txt`, `.gitignore` | Test discovery, test dependency, and local artifact exclusions |
| `ROADMAP.md` | Complete development plan and Git policy |
| `reports/PHASE_01_REPORT.md` | Phase 1 implementation and verification record |

## 4. Architecture and Algorithm Decisions

- `BoardConfig` requires positive dimensions and permits zero mines through one fewer mine than the number of cells. Engine coordinates are zero-based `(row, column)` tuples. The CLI translates coordinates at the boundary.
- `Game` starts in `READY`. Reading cells, flagging, and attempting to reveal a flagged cell leave the layout ungenerated. The first successful reveal generates and stores one immutable `Board` and transitions through `ACTIVE`.
- The sampler uses row-major candidates and a per-game random number generator. It samples without replacement outside the in-bounds portion of the starting 3 × 3 area. If that area leaves too few candidates, the sampler protects just the clicked cell and uses the remaining cells as candidates.
- Each mine contributes one to each in-bounds neighbor's count, including diagonals. The engine holds the layout and exposes only visible cell snapshots through `Game.cell_at`. Hidden and flagged cells have no displayed clue.
- Flood fill uses an explicit stack. It expands from zeros to their unflagged neighbors and reveals numbered boundary cells. Unflagging makes a cell eligible for a later reveal. A repeated reveal on an open cell leaves the state unchanged.
- Revealing every safe cell wins. Revealing a mine loses. `WON` and `LOST` freeze further mutations. Flags are player markings and have no effect on mine placement or the win condition.

## 5. Automated Test Results

The complete suite passed on Windows with Python 3.15.0 and pytest 9.2.0. The Phase 1 run finished with **101 passed in 0.55 seconds**. The Git handoff rerun finished with **101 passed in 0.56 seconds**.

| Acceptance criterion | Verification |
| --- | --- |
| Correct mine placement and adjacent counts | Exact mine counts, in-bounds coordinates, a hand-calculated fixture, and an independent geometric count check |
| Safe first click and preferred starting area | Center, edge, corner, and narrow layouts, including exact capacity and dense fallback cases |
| Empty-cell flood fill | Numbered boundaries, disconnected zero regions, a 2,500-cell empty board, and a single-cell board |
| Flagging and unflagging | Duplicate operations, flags before first reveal, and blocked direct and automatic reveals |
| Win and loss detection | All safe cells revealed, a lost game after exposing a mine, flags alone insufficient to win, and frozen terminal state |
| Invalid configuration and coordinates | Invalid types, negative and zero dimensions, illegal mine counts, malformed and out-of-bounds coordinates, and invalid CLI input |
| Repeated operations and reproducible seeds | A single layout generation, idempotent commands, repeatable layouts, and stable seeding despite prior flag operations |
| Playable CLI | Subprocess tests for the module entry point, one-based moves, win and loss messages, and clean exit |

An additional functional sweep covered every rectangular board from 1 to 4 rows and 1 to 4 columns, every valid mine count, every first-click coordinate, and seeds `0`, `1`, `17`, and `-73`. It passed **3,600 layout and win checks** and **2,362 loss checks** in **0.26 seconds**. The reference computed counts from coordinate distances and used a queue to check flood-fill results. Safe clicks in this check were selected using test-only ground truth.

To run the complete pytest suite in a Windows virtual environment from the project root, use the following commands.

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
& ./.venv/Scripts/python.exe -m pytest -ra
```

## 6. Benchmark Results

The timings above describe verification runs. The generator and solver performance benchmarks belong to Phase 8.

## 7. Known Limitations

- Phase 1 boards are randomly placed and may require guessing. Logically verified board acceptance belongs to Phase 4.
- Seeded reproducibility is scoped to the same engine and Python version, configuration, and first-click coordinate.
- The CLI shows the exploded mine at loss and keeps other covered cells hidden.

## 8. Unresolved Issues

None identified within Phase 1 scope. Verification used Python 3.15.0 on Windows.

## 9. Deviations from the Original Requirements

None.

## 10. Recommended Next Steps

After approval, begin Phase 2 by defining the restricted solver input, then implement and test basic guaranteed-safe and guaranteed-mine deductions on manually constructed visible states.

## 11. Completion Assessment

Phase 1 meets the requested acceptance criteria. The engine, CLI, test suite, and roadmap are ready for review. Phase 2 awaits approval.

## Phase 1 Git Handoff

- **Branch** `feature/phase-01-core-engine` is checked out in a newly initialized local repository. Phase 1 files are untracked pending the first commit. Git ignores the virtual environment, pytest cache, and Python bytecode.
- **Recommended commit message** `Implement Phase 1 Minesweeper engine and CLI`
- **Changed files** 13 files cover the engine, CLI, tests, development configuration, roadmap, and this report. See the [file inventory](#3-files-created).
- **Automated tests** 101 passed in 0.56 seconds on the Git handoff rerun.
- **Recommended version** `0.1.0`, with annotated tag `v0.1.0`.
- **Merge readiness** The tested Phase 1 snapshot is ready to establish `main`. This repository has no prior history, so `main` can point directly to the first approved Phase 1 commit. Later phases can use a feature-branch merge into `main`.

Recommended commands for the initial snapshot and release, subject to approval.

```powershell
git status --short --branch
git add -- .gitignore ROADMAP.md pyproject.toml requirements-dev.txt minesweeper tests reports/PHASE_01_REPORT.md
git diff --cached --check
git diff --cached --stat
git commit -m "Implement Phase 1 Minesweeper engine and CLI"
git switch -c main
git tag -a v0.1.0 -m "Phase 1 core engine"
```
