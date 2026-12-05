# Phase 08B — Solver and Verification Optimization

## 1. Objective

Reduce repeated neighbor calculations and player-visible snapshot work. Preserve ordered deductions, exact difficulty classification, bounded inference, and independent verification. Stage 8B.1 was implemented and measured on its own before work started on Stage 8B.2.

## 2. Baseline revision and environment

Phase 8B started on a clean `feature/phase-08-optimization` at `0818f83`, the approved Phase 8A commit. Its production code matches `v0.7.0` at `d9548f5`. The roadmap and earlier phase reports defined the behavior under comparison. The Phase 8A results identified clue traversal and snapshot construction as the largest costs in the Large generation profile.

The measurement host ran Windows 11 build 26200 on x64 with an Intel Core i7-14700, Python 3.15.0, pytest 9.2.0, and Tcl/Tk 9.0.4. Source configurations were run from separate directories using the same interpreter and `PYTHONHASHSEED=17`. Raw metadata records SHA-256 fingerprints of the production files. Historical benchmark CSVs remain under their original paths.

## 3. Baseline verification

The untouched baseline passed **348 tests in 6.75 seconds** with configured Tk. An earlier run skipped one graphical case after an intermittent Tcl script read error. The rerun executed all tests. The fresh baseline reproduced the archived Phase 8A deterministic work results. Timings below use fresh source-matched runs except where the operational comparison explicitly uses the historical baseline.

## 4. Geometry-cache implementation

`BoardConfig.neighbor_positions` returns immutable row-major tuples. `neighbors` still yields an iterator with the previous ordering and validation. Solver clue construction reads the tuple directly, while existing engine consumers use the iterator as before.

An eight-entry least-recently-used cache stores a flat tuple of neighbor tuples indexed by row and column. Dimensions form the key. Coordinate tuples are shared inside a table. A shape with more than 3,072 cells generates at most eight neighbors for the requested coordinate and bypasses the cache. This includes impractically wide or tall configurations. The cache holds geometry only. Concurrent readers get equivalent immutable tuples. A simultaneous cold miss can briefly duplicate construction for one shape.

## 5. Geometry correctness and memory

The geometry tests compare every coordinate against a distance-based reference on all presets, a custom rectangle, single-cell, vertical and horizontal narrow boards, and a 48 × 64 board. They verify cross-layout reuse, dimension isolation, immutability, eviction, concurrent cold access, rejection before allocation, and oversized fallback.

On the Large preset, 9,600 warm iterator queries took 4.28 ms with the table versus 9.23 ms before it. The first lookup built the table in 0.40 ms and retained about 85 KiB. A 48 × 64 shape built in 2.70 ms and retained about 548 KiB. Its 61,440 warm queries took 28.71 ms versus 61.21 ms. Sixty queries on a 100,000-column board took 0.044 ms using the oversized fallback. Repeating 64 Large layout generations produced 6,399 cache hits and one miss. Cycling through 15 near-maximum custom dimensions left eight cached shapes, with about 4.39 MiB retained and 4.56 MiB peak traced Python allocations. [Geometry timings](../benchmarks/phase_08b/geometry/geometry.csv) · [Cache lifecycle](../benchmarks/phase_08b/geometry/cache_lifecycle.csv)

## 6. Visible snapshot implementation

The ordinary engine path copies clue values only for already revealed cells and copies player flags directly. It derives hidden coordinates from board dimensions and the visible clue keys. It preserves row-major clue insertion and uses the existing validated `SolverView` constructor. Thus external snapshots retain all copying, type checks, and solver validation. Alternate games and instrumented cell readers still use the original public per-cell path.

## 7. Snapshot invalidation and isolation

Each request builds a detached snapshot. The game supplies the current revealed set and ordinary flags, and the caller supplies that session's logically confirmed mines. There is no player-state cache or revision key. A reveal, flood fill, chord, flag change, restart, new game, or accepted generation is reflected on the next capture. Mine confirmations can change between reads of the same game without modifying a previously returned view. Lost games reject capture before reading any clue values.

Tests compare bulk captures to individual reads, including after an incorrect flag, a flood reveal, a chord, and a restart. Two different layouts with the same visible information produce equal snapshots. Cancelled and failed requests leave no state to reuse.

## 8. Independent proof verification

The proof checker continues to reconstruct BASIC equations and SUBSET provenance, independently enumerate CSP possibilities, and reconcile GLOBAL counts. A test prevents the ambiguity checker from reading the production neighbor table. The engine and restricted snapshot types remain shared between production inference and verification, so an engine geometry or clue error could affect both. The independent distance-based oracle, exhaustive forced-variable comparisons, and flood reference remain separate. Complete trace replay, verification limits, individual hint verification, and ambiguity verification are unchanged.

## 9. Modified and added files

| Area | Files |
| --- | --- |
| Geometry | `minesweeper/board.py`, `minesweeper/constraints.py` |
| Visible snapshots | `minesweeper/game.py`, `minesweeper/solver_session.py` |
| Tests | `tests/test_geometry_cache.py`, `tests/test_snapshot_bulk.py` |
| Benchmark tooling | `benchmarks/phase_08a.py` adds optional detailed measurements and sample selection. `benchmarks/phase_08b.py` runs and compares configurations. |
| Raw outputs and report | `benchmarks/phase_08b/`, `reports/PHASE_08B_SOLVER_OPTIMIZATION_REPORT.md` |

The new detailed data includes ordered full proof signatures alongside the existing technique and target signatures, exact-search and ambiguity signatures, and snapshot capture timing. Running the ordinary Phase 8A entry point keeps its existing default data format.

## 10. Automated tests

The geometry-only full suite passed **361 tests in 7.23 seconds**, including 13 geometry tests. The combined focused run passed **37 tests** across snapshot, solver-session, and advanced-solver cases.

The isolated snapshot-only suite passed **356 tests in 7.96 seconds**. The final combined suite passed **369 tests in 8.37 seconds** with mapped Tk and unraisable exceptions and runtime warnings treated as errors. All final tests executed.

## 11. Exhaustive reference checks

The preserved counts are 3,600 layout and win checks, 2,362 loss checks, 2,060 flagged flood-fill checks, 24,790 layout-state pairs, 12,829 active positions, 50,151 forced-variable checks, 12,218 independently verified batches, 611 independently checked ambiguities, and 145 exact 50/50 checks. Ten alternate accepted-board playthroughs exercise different legal moves and an initially incorrect flag in each configuration audit.

## 12. Deterministic behavioral equivalence

Every source configuration matched Phase 8A on the shared fields. Across geometry-only, snapshot-only, and combined runs there were zero differences against the fresh baseline in 128 solver rows, 100 work-only requests, 491 candidate records, 576 hints, and 10 alternate playthroughs per configuration. These comparisons include full ordered proof digests, confirmed mines, exact search and ambiguity evidence, minimum difficulty, rejection reasons, accepted layout digests, and chosen hint evidence. The operational deadline run is evaluated separately because it can reach a different candidate. [Geometry equivalence](../benchmarks/phase_08b/geometry_equivalence.csv) · [Snapshot equivalence](../benchmarks/phase_08b/snapshot_equivalence.csv) · [Combined equivalence](../benchmarks/phase_08b/combined_equivalence.csv)

## 13–15. Geometry-only, snapshot-only, and combined timing

The primary audit ran the same 32 layouts under each capability, with unchanged work limits and verification. Values are mean / median / nearest-rank P95 / maximum in milliseconds. Independent replay includes the 63 winning traces. Profile instrumentation ran separately.

| Workload | Baseline | Geometry only | Snapshot only | Combined |
| --- | --- | --- | --- | --- |
| BASIC | 5.01 / 1.63 / 16.59 / 40.50 | 3.94 / 1.25 / 13.66 / 29.61 | 3.85 / 1.67 / 11.22 / 29.67 | 2.83 / 1.06 / 8.59 / 21.10 |
| SUBSET | 21.95 / 4.13 / 96.55 / 149.47 | 16.66 / 3.21 / 72.71 / 113.10 | 20.11 / 4.25 / 91.42 / 136.68 | 14.67 / 3.13 / 69.80 / 98.34 |
| CSP | 28.14 / 7.14 / 108.99 / 147.58 | 21.40 / 5.98 / 84.54 / 112.61 | 25.47 / 6.75 / 98.11 / 131.85 | 18.73 / 4.48 / 75.28 / 99.00 |
| GLOBAL | 28.46 / 7.25 / 112.14 / 149.27 | 21.58 / 6.01 / 84.60 / 111.86 | 25.66 / 6.35 / 96.85 / 134.99 | 18.82 / 4.81 / 73.91 / 98.42 |
| All solving | 20.89 / 3.93 / 101.12 / 149.47 | 15.89 / 3.07 / 76.21 / 113.10 | 18.77 / 3.96 / 91.42 / 136.68 | 13.76 / 2.60 / 68.37 / 99.00 |
| Independent replay | 3.69 / 0.83 / 25.26 / 30.29 | 3.62 / 0.82 / 24.92 / 28.42 | 2.18 / 0.71 / 13.31 / 16.11 | 2.06 / 0.52 / 12.90 / 15.32 |

Geometry alone improved the primary pooled solver median by 21.9%. Bulk snapshots alone chiefly improved replay and the solver tail. With both changes the solver median improved by **33.9%** and independent replay median by **37.8%**, using the fresh baseline medians as denominators. [Baseline solver CSV](../benchmarks/phase_08b/baseline/solver.csv) · [Geometry only](../benchmarks/phase_08b/geometry/solver.csv) · [Snapshot only](../benchmarks/phase_08b/snapshot/solver.csv) · [Combined](../benchmarks/phase_08b/combined/solver.csv)

Two additional timing passes reversed the configuration order. The table gives ranges of individual-run medians for all three solver and replay runs, and ranges of total solver time in the two repeated ten-request Large center cohorts. The repeated center cohorts used 62 matched candidates each.

| Configuration | Solver median (ms) | Replay median (ms) | Repeated Large center solver time (s) |
| --- | ---: | ---: | ---: |
| Baseline | 3.93–4.33 | 0.785–0.828 | 8.35–13.43 |
| Geometry only | 3.02–3.11 | 0.784–0.820 | 6.48–9.43 |
| Snapshot only | 3.12–3.96 | 0.536–0.712 | 11.03–11.69 |
| Combined | 2.51–2.61 | 0.515–0.538 | 7.30–7.33 |

Individual timings varied across passes. The snapshot-only center sample exceeded the faster baseline repeat, while bulk capture improved independent replay in both orders. [First repeat](../benchmarks/phase_08b/repeat_1) · [Reverse-order repeat](../benchmarks/phase_08b/repeat_2)

## 16. Generation performance

The matched matrix had 59 accepted requests, 41 attempt-limit outcomes, 491 candidates, 1,226 exact-difficulty capability evaluations, and 250 proven-guess candidate rejections for every configuration. Zero invalid layouts, incorrect classifications, and computational limits were observed.

| Configuration | All core time (s) | ANY median (ms) | Exact median (ms) | Large candidate solver time (s) | Independent replay total (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 27.16 | 24.45 | 121.75 | 22.07 | 0.430 |
| Geometry only | 21.15 | 18.71 | 96.26 | 17.09 | 0.438 |
| Snapshot only | 24.50 | 21.41 | 100.76 | 19.93 | 0.249 |
| Combined | 17.55 | 15.59 | 74.90 | 14.27 | 0.242 |

Large candidate solver time fell **35.4%** on the same attempted layouts and solve policies. The all-request core median fell from 52.13 to 32.57 ms and P95 from 1,257.34 to 804.21 ms. This measures work per matched request independently of a wall-clock production cutoff. [Matched requests](../benchmarks/phase_08b/combined/generation.csv) · [Matched candidates](../benchmarks/phase_08b/combined/candidates.csv)

The separate operational run used the Phase 8A 100-request matrix, 100 attempts, and the five-second deadline. It accepted 92 requests versus 84 in Phase 8A. Request timeouts fell from 14 to six, and attempt-limit failures remained at two. All 18 standard ANY requests succeeded in both runs. Combined generation reached 1,363 candidates and 3,902 exact capability evaluations, compared with 1,132 and 2,995 in Phase 8A. The respective proven-guess counts were 766 and 554 over those different candidate populations. All 92 accepted boards passed independent replay and difficulty auditing, with zero invalid boards or classifications.

| Large tier | Phase 8A accepts | Combined accepts | Phase 8A median (ms) | Combined median (ms) |
| --- | ---: | ---: | ---: | ---: |
| ANY | 6/6 | 6/6 | 602.79 | 371.48 |
| EASY | 1/6 | 1/6 | 5,001.07 | 5,000.74 |
| NORMAL | 2/6 | 5/6 | 5,001.22 | 4,126.07 |
| HARD | 5/6 | 6/6 | 3,357.33 | 1,418.69 |
| EXPERT | 2/6 | 6/6 | 5,001.13 | 3,167.83 |

| Request population | Phase 8A core mean / median / P95 / max (ms) | Combined core mean / median / P95 / max (ms) |
| --- | --- | --- |
| All requests | 1,116.64 / 148.69 / 5,001.45 / 5,002.17 | 797.01 / 75.76 / 5,000.54 / 5,010.52 |
| Accepted requests | 474.06 / 66.34 / 2,633.78 / 4,576.45 | 532.40 / 42.73 / 3,681.46 / 4,661.93 |
| Unsuccessful requests | 4,490.20 / 5,001.27 / 5,002.17 / 5,002.17 | 3,840.01 / 5,000.74 / 5,010.52 / 5,010.52 |

The successful population expanded to include more Large exact requests, which can raise its mean and tail. The fixed-work comparison isolates per-workload speed. The operational data shows how much the tested requests completed before their deadline. Large EASY remained rare despite the number of candidate attempts rising from 92 to 197. [Operational requests](../benchmarks/phase_08b/operational/generation.csv) · [Operational candidates](../benchmarks/phase_08b/operational/candidates.csv)

## 17. Hint performance

The 576 requests returned 479 verified hints with unchanged technique and proof selection, zero invalid hints, and zero unintended mutations. Times are medians in milliseconds and use the Phase 8A hint budgets. Snapshot time includes construction of the immutable view.

| Configuration | Snapshot | Inference | Independent checking | Flag audit | End to end |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 0.202 | 0.668 | 0.061 | 0.122 | 1.162 |
| Geometry only | 0.201 | 0.569 | 0.061 | 0.122 | 1.052 |
| Snapshot only | 0.094 | 0.681 | 0.061 | 0.125 | 1.093 |
| Combined | 0.094 | 0.500 | 0.061 | 0.124 | 0.889 |

The combined median was 23.5% lower than baseline. Medians in each column are computed independently. [Hint details](../benchmarks/phase_08b/combined/hints.csv)

During timing repeats, two Large positions intermittently reached the separate 25 ms flag-assumption deadline. Ten request rows across the baseline and optimized repetitions differed only in whether the flag audit returned feasible or had no result. Selected proofs and hint statuses matched in every repeat. With wall-clock cutoffs disabled and work limits held fixed, all 576 requests matched in every configuration, including the flag audit outcomes. [Repeat checks](../benchmarks/phase_08b/repeat_equivalence.csv) · [Work-only hint checks](../benchmarks/phase_08b/hints_work_equivalence.csv)

## 18. Memory comparisons

Python allocation peaks in KiB for the fixed Phase 8A profile workloads are below. Geometry retention is measured separately because the profiled runs can begin with preexisting tables. `tracemalloc` excludes native allocations and process RSS.

| Configuration | Solve | Independent replay | Generation | Hints |
| --- | ---: | ---: | ---: | ---: |
| Archived Phase 8A | 241 | 107 | 521 | 288 |
| Fresh baseline | 241 | 107 | 521 | 288 |
| Geometry only | 177 | 107 | 287 | 236 |
| Snapshot only | 210 | 135 | 476 | 268 |
| Combined | 188 | 135 | 250 | 240 |

Bulk replay allocates a temporary board-coordinate collection for the hidden complement, which raised its traced peak by about 28 KiB. Other combined profile peaks fell. The cache trades bounded retained geometry memory for fewer coordinate allocations during play. [Combined allocation measurements](../benchmarks/phase_08b/combined/memory.csv)

Separate Windows `Get-Process` readings put peak working set at **32.13 MiB** for baseline, **31.56 MiB** for geometry only, **32.23 MiB** for snapshot only, and **31.36 MiB** for combined. These are OS high-water values for the whole profile driver, including setup and instrumentation. They use the fixed profile shapes. The near-maximum custom-shape churn is captured separately by the geometry allocation measurement above. [Baseline working set](../benchmarks/phase_08b/baseline/process_memory.csv) · [Combined working set](../benchmarks/phase_08b/combined/process_memory.csv)

## 19. Updated profiles

The instrumented Large generation workload covers three exact-difficulty targets and four attempts each. The same 1,107 snapshots were built in every variant. Bulk construction cut individual `cell_at` calls from 542,880 to 11,520, and snapshot time from 2,065 to 892 ms cumulative. Geometry changed clue-neighbor time from 2,605 to 1,224 ms cumulative with the same 422,028 clue visits. Cumulative neighbor and clue timings overlap. Normalization stayed near 43 ms and exact component search near 25 ms in this workload.

The three-trace replay profile spent 112 ms constructing views before the change and 54 ms afterward. Independent batch checks stayed near 5 ms. Production exact-search algorithms and ordered work did not change. [Fresh baseline profile](../benchmarks/phase_08b/baseline/profile.csv) · [Combined profile](../benchmarks/phase_08b/combined/profile.csv)

## 20. Retention decisions

Both changes produced measurable benefits with equivalent proofs and bounded memory costs. Geometry alone reduced repeated traversal time. Bulk capture alone reduced individual cell reads and independent replay time. The combined configuration improved the solver median and Large matched evaluation time beyond the proposed 25% and 30% investigation targets. The 3,072-cell cutoff keeps precomputation bounded for large custom boards. Exact-search caching and incremental constraints remain lower priorities given the measured distribution of work.

## 21. Known limitations

The timing samples include a mix of short and long operations and show machine-load variation, especially in the Large center repeat. Cold lookup costs more than a single direct calculation, and the shape cache retains memory until eviction. The visible complement still allocates coordinates and the public constructor still validates and copies caller-visible data. Operational acceptance rates describe the sampled seeds. GUI click-to-display and worker architecture optimization belong to Phase 8D.

## 22. Unresolved issues

Large EASY succeeded in one of six default-budget requests despite the higher candidate throughput. Runtime testing remains limited to the configured Windows/Python environment. The earlier Python 3.10, human gameplay, and physical display-scaling checks remain open for wider validation.

## 23. Deviations and measurement notes

The fresh four-configuration comparison used deterministic work-only generation. The combined operational run is compared with the archived Phase 8A five-second results on the same request IDs. The machine differed in instantaneous load and the deadline admitted different candidates. The allocation and process-memory measurements are separate from ordinary latency. Wall-clock hint-repeat variation is limited to the two optional flag-audit outcomes documented above.

## 24. Completion assessment

The technical criteria for Phase 8B passed. The changes are ready for review on the Phase 8 branch. The optimization report and raw data can serve as the starting comparison for Phase 8C.

To reproduce the combined workload from the repository root:

```powershell
$env:PYTHONHASHSEED = '17'
python -m benchmarks.phase_08b --variant combined --suite audit --output "$env:TEMP/minesweeper-08b-audit"
python -m benchmarks.phase_08b --variant combined --suite hint-work --output "$env:TEMP/minesweeper-08b-audit"
python -m benchmarks.phase_08b --variant combined --suite profile --output "$env:TEMP/minesweeper-08b-profile"
python -m benchmarks.phase_08b --variant combined --suite operational --output "$env:TEMP/minesweeper-08b-operational"
```

For the four-way comparison, use an isolated copy of `0818f83` for each configuration, with the current benchmark scripts. The geometry-only copy overlays `board.py` and `constraints.py`. The snapshot-only copy overlays `game.py` and `solver_session.py`. The combined copy overlays all four files. Run the same commands with distinct variant labels and destinations. The Python `compare` function in `benchmarks.phase_08b` checks the non-timing fields.

## 25. Recommended Phase 8C priorities

1. Test target-aware early rejection behind a matched comparison. A conclusively stalled target can reject that request's candidate before stronger capabilities are evaluated. Carry weak-capability limits and unclassified ambiguity through as separate outcomes.
2. Recheck Large EASY, NORMAL, and EXPERT with the fixed work matrix and the five-second operational budget. Large EASY reached 197 attempts across its six requests and still accepted just one board. Full-diagnostic sampling should measure ambiguity separately from the early-rejection path.
3. Use fresh holdout seeds and measure candidate diversity before considering placement changes. Every accepted candidate should still prove its exact tier and pass a complete independent trace replay.

## 26. Git handoff

Recommended commit message `perf: cache board geometry and streamline solver snapshots`. The proposed release version remains `v0.9.0` for the completed Phase 8. Continue on `feature/phase-08-optimization` after review.

```powershell
git switch feature/phase-08-optimization
git status --short --branch
git add -- minesweeper/board.py minesweeper/constraints.py minesweeper/game.py minesweeper/solver_session.py
git add -- tests/test_geometry_cache.py tests/test_snapshot_bulk.py benchmarks/phase_08a.py benchmarks/phase_08b.py benchmarks/phase_08b reports/PHASE_08B_SOLVER_OPTIMIZATION_REPORT.md
git diff --cached --check
git diff --cached --stat
git commit -m "perf: cache board geometry and streamline solver snapshots"
```
