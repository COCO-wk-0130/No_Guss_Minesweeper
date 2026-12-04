# Phase 02 — Basic Logical Solver

## 1. Objective

Implement a deterministic solver that identifies guaranteed safe cells and mines from individual visible clues. Keep inference independent of the engine's ground truth and stop when the supported rules can make no further progress.

## 2. Implementation Summary

- Added immutable player-visible snapshots, structured deduction records, and a pure single-clue inference operation.
- Added an engine adapter that checks each deduction round, applies proved-safe reveals, and includes flood-fill clues in the next round. It returns `SOLVED`, `STALLED`, `INCONSISTENT`, or `NOT_STARTED`.
- Added unit and integration tests, an independent small-board reference check, and a reproducible preliminary benchmark.
- Reviewed the roadmap, Phase 1 report, and engine interfaces before implementation. The Phase 1 sweep is described in its report. The repository had no reusable test or script for that sweep.

## 3. Files Created

| Path | Purpose |
| --- | --- |
| `minesweeper/solver.py` | Restricted input, pure deductions, validation, and proof records |
| `minesweeper/solver_session.py` | Public engine adapter, iterative execution, and outcomes |
| `tests/test_solver.py` | Pure deduction, constraint validation, and brute-force reference checks |
| `tests/test_solver_session.py` | Engine integration, flag behavior, termination, and indistinguishable layouts |
| `benchmarks/phase_02.py` | Reproducible evaluation and ground-truth verification |
| `benchmarks/phase_02_results.csv` | Raw measurements for all 300 benchmark boards |
| `reports/PHASE_02_REPORT.md` | Phase 2 implementation, evidence, and handoff |

All seven Phase 2 files are new. The engine, CLI, and Phase 1 test files have the same contents as at `v0.1.0`.

## 4. Solver Architecture

`deduce(view)` returns structured deductions or a contradiction. Each record identifies the technique, clue coordinates and value, adjacent confirmed mines, unresolved neighbors, remaining mine count, proven cells, and an explanation. Records follow row-major clue order. Multiple clues can independently prove the same cell, so the trace keeps each source and execution applies each target at most once.

`solve(game)` obtains views through `view_from_game`, using the engine's public configuration and cell operations. It checks the entire round before recording mines or changing the game. Confirmations are kept in the solver session and are available to the next round. The adapter reveals proven safe cells in row-major order and lets the engine perform flood fill. Every successful round resolves at least one unknown cell through confirmation or reveal, so a finite board bounds the number of rounds. A game awaiting its first reveal returns `NOT_STARTED`. A previously lost game returns `INCONSISTENT`.

## 5. Restricted Input Design

The snapshot holds the immutable dimensions and total mine count, a copied read-only mapping of revealed coordinates to clue values, and frozen sets of hidden cells, flags, and confirmed mines. Flags and confirmed mines are distinct subsets of the hidden cells and may overlap. The deduction function accepts only `SolverView`. It has no game or layout reference and receives clue values solely for revealed cells.

Ordinary flags have no effect on the equations. A flag on an unresolved cell stays in place unless a proof establishes that the cell is safe and the solver needs to reveal it. Confirming a mine updates logical knowledge without changing the player's flags.

## 6. Deduction Rules and Soundness

For a revealed clue of value `N`, let `F` count its confirmed adjacent mines and let `U` be its unresolved adjacent cells. Revealed neighbors are safe. For any arrangement that satisfies the visible clues and confirmations, exactly `R = N - F` of the cells in `U` are mines.

- **Guaranteed mines.** If `U` is nonempty and `R = |U|`, every member of `U` must be a mine. A safe member would leave fewer than `R` possible mine positions.
- **Guaranteed safe cells.** If `U` is nonempty and `R = 0`, every member of `U` must be safe. A mine there would raise the adjacent total above `N`.

These rules preserve truth from initially valid clues. A confirmed mine remains sound when used in a later equation because it came from an earlier proven deduction. The engine's flood fill reveals only safe neighbors of a zero. Together these facts justify every reveal made by the solver from a valid game state.

The solver checks coordinates, clue ranges, cell classifications, remaining mine counts, and the total mine count. It rejects a batch if any cell is proved both safe and mined or if the conclusions exceed the available safe cells or mines. An inconsistent batch supplies no moves. The total mine count is used for consistency checks and completion accounting, while individual clues supply all deductions.

## 7. Automated Test Results

Tested on Windows with Python 3.15.0 and pytest 9.2.0. The Phase 1 baseline passed **101 tests in 0.52 seconds**. The complete suite passed **145 tests in 0.61 seconds**, including **44 Phase 2 tests**.

| Acceptance criterion | Verification |
| --- | --- |
| Sound guaranteed-safe and guaranteed-mine rules | Hand-constructed clues and an independent reference over all 4,032 layout and visible-state pairs for 2 × 3 boards with at least one safe cell |
| Restricted and immutable input | Snapshot copy and attribute checks, visible clue reads, and rejection of live game and layout objects by inference |
| Deterministic proofs and correct behavior under ambiguity | Row-major ordering, duplicate proof tests, and two different mine arrangements with identical visible clues and flags that both stall |
| Contradictions prevent execution | Invalid-input fixtures and an integration test that rejects a conflicting round before any reveal or unflag |
| Iteration and termination | A four-round solve using flood-fill clues, already-won and unstarted games, and an engine that declines a reveal |
| Ordinary flags remain assumptions | Fixtures with both correct and incorrect flags, including unflagging a safe cell only after a proof |

The test reference groups all compatible layouts by their visible clues, confirmed mines, and total mine count. Every returned claim agreed with every layout in its group.

## 8. Preliminary Benchmark Results

The benchmark uses seeds `0` through `99` for each configuration. The initial reveal is at `(rows // 2, columns // 2)` in zero-based coordinates. The three starting coordinates were `(4, 4)`, `(8, 8)`, and `(8, 15)`. Solver time includes view construction, inference, and engine operations after the initial reveal. It excludes board placement, the initial reveal, and ground-truth verification. Deduction counts are per-board distinct positions. A flood-fill reveal counts only if a deduction separately proved that position.

| Board | Boards | Solved | Stalled | Inconsistent | Completion | Mean solver time | Safe deductions | Mine deductions | Invalid deductions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 9 × 9, 10 mines | 100 | 63 | 37 | 0 | 63% | 1.355 ms | 1,536 | 846 | 0 |
| 16 × 16, 40 mines | 100 | 26 | 74 | 0 | 26% | 7.248 ms | 6,398 | 2,970 | 0 |
| 16 × 30, 99 mines | 100 | 1 | 99 | 0 | 1% | 10.247 ms | 6,937 | 3,313 | 0 |
| **Total** | **300** | **90** | **210** | **0** | **30%** | **6.283 ms** | **14,871** | **7,129** | **0** |

The benchmark compared each claim with a ground-truth layout reconstructed outside the solver from the same board parameters and seed. A second run with `PYTHONHASHSEED=31` reproduced all 300 rows on every non-timing field. Timing measurements vary by run. The [raw CSV](../benchmarks/phase_02_results.csv) contains one row per board.

To reproduce the run from the repository root, use the Python version used above and choose a separate output file if keeping the checked-in measurements.

```sh
python -m benchmarks.phase_02 --output phase_02_replay.csv
```

## 9. Known Limitations

- Single-clue reasoning stalls on genuine ambiguity and on boards that require stronger deductions. Completion rates describe this seed set and first-click policy.
- Contradiction detection is local to individual clues, directly conflicting conclusions, and mine-count consistency bounds. Globally unsatisfiable systems of overlapping constraints can pass these checks.
- Structurally malformed snapshot inputs, such as non-integer clues or malformed coordinates, raise `TypeError` at construction. A well-formed snapshot with contradictory values returns a diagnostic and no deductions.
- Verification used Python 3.15.0 on Windows. Board sampling and timings are documented for that environment.

## 10. Unresolved Issues

None identified within the requested Phase 2 scope.

## 11. Deviations from Requirements

None.

## 12. Phase Completion Assessment

Phase 2 meets the acceptance criteria and is ready for review and merge approval. All Phase 1 and Phase 2 tests passed, the benchmark replay reproduced all non-timing results, and neither the independent reference nor the preliminary evaluation found an invalid deduction. The mathematical guarantee for each individual rule follows from its clue equation. The empirical checks test the implementation of those rules.

## 13. Recommended Phase 3 Priorities

Begin with explicit constraints and subset deductions. Extend the independent reference tests as overlapping-constraint reasoning is introduced. Add component decomposition and bounded exact search incrementally, returning an unresolved result whenever search limits prevent a complete proof.

## 14. Git Handoff

- **Branch** `feature/phase-02-basic-solver`.
- **Recommended commit message** `Implement Phase 2 basic Minesweeper solver`.
- **Proposed version and tag** `0.2.0` and `v0.2.0`.
- **Merge readiness** The branch carries the existing README commit `4dc3623` as its base. The current `main` is an ancestor. A fast-forward after the Phase 2 commit would include both changes.

Recommended commands after explicit approval for the commit, merge, and tag.

```powershell
git status --short --branch
git add -- minesweeper/solver.py minesweeper/solver_session.py tests/test_solver.py tests/test_solver_session.py benchmarks/phase_02.py benchmarks/phase_02_results.csv reports/PHASE_02_REPORT.md
git diff --cached --check
git commit -m "Implement Phase 2 basic Minesweeper solver"
git switch main
git merge --ff-only feature/phase-02-basic-solver
git tag -a v0.2.0 -m "Phase 2 basic logical solver"
```
