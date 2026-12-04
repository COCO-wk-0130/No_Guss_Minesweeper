# Phase 03 — Advanced Logical Solver

## 1. Objective

Extend the visible-information solver with subset deduction, exhaustive component solving, and exact reconciliation of the total mine count. Preserve the basic-only API and require a sound proof for every solver action.

## 2. Baseline Verification

Work began from the clean `main` revision `354c79d`, tagged `v0.2.0`. I reviewed the roadmap, both earlier reports, the restricted snapshot, deduction records, and solver-session boundary. The original **145 tests passed in 0.73 seconds** on Windows with Python 3.15.0 and pytest 9.2.0. A Phase 2 benchmark replay matched all 300 rows outside timing. The original [Phase 2 CSV](../benchmarks/phase_02_results.csv) was preserved and checked against the Phase 3 BASIC rows.

Compatibility risks were changing the default solver, proof or round order, the meaning of player flags, and the status used for a basic stall. The acceptance checks were an unchanged BASIC benchmark outside timing, focused tests for each stage, exact agreement with an independent reference on forced values, and zero invalid claims in the matched evaluation. `deduce(view)` and `solve(game)` still select BASIC. The advanced capabilities are opt-in, and new deduction evidence and statuses extend the original records.

## 3. Implementation by Stage

| Stage | Deliverable | Focused run at implementation |
| --- | --- | --- |
| 3A | Immutable binary equations, normalized variables, duplicate screening, and clue provenance | 43 passed |
| 3B | Strict subset subtraction, iterative simplification, and derivation limits | 16 passed |
| 3C | Frontier decomposition, deterministic exhaustive search, and exact possible values by component mine count | 24 passed |
| 3D | Global allocation feasibility, unconstrained-cell reasoning, and ambiguity detection | 17 passed |
| Integration | Capability policy, engine integration, replayable traces, and brute-force comparison | 18 passed |

The focused runs overlap in coverage. The complete-suite total is reported below.

## 4. Files Created and Modified

| Paths | Change |
| --- | --- |
| `minesweeper/solver.py`, `minesweeper/solver_session.py` | Extended the proof records and session while retaining the basic defaults |
| `minesweeper/constraints.py`, `minesweeper/subset.py` | Added normalized equations, provenance, and iterative subset closure |
| `minesweeper/constraint_search.py`, `minesweeper/global_constraints.py` | Added component search, aggregated possibilities, and global reconciliation |
| `minesweeper/advanced_solver.py`, `minesweeper/solver_limits.py` | Added capability selection, analysis, and work budgets |
| `tests/test_constraints.py`, `tests/test_constraint_search.py`, `tests/test_global_constraints.py`, `tests/test_advanced_solver.py` | Added focused, reference, and integration tests |
| `benchmarks/phase_03.py`, `benchmarks/phase_03_matched.csv`, `benchmarks/phase_03_exploratory.csv` | Added the evaluation harness and both raw result sets |
| `reports/PHASE_03_REPORT.md` | Added the verification and Git handoff |

## 5. Constraint Representation

Each revealed clue contributes an equation `sum(U) = N - F`, where each variable in `U` is a zero-based unresolved neighbor and takes value `0` for safe or `1` for mine. `N` is the clue and `F` counts logically confirmed adjacent mines. The immutable equation stores a sorted tuple of distinct variables and a count between zero and the number of variables. Equal equations merge direct clue sources. Different counts on the same variable set are contradictory. A satisfied empty equation adds no restriction.

Direct evidence stores the source coordinates, clue value, and confirmed neighbors. Derived evidence retains both parent equations in subtraction order. Component and global evidence store the original equations and feasibility summaries. The explanation is a separate text field. Inference receives a `SolverView`. Ordinary flags remain unresolved until proof establishes their value.

## 6. Subset Deduction

The solver indexes equations by their variables and checks pairs with a shared variable in deterministic order. If one variable set is a strict subset of the other, it subtracts the smaller count and removes its variables from the larger equation. New equations join the worklist, allowing deductions to simplify later equations. The solver deduplicates equivalent residuals and rejects impossible or conflicting counts. A residual of zero proves its variables safe, and a residual equal to its size proves them mined. The worklist stops at closure or at the comparison budget.

## 7. Connected Components

The variable-to-equation incidence graph connects variables through shared clues. Starting in row-major order, a traversal follows equations and their variables until it finds the entire connected component. Variable order within a component is row-major and the equations retain normalized order. Unknown cells with no incident equation remain outside the frontier.

## 8. Exact Component Search

The solver uses iterative depth-first search with a deterministic most-constrained-first heuristic based on equation incidence count and row-major tie-breaking. Each branch tries `0` before `1`. Per equation it tracks the number of vacancies and how many mines are still required, updating only incident equations. Propagation forces the remainder when the required count is zero or equals the number of vacancies. An assignment trail restores both counters when backtracking. A branch is pruned if the required count falls outside the possible range.

Each completed component stores the number of feasible assignments and accumulates possible safe and mined values in masks indexed by its variable order, grouped by mine count. A result also records variables, equations, visited nodes, feasible leaves examined, elapsed time, and completion. This retains unconditional and conditional value evidence without keeping full assignments. An exhausted component with zero feasible assignments is contradictory. An interrupted search retains work counters and omits the value evidence.

## 9. Global Mine-Count Reconciliation

Prefix and suffix dynamic programs combine reachable component mine counts. Counts above the remaining total are discarded. For each count in a component, the solver asks whether an attainable sum from the other components leaves between zero and the number of outside cells for the unallocated mines. This identifies the counts that participate in a valid total. It then checks values only in those supported count layers. It proves every outside cell safe if the outside count must be zero, and every outside cell mined if the outside count must fill the outside region. A total with no allocation is inconsistent.

## 10. Mathematical Correctness

- **Basic rules.** The clue equation has exactly `N - F` mines among its unresolved neighbors. A count of zero forces all safe, and a count equal to the number of unresolved neighbors forces all mined.
- **Subset rules.** Subtracting a true equation from a true equation on its superset cancels exactly the shared variables. The residual holds in every compatible arrangement, including when its parents are themselves derived.
- **Local exact reasoning.** Search branches on both values for each unassigned variable. Propagation uses the two basic rules, and pruning eliminates only a branch that cannot satisfy an equation. Thus the combined masks include the values of every satisfying assignment. A variable is forced precisely when only one value appears.
- **Global exact reasoning.** Components share no equation or variable. Any combination of their valid assignments satisfies the local clues. The only remaining coupling is the sum of their mine counts plus the outside mine count. The dynamic program checks this sum exactly. All assignments in a supported count layer can be combined with witnesses from other components, since only their counts affect the total. Outside cells can exchange mine positions at any interior outside count, so their individual values are forced only at the extremes.

The session adds mine facts only after a proof and uses public engine operations for safe reveals. Flood fill from a zero reveals safe neighbors by the same zero-clue rule. These arguments apply to valid player knowledge. The reference and benchmarks verify the implementation of the arguments.

## 11. Limits and Fallbacks

| Control | Default | Scope |
| --- | ---: | --- |
| Subset comparisons | 5,000 | Per subset round |
| Component variables | 64 | Per component |
| Search nodes | 100,000 | Across a solve or standalone analysis |
| Global feasibility work | 100,000 | Across a solve or standalone analysis, counting candidate sum pairs and supported-count checks |
| Elapsed time | Optional | Cooperative deadline across a solve or standalone analysis |

Each round uses the simplest available technique and restarts from BASIC after applying proofs. The solver checks detected contradictions before applying that round. When subset closure reaches its comparison limit, SUBSET reports `LIMIT_REACHED` and CSP or GLOBAL can still evaluate the original equations within the remaining budgets. If a component cannot complete, finished components may still yield sound local proofs. Dependent global deductions require every component to finish. Exhausted work without an independent deduction reports `LIMIT_REACHED`. BASIC, SUBSET, and CSP stalls retain `STALLED`. GLOBAL reports `AMBIGUOUS` only after exhaustive feasibility establishes that no unresolved variable is forced. `SOLVED`, `INCONSISTENT`, and `NOT_STARTED` retain their meanings.

To opt in, call `solve(game, SolverCapability.GLOBAL, limits=SolverLimits(...))` using `SolverCapability` from `minesweeper.advanced_solver` and `SolverLimits` from `minesweeper.solver_limits`. `analyze(view, capability, limits=...)` runs one inference round without an engine.

## 12. Automated Test Results

The complete suite passed **196 tests in 1.07 seconds**, with all 145 existing tests and 51 new tests passing. Fixed layouts exercise the lowest capability needed for each solve. Tests cover ordered traces, flagged cells, flood fill, duplicate and conflicting equations, pruning, interrupted searches, proven ambiguity, and rejection of live `Game` and `Board` inputs.

## 13. Independent Reference Results

The reference groups **4,032** layout and visible-state pairs over all 2 × 3 boards with at least one safe square. It computes clues from coordinate distances and enumerates the admissible layouts. Every production claim agreed with every compatible reference arrangement. The complete global feasibility layer found exactly the reference's forced variables in every snapshot. A separate check evaluated **511** combinations of clue values and totals on a 1 × 4 board, verifying agreement on inconsistent states as well as exact forced values on compatible states. The test reference also replays fixed-layout traces and checks original clue and subset evidence directly against the visible snapshots.

## 14. Benchmark Comparison

The matched run used the Phase 2 board configurations and 100 seeds per board size, `0` through `99`. Starts were `(4, 4)`, `(8, 8)`, and `(8, 15)` in zero-based coordinates. Each layout was evaluated separately at all four capabilities. Timing starts after the initial reveal and includes the solver session. The harness verifies each distinct cell claim against the seeded layout outside the solver. P95 uses the nearest-rank method. The raw rows include each seed, its BASIC and immediately weaker outcomes, limits, work, timing, and deduction counts. [Matched CSV](../benchmarks/phase_03_matched.csv)

| Board | Mode | Runs | Solved | Stalled | Ambiguous | Inconsistent | Limited | Completion | Mean ms | Median ms | P95 ms | Max ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 9 × 9 | BASIC | 100 | 63 | 37 | 0 | 0 | 0 | 63.0% | 1.388 | 1.355 | 2.094 | 3.376 |
| 9 × 9 | SUBSET | 100 | 78 | 22 | 0 | 0 | 0 | 78.0% | 2.796 | 2.705 | 4.517 | 6.796 |
| 9 × 9 | CSP | 100 | 83 | 17 | 0 | 0 | 0 | 83.0% | 2.910 | 2.821 | 4.559 | 6.393 |
| 9 × 9 | GLOBAL | 100 | 93 | 0 | 7 | 0 | 0 | 93.0% | 2.957 | 2.813 | 4.731 | 6.622 |
| 16 × 16 | BASIC | 100 | 26 | 74 | 0 | 0 | 0 | 26.0% | 7.550 | 7.915 | 12.556 | 23.035 |
| 16 × 16 | SUBSET | 100 | 48 | 52 | 0 | 0 | 0 | 48.0% | 18.382 | 18.774 | 34.304 | 42.223 |
| 16 × 16 | CSP | 100 | 60 | 40 | 0 | 0 | 0 | 60.0% | 20.839 | 20.396 | 34.917 | 41.546 |
| 16 × 16 | GLOBAL | 100 | 73 | 0 | 27 | 0 | 0 | 73.0% | 21.172 | 20.580 | 35.215 | 40.449 |
| 16 × 30 | BASIC | 100 | 1 | 99 | 0 | 0 | 0 | 1.0% | 10.181 | 9.368 | 25.155 | 33.026 |
| 16 × 30 | SUBSET | 100 | 8 | 92 | 0 | 0 | 0 | 8.0% | 40.425 | 39.322 | 94.379 | 124.571 |
| 16 × 30 | CSP | 100 | 11 | 89 | 0 | 0 | 0 | 11.0% | 66.369 | 66.806 | 113.088 | 131.786 |
| 16 × 30 | GLOBAL | 100 | 16 | 0 | 84 | 0 | 0 | 16.0% | 66.797 | 67.372 | 113.905 | 135.428 |
| All | BASIC | 300 | 90 | 210 | 0 | 0 | 0 | 30.0% | 6.373 | 3.018 | 18.271 | 33.026 |
| All | SUBSET | 300 | 134 | 166 | 0 | 0 | 0 | 44.7% | 20.534 | 13.035 | 79.055 | 124.571 |
| All | CSP | 300 | 154 | 146 | 0 | 0 | 0 | 51.3% | 30.039 | 18.330 | 99.009 | 131.786 |
| All | GLOBAL | 300 | 182 | 0 | 118 | 0 | 0 | 60.7% | 30.309 | 18.896 | 97.980 | 135.428 |

The work table counts distinct cell claims per board and technique. Assignment counts sum feasible component leaves visited across rounds. The component maximum is the largest single component observed.

| Mode | Basic safe | Basic mine | Subset | CSP | Global | Search nodes | Feasible assignments | Max component | Invalid claims |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BASIC | 14,871 | 7,129 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| SUBSET | 19,038 | 8,947 | 1,536 | 0 | 0 | 0 | 0 | 0 | 0 |
| CSP | 24,238 | 11,095 | 2,229 | 1,051 | 0 | 38,345 | 19,056 | 40 | 0 |
| GLOBAL | 24,248 | 11,102 | 2,236 | 1,051 | 163 | 38,375 | 19,076 | 40 | 0 |

Per-seed outcome comparisons found 44 BASIC stalls solved by SUBSET, 20 SUBSET stalls solved by CSP, and 28 CSP stalls solved by GLOBAL. The other 118 CSP stalls were proven ambiguous under GLOBAL. Every board solved at a weaker capability was also solved at each stronger one. BASIC matched the original 300 Phase 2 rows on every shared non-timing field.

The separate exploratory run used seeds `100` through `119` per board size. Even seeds started at the top-left corner and odd seeds on the top edge at the center column, for 60 layouts and 240 runs. It recorded zero terminal limit outcomes, inconsistencies, or invalid claims. [Exploratory CSV](../benchmarks/phase_03_exploratory.csv)

| Mode | Solved | Stalled | Ambiguous | Completion | Mean ms | Median ms | P95 ms | Max ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BASIC | 20 | 40 | 0 | 33.3% | 5.211 | 2.363 | 15.477 | 39.144 |
| SUBSET | 32 | 28 | 0 | 53.3% | 22.251 | 7.432 | 96.971 | 136.294 |
| CSP | 34 | 26 | 0 | 56.7% | 30.129 | 16.624 | 113.500 | 136.075 |
| GLOBAL | 34 | 0 | 26 | 56.7% | 30.362 | 16.773 | 113.882 | 146.475 |

A replay with `PYTHONHASHSEED=37` reproduced all 1,200 matched rows and 240 exploratory rows outside timing. Reproduce from the repository root using the benchmark environment above. Choose separate output files to retain the recorded measurements.

```sh
python -m benchmarks.phase_03 --output phase_03_matched_replay.csv
python -m benchmarks.phase_03 --exploratory --output phase_03_exploratory_replay.csv
```

## 15. Performance Bottlenecks

The slowest matched run was 16 × 30 seed `10` in GLOBAL at 135.428 ms, with 61 search nodes and a largest component of 19 cells. A separate profiled run of that case showed 86 snapshot passes. Clue normalization took 193.66 ms cumulatively under profiling, snapshot construction 158.54 ms, and basic inference 130.22 ms. Exact search took 0.94 ms and reconciliation 0.03 ms under the same profiling run. These profile times include instrumentation overhead. This case was dominated by revisiting visible clues and building snapshots across many successful rounds. Other layouts may spend most of their time in exponential exact search, which is why the work limits remain configurable.

## 16. Known Limitations

- The solver stops with the least complex available proof in each round. Full satisfiability is checked when the applicable exact stages run. Earlier stages can act on sound local proofs from a valid game without having established global consistency of an arbitrary supplied snapshot.
- With a cutoff, the search can leave a board unresolved even when another proof or a complete solution exists. The global stage requires complete component feasibility. A wall-clock limit is cooperative and timing can vary by machine and run.
- A solved result means every safe cell is open. The session can finish before explicitly confirming the identity of every remaining mine.
- Completion rates describe these seeds and first-click policies. Randomly generated boards can still require guessing.

## 17. Unresolved Issues

None identified within Phase 3 scope.

## 18. Deviations from Requirements

None.

## 19. Phase Completion Assessment

Phase 3 meets the acceptance criteria and is ready for review and merge approval. The existing solver behavior is preserved, all stages have independent or targeted tests, and no invalid deductions were observed over 1,440 benchmark runs. Exhaustive results, contradictions, and computational limits are reported separately.

## 20. Recommended Phase 4 Priorities

Define the candidate acceptance and trace-replay contract before adding retry logic. Require a complete solved trace from the chosen first click, verify that replay preserves the original board for gameplay, and attach distinct diagnostics for ambiguity and resource-limit exhaustion. Set bounded generation attempts and measure acceptance using the established seed policies.

## 21. Git Handoff

- **Branch** `feature/phase-03-advanced-solver`, based on `v0.2.0`.
- **Changed files** 14 new files and two updated solver modules, listed in the file inventory.
- **Tests** 196 passed.
- **Recommended version and tag** `0.3.0` and `v0.3.0`.
- **Recommended commit message** `feat: implement advanced logical solver`.
- **Merge readiness** Ready for a fast-forward into `main` after review and approval.

Recommended commands after explicit approval for the commit, merge, and tag.

```powershell
git status --short --branch
git add -- minesweeper/solver.py minesweeper/solver_session.py minesweeper/advanced_solver.py minesweeper/constraints.py minesweeper/subset.py minesweeper/constraint_search.py minesweeper/global_constraints.py minesweeper/solver_limits.py
git add -- tests/test_constraints.py tests/test_constraint_search.py tests/test_global_constraints.py tests/test_advanced_solver.py
git add -- benchmarks/phase_03.py benchmarks/phase_03_matched.csv benchmarks/phase_03_exploratory.csv reports/PHASE_03_REPORT.md
git diff --cached --check
git commit -m "feat: implement advanced logical solver"
git switch main
git merge --ff-only feature/phase-03-advanced-solver
git tag -a v0.3.0 -m "Phase 3 advanced logical solver"
```
