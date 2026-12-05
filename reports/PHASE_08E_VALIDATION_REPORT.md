# Phase 8E — Final validation and release readiness

## 1. Objective and baseline

Validate the combined No-Guess Minesweeper release candidate. The approved Phase 8D source was `ac1ec7883dcafcf4c7663d843f9076bbd4276df0` on `feature/phase-08-optimization`. The branch was clean at inspection. The initial complete run eventually passed **403 tests with mapped Tk** after transient Tcl library read failures. `main` still points to `d9548f5`, tagged `v0.7.0`.

The release candidate retains immutable geometry caching, bulk visible snapshots, target-aware exact selection, full diagnostics, batched independently verified hint prerequisites, explicit flag-audit outcomes, adaptive Tk polling and Canvas reuse. Uniform mine placement and a thread worker remain the defaults. Phase 8E corrected the Canvas resource growth reproduced during board-size changes and added a mapped regression test. The renderer is the only production change. [Phase 8D report](PHASE_08D_GUI_OPTIMIZATION_REPORT.md) · [Validation environment](../benchmarks/phase_08e/environment.json)

## 2. Validation environment

- Windows 11 build 26300, Intel Core i7-14700 with 28 logical processors, and 33,980,268,544 bytes of reported physical memory. The mapped desktop was 2560 × 1440 at about 96 DPI.
- Primary timing used CPython 3.15.0 and Tcl/Tk 9.0.4. Separate clean Windows runtime checks used CPython 3.10.21 and 3.13.15 with Tcl/Tk 8.6.15. Pytest resolved to 9.2.0 from the declared `pytest>=8.0` requirement. Runtime dependencies are from the Python standard library.
- Candidate and request cohorts are fixed in the benchmark code. Work-only replays exclude timing fields and compare separate Python processes. Operational cohorts use the normal five-second request deadline. Timing results characterize this environment and the observed workload, including scheduling variation. [Runtime and dependency records](../benchmarks/phase_08e/compatibility/)

## 3. Independent reference results

The Phase 8A framework reproduced every non-timing result. The coordinate-distance oracle, complete feasible-layout enumeration and independent flood-fill oracle remain the reference. Tests also reject forged evidence and unsupported deductions that agree with the hidden layout. Coverage includes BASIC soundness, SUBSET provenance, CSP feasibility, GLOBAL mine reconciliation, forced-value completeness and resource limits that leave inference unresolved.

| Independent check | Final count |
| --- | ---: |
| Layout and win checks | 3,600 |
| Loss checks | 2,362 |
| Flag-blocked floods | 2,060 |
| Exhaustive layout-state pairs | 24,790 |
| Distinct active visible states | 12,829 |
| Forced-variable checks | 50,151 |
| Independently checked proof batches | 12,218 |
| Independently checked ambiguity results | 611 |
| Exact 50/50 checks | 145 |

The ten original alternate paths reproduced their outcomes, including the archived action order. [Engine sweep](../benchmarks/phase_08e/regression/legacy/engine_sweep.csv) · [Exhaustive checks](../benchmarks/phase_08e/regression/legacy/reference.csv) · [Comparison](../benchmarks/phase_08e/regression_comparison.csv)

## 4. Fixed-candidate benchmark

The matrix includes 2,700 standard identities, with 300 seeds per size and center, edge and corner start, and 300 custom identities. The standard cohorts are nine historical seeds, 18 regression seeds and 2,673 holdouts. Ten custom shapes cover single-cell boards, both narrow orientations, rectangles, empty and dense boards, first-click fallback, 48 × 64 desktop maximum and a 52 × 72 engine board. A fingerprint includes dimensions, mine count and sorted mine coordinates. All 91 repeats occurred in the custom cohort, including degenerate layouts. Rates below describe identities in this sample. [Fixed candidate observations](../benchmarks/phase_08e/boards/fixed.csv)

| Matrix | Identities | Distinct layouts | EASY | NORMAL | HARD | EXPERT | Proven ambiguity | Final limit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Small | 900 | 900 | 505 | 191 | 19 | 66 | 119 | 0 |
| Medium | 900 | 900 | 200 | 281 | 51 | 81 | 287 | 0 |
| Large | 900 | 900 | 0 | 29 | 44 | 38 | 789 | 0 |
| Custom | 300 | 209 | 126 | 20 | 3 | 6 | 145 | 0 |
| Total | 3,000 | 2,909 | 831 | 521 | 117 | 191 | 1,340 | 0 |

All **1,660** winning traces passed independent verification. Across all candidate evaluations, solver time was **3,000 / 44.68 / 6.59 / 188.70 / 1,426.45 ms** in n / mean / median / P95 / max order, summed across evaluated capabilities per identity. Winning-trace verification was **1,660 / 3.72 / 0.77 / 15.21 / 78.71 ms**. There were zero invalid deductions and zero independent verification mismatches. One ambiguity audit exhausted the default verifier's node budget and passed a separate bounded diagnostic replay. Section 8 gives the evidence and limit. [Fixed summaries](../benchmarks/phase_08e/fixed_summary.csv) · [Timing distributions](../benchmarks/phase_08e/timings.csv)

## 5. Standard ANY generation benchmark

The operational defaults accepted **900 of 900** holdout requests, meeting the above-99% observed target. The Wilson 95% interval is **99.57–100%** for the pooled sample. Each size accepted 300 of 300, with intervals of **98.74–100%**. These intervals are for request success in this fixture matrix.

| Size | Success | Candidate attempts | Candidate yield | Proven guess candidates | Work limits |
| --- | ---: | ---: | ---: | ---: | ---: |
| Small | 300/300 | 348 | 86.21% | 48 | 0 |
| Medium | 300/300 | 455 | 65.93% | 155 | 0 |
| Large | 300/300 | 2,563 | 11.71% | 2,261 | 2 |
| Total | 900/900 | 3,366 | 26.74% | 2,464 | 2 |

Attempts were **3.74 mean, 1 median, 15 P95, 57 max**. Successful request latency was **115.06 / 20.68 / 543.57 / 1,423.83 ms** mean / median / P95 / max. There were zero unsuccessful requests, timeouts, attempt-limit outcomes or invalid accepted boards. Each accepted layout was regenerated from its seed and checked for dimensions, mine count, first-click protection, the complete winning trace, the returned state and restart identity. [Raw ANY requests](../benchmarks/phase_08e/boards/any.csv) · [Operational summaries](../benchmarks/phase_08e/operational_summary.csv)

## 6. Exact-difficulty generation benchmark

Each cell in the table represents 60 independent requests, with 20 per start category. The budget remained five seconds and 100 attempts. Candidate yield uses all attempted candidates for that combination. The accepted layout, starting state, restart, and complete trace were independently audited. Each exact acceptance was also freshly solved at its requested capability and every weaker capability was required to stall.

| Size | Tier | Accepted | Candidate yield | Attempt limit | Timeout |
| --- | --- | ---: | ---: | ---: | ---: |
| Small | EASY | 60/60 | 57.69% | 0 | 0 |
| Small | NORMAL | 60/60 | 23.44% | 0 | 0 |
| Small | HARD | 55/60 | 2.35% | 5 | 0 |
| Small | EXPERT | 60/60 | 6.59% | 0 | 0 |
| Medium | EASY | 60/60 | 20.48% | 0 | 0 |
| Medium | NORMAL | 60/60 | 28.99% | 0 | 0 |
| Medium | HARD | 59/60 | 5.15% | 1 | 0 |
| Medium | EXPERT | 60/60 | 11.17% | 0 | 0 |
| Large | EASY | 4/60 | 0.07% | 56 | 0 |
| Large | NORMAL | 60/60 | 3.42% | 0 | 0 |
| Large | HARD | 60/60 | 4.91% | 0 | 0 |
| Large | EXPERT | 45/60 | 2.63% | 0 | 15 |

Overall, **643 of 720** succeeded, or 89.31% with a 95% interval of 86.84–91.36%. The 16,333 candidates yielded 643 accepted layouts (3.94%), 3,831 below-tier classifications, 10,023 unclassified target stalls, 1,820 proven guesses, one work limit, and 15 candidate timeouts. There were 30,439 capability evaluations. Zero accepted boards had an incorrect tier or an invalid layout or proof. [Exact request records](../benchmarks/phase_08e/boards/exact.csv)

| Status | n | Mean | Median | P95 | Max |
| --- | ---: | ---: | ---: | ---: | ---: |
| All exact generation, ms | 720 | 486.29 | 107.51 | 2,420.60 | 5,001.10 |
| Accepted exact generation, ms | 643 | 379.60 | 67.59 | 1,925.89 | 4,926.36 |
| Failed exact generation, ms | 77 | 1,377.19 | 509.59 | 5,000.71 | 5,001.10 |
| External acceptance and exact-tier audit, ms | 643 | 44.11 | 19.94 | 160.94 | 320.19 |

The release notice should say that Large EASY often reaches the attempt limit and that Large EXPERT can reach the deadline. Recommend ANY for players who prioritize a quick verified start, and disclose the measured Small HARD and Medium HARD attempt exhaustion. [Per-tier and per-start timing](../benchmarks/phase_08e/timings.csv)

## 7. Deterministic regression

The Phase 8A and 8B replay matched all non-timing shared fields for 128 solver records, 100 work-only requests, 491 candidate records and ten alternate paths. Against Phase 8A the 576 replayed hint snapshots had 100 changed selections or outcomes. The Phase 8B archive additionally stores proof digests, bringing the count with any changed hint field to 102. These changes are the expected Phase 8D hint selection changes, with each current proof independently checked.

Phase 8C's full and target-aware matrices each matched 100 requests and 491 candidates under separate processes with `PYTHONHASHSEED=123` and `719`, and in reversed policy order. Seeds, layouts, ordered proof hashes, statuses, exact classifications, guess evidence, work counters and the 491 policy-equivalence records matched. Full diagnostics proved guessing on 250 candidates. The target-aware policy proved guessing on 99 and left 180 below GLOBAL as unclassified early target stalls. [Regression comparison](../benchmarks/phase_08e/regression_comparison.csv)

## 8. Guess-situation analysis

Complete independent GLOBAL analysis certified ambiguity on **1,340 of 3,000** fixed identities (44.67%). On the 2,700 distinct standard layouts the rate was 1,195/2,700 (44.26%). More than one category can apply to the same terminal position. These observations make no population claim about targeted or repeated layouts.

| Ambiguity evidence | Identities |
| --- | ---: |
| Two-cell component or outside pair | 388 |
| Certified exact 50/50 | 375 identities, 429 pairs |
| Three-cell ambiguity | 154 |
| Larger component | 1,043 |
| Multiple independent components | 145 |
| Unconstrained cells | 1,066 |
| Global allocations | 894 |
| Other | 0 |

Ambiguous candidates averaged 56.9% completion and 159.9 unresolved cells at the terminal state. The 48-cell component on `large/edge/1979609510` exhausted the default independent verifier. The fixed diagnostic reran that check with a one-million-node and one-million-global-work cap. It certified the result in 1,158.62 ms including the initial attempt. The diagnostic can record an unresolved outcome if that extra cap is reached. Operational generation and hint verification keep their original budgets. [Ambiguity classifications and assignment counts](../benchmarks/phase_08e/boards/fixed.csv)

## 9. Alternate gameplay validation

**150 of 150 paths won** from 50 distinct verified layouts. The matrix covers all three sizes, all three start categories and the four exact tiers, including all three Large EASY start categories sourced from the operational successes. Three policies selected first, last or seeded-random verified safe moves and varied the order of confirmed mine flags. The benchmark checked visible-state proof batches before playing each move. It completed 19,169 rounds and removed 2,432 deliberately set incorrect flags from proven-safe cells. Movement and restart used public game operations. There were zero unresolved paths, unexpected ambiguities or losses. [Replayable move histories](../benchmarks/phase_08e/play/alternate.csv)

## 10. Hint validation

The primary corpus has **3,675 requests**, **2,826 distinct visible snapshots**, and **105 distinct layout fingerprints**. Every returned prerequisite and final proof was independently replayed. The real hint controller adopted the result and advanced the same immutable proof through all three levels. Each audit checked the player view before and after, including ordinary flags. Small positions within the enumeration bound were also checked against all feasible hidden arrangements.

| Primary hint outcome | Count |
| --- | ---: |
| Verified hints | 3,275 (89.12%) |
| New safe reveal | 746 |
| New mine flag | 2,346 |
| Proven incorrect flag | 78 |
| Existing flag only | 274 |
| Collective contradiction | 389 |
| Proven ambiguity, including four collective contradictions | 12 |
| Hint work limit | 3 |
| Separate flag audit unresolved | 6 |
| Invalid hints or unintended mutations | 0 |

Action categories overlap. Difficulty distribution and stage are included per request. The primary technique counts were BASIC 2,894, SUBSET 243, CSP 98 and GLOBAL 40. GLOBAL included 38 Small-board selections and two 5 × 5 reference selections. Core latency was **2.22 / 1.21 / 9.47 / 30.06 ms** mean / median / P95 / max. The independent repeat-verification P95 was 0.30 ms. Among verified hints, the prerequisite P95 was four, max 15, and answer length P95 was 1,051 characters, max 2,807. [Primary hint results](../benchmarks/phase_08e/play/hints.csv)

The targeted GLOBAL study used 612 separate requests on verified Medium and Large EXPERT layouts. Actual certificate moves produced four normal-policy GLOBAL hints on two Medium layouts. The 114 Large certificate probes and 255 additional probes along alternate Large paths yielded zero selected GLOBAL hints, even when the solver used GLOBAL with already-verified mine facts. Large GLOBAL is still covered by the solver, checker, and exact generator. A normally selected Large GLOBAL hint remains a coverage gap. All 438 targeted proofs passed replay and visible-state checks. [Targeted hint results](../benchmarks/phase_08e/play/targeted_global.csv)

## 11. GUI performance

The final repeat used the 16 matched Phase 8D scenarios and 30 trials per scenario with alternating order, giving 480 mapped jobs, 480 render observations and 1,989 heartbeats. The table uses **n / mean / median / P95 / max** in milliseconds. The display endpoint is Tk idle after adoption. Polling, transfer, computation, snapshot, status, adoption and Canvas details are also recorded individually.

| Mapped metric | Phase 8D retained P95 | Phase 8E after the Canvas fix |
| --- | ---: | ---: |
| Startup | 114.78 | 480 / 133.97 / 133.08 / 158.11 / 205.49 |
| Small ANY click to display | 24.18 | 30 / 25.36 / 25.04 / 28.32 / 29.57 |
| Medium ANY click to display | 61.00 | 30 / 44.41 / 41.40 / 60.96 / 63.06 |
| Large ANY click to display | 157.30 | 30 / 131.31 / 136.17 / 146.80 / 149.99 |
| Large EASY attempt-limit display | 725.98 | 30 / 695.00 / 693.33 / 712.22 / 718.94 |
| Large NORMAL click to display | 467.05 | 30 / 455.67 / 454.33 / 478.21 / 478.23 |
| Large HARD click to display | 149.72 | 30 / 133.06 / 125.23 / 148.84 / 174.10 |
| Large EXPERT click to display | 2,164.17 | 30 / 2,084.59 / 2,081.27 / 2,123.14 / 2,139.45 |
| Status from input on Large exact jobs | 71.10 | 120 / 45.23 / 39.59 / 75.29 / 83.61 |
| Rapid failed-request retry | 32.30 | 30 / 22.45 / 19.79 / 32.86 / 33.37 |
| BASIC hint click to display | 44.51 | 90 / 23.44 / 21.18 / 36.72 / 38.21 |
| Advanced hint click to display | 45.23 | 90 / 23.47 / 22.40 / 39.11 / 51.61 |
| Large exact heartbeat, 15 ms requested | 94.91 | 1,639 / 60.04 / 47.96 / 124.30 / 251.15 |
| Large single-cell paint | 0.30 | 30 / 0.27 / 0.25 / 0.32 / 0.74 |
| Large unchanged redraw | 0.37 | 30 / 0.28 / 0.28 / 0.30 / 0.31 |
| Large flood render | 13.63 | 30 / 12.49 / 12.41 / 12.88 / 14.12 |
| Custom restart | 1.44 | 30 / 1.45 / 1.37 / 1.67 / 2.77 |
| Custom new game | 6.55 | 30 / 6.11 / 6.03 / 6.94 / 7.44 |
| Custom theme switch | 39.74 | 30 / 37.51 / 37.45 / 39.23 / 40.15 |
| Custom two-axis scrolling | — | 30 / 16.99 / 16.75 / 18.17 / 19.39 |

The comparable Phase 8A Large Canvas workload had unchanged redraw medians of **19.88 and 19.03 ms** in its two three-trial runs. Its flood medians were 17.05 and 13.18 ms. Phase 8A heartbeat cadence was 20 ms and observed Large medians were 56.07 and 49.18 ms, so use the 15 ms Phase 8D series for a direct heartbeat comparison. Large exact heartbeat P95 increased from 94.91 ms in 8D to 109.71 ms in the initial 8E run and 124.30 ms in the final run. The first 8E run used the same production digest as 8D and showed slower startup and more variable window shutdown. In an isolated 24-job repeat, startup median was 127.74 ms and close median was 7.56 ms. The cause of the startup shift was not isolated. [Pre-fix GUI data](../benchmarks/phase_08e/gui/) · [Final GUI data](../benchmarks/phase_08e/gui_final/) · [Cross-phase timings](../benchmarks/phase_08e/timings.csv)

## 12. Cancellation and lifecycle

The primary stress suite completed **500 paired restart/new-game cycles** (420 headless, 80 mapped) and **120 controlled race cycles** (100 headless, 20 mapped). The 420 headless generations accepted verified boards, and the separate narrow request failed cleanly before a successful verified retry. The Canvas fix received a fresh run of all 80 mapped restart/new-game cycles and 20 mapped races. A further 300 mapped cycles and 20 races were recorded in the pre-fix memory follow-up. Events synchronized pending work and cancellation. Checks included duplicate requests, cancellation before dispatch and during verification, new game with delayed success or error, mutation and chord during a hint, restart, and shutdown with a live generation or hint. No stale board or overlay published, no invalid terminal state remained, and no worker or unhandled exception remained after cleanup. [Headless lifecycle observations](../benchmarks/phase_08e/lifecycle/) · [Final mapped lifecycle observations](../benchmarks/phase_08e/lifecycle_final/)

| Latency, ms | n | Mean | Median | P95 | Max |
| --- | ---: | ---: | ---: | ---: | ---: |
| Click to cancel callback, requested at 80 ms | 30 | 128.12 | 124.64 | 174.78 | 183.41 |
| Cancel callback to worker computation exit | 30 | 0.54 | 0.48 | 1.04 | 1.16 |
| Tk shutdown during live generation | 30 | 23.78 | 23.11 | 27.30 | 40.52 |
| Tk shutdown to worker cleanup observed, from start of close | 30 | 23.79 | 23.12 | 27.31 | 40.53 |

Tk can take tens of milliseconds to service a cancel click under CPU load. The cooperative worker responds promptly once that callback runs. [Cancellation observations](../benchmarks/phase_08e/gui_final/gui_jobs.csv)

## 13. Memory and resources

The geometry cache held at most eight immutable shapes. Fifteen near-maximum shapes caused 15 misses and retained eight entries, about 4.39 MiB traced. Repeated generation retained one cached shape. The 420-cycle headless session ended at 39.32 MiB working set, up from 38.75 MiB, with a 275 KiB Python peak. A 300-request hint replay ended 120 KiB above its working-set start, with about 305 KiB traced peak. The final 480-window benchmark reached 123.54 MiB working set and a separately traced 1.11 MiB render peak. The idle timer polled three times in each of 30 roughly 750 ms runs. The idle CPU median was 0 ms and P95 15.62 ms at Windows counter resolution. [Geometry cache](../benchmarks/phase_08e/geometry/cache_lifecycle.csv) · [Headless and hint memory](../benchmarks/phase_08e/lifecycle/) · [Final GUI environment](../benchmarks/phase_08e/gui_final/gui_environment.csv) · [Idle observations](../benchmarks/phase_08e/gui_final/gui_idle.csv)

Before the fix, the mixed custom-board follow-up reached 115.23 MiB working set and held there once the shape was fixed. A narrower control alternated two board sizes for 300 changes, with no game generation and no populated geometry cache. Working set grew **189.48 MiB** before the fix (69.74 to 259.22 MiB). The bare Tk probe reproduced growth both when deleting items and when destroying their Canvas. Switching only themes plateaued near 70.57 MiB. The production fix reuses tile, edge and glyph items across configurations, hides surplus cells and bounds the pool at the largest board shown in that window. The same shape control after the fix grew **8.16 MiB** (70.22 to 78.38 MiB), a **95.7% reduction**. The residual includes native memory and the pool's initial growth. It remains visible in the long reconfiguration probe. [Before and isolation data](../benchmarks/phase_08e/memory_followup/) · [After data](../benchmarks/phase_08e/memory_final/native_shape.csv)

## 14. Python and platform compatibility

| Windows runtime | Tcl/Tk | Tests | Installed-source CLI and mapped desktop |
| --- | --- | --- | --- |
| CPython 3.10.21 | 8.6.15 | 404 passed in 10.48 s | Passed |
| CPython 3.13.15 | 8.6.15 | 404 passed in 9.15 s | Passed |
| CPython 3.15.0 | 9.0.4 | 404 passed in 8.80 s | Passed |

All final runs had no skips, including 18 mapped Tk tests per runtime. Clean venvs installed test dependencies from `requirements-dev.txt`. The compatibility harness stages the source package in the venv, then launches a CLI win and the Tk launcher from outside the checkout. The desktop smoke generates a verified board, plays a move, verifies a hint through all levels, restarts and cancels before dispatch. This validates the advertised Python 3.10 minimum on the tested Windows configuration. No additional OS runtime was available. [Final smoke and pytest logs](../benchmarks/phase_08e/compatibility_final/)

## 15. Defects discovered and corrected

- **Test environment setup.** Repeated Tk interpreter creation intermittently could not read Tcl library scripts or initialize `tcl_findLibrary`. It reproduced on more than one runtime and manifested as mapped skips. The fixture now retries those initialization failures up to three times. A graphical check still skips when the display is unavailable. Final compatibility runs passed with every test executed. This change has no effect on player behavior or benchmark timings.
- **P1, fixed.** Repeated custom grid changes recreated thousands of Canvas items. Windows Tk 9.0.4 retained working set during the rebuilds, even in the bare Canvas control. `minesweeper/desktop/board_view.py` now resizes and reuses a bounded item pool. A mapped regression checks stable item identities, hiding of out-of-bounds tiles, rendering under a changed theme and tile size, and correct flag reset and input routing when the board grows again. Section 13 gives the measured reduction.
- **Fixed benchmark proof budget.** One valid ambiguity required more work from the independent checker than the solver. The fixed diagnostic now records that condition and performs a separate bounded retry. An exhausted retry remains unresolved. This has no operational budget effect.
- **Benchmark presentation assertion.** The initial release harness expected mine markers only for the final deduction. Answer level also displays independently verified mine prerequisites. The harness compares markers with the union of proved mine targets and still checks action metrics against the final deduction.

No P0 defect or unresolved P1 production defect was observed in the final checks. The release observations below identify the P2 limitations and coverage gaps.

## 16. Human acceptance status

All mapped tests are scripted. Human checks for mouse and keyboard play, chord, hints, cancellation, themes, resizing, scrolling and physical Windows scaling at 100%, 125% and 150% are **pending**. The consolidated desktop checklist includes setup and steps to complete before Phase 9. [Human acceptance checklist](PHASE_06_GUI_CHECKLIST.md)

## 17. Remaining limitations

- Large EASY has low uniform-placement yield. Large EXPERT is deadline sensitive, and Small HARD had five attempt-limit outcomes. Offer ANY when exact-tier selection is optional.
- The API-opt-in clustered placement frequently produces near-complete openings and limited play after the first reveal. The default remains uniform.
- Long thread-based generation still delays Tk heartbeats and cancel callbacks. The Phase 8D process prototype measured a responsiveness benefit with startup, memory, and lifecycle costs.
- Advanced hint chains can be long. Human readability and the relationship between solver tiers and perceived difficulty still need human validation.
- Windows runtime evidence covers the listed Python/Tk builds. Linux, macOS, other configurations and physical scaling need separate checks before claiming support there.

## 18. Deviations and reproduction

The primary hint corpus overshot the approximate target of 3,000 requests at 3,675. Targeted probes are separate. Medium GLOBAL coverage was achieved using actual public play along independently verified certificates. Targeted Large play exercised proven GLOBAL solving with prior checked facts and did not yield a normal-policy selected GLOBAL hint. The GUI timing endpoints represent the Tk event loop, and the cancellation and heartbeat timing targets were not consistently met with the retained thread backend.

From the source checkout with Windows Tk available and the development requirements installed:

```powershell
$out = Join-Path $env:TEMP ('minesweeper-phase8e-' + [guid]::NewGuid())
New-Item -Path $out -ItemType Directory | Out-Null
Copy-Item -LiteralPath 'benchmarks/phase_08e/gui' -Destination $out -Recurse
python -m pytest -q -ra -p no:cacheprovider -W error::pytest.PytestUnraisableExceptionWarning -W error::RuntimeWarning
python -m benchmarks.phase_08e_boards --suite fixed --output "$out/boards"
python -m benchmarks.phase_08e_boards --suite any --output "$out/boards"
python -m benchmarks.phase_08e_boards --suite exact --output "$out/boards"
python -m benchmarks.phase_08e_play --fixed "$out/boards/fixed.csv" --exact "$out/boards/exact.csv" --output "$out/play"
$env:PYTHONHASHSEED = '123'
python -m benchmarks.phase_08b --suite audit --variant phase_08e --output "$out/regression/legacy"
python -m benchmarks.phase_08c --suite matched --output "$out/regression/hash123"
$env:PYTHONHASHSEED = '719'
python -m benchmarks.phase_08c --suite matched --order target-first --output "$out/regression/hash719"
Remove-Item Env:PYTHONHASHSEED
python -m benchmarks.phase_08d_gui --trials 30 --reverse --output "$out/gui_final"
python -m benchmarks.phase_08d_gui --trials 30 --idle --output "$out/gui_final"
python -m benchmarks.phase_08e_lifecycle --scope control --output "$out/gui"
python -m benchmarks.phase_08e_lifecycle --scope headless --output "$out/lifecycle"
python -m benchmarks.phase_08e_lifecycle --scope mapped --output "$out/lifecycle_final"
python -m benchmarks.phase_08e_lifecycle --scope mapped --cycles 240 --steady-cycles 60 --output "$out/memory_followup"
python -m benchmarks.phase_08e_lifecycle --scope native --native-variable shape --output "$out/memory_final"
python -m benchmarks.phase_08e_lifecycle --scope native --native-variable theme --output "$out/memory_followup"
python -m benchmarks.phase_08e_lifecycle --scope primitive --output "$out/memory_followup"
python -m benchmarks.phase_08b --suite geometry --variant phase_08e --output "$out/geometry"
python -m benchmarks.phase_08e_summary "$out"
```

For the pre-fix comparison, export `ac1ec78` to a separate directory and copy in the Phase 8E lifecycle benchmark module. Run its native shape control against that source. The archived pre-fix GUI directory supplies the measured comparison in the summary command above.

For the runtime matrix, create separate venvs with the desired interpreter and install `requirements-dev.txt` in each. Run `python -m benchmarks.phase_08e_compat --output "$out/compatibility_final" --python <path-to-python-3.10-venv> <path-to-python-3.13-venv> <path-to-python-3.15-venv>` with the venv executable paths. On an affected Python/Tk ZIP installation, extract the matching Tcl and Tk library scripts and set `TCL_LIBRARY` and `TK_LIBRARY` for that interpreter. Use fresh output directories when preserving previous measurements.

## 19. Release-candidate readiness

**Conditionally ready for release-candidate approval.** The correctness gates passed on the measured workloads. All 1,543 operational acceptances were independently verified with zero incorrect exact tiers. There were zero unsupported hints, unintentional hint mutations, stale adoptions, or unexpected proven ambiguity on correctly played verified boards. Cleanup and the advertised minimum Python runtime were exercised on Windows. Public release remains contingent on human acceptance and confirmation of the intended platform support. Experimental placement and process workers remain opt-in research.

Recommended commit message `fix: bound Canvas allocations and validate v0.9.0`. Proposed prerelease tag `v0.9.0-rc.1` and target version `v0.9.0`. Review and approve the two Phase 8 reports before staging and committing. Separate approval is required for the merge and for each tag. [Consolidated Phase 8 report and Git handoff](PHASE_08_REPORT.md)

## 20. Recommended Phase 9 priorities

Complete the human checklist and agree on the platform coverage to publish. Test packaging and the Tcl/Tk libraries on clean target machines, preserving CLI and mapped-game smoke tests alongside any package inspections. Include measured exact-tier availability warnings with release materials. Revisit native Tk memory under long custom-board churn and work on human readability of advanced hints using real observations. A generation-only process can be considered separately if measured heartbeat and cancellation delays remain material.
