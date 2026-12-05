# Phase 08A — v0.7.0 Baseline and Correctness Audit

## Scope and baseline

Phase 8A establishes repeatable correctness and performance measurements for later optimization. Production code matches `v0.7.0` at `d9548f5269e0c5777ca49e784534272d0e5dfca9`. The repository started clean on `feature/phase-08-optimization`. The original graphical suite passed **341 of 341 tests in 7.22 seconds**. The roadmap, preceding reports, guess-situation results, and desktop checklist informed the sampling and checks. The historical reports and CSVs remain intact.

The deliverables are a reusable engine sweep, an independent exhaustive reference, matched benchmark workloads, regression tests, raw data, and priorities based on profiling. The tagged gameplay, proof acceptance, solver, and worker policies are the policies measured here.

## Environment and reproduction

The measured environment was Windows 11 build 26200 on x64, Intel Core i7-14700 with 28 logical processors, Python 3.15.0, pytest 9.2.0, and Tcl/Tk 9.0.4. Tk reported 2560 × 1440 at 96.05 pixels per inch. A fresh Python 3.15 virtual environment without runtime packages ran the CLI and mapped the desktop. All 31 production modules parsed with Python 3.10 grammar. Python 3.10–3.14 interpreters were unavailable locally. Python 3.10 runtime compatibility, other platforms, human gameplay, and physical display scaling remain open.

Run from the repository root with working Tcl/Tk for the graphical suite. Set `TCL_LIBRARY` and `TK_LIBRARY` to the matching runtime scripts if your Python installation requires those paths. Use an alternate output directory to keep this run available for comparison.

```powershell
$env:PYTHONHASHSEED = '17'
python -m benchmarks.phase_08a --output "$env:TEMP/minesweeper-08a-fresh"

$env:PYTHONHASHSEED = '37'
python -m benchmarks.phase_08a --suite generation --budget work --no-diagnostics --output "$env:TEMP/minesweeper-08a-replay" --compare-work benchmarks/phase_08a
```

Sample IDs specify configuration, start, and seed. Generation IDs add budget and difficulty. Accepted-layout and ordered trace signatures support matched comparison. Historical seeds are 0–2 for center, edge, and corner. Holdout generation seeds are 81001–81003 and solver seeds add 81011–81013. Custom boards use 81021. Solver and verifier limits were 5,000 subset checks, 64 component variables, 100,000 search nodes, and 100,000 global work units. Operational generation used 100 attempts and five seconds. Work-only generation used eight attempts, with no deadline. Diagnostic summaries ran after core generation and used a deterministic component cap.

The work-only replay changed the process, hash seed, and diagnostic-summary setting. All **100 request records and 491 candidate records** matched on comparable non-timing fields. Operational requests have wall-clock deadlines and are sensitive to machine load. [Raw outputs and environment](../benchmarks/phase_08a) · [Replay comparison](../benchmarks/phase_08a/reproducibility.csv)

## Independent correctness audit

| Check | Result |
| --- | --- |
| Restored Phase 1 engine sweep | 3,600 layout and win checks, 2,362 loss checks, and 2,060 new flagged flood-fill checks. The matrix covers 1–4 × 1–4 dimensions, every legal mine count and first click, and the original four seeds. |
| Exhaustive visible-state comparison | 24,790 layout–state pairs grouped into 12,829 active visible positions. The oracle directly checks complete mine sets against the open clues. |
| Forced-variable completeness | All 27,005 forced safe values and 23,146 forced mine values matched exact GLOBAL. The audit tests that stage directly because normal escalation can stop after finding a simpler move. |
| Production rounds and ambiguity | 12,218 production proof batches independently verified. All 611 ambiguity results independently verified. The 145 reported exact 50/50 pairs matched equal and mutually exclusive full-layout counts. |
| Inconsistent, incomplete, and forged proofs | Tests exercise impossible totals, exhausted search, correct layout values without supporting proof, SUBSET provenance, CSP alternatives, GLOBAL allocations, and incorrect or contradictory flags. |
| Accepted layout and difficulty | All 143 accepted pilot requests passed independent complete trace replay. Seed reconstruction matched the player's layout and opening. Exact categories passed fresh weaker-capability stall checks. Zero invalid boards and zero incorrect difficulty labels were observed. |
| Alternate play and late hints | All 10 alternate paths used different reveal sequences and won, including three Large starts. Each resolved a deliberately wrong flag through a verified reveal and preserved layout identity on restart. Nine late requests found a verified hint and one identified a collective flag contradiction. Complete checks found zero unavoidable guesses on these paths. |

The complete-layout oracle derives adjacency from coordinate distances. It does not use production neighbor generation, constraint normalization, component decomposition, deduction rules, or verification search. The flood oracle uses a queue. Ground truth is used to select test inputs and audit outputs. Alternate gameplay selects its moves using checked visible-state proofs.

Production inference and independent verification share the snapshot type, proof schemas, limits, and the engine's visible clues. Replay shares the engine's reveal and flood rules. Seed reconstruction shares the production sampler. The difficulty recheck uses the same operational capability definitions and solver. The separate small-board oracles address these sources of common-mode error. [Engine sweep](../benchmarks/phase_08a/engine_sweep.csv) · [Exhaustive comparisons](../benchmarks/phase_08a/reference.csv) · [Alternate paths](../benchmarks/phase_08a/paths.csv)

## Solver and independent replay

The 32 fixed layouts include 27 standard layouts and five custom configurations. Each ran with all four capabilities and matched budgets. All 63 winning runs were replayed and the 13 GLOBAL ambiguity results were independently checked. Timings are mean / median / nearest-rank P95 / maximum in milliseconds. Replay timings cover completed traces only.

| Capability | Solved | Stalled | Ambiguous | Solver latency | Replay latency | Search nodes |
| --- | ---: | ---: | ---: | --- | --- | ---: |
| BASIC | 9 | 23 | 0 | 4.92 / 1.58 / 16.13 / 38.21 | 1.50 / 0.85 / 5.47 / 5.47 | 0 |
| SUBSET | 17 | 15 | 0 | 22.09 / 4.27 / 96.70 / 152.78 | 3.00 / 0.79 / 25.33 / 25.33 | 0 |
| CSP | 18 | 14 | 0 | 29.37 / 7.20 / 118.06 / 152.12 | 4.43 / 0.80 / 28.33 / 28.33 | 2,196 |
| GLOBAL | 19 | 0 | 13 | 28.56 / 7.19 / 107.55 / 152.23 | 4.61 / 0.85 / 30.05 / 30.05 | 2,199 |

Independent ambiguity checks took a 0.62 ms median and 1.09 ms maximum. Summarizing the completed proof took a 0.01 ms median and 0.02 ms maximum. Match on sample ID and capability when replaying these workloads. [Raw solver data](../benchmarks/phase_08a/solver.csv)

## Generation and guess-situation baseline

Each cell gives accepted requests and median operational core latency in milliseconds across six requests. Historical and holdout cohorts each include center, edge, and corner. Both successes and failures contribute to the median.

| Size | ANY | EASY | NORMAL | HARD | EXPERT |
| --- | --- | --- | --- | --- | --- |
| Small | 6/6 · 4.71 | 6/6 · 3.60 | 6/6 · 15.20 | 5/6 · 115.09 | 6/6 · 37.84 |
| Medium | 6/6 · 49.95 | 6/6 · 104.65 | 6/6 · 110.72 | 6/6 · 842.32 | 6/6 · 577.49 |
| Large | 6/6 · 602.79 | 1/6 · 5,001.07 | 2/6 · 5,001.22 | 5/6 · 3,357.33 | 2/6 · 5,001.13 |

The custom sample includes a single cell, a narrow board, a 6 × 11 rectangle, a dense protection fallback, and a zero-mine board under ANY and EASY. All 18 standard ANY requests succeeded. These samples are too small to establish the wider Phase 8 success targets or infer a change from the historical Phase 5 rates.

| Policy | Accepted | Request timeouts | Attempt exhaustion | Candidates | Candidate acceptance | Proven guesses | Difficulty mismatches | Candidate timeouts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 attempts, 5 s | 84/100 | 14 | 2 | 1,132 | 84/1,132 | 554 | 480 | 14 |
| 8 attempts, work only | 59/100 | 0 | 41 | 491 | 59/491 | 250 | 182 | 0 |

The 1,623 candidate evaluations represent 662 distinct configuration/start/seed identities. The 143 accepted requests represent 63 distinct layout digests. Repeated observations across tiers and policies support paired comparison. No candidate returned a computational-limit rejection, unresolved exact classification, diagnostic error, or correctness failure in this pilot.

| Policy and status | Core latency mean / median / P95 / max (ms) |
| --- | --- |
| Default accepted | 474.06 / 66.34 / 2,633.78 / 4,576.45 |
| Default unsuccessful | 4,490.20 / 5,001.27 / 5,002.17 / 5,002.17 |
| Work-only accepted | 227.45 / 60.39 / 1,307.92 / 2,693.80 |
| Work-only unsuccessful | 1,028.13 / 626.57 / 2,639.47 / 2,684.69 |

The default cohort averaged 11.32 attempts and reached 100 attempts. Exact requests recorded 2,995 capability evaluations. Generation spent 1.10 seconds in independent replay out of 111.66 core seconds, about 0.98%. Optional diagnostic summaries added 6.7 ms after core generation. Among the 554 proven-guess candidate observations, 485 involved unconstrained cells, 457 larger components, 406 global allocation variation, 166 two-cell patterns, 61 three-cell patterns, and 51 multiple independent components. Categories overlap. There were 162 candidates with a proved exact 50/50 pair. The optional reporting cost excludes solver time required to establish ambiguity. A later change to early rejection can change which candidates reach that analysis. [Requests](../benchmarks/phase_08a/generation.csv) · [Candidates](../benchmarks/phase_08a/candidates.csv)

## Hint and desktop baseline

The Phase 7 corpus and nine fixed holdout boards produced 576 requests across reachable states and absent, correct, and incorrect flags. The benchmark returned 479 verified hints, including four that proved an incorrect flag. It observed zero unsupported hints, mutations, internal errors, computational limits, or verified games with proven ambiguity. The independent small-layout reference covered 105 requests. Other results included 89 collective flag contradictions and eight proven-ambiguity outcomes. Four contradiction outcomes also separately established ambiguity. Technique counts were 417 BASIC, 33 SUBSET, 27 CSP, and two GLOBAL. Both GLOBAL hints came from the existing verified small reference board.

The final deduction offered a new safe reveal in 64 requests, a new flag in 359, a proven incorrect flag in four, and only existing-flag confirmation in 85 (17.7% of verified hints). Action counts can overlap. Verified prerequisites were needed in 115 hints, including 91 using all four permitted prerequisite steps. Across all requests the core latency was 2.59 / 1.20 / 9.49 / 28.85 ms. Inference was 1.91 / 0.67 / 8.09 / 25.44 ms. Independent checking was 0.13 / 0.06 / 0.50 / 1.26 ms. The flag assumption audit reached 19.21 ms. [Hint requests](../benchmarks/phase_08a/hints.csv)

Primary mapped trials repeated each fixed job three times. The status timing measures controller publication. Pointer input-to-render includes Tk idle processing. The ordinary heartbeat runs while generation is active.

| Mapped measurement | Observations | Median (ms) | P95 / max (ms) |
| --- | ---: | ---: | ---: |
| Traditional pointer input to first render | 9 | 5.88 | 73.99 / 73.99 |
| Verified generation click to status | 9 | 0.51 | 1.08 / 1.08 |
| Verified generation click to board | 9 | 86.42 | 416.92 / 416.92 |
| Ordinary generation heartbeat, requested 20 ms | 10 | 54.78 | 398.75 / 398.75 |
| Cancel callback offset, requested 100 ms | 3 | 151.35 | 209.99 / 209.99 |
| Cancel to worker exit | 3 | 19.79 | 64.50 / 64.50 |
| Close to window destruction during generation | 3 | 7.79 | 9.55 / 9.55 |
| BASIC hint click to display | 9 | 62.23 | 142.92 / 142.92 |
| Advanced hint click to display | 9 | 24.20 | 65.43 / 65.43 |

BASIC worker computation took at most 0.57 ms for the primary mapped trials. Click-to-display exceeded the 50 ms BASIC P95 target in both the primary and fresh runs. The fresh run measured 21.49 ms median and 65.50 ms P95. All advanced trials met 500 ms across both runs. The second run's maximum ordinary generation heartbeat was 85.90 ms. The gap from the first run's 398.75 ms maximum shows the sensitivity of this small sample to scheduling and rendering variation. A separate stress job repeated 40 verified CSP requests and measured an 84.61 ms maximum heartbeat gap in the primary run. The stress job was excluded from ordinary latency. All cancellation and close trials ended with the worker stopped. Each delayed valid reply was rejected after a board mutation, with zero stale overlays. [Primary GUI](../benchmarks/phase_08a/gui.csv) · [Primary hint display](../benchmarks/phase_08a/gui_hints.csv) · [Repeat GUI](../benchmarks/phase_08a/gui_repeat.csv) · [Repeat hint display](../benchmarks/phase_08a/gui_hints_repeat.csv)

## Profile findings and implementation order

The isolated profile used three verified Expert layouts across the presets for solver and replay, three four-candidate Large exact requests for generation, and 12 fixed Expert views for hints. Cumulative costs include nested calls and should be compared within the same workload. Separate `tracemalloc` runs observed Python allocation peaks of 241 KiB for solving, 107 KiB for replay, 521 KiB for generation, and 288 KiB for hints. Native Tk memory and process RSS were outside these allocation measurements. [Profile calls](../benchmarks/phase_08a/profile.csv) · [Python allocation peaks](../benchmarks/phase_08a/memory.csv)

| Priority | Proposed change | Evidence and comparison |
| --- | --- | --- |
| 1 | Cache immutable neighbor coordinates in Phase 8B | In the bounded Large profile, `clue_neighbors` took 5.02 s cumulative across 422,028 calls. Its nested `BoardConfig.neighbors` generator took 3.05 s including iterator resumes. Geometry depends on dimensions and coordinates. Compare ordered traces, capability outcomes, and cache memory. |
| 2 | Reduce visible snapshot construction in Phase 8B | Large generation spent 4.18 s in 1,107 `view_from_game` calls including 542,880 cell reads and 0.93 s in `SolverView` construction and validation. Isolated replay spent 254 ms of 276 ms cumulative constructing views. Independent batch checking took 11.6 ms. Preserve the visible-information boundary and mandatory independent checks. |
| 3 | Stop conclusive above-target candidates at their requested capability in Phase 8C | The pilot recorded **941 later capability evaluations** after 453 candidates had stalled at the target and every weaker tier. Large EASY accounts for 256 later evaluations and Large NORMAL for 149. This estimates work eligible for evaluation, with no projected speedup. Keep full diagnostics available and represent incomplete classification explicitly. EXPERT has no stronger tier to skip. |
| 4 | Improve hint usefulness and prerequisite cost in Phase 8D | The fixed hint profile spent 295 ms in 36 analysis rounds for 12 requests. The separate flag audit took 44 ms. The 85 existing-flag-only answers and absence of standard GLOBAL hints identify useful follow-up comparisons. |
| 5 | Separate GUI dispatch and redraw costs before changing the worker | Fast BASIC computations coexist with display delays up to 143 ms, full redraws up to 118 ms, and large heartbeat outliers. Measure the existing 25 ms polling and rendering costs before evaluating process transfer. |
| 6 | Revisit exact component reuse on workloads with more exact-search cost | The Large generation profile spent 54.6 ms on production component search, 35.1 ms on subset search, 82.5 ms on normalization, 3.5 ms on component decomposition, and 1.2 ms on reconciliation. These profiles prioritize repeated clue and visible-state traversal. |

Start **Phase 8B** with the immutable geometry pilot. Compare it with the fixed solver and verification samples and reassess memory and ordered proofs before another change. The recorded scope is a baseline. Candidate placement strategies, process workers, and broader release validation have later phase gates.

## Automated tests and handoff

The final full suite passed **348 tests in 8.06 seconds** with mapped Tk and unraisable exceptions and runtime warnings treated as errors. It includes seven new audit checks. One earlier run skipped a graphical case after an intermittent Tcl script read error. The final run executed every test.

The new files are the baseline runner, the independent reference and audit modules, mapped GUI and profiling modules, raw CSVs under `benchmarks/phase_08a/`, `tests/test_phase_08_audit.py`, and this report. The baseline is ready for review on the feature branch. Keep `main` at the approved Phase 7 baseline while the later Phase 8 changes are evaluated. The proposed version for the **completed Phase 8** is `v0.9.0`.

Recommended commit message `test: establish Phase 8 performance and correctness baseline`. After approval, stage and review the baseline on its feature branch.

```powershell
git switch feature/phase-08-optimization
git status --short --branch
git add -- benchmarks/phase_08a.py benchmarks/phase_08_audit.py benchmarks/phase_08_reference.py benchmarks/phase_08_gui.py benchmarks/phase_08_profile.py benchmarks/phase_08a tests/test_phase_08_audit.py reports/PHASE_08A_BASELINE_REPORT.md
git diff --cached --check
git diff --cached --stat
git commit -m "test: establish Phase 8 performance and correctness baseline"
```
