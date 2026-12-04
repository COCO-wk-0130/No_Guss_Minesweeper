# Phase 04 — No-Guess Board Generation

## 1. Objective

Generate a fixed, first-click-safe board and return it only with a verified complete logical solution. Record why each candidate was rejected and reserve unavoidable-guess classifications for a completed GLOBAL proof.

## 2. Baseline and Implementation

The work began on `feature/phase-04-no-guess-generator` at `v0.3.0` (`8f16b61`). All **196 baseline tests passed in 1.10 seconds** on Windows with Python 3.15.0 and pytest 9.2.0. The Phase 2 and Phase 3 CSV files were preserved.

`generate(config, first_click, master_seed, options=...)` samples the first candidate with the master seed, then draws retry seeds from a private seeded random generator. It uses the engine's existing first-click protection. The `Game.from_layout` constructor starts independently playable sessions on the same immutable layout. Validation and replay use their own sessions. The returned player game opens only the selected first click and its normal flood-fill region.

Generation defaults to GLOBAL capability, 100 attempts, the Phase 3 deterministic solver budgets, and core diagnostics. The caller can configure attempt, request time, and per-solve limits. The request deadline is cooperative and caps both solving and replay. A request can exhaust its attempts even when its individual candidates fail by different causes. Correctness failures stop the request and retain the failing candidate record.

## 3. Acceptance and Trace Verification

Acceptance requires the solver to win on the candidate and the recorded trace to win again from the original start. The verifier reconstructs visible information for each round, recomputes the deterministic proof, compares the structured evidence and claimed cells, and applies the proven safe moves. Explanatory text can change independently of the proof. A separate layout audit checks the recorded safe and mine claims against ground truth outside inference.

Each initial flood reveal follows the zero-clue rule. Every subsequent reveal is implied by a replayed deduction or a resulting zero region. Induction over the certificate establishes that every revealed cell is safe and that the complete solution needs no guess from the chosen start. A stalled, ambiguous, interrupted, contradictory, or unverified candidate provides no player game. Benchmark auditing reconstructs the seeded layout and also exercises the returned player game through the trace, outside generation timings.

## 4. Guess-Situation Analysis

### Failure classification

| Candidate rejection | Evidence |
| --- | --- |
| `INSUFFICIENT_CAPABILITY` | The selected solver stopped without a proof of ambiguity. |
| `PROVEN_UNAVOIDABLE_GUESS` | The terminal GLOBAL analysis completed and found compatible arrangements with both values possible for each unresolved cell. |
| `COMPUTATIONAL_LIMIT` | A deterministic work, component-size, or search budget prevented the solver or verifier from finishing. |
| `EXECUTION_TIMEOUT` | The solver, verifier, or request reached its wall-clock deadline. A request can time out before starting a candidate. |
| `INCONSISTENT_CONSTRAINTS` | The solver reported inconsistent visible constraints. |
| `INVALID_DEDUCTION` | A recorded claim or solver action disagreed with the candidate's fixed layout. |
| `TRACE_VERIFICATION_FAILED` | A reported solution failed proof replay or failed to reveal every safe cell. |
| `INTERNAL_ERROR` | An unexpected implementation failure or unsupported terminal result occurred. |

The original solver statuses remain intact. `LIMIT_REACHED` now carries a work or timeout subtype. A terminal `AMBIGUOUS` result retains its completed GLOBAL proof. Partial searches identify unresolved cases, and a locally ambiguous component does not establish unavoidable guessing while another cell is forced.

### Ambiguity evidence

The optional analysis reads the completed proof. It records component sizes and the number of component assignments in globally supported mine-count layers. It identifies two-cell, three-cell, larger, independently ambiguous, unconstrained, and globally coupled patterns. A variable number of mines in a component or outside region demonstrates multiple global allocations. Two or more components with fixed supported mine counts and multiple assignments are sufficient to label independent ambiguity. This independence test is conservative when a component supports several mine counts.

An exact 50/50 label requires a symmetric pair under the uniform distribution over all compatible layouts. A constrained two-cell component qualifies when its only supported count is one and both swapped placements exist. Two unconstrained cells qualify when every global allocation leaves exactly one mine for the pair. In both cases swapping the pair preserves all outside placements and pairs the compatible layouts one to one. Other two-cell ambiguity gets a structural label only. No inferred probability is used for a move.

The diagnostic pass uses existing proof statistics and does not enumerate additional layouts. Its bounds apply per diagnosed candidate. Detailed work runs after candidate selection, outside the generation deadline and timings. A cutoff retains the core reason and marks component details partial. Errors in optional reporting are recorded separately.

### Benchmark method and generation outcomes

The benchmark used the Phase 3 configuration and center-start policy, GLOBAL capability, master seeds `0` through `99` per configuration, and a cap of **12 attempts per request**. The beginner, intermediate, and expert labels identify the 9 × 9 with 10 mines, 16 × 16 with 40 mines, and 16 × 30 with 99 mines configurations. They are configuration labels for this comparison. There were no wall-clock cutoffs during measurement. Optional detailed diagnostics were enabled.

| Configuration | Requests | Accepted | Failed requests | Request failure rate | Candidates | Rejected candidates | Proven forced-guess rate per candidate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Beginner | 100 | 100 | 0 | 0.0% | 108 | 8 | 7.4% |
| Intermediate | 100 | 100 | 0 | 0.0% | 141 | 41 | 29.1% |
| Expert | 100 | 93 | 7 | 7.0% | 500 | 407 | 81.4% |
| **Total** | **300** | **293** | **7** | **2.3%** | **749** | **456** | **60.9%** |

All rejected candidates in this run were proven unavoidable guesses. All seven failed requests exhausted their attempt budgets. Candidate-level resource-limit and internal correctness failure rates were each **0%** for all three configurations. There were zero diagnostic errors and **zero invalid accepted boards** in the separate accepted-board audit. The raw candidate CSV records rejections and proven status per layout. The request CSV records accepted seeds and failures separately. [Candidate CSV](../benchmarks/phase_04_candidates.csv) · [Request CSV](../benchmarks/phase_04_requests.csv) · [Summary CSV](../benchmarks/phase_04_summary.csv)

The original Phase 3 GLOBAL run and the 300 first attempts matched on configuration, seed, starting coordinate, and solver outcome. Both had **182 solved** and **118 ambiguous** first layouts. The additional 111 accepted requests came from retries.

### Ambiguity distributions

Frequencies below use proven ambiguous candidates with complete details as the denominator. Classes can overlap. All 456 proven ambiguous candidates were described fully in this run.

| Configuration | Ambiguous | Two-cell | Exact 50/50 | Three-cell | Larger component | Multiple independent | Unconstrained | Global allocations | Other |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Beginner | 8 | 3 (37.5%) | 3 (37.5%) | 1 | 4 | 0 | 4 | 4 | 0 |
| Intermediate | 41 | 14 (34.1%) | 13 (31.7%) | 4 | 27 | 3 | 22 | 19 | 0 |
| Expert | 407 | 173 (42.5%) | 168 (41.3%) | 72 | 362 | 93 | 341 | 326 | 0 |
| **Total** | **456** | **190 (41.7%)** | **184 (40.4%)** | **77** | **393** | **96** | **367** | **349** | **0** |

The six candidates with a two-cell label and no certified 50/50 illustrate why size alone is insufficient. The larger-component, unconstrained-cell, and global-allocation categories occurred in 86.2%, 80.5%, and 76.5% of proven ambiguous candidates, respectively. The summary CSV includes the frequencies of every class by configuration.

### Progress and diagnostic cost

The completion percentage averages safe cells revealed over proven ambiguous candidates. Unresolved counts average hidden cells whose values remained unknown at candidate rejection. Core generation time ends before optional summaries and excludes the separate accepted-board audit.

| Configuration | Mean safe cells revealed at ambiguity | Mean unresolved cells at rejection | Mean core time per request | Total detail time | Detail overhead relative to core time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Beginner | 76.23% | 20.63 | 6.465 ms | 0.094 ms | 0.015% |
| Intermediate | 77.79% | 58.83 | 54.926 ms | 0.444 ms | 0.008% |
| Expert | 72.53% | 135.37 | 461.151 ms | 3.041 ms | 0.007% |
| **Total** | **73.06%** | **126.47** | **174.181 ms** | **3.580 ms** | **0.007%** |

A core-only replay with `PYTHONHASHSEED=37` matched all 749 candidate rows and 300 request rows on selection, status, and progress. Reproduce the run from the project root with the same Python environment. Choose a separate output directory to preserve the published measurements.

```sh
python -m benchmarks.phase_04 --output-dir phase_04_replay
python -m benchmarks.phase_04 --core-only --output-dir phase_04_core_replay
```

## 5. Changed Files

| Paths | Change |
| --- | --- |
| `minesweeper/generator.py`, `minesweeper/solution_trace.py`, `minesweeper/generation_diagnostics.py` | Added bounded generation, trace replay, rejection classes, and ambiguity summaries |
| `minesweeper/game.py` | Added fixed-layout start sessions |
| `minesweeper/solver_limits.py`, `minesweeper/constraint_search.py`, `minesweeper/global_constraints.py`, `minesweeper/advanced_solver.py`, `minesweeper/solver_session.py` | Added typed limit causes and retained completed terminal GLOBAL evidence |
| `tests/test_generator.py`, `tests/test_generation_diagnostics.py` | Added acceptance, failure classification, proof, and reporting tests |
| `benchmarks/phase_04.py`, `benchmarks/phase_04_candidates.csv`, `benchmarks/phase_04_requests.csv`, `benchmarks/phase_04_summary.csv` | Added generation benchmark and measurements |
| `README.md`, `reports/PHASE_04_REPORT.md` | Documented the Python API and findings |

## 6. Test Results

The complete suite passed **226 tests in 1.10 seconds**, including 30 new tests and all 196 earlier tests. Tests cover genuine and temporary 50/50 situations, independent components, unbiased and unequally weighted two-cell patterns, forced and ambiguous global allocations, contradictory input, interrupted search, optional diagnostic cutoffs, trace tampering, and seeded retries. Fault injection exercises invalid deductions, inconsistent states, trace failures, exceptions, and diagnostic errors. Candidate and request benchmark rates have a separate denominator test.

## 7. Limitations and Next Steps

- The guarantee applies to boards returned by the verified Python API for their chosen starting coordinate. The existing random terminal entry point keeps its original gameplay.
- The verifier reuses the production deduction rules on a fresh session. The benchmark adds a ground-truth audit and playback on the returned game. An independently implemented advanced proof checker remains a useful future validation tool.
- Exact 50/50 labels cover the proven symmetric two-cell cases above. General probability calculations and independence proofs for variable mine-count allocations are outside the diagnostic method.
- These rates describe the sample, capability, and retry cap used. The expert configuration accounted for every failed request and most diagnostic observations. Measure broader seed groups and alternate starting locations before setting a release retry budget. Profile repeated solver and replay work before optimizing. Keep acceptance tied to a verified complete trace if candidate selection changes.

## 8. Unresolved Issues and Deviations

None identified within the requested generation and diagnostic scope.

## 9. Completion and Git Handoff

Phase 4 meets the generation and diagnostic acceptance criteria. The branch is ready for review and an approved fast-forward merge. The recommended commit message is `feat: add verified generation and guess diagnostics`. Proposed version `0.4.0`, tag `v0.4.0`.

Recommended commands after explicit approval for commit, merge, and tag.

```powershell
git status --short --branch
git add -- README.md minesweeper/advanced_solver.py minesweeper/constraint_search.py minesweeper/game.py minesweeper/global_constraints.py minesweeper/solver_limits.py minesweeper/solver_session.py
git add -- minesweeper/generation_diagnostics.py minesweeper/generator.py minesweeper/solution_trace.py tests/test_generation_diagnostics.py tests/test_generator.py
git add -- benchmarks/phase_04.py benchmarks/phase_04_candidates.csv benchmarks/phase_04_requests.csv benchmarks/phase_04_summary.csv reports/PHASE_04_REPORT.md
git diff --cached --check
git commit -m "feat: add verified generation and guess diagnostics"
git switch main
git merge --ff-only feature/phase-04-no-guess-generator
git tag -a v0.4.0 -m "Phase 4 verified generation and guess diagnostics"
```
