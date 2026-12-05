# Phase 8D — GUI responsiveness and hint optimization

## 1. Objective and baseline

Phase 8D improves the responsiveness of the Tk desktop and the usefulness of independently verified hints. The approved Phase 8C baseline was commit `1e72e0ea3591d561623f06c9cf8902e3fde84ea9` on `feature/phase-08-optimization`. The initial branch was clean. A complete pre-change run passed **395 tests with mapped Tk** after the bundled Tcl/Tk library scripts were extracted to temporary directories for reliable Windows startup. The run used Windows 11 build 26300, Python 3.15.0, pytest 9.2.0, Tcl/Tk 9.0.4, and a 2560 × 1440 desktop at about 96 DPI. The GUI CSVs record the runtime and source digests for each measured stage. [Baseline environment](../benchmarks/phase_08d/baseline/gui_environment.csv)

## 2. Fresh profiling

The fresh baseline replayed 16 mapped scenarios six times, with the order reversed on alternating trials. The scenarios used Small, Medium and Large ANY, all four Large exact tiers, repeated unsuccessful requests, live cancellation and shutdown, and six fixed BASIC, SUBSET, CSP and GLOBAL hint positions from earlier mapped benchmarks. Rendering used the three presets and a 36 × 50 custom configuration. The separate hint corpus used the same visible-state identities for baseline and optimized requests. Forced-budget cases have their own cohort. [Mapped observations](../benchmarks/phase_08d/baseline/gui_jobs.csv) · [Hint observations](../benchmarks/phase_08d/baseline/hints.csv)

For hints, the fresh baseline median was 27.29 ms from enqueue to poll, 7.70 ms from adoption to idle, 0.68 ms in the worker and 0.32 ms in adoption including Canvas calls. Polling and Tk idle scheduling dominated these short jobs. For the four Large exact workloads, the worker median was 540.02 ms, with P95 at 2,146.79 ms. Pending status could reach the Tk idle boundary well before generation finished. See sections 15 and 16 for the timings by stage.

## 3. Hint usefulness optimization

Existing-flag-only hints fell from **146 to 66** across the matched corpus, a **54.8% reduction**. New safe reveals rose from 98 to 177, new mine flags from 478 to 511, and individually proved incorrect flags from 5 to 21. Verified hints increased from 694 to 710. The no-flags group returned the same counts and techniques for every measured category. The answer now states when it only confirms a flag.

## 4. Hint-selection policy

The search keeps the four default prerequisite inference rounds and permits up to four disjoint BASIC mine-confirmation records per round. Each batch operates on an immutable view. Compatible all-mine equations remain valid if rechecked in sequence. The existing sort order still favors simpler available reasoning, a proof that removes an incorrect flag, and a new action among equivalent choices. Compatible mine confirmations use a deterministic order. The verified facts feed subsequent rounds in that request only.

An inference or independent-verification limit can return the first fully checked flag confirmation as a fallback. All-BASIC explanations keep the transitive clue dependencies of the final action. Explanations with advanced evidence keep the full verified sequence. Long BASIC prefixes use shorter wording while retaining source clues and answer-level coordinates. This kept median explanation length at 233 characters and reduced the mean from 498 to 432, with a longer tail. The largest matched explanation grew from 1,927 to 2,807 characters.

## 5. Independent verification

Every displayed target comes from proof records independently checked against visible clues and the total mine count. Prerequisites enter subsequent rounds only after verification. The benchmark reverified every returned proof sequence and checked its conclusions against reference information. Ambiguity still requires complete GLOBAL reasoning and an independent ambiguity check. A separate flag-assumption audit reports contradictions without naming a particular flag unless the search proves that cell safe. Six audit requests exhausted the audit budget under each policy, and the desktop now explicitly reports that outcome. All three progressive levels keep one selected proof. All matched hint positions had zero unexpected game mutations.

## 6. Expanded hint corpus

The 831 requests are the 576 Phase 8A hint positions, 252 requests along added gameplay paths, and three bounded custom requests. The added paths use nine independently verified EXPERT layouts across all three presets and center, edge and corner starts. Each path gets one checked safe move at a time, choosing the first or last available safe coordinate. Flags and safe moves use public `Game` operations. The benchmark samples early, middle and late progress and the first visit to stronger analysis on each path. Each sampled view has absent, correct and deliberately incorrect flag variants. SHA-256 identities of configuration, visible clues, covered cells and flags match across both policy runs. [Corpus and grouped outcomes](../benchmarks/phase_08d/hint_groups.csv)

The optimized policy selected 22 GLOBAL hints. Twenty were from reachable Small-board play, including 12 along the new paths. The other two were the targeted 5 × 5 reference fixture, which also supplied both baseline GLOBAL observations. Medium and Large contributed selected SUBSET and CSP results and zero selected GLOBAL results. The corpus includes 252 Large requests and 183 late-game requests across sizes. Twelve Traditional requests reached independently proved ambiguity, four of which displayed a collective flag contradiction. Three custom requests deliberately exhausted the search budget.

## 7. Hint usefulness comparisons

Counts below are per request. A final deduction can contain both safe and mined targets, or safe targets with and without flags, so the action columns can overlap. Flag-only requires every final target to be a previously flagged mine, with no safe target. Counts of verified techniques include both standard hints and individual incorrect-flag proofs. All timing summaries use the nearest-rank P95. [All groups and techniques](../benchmarks/phase_08d/hint_groups.csv) · [Timing and work summaries](../benchmarks/phase_08d/timings.csv)

| Cohort | Requests per policy | Verified | New safe | New mine flag | Incorrect flag | Existing flag only |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 831 | 694 → 710 | 98 → 177 | 478 → 511 | 5 → 21 | 146 → 66 |
| Small | 261 | 202 → 213 | 50 → 79 | 144 → 163 | 1 → 12 | 23 → 2 |
| Medium | 288 | 245 → 249 | 19 → 37 | 176 → 180 | 3 → 7 | 54 → 33 |
| Large | 252 | 236 → 236 | 26 → 57 | 148 → 158 | 0 → 0 | 68 → 31 |
| EASY | 90 | 68 → 68 | 3 → 3 | 65 → 65 | 1 → 1 | 0 → 0 |
| NORMAL | 132 | 108 → 111 | 9 → 23 | 79 → 85 | 0 → 3 | 20 → 1 |
| HARD | 150 | 136 → 136 | 27 → 37 | 102 → 103 | 2 → 2 | 23 → 11 |
| EXPERT | 405 | 343 → 356 | 57 → 106 | 207 → 233 | 2 → 15 | 89 → 46 |
| Traditional | 54 | 39 → 39 | 2 → 8 | 25 → 25 | 0 → 0 | 14 → 8 |
| Early | 177 | 151 → 151 | 29 → 29 | 128 → 128 | 1 → 1 | 0 → 0 |
| Middle | 180 | 155 → 154 | 9 → 21 | 133 → 133 | 1 → 0 | 13 → 0 |
| Late | 183 | 143 → 148 | 9 → 33 | 108 → 110 | 1 → 6 | 25 → 4 |
| Before SUBSET | 135 | 121 → 124 | 28 → 50 | 38 → 49 | 0 → 3 | 55 → 22 |
| Before CSP | 57 | 54 → 54 | 21 → 25 | 38 → 42 | 1 → 1 | 16 → 12 |
| Before GLOBAL | 84 | 61 → 70 | 2 → 19 | 30 → 46 | 1 → 10 | 31 → 22 |
| Traditional stall | 15 | 9 → 9 | 0 → 0 | 3 → 3 | 0 → 0 | 6 → 6 |

| Result or work | Baseline | Optimized |
| --- | ---: | ---: |
| BASIC / SUBSET / CSP / GLOBAL | 612 / 53 / 27 / 2 | 566 / 91 / 31 / 22 |
| Collective flag contradictions | 126 | 110 |
| Proven ambiguity including overlaps | 12 | 12 |
| Unresolved main hint search | 3 | 3 |
| Mean inference rounds, all requests | 2.07 | 1.77 |
| Prerequisite records, mean / P95 / max per verified hint | 0.99 / 4 / 4 | 0.87 / 6 / 15 |
| Answer characters, mean / P95 / max per verified hint | 498 / 1,179 / 1,927 | 432 / 1,292 / 2,807 |
| Mean verification time per request | 0.13 ms | 0.14 ms |
| Mean verifier search nodes / global work / subset steps per request | 1.08 / 0.06 / 0.23 | 1.20 / 0.19 / 0.40 |
| Mean flag-audit time per request, including zero for skipped audits | 0.39 ms | 0.39 ms |
| Invalid hints / unintended mutations | 0 / 0 | 0 / 0 |

## 8. Polling and dispatch optimization

Tk wakes the poll timer when a request enters its pending state. The intervals are 8 ms for hints, 15 ms for generation, and 250 ms when idle. The loading state is published before the existing idle dispatch, and all widget access stays on the GUI thread. Duplicate reveals during generation leave the existing dispatch and poll schedule in place. Request IDs, game IDs and view revisions still control result adoption.

The intermediate polling run used the Hint optimization and existing Canvas implementation. Hint polling P95 was 62.38 ms baseline, 20.89 ms at this stage and 18.64 ms after the renderer change. BASIC input-to-display P95 was 102.43, 42.17 and 44.51 ms respectively. The long-job heartbeat median rose in the retained configuration and its P95 was effectively flat. Section 10 measures that remaining thread contention. [Polling stage observations](../benchmarks/phase_08d/polling/gui_jobs.csv)

## 9. Canvas rendering optimization

Tiles are created with their covered appearance. Redraws compare immutable, player-visible cells against the values last painted, then update changed Canvas items. Theme changes invalidate the paint cache, grid rebuilds recreate it, and every draw reads the engine's current visible state. Hint geometry is reused when its cells and marks match. Resize still repositions the board and its overlay. Mapped tests check that hidden mines stay covered, loss shows mine and wrong-flag glyphs, restart resets terminal tiles, clue markers are reused between hint levels, and theme changes rebuild the overlay.

All table entries use **n / mean / median / P95 / max** in milliseconds. A full redraw on this workload repeats the same visible state. A flood render applies a changed group of cells.

| Canvas operation | Baseline | Optimized |
| --- | ---: | ---: |
| Large initial board | 6 / 50.20 / 43.50 / 86.13 / 86.13 | 6 / 36.63 / 36.50 / 37.32 / 37.32 |
| Large single cell | 6 / 0.34 / 0.27 / 0.73 / 0.73 | 6 / 0.27 / 0.26 / 0.30 / 0.30 |
| Large full redraw | 6 / 23.42 / 19.20 / 36.05 / 36.05 | 6 / 0.30 / 0.29 / 0.37 / 0.37 |
| Large flood | 6 / 39.68 / 13.52 / 165.14 / 165.14 | 6 / 13.05 / 13.10 / 13.63 / 13.63 |
| Custom theme | 6 / 85.01 / 41.07 / 286.91 / 286.91 | 6 / 38.40 / 38.68 / 39.74 / 39.74 |
| Custom resize | 6 / 3.18 / 2.88 / 4.46 / 4.46 | 6 / 2.69 / 2.67 / 2.97 / 2.97 |
| Custom restart | 6 / 38.08 / 33.29 / 63.52 / 63.52 | 6 / 1.40 / 1.40 / 1.44 / 1.44 |
| Custom new game | 6 / 40.79 / 35.24 / 67.22 / 67.22 | 6 / 6.15 / 6.17 / 6.55 / 6.55 |

The polling-only Large full redraw median was 19.41 ms and its custom restart median was 34.21 ms. These changes are attributable to the Canvas stage. [Render data for all sizes](../benchmarks/phase_08d/timings.csv)

## 10. Thread and process investigation

The isolated Windows `spawn` experiment keeps one warm process per trial. The parent sends a copy of visible clues, unknown cells and flags, and reconstructs an immutable view in the child. Both backends use the same computation and independent verification. Structured replies carry request, game and revision identities through the existing controller. The child uses the submitted options and reduces the remaining generation deadline by transfer time. Cancellation is cooperative. The protocol exercise independently replayed the accepted layout and proof, checked hint identity and proof replay, observed a request deadline, and killed an in-flight worker to test error delivery and child reap. All six normal child exits and the forced termination were reaped. [Process results](../benchmarks/phase_08d/process/)

Entries use **n / mean / median / P95 / max** in milliseconds. The paired long workloads are Large EASY and EXPERT. Heartbeats requested 15 ms. A cancellation callback was requested at 80 ms after click handling.

| Paired metric | Thread | Warm process |
| --- | ---: | ---: |
| Long-generation heartbeat | 316 / 52.88 / 47.12 / 95.71 / 206.91 | 1,066 / 15.94 / 15.74 / 16.88 / 28.94 |
| Long generation click to Tk idle | 12 / 1,418.04 / 1,409.53 / 2,172.38 / 2,172.38 | 12 / 1,436.79 / 1,418.82 / 2,262.61 / 2,262.61 |
| Long generation pending display | 12 / 38.82 / 39.37 / 54.32 / 54.32 | 12 / 17.40 / 17.40 / 18.17 / 18.17 |
| BASIC hint click to Tk idle | 18 / 21.67 / 17.71 / 36.93 / 36.93 | 18 / 21.57 / 17.33 / 36.62 / 36.62 |
| Advanced hint click to Tk idle | 18 / 21.95 / 19.23 / 36.04 / 36.04 | 18 / 19.95 / 17.56 / 36.60 / 36.60 |
| Click to cancellation callback | 6 / 124.39 / 110.01 / 193.74 / 193.74 | 6 / 90.18 / 89.91 / 92.28 / 92.28 |
| Callback to worker computation exit | 6 / 0.53 / 0.55 / 0.67 / 0.67 | 6 / 0.37 / 0.36 / 0.48 / 0.48 |

Windows process startup median was 153.22 ms and cooperative shutdown median was 12.62 ms, each from six samples. Warm headless dispatch, computation and receipt took a median 0.33 ms for the small hint and 0.92 ms for the custom generation request. Across 66 process jobs, median request encoding and decoding were 0.08 and 0.09 ms. Median result encoding and parent read/decode were 0.05 and 0.07 ms. The encoded-to-read interval includes waiting for Tk and had a median of 7.71 ms and P95 of 17.55 ms. The median and maximum result packet sizes were 935 and 45,825 bytes. The child working set was about 32.4 MiB at the median. Packaging would need a tested spawn entry point, process lifetime and error recovery. [Transfer and runtime data](../benchmarks/phase_08d/process/transfer.csv) · [Startup and shutdown data](../benchmarks/phase_08d/process/runtime.csv)

## 11. Retained and rejected experiments

The retained changes are batched verified prerequisites, compact BASIC explanations, explicit flag-audit status, adaptive polling and Canvas reuse. Immediate dispatch inside the input callback was left out after profiling showed short dispatch cost and a clear benefit to preserving the pending-state paint opportunity. The process prototype demonstrated a substantial heartbeat and cancel callback benefit during long generation. Shipping it would also add a cold start, about 32 MiB of child memory, serialization and lifecycle responsibilities. Whole-request generation and hint latency did not materially improve in the paired run, so the application continues to use threads. The isolated benchmark preserves the evidence for a future generation-only decision.

## 12. Files

| Area | Files |
| --- | --- |
| Hint inference and explanation | `minesweeper/hints.py`, `minesweeper/hint_presentation.py`, `minesweeper/desktop/hint_session.py` |
| Tk scheduling and painting | `minesweeper/desktop/app.py`, `minesweeper/desktop/board_view.py` |
| Tests | `tests/test_hints.py`, `tests/test_desktop_session.py`, `tests/test_desktop_tk.py` |
| Benchmarks and evidence | `benchmarks/phase_08d_hints.py`, `benchmarks/phase_08d_gui.py`, `benchmarks/phase_08d_process.py`, `benchmarks/phase_08d_summary.py`, `benchmarks/phase_08d/` |
| Documentation | `README.md`, `reports/PHASE_06_GUI_CHECKLIST.md`, `reports/PHASE_08D_GUI_OPTIMIZATION_REPORT.md` |

## 13. Automated tests

The full final suite passed **403 tests in 8.29 seconds**, including all 17 mapped Tk tests, with no skips. Both Pytest unraisable-exception warnings and runtime warnings were configured as errors. The focused check after polling and rendering passed 75 tests before two additional mapped flag-feedback cases were added.

## 14. Independent correctness audit

The Phase 1 engine sweep reproduced 3,600 layout/win checks, 2,362 losses and 2,060 blocked floods. The exhaustive check reproduced 24,790 layout-state pairs, 12,829 distinct active views, 50,151 forced-variable checks, 12,218 independently verified proof batches, 611 ambiguity results and 145 exact 50/50 checks. All ten alternate paths matched.

The Phase 8C replay checked 100 full and 100 target-aware requests, each with 491 candidate records. The full-policy replay also compared identities and diagnostics to the Phase 8B matched archive. Each policy accepted 59 and reached the attempt limit for 41. All 118 accepted runs passed independent replay, with zero invalid boards and zero incorrect requested tiers. Every comparable non-timing field matched the archived data, including candidate selection, layouts, ordered proofs, exact tiers, and guess diagnostics. Full mode again recorded 250 proven guessing candidates. Target-aware recorded 99 and stopped early on 180. The GUI work preserves uniform default placement, the experimental opt-in, both evaluation policies and the shared generation deadline. [Regression checks](../benchmarks/phase_08d/regression.csv) · [Raw reference observations](../benchmarks/phase_08d/reference/) · [Generation replay](../benchmarks/phase_08d/generation_regression/)

## 15. GUI performance

Input-to-display ends at an `after_idle` callback after adoption. It is a Tk event-loop measurement. Input handling, pending idle, snapshots where applicable, dispatch, work, enqueue, polling, adoption, Canvas time and final idle are in the raw jobs. Tables use **n / mean / median / P95 / max** in milliseconds.

| Mapped workload | Baseline | Optimized |
| --- | ---: | ---: |
| Startup through first idle | 96 / 113.81 / 100.53 / 231.79 / 264.18 | 96 / 95.19 / 94.99 / 114.78 / 152.13 |
| Small ANY click to display | 6 / 59.05 / 38.19 / 190.81 / 190.81 | 6 / 23.51 / 23.30 / 24.18 / 24.18 |
| Medium ANY click to display | 6 / 76.34 / 67.32 / 161.29 / 161.29 | 6 / 47.79 / 42.05 / 61.00 / 61.00 |
| Large ANY click to display | 6 / 206.45 / 178.85 / 317.54 / 317.54 | 6 / 134.14 / 136.32 / 157.30 / 157.30 |
| Large EASY attempt limit | 6 / 759.43 / 718.83 / 970.02 / 970.02 | 6 / 702.71 / 701.89 / 725.98 / 725.98 |
| Large NORMAL click to display | 6 / 485.90 / 473.22 / 552.93 / 552.93 | 6 / 451.33 / 449.57 / 467.05 / 467.05 |
| Large HARD click to display | 6 / 176.12 / 164.25 / 226.34 / 226.34 | 6 / 139.52 / 141.78 / 149.72 / 149.72 |
| Large EXPERT click to display | 6 / 2,205.20 / 2,187.72 / 2,386.70 / 2,386.70 | 6 / 2,125.45 / 2,129.77 / 2,164.17 / 2,164.17 |
| Large exact pending status to Tk idle, from input | 24 / 52.42 / 39.44 / 85.68 / 284.53 | 24 / 41.13 / 35.49 / 71.10 / 82.51 |
| Large exact heartbeat, 15 ms requested | 460 / 45.60 / 35.67 / 94.50 / 300.47 | 385 / 52.03 / 47.36 / 94.91 / 187.62 |
| Large exact Canvas during adoption | 24 / 3.51 / 4.17 / 5.44 / 8.80 | 24 / 0.80 / 1.01 / 1.23 / 1.30 |
| Narrow failure then retry, second request | 6 / 31.40 / 31.68 / 39.75 / 39.75 | 6 / 31.61 / 31.71 / 32.30 / 32.30 |
| Click to cancellation callback | 6 / 119.03 / 107.33 / 187.56 / 187.56 | 6 / 127.68 / 124.20 / 182.67 / 182.67 |
| Cancellation callback to status publication | 6 / 1.01 / 1.06 / 1.61 / 1.61 | 6 / 0.84 / 0.71 / 1.64 / 1.64 |
| Cancellation callback to worker computation exit | 6 / 0.76 / 0.78 / 1.30 / 1.30 | 6 / 0.60 / 0.50 / 1.33 / 1.33 |
| Tk shutdown during generation | 6 / 5.50 / 5.50 / 6.11 / 6.11 | 6 / 5.58 / 5.29 / 6.94 / 6.94 |

The long-generation heartbeat P95 and cancellation callback targets were missed on the retained thread backend. Maximum heartbeat improved in this run. The first narrow failure median rose from 21.29 to 29.13 ms, with P95 falling from 33.66 to 32.26 ms. The repeat and other short matched requests showed no comparable tail regression. [GUI timing summary](../benchmarks/phase_08d/timings.csv)

## 16. Hint latency

Entries use **n / mean / median / P95 / max** in milliseconds. The core benchmark includes inference, verification, flag audit and presentation, without Tk or a queue. The mapped advanced group is SUBSET, CSP and GLOBAL.

| Stage | Baseline | Optimized |
| --- | ---: | ---: |
| Core hint workload | 831 / 2.30 / 1.06 / 9.65 / 29.53 | 831 / 2.12 / 0.97 / 8.66 / 30.98 |
| Input handler and pending publication | 36 / 0.74 / 0.71 / 1.25 / 1.48 | 36 / 0.69 / 0.65 / 1.09 / 1.13 |
| Visible snapshot | 36 / 0.11 / 0.10 / 0.16 / 0.30 | 36 / 0.12 / 0.10 / 0.22 / 0.22 |
| Dispatch | 36 / 0.26 / 0.24 / 0.44 / 0.50 | 36 / 0.26 / 0.24 / 0.39 / 0.43 |
| Worker computation | 36 / 1.07 / 0.68 / 2.35 / 2.90 | 36 / 0.88 / 0.62 / 1.99 / 2.19 |
| Poll delay | 36 / 24.10 / 27.29 / 62.38 / 69.40 | 36 / 11.11 / 9.14 / 18.64 / 24.40 |
| Adoption and drawing | 36 / 0.41 / 0.32 / 0.80 / 1.23 | 36 / 0.33 / 0.29 / 0.57 / 0.76 |
| Canvas subset of adoption | 36 / 0.14 / 0.10 / 0.30 / 0.54 | 36 / 0.13 / 0.11 / 0.34 / 0.34 |
| Adoption to Tk idle | 36 / 14.62 / 7.70 / 59.66 / 152.78 | 36 / 8.79 / 7.72 / 17.49 / 23.16 |
| BASIC click to display | 18 / 39.25 / 31.07 / 102.43 / 102.43 | 18 / 22.14 / 17.74 / **44.51** / 44.51 |
| Advanced click to display | 18 / 43.16 / 26.94 / 219.43 / 219.43 | 18 / 21.99 / 19.14 / **45.23** / 45.23 |

Thread reply enqueue took under 0.01 ms at this scale. Both provisional hint latency targets were met. [Hint timing summary](../benchmarks/phase_08d/timings.csv)

## 17. Cancellation and races

Controlled workers and synchronization events tested cancellation before Tk dispatch, during generation evaluation and verification, and during hint inference and proof checking. Candidate construction cancellation also passed its engine tests. Controller cases covered duplicate submissions, flag and chord invalidation, new game and restart during pending work, delayed success and delayed errors, and clearing hints on state change. Mapped tests exercised both mutation during a hint and closure during computation. Timed generation closure observed worker exit in all six trials for each retained stage. The process protocol experiment propagated an unexpected worker exit through the active request identity. No stale response published a board or hint in these checks.

## 18. CPU and memory

Six idle samples per build counted a median of 24 baseline polls and three optimized polls per roughly 750 ms. Median idle CPU time went from 15.62 to 0 ms per sample, with a Windows counter step of about 15.62 ms and a first-trial outlier in both runs. Mapped hint jobs used median 15.62 ms CPU in both builds. The four pooled Large exact jobs used median 601.56 ms CPU at baseline and 585.94 ms optimized. The end-of-run GUI working set increased from 80.8 to 81.2 MiB. The separately traced Python peak for custom rendering rose from 0.93 to 1.09 MiB. The GUI working-set samples are whole-process observations. [Idle observations](../benchmarks/phase_08d/optimized/gui_idle.csv) · [Working set and allocation observations](../benchmarks/phase_08d/optimized/gui_environment.csv)

## 19. Mapped and human acceptance

Scripted mapped runs covered all three sizes, long exact generation, retries, cancellation, the three hint levels, flag confirmation, incorrect flags, collective contradictions, ambiguity, restart, new game, themes, keyboard input, resize, scrolling and shutdown during work. Human play, human evaluation of explanations and physical Windows display-scaling changes are pending. [Desktop acceptance checklist](PHASE_06_GUI_CHECKLIST.md)

## 20. Known limitations

The GUI benchmark uses one Windows environment and measures the Tk idle boundary as a presentation proxy. Six samples per individual scenario give a coarse P95. The phase measures process CPU time with coarse Windows resolution. Process transfer waiting includes application polling. Human comprehension of the longer advanced hint sequences has yet to be evaluated. The fixed Large EASY choice hit its 100-attempt limit on all benchmark runs.

## 21. Unresolved issues

Long CPU-bound generation can still delay Tk callbacks with the retained worker. The mapped advanced hints are short workloads, and the added standard-board corpus yielded selected GLOBAL proofs only on Small. The generation release sample and broader desktop environment coverage remain Phase 8E work.

## 22. Deviations and reproduction

The latency target for the retained long-request event loop and the target for cancellation callback responsiveness were missed. The process benchmark had a clear responsiveness gain during long generation and remains a research tool. The runtime bundle needed extracted Tcl/Tk library scripts for repeatable mapped runs. The headless reference, hints and generation audits use the ordinary Python module entry points.

From the repository root, with a mapped Tk desktop and the development requirements installed:

```powershell
python -m pytest -ra -W error::pytest.PytestUnraisableExceptionWarning -W error::RuntimeWarning
python -m benchmarks.phase_08d_hints --output benchmarks/phase_08d/optimized
python -m benchmarks.phase_08d_gui --trials 6 --reverse --output benchmarks/phase_08d/optimized
python -m benchmarks.phase_08d_gui --idle --output benchmarks/phase_08d/optimized
python -m benchmarks.phase_08d_process --trials 6 --output benchmarks/phase_08d/process
python -m benchmarks.phase_08a --suite reference --output benchmarks/phase_08d/reference
python -m benchmarks.phase_08b --suite paths --variant phase_08d --output benchmarks/phase_08d/reference
python -m benchmarks.phase_08c --suite matched --output benchmarks/phase_08d/generation_regression
python -m benchmarks.phase_08d_summary benchmarks/phase_08d
```

To reproduce the baseline, export `1e72e0e` to a separate directory, copy in the Phase 8D hint and GUI benchmark modules, and run those modules against the archived source with `--output` pointing to a fresh baseline output directory. The polling snapshot used the hint and application scheduling changes with the archived Canvas renderer.

## 23. Phase completion assessment

Phase 8D meets its correctness and benchmark acceptance criteria and is ready for approval and a commit on the optimization branch. Flag usefulness and both hint latency targets were met. All mapped and automated correctness checks passed, with zero invalid accepted boards, unsupported hints, unintended game mutations or observed stale displays. The Phase 8 branch is a merge candidate after the required Phase 8E release validation and separate approval.

## 24. Recommended Phase 8E priorities

Run the larger independent acceptance and release benchmarks across all presets and exact difficulty tiers. Repeat long-generation heartbeat and cancellation timings on more Windows configurations and finish the human desktop checklist, including scaling and explanation readability. Extend the holdout with reachable Medium and Large positions where the selected hint actually uses GLOBAL. Use the paired worker data to evaluate a future generation-only process if long-job responsiveness needs further engineering.

## 25. Git handoff

Recommended commit message `perf: improve desktop responsiveness and verified hint usefulness`. Proposed release version `v0.9.0` remains for completed Phase 8 after Phase 8E. Review this phase on `feature/phase-08-optimization`. Run the staging and commit commands only after approval.

```powershell
git status --short --branch
git diff --check
git add -- README.md minesweeper/hints.py minesweeper/hint_presentation.py minesweeper/desktop/app.py minesweeper/desktop/board_view.py minesweeper/desktop/hint_session.py tests/test_hints.py tests/test_desktop_session.py tests/test_desktop_tk.py benchmarks/phase_08d_hints.py benchmarks/phase_08d_gui.py benchmarks/phase_08d_process.py benchmarks/phase_08d_summary.py benchmarks/phase_08d reports/PHASE_06_GUI_CHECKLIST.md reports/PHASE_08D_GUI_OPTIMIZATION_REPORT.md
git diff --cached --check
git commit -m "perf: improve desktop responsiveness and verified hint usefulness"
```
