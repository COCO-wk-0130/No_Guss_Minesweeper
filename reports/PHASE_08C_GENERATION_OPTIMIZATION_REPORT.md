# Phase 08C — Difficulty-Specific Generation Optimization

## 1. Objective and baseline

Reduce generation work for exact difficulty requests and measure whether a different placement strategy improves the yield of Large EASY boards. The branch started clean at the approved Phase 8B commit `ff02448` on `feature/phase-08-optimization`. Its immutable neighbor cache and bulk visible snapshots remain part of the production path. The mapped Tk baseline passed **369 tests in 8.85 seconds**. An earlier run skipped one GUI case after an intermittent Tcl script read failure.

Phase 8B accepted 59 of 100 work-only requests after 491 candidates and 1,226 exact capability runs. Its five-second run accepted 92 of 100, including one of six Large EASY and five of six Large NORMAL requests. Current measurements use the same Windows 11 and Python 3.15.0 environment. Mapped tests use Tcl/Tk 9.0.4. All historical reports and CSV results remain available.

## 2. Target-aware evaluation

Each capability still starts a fresh game with the original opening and flags. Its solver work limits reset and its remaining time is clipped to the shared generation deadline. The normal exact request uses the target as a stopping point below GLOBAL.

| Requested tier | Progression and terminal rule |
| --- | --- |
| EASY | BASIC must solve. A conclusive BASIC stall rejects the candidate. |
| NORMAL | BASIC must stall and SUBSET must solve. A SUBSET stall rejects the candidate. |
| HARD | BASIC and SUBSET must stall and CSP must solve. A CSP stall rejects the candidate. |
| EXPERT | The existing four-capability evaluation establishes the three weaker stalls and the GLOBAL solution. |
| ANY | The existing verified-generation path uses its configured solver capability and independent trace replay. |

A weaker solution establishes a lower category. A limit at a weaker or target tier ends a truncated evaluation without classification. Exact acceptance still requires the minimum capability to equal the request and the selected trace to pass an independent replay that reaches a win.

## 3. Early-rejection classification

| Outcome | Meaning |
| --- | --- |
| `DIFFICULTY_BELOW` | A weaker capability solved and established a lower category. |
| `TARGET_CAPABILITY_INSUFFICIENT` | A target below GLOBAL conclusively stalled. The final difficulty remains unclassified. |
| `DIFFICULTY_ABOVE` | Full evaluation established a higher exact category. |
| `PROVEN_UNAVOIDABLE_GUESS` | A completed GLOBAL search supplied ambiguity evidence. |
| `DIFFICULTY_UNRESOLVED` | A weaker run exhausted its work limits. |
| `COMPUTATIONAL_LIMIT` or `EXECUTION_TIMEOUT` | The search, request deadline, or verification budget stopped progress. |
| Existing correctness failures | Contradiction, invalid deductions, independent verification failure, and internal errors still fail the generation request. |

The candidate record lists the chosen policy, capability outcomes, observed progress, and any proven classification. The rejected candidate's initial seed sequence is unchanged for uniform placement.

## 4. Full-diagnostic mode

`evaluate_difficulty` remains the public full evaluator. In the generator, `GenerationOptions(evaluation_policy=EvaluationPolicy.FULL, detailed_diagnostics=True)` requests full candidate classification and bounded ambiguity summaries. Supplying just `detailed_diagnostics=True` keeps the existing full-policy behavior. An explicit target-aware policy can still summarize already proven GLOBAL ambiguity. No strong search is added after a target-aware early rejection. Optional summaries run after core generation and are timed separately.

## 5. Solver-work reuse investigation

A benchmark-only adapter tried sharing the immutable opening view while retaining fresh games and fresh work budgets. It compared complete proof records and per-capability outcomes on 27 boards, ordinary and zero-subset-check work limits, two repeat orders, and pre-existing player flags. All comparisons matched. With ordinary limits it reused 46 of 73 opening captures per pass. Eliminating those captures saved roughly 4–7 ms of snapshot work across runs that took approximately 1.3–2.3 seconds. Whole-run timings showed no consistent improvement.

The sampled adjacent capability runs shared all 969 comparable completed rounds per ordinary pass and 789 under the subset cutoff. Equal completed proof prefixes alone do not establish equivalence of the next round. BASIC can return before building the frontier equations. SUBSET can exhaust its work while CSP falls through to independent exact search. In the cutoff cohort, for example, `small/center/81011` had `SUBSET/LIMIT_REACHED` followed by `CSP/SOLVED`, leaving the minimum unresolved. Resuming a session would need to preserve all preceding stronger-policy checks, fresh work accounting, cancellation, and confirmed-mine provenance. Independent sessions remain the production design. [Reuse trials](../benchmarks/phase_08c/reuse/reuse.csv)

## 6. Experimental candidate placement

Large EASY had low uniform yield even after increasing the number of attempted layouts. The placement experiment draws up to four random anchors outside the protected opening, ranks cells by the nearest anchor's Chebyshev distance with seeded jitter, and fills exactly the configured number of positions. Each attempt starts with a fresh candidate seed and owns a unique immutable layout. It uses the same first-click protection rule as uniform placement, including dense fallback.

This is a biased randomized placement experiment. It gives clustered mines a higher chance of selection, with no fixed stored board templates. Construction can check cancellation and the request deadline while traversing or ranking the board. An attempt that stops there cannot enter inference or acceptance. Its completed candidates are checked from the original opening with the same target evaluator and independent trace gate as uniform placement.

The algorithm identifier `clustered_v1`, dimensions, mine count, starting coordinate, and candidate seed reconstruct a candidate using `construct_candidate`. Layout objects are kept behind the engine's visible-state boundary during play.

## 7. Retention and correctness

Target-aware evaluation is the ordinary policy for exact requests. The full policy remains available for diagnostics and benchmarking. Opening-view sharing remained a benchmark experiment because its benefit was small and its isolated-session callers would need additional state plumbing.

No truncated solve can become an exact classification unless all required weaker tiers completed and stalled. The target operation still runs the original solver on a fresh game. A future or unseen stronger deduction therefore cannot affect eligibility for the current target. The independent gate reconstructs the exact layout and rejects unsupported moves, incomplete traces, resource failures, or late results. Candidate selection uses the same seeded sequence and stays within the requested attempt cap.

## 8. Files and automated checks

| Area | Files |
| --- | --- |
| Generation and status policy | `minesweeper/difficulty.py`, `minesweeper/generation_diagnostics.py`, `minesweeper/generator.py` |
| Shared protection and experimental placement | `minesweeper/board.py`, `minesweeper/candidate_placement.py` |
| Tests | `tests/test_difficulty.py`, `tests/test_candidate_placement.py` |
| Benchmarks | `benchmarks/phase_08c.py`, `benchmarks/phase_08c_reuse.py`, and raw CSVs under `benchmarks/phase_08c/`. The Phase 8A audit helper accepts an explicitly reconstructed experimental layout and preserves its existing default. |

The target-aware stage passed **383 tests** before placement work began. Tests exercise every exact tier, cutoffs at BASIC, SUBSET, and CSP, weaker and target limits, diagnostic compatibility, genuine ambiguity, shared deadlines, cancellation between tiers, seeded retries, contradiction, invalid deduction, and independent verification failure. Prior tests which assert higher full classifications explicitly select the full policy and retain their original assertions. Placement tests cover reconstruction and protection on standard, rectangular, narrow, dense, single-cell, and zero-mine boards, interruption during construction, and independent replay failure.

## 9. Matched evaluation and deterministic equivalence

Both policies selected the same 59 verified boards from 491 attempts across all 100 Phase 8B work-only requests. Candidate seeds, accepted layouts, and ordered proof signatures matched. The full policy also matched the archived Phase 8B decisions, diagnostics, and ordered accepted proofs. The reverse-order run with a different Python hash seed reproduced the result.

| Measure | Full evaluation | Target-aware evaluation |
| --- | ---: | ---: |
| Exact capability runs | 1,226 | 871 |
| Exact solver rounds skipped | — | 7,856 |
| Exact search nodes skipped | — | 58,956 |
| Exact classification time, primary / reverse (s) | 28.74 / 31.05 | 17.43 / 15.45 |
| Large exact classification time, primary / reverse (s) | 25.74 / 25.42 | 13.46 / 13.36 |
| Core time, all requests, primary / reverse (s) | 31.18 / 33.82 | 20.13 / 17.91 |

Target-aware evaluation skipped **355 capability runs**, or 29.0% of full exact runs. Matched classification time fell **39.3%** in the primary run and **50.2%** in the reverse-order run, using the respective fresh full-policy results as denominators. Large classification fell about 48% in both. Absolute timings differed from Phase 8B, whose archived combined core was 17.55 seconds. The fresh policy pairs isolate this change from run-to-run timing variation. ANY layout, status, and proof identity matched. Its measured timing differences varied across orders with the same code path.

Full analysis proved unavoidable guessing for 250 of the 491 candidates. Target-aware processing proved it for 99 and left 180 as conclusive target stalls. On this common sample a full rerun classified those 180 as 151 proven ambiguous and 29 exact categories above target. The target result itself reports neither conclusion for those candidates. [Matched decisions](../benchmarks/phase_08c/matched/equivalence.csv) · [Reverse-order decisions](../benchmarks/phase_08c/repeat/equivalence.csv)

A final rerun after adding experimental placement matched all 491 candidates and all accepted proofs again, using uniform placement and a third Python hash seed. That pair measured 32.66 seconds of exact classification for full evaluation and 12.26 seconds for target-aware evaluation. Ambiguity-summary time in the primary run was 2.7 ms for full evaluation and 1.6 ms for target-aware evaluation. Most diagnostic cost is the stronger inference before ambiguity can be proved. [Final matched rerun](../benchmarks/phase_08c/final_matched/equivalence.csv)

## 10. Operational generation

The target-aware policy replayed all 100 Phase 8A/8B IDs and ran 360 independent holdout requests. Across the standard configurations this yields 30 requests per size and tier with center, edge, and corner starts. The primary budget stayed at 100 attempts and five seconds.

| Sample | Requests accepted | Timeouts | Attempt exhaustion | Core mean / median / P95 / max (ms) |
| --- | ---: | ---: | ---: | --- |
| Phase 8B archived matched IDs | 92/100 | 6 | 2 | 797.01 / 75.76 / 5,000.54 / 5,010.52 |
| Phase 8C matched IDs | 90/100 | 3 | 7 | 506.53 / 42.66 / 2,516.06 / 5,002.27 |
| Phase 8C independent holdout | 325/360 | 12 | 23 | 609.78 / 108.26 / 3,450.10 / 5,002.95 |

The two Phase 8C samples evaluated 1,662 and 6,364 candidates, respectively. They averaged 16.62 and 17.68 attempts per request, with a maximum of 100. The matched run spent 48.53 seconds in inference and 0.72 seconds in independent verification. The holdout run spent 209.93 and 3.30 seconds, respectively. Matched success and failure medians were 28.07 and 1,074.30 ms. Holdout success and failure medians were 76.38 and 1,104.86 ms. All 415 accepted layouts passed independent audit with zero invalid layouts or incorrect classifications.

The table gives accepted requests and median latency in milliseconds across all 30 standard requests per cell.

| Configuration | ANY | EASY | NORMAL | HARD | EXPERT |
| --- | --- | --- | --- | --- | --- |
| Small | 30/30 · 3.0 | 30/30 · 2.1 | 30/30 · 5.8 | 28/30 · 61.3 | 30/30 · 25.7 |
| Medium | 30/30 · 37.0 | 30/30 · 36.0 | 30/30 · 65.7 | 30/30 · 572.1 | 30/30 · 294.9 |
| Large | 30/30 · 490.4 | 3/30 · 837.8 | 30/30 · 1,038.9 | 26/30 · 1,698.0 | 19/30 · 2,915.5 |

On matched Large requests, NORMAL improved from 5/6 to 6/6 and HARD stayed at 6/6. EASY stayed at 1/6 and reached the attempt cap faster on most failures. EXPERT fell from 6/6 to 3/6 in the matched operational run. A contemporaneous control paired full and target-aware policies on the six original Large ANY and six Large EXPERT requests. Both policies accepted the same six ANY and three EXPERT layouts, evaluated 44 ANY and 155 EXPERT candidates in total, and matched accepted seeds and proofs. The three timed-out requests reached different final attempts with the same seed order over each common prefix. Median times were 227/232 ms for ANY and 4,381/4,459 ms for EXPERT under full/target-aware settings. The control confirms deadline sensitivity for these seeds. The cause of the timing difference between Phase 8B and 8C remains open. [Matched requests](../benchmarks/phase_08c/operational/operational_requests.csv) · [Holdout requests](../benchmarks/phase_08c/holdout/holdout_requests.csv) · [Paired control](../benchmarks/phase_08c/operational_control/control_equivalence.csv)

## 11. Experimental placement

The development cohort used 12 Large EASY requests, four per start position, and eight work-only attempts. Clustered placement accepted 7 of 12 requests in 62 candidates, compared with 0 of 12 in 96 uniform candidates. A fixed development subsample classified the first generated layout from each request independently of target-aware rejection. Uniform yielded one NORMAL and 11 proven ambiguous boards. Clustered placement yielded one EASY, one NORMAL, and ten proven ambiguous boards. Thus candidate clustering still requires ordinary logical validation.

The independent placement holdout used seeds 97000–97023, with eight per start position, the same policy, and the same limits of 100 attempts and five seconds per request. Placement parameters were set using the development cohort alone.

| Holdout measurement | Uniform | Clustered v1 |
| --- | ---: | ---: |
| Requests accepted | 1/24 | 24/24 |
| Candidates accepted | 1/2,375 | 24/187 |
| Mean attempts for successful requests | 75.00 | 7.79 |
| Maximum attempts | 100 | 20 |
| Median core time across requests | 753.86 ms | 55.96 ms |
| Median accepted-request core time | 603.26 ms | 55.96 ms |
| Mean construction time per candidate | 0.18 ms | 0.83 ms |
| Total solver time | 16,174.39 ms | 1,206.40 ms |
| Total independent replay time | 26.31 ms | 69.75 ms |
| Invalid accepted boards or wrong tiers | 0 | 0 |

These are observed yields under the stopping policies. Early success ends a request, so the two placements explore different numbers of attempts. [Development comparison](../benchmarks/phase_08c/placement_development) · [Holdout comparison](../benchmarks/phase_08c/placement_holdout)

## 12. Large EASY and candidate diversity

Uniform Large EASY remained rare after early rejection. It accepted 3 of 30 requests in the main operational sample and 1 of 24 in the separate placement holdout. The clustered experiment raised yield, and its board distribution changed materially. All 24 accepted holdout layouts were distinct, including when checked up to row and column reflections. In the 84 same-start layout pairs, the median fraction of mine positions that differed was 79.3%.

The cluster holdout median opening exposed **97.9%** of safe cells, with a 24.7–99.7% range. Its median opening frontier was 55 cells, median adjacent-mine pair count was 287, and solution depths ranged from two to six rounds. The one accepted uniform board opened 2.6% of safe cells, had an eight-cell frontier and 88 adjacent-mine pairs, and took 61 rounds. A single uniform acceptance is insufficient to estimate the wider uniform distribution. Every accepted holdout trace used BASIC alone.

Clustered v1 remains an explicit API experiment. Its high spatial diversity and low latency make it useful for controlled trials, while its typically very short games limit its suitability for ordinary play. Uniform placement remains the desktop, CLI, and API default. [Layout diversity](../benchmarks/phase_08c/placement_holdout/clustered_v1_diversity.csv) · [Pairwise spatial data](../benchmarks/phase_08c/placement_holdout/spatial_variation.csv)

## 13. Guess-situation analysis

At fixed work, target-aware generation is comparable to the full policy on the same candidate IDs. The 151 fewer proven-guess observations are among 180 unclassified early rejections. In the operational matched sample, 221 of 1,662 candidates were proved ambiguous and 935 stopped at their target without full classification. The independent operational holdout recorded 645 of 6,364 proven ambiguous and 3,988 target stalls. The placement holdout used the EASY stopping rule, so its rejected layouts remain unclassified. A sampled candidate's termination at BASIC, SUBSET, or CSP supplies no GLOBAL ambiguity claim. All previous exact 50/50 proof checks are preserved.

## 14. Independent regression and reproducibility

The final complete suite passed **395 tests in 7.66 seconds** with mapped Tk and unraisable exceptions and runtime warnings treated as errors. The added placement tests cover deadline expiration and cancellation during construction. Clustered accepted results retain enough seed and strategy provenance to replay the layout.

The Phase 8A reference framework was rerun, including the Phase 1 3,600-layout and win sweep, 2,362 loss cases, 2,060 flagged flood-fill cases, 24,790 exhaustive layout-state pairs, 50,151 forced-variable checks, 12,218 independently verified proof batches, 611 independently checked ambiguity results, and 145 exact 50/50 checks. The original ten alternative accepted-board gameplay paths remain a separate replay check. Every accepted benchmark result first passed the production independent verifier and was subsequently audited against its reconstructed layout, original protection, exact category, immutable restart, and prepared player state. [Reference outputs](../benchmarks/phase_08c/reference)

Generation remains reproducible for a fixed configuration, starting coordinate, seed, strategy, and work budget in the recorded environment. The alternate-placement development cohort matched every non-timing row after replay in a fresh process with a different hash seed. This includes both candidate sequences, selected layouts, first-candidate classifications, and spatial measurements. [Placement reproducibility](../benchmarks/phase_08c/placement_development/reproducibility.csv)

## 15. Reproduction commands

```powershell
$env:PYTHONHASHSEED = '17'
python -m benchmarks.phase_08c --suite matched --output "$env:TEMP/minesweeper-08c-matched"
python -m benchmarks.phase_08c_reuse --output "$env:TEMP/minesweeper-08c-reuse"
python -m benchmarks.phase_08c --suite operational --output "$env:TEMP/minesweeper-08c-operational"
python -m benchmarks.phase_08c --suite holdout --holdouts-per-start 8 --output "$env:TEMP/minesweeper-08c-holdout"
python -m benchmarks.phase_08c --suite placement-development --holdouts-per-start 4 --output "$env:TEMP/minesweeper-08c-development"
python -m benchmarks.phase_08c --suite placement-holdout --holdouts-per-start 8 --output "$env:TEMP/minesweeper-08c-placement"
```

## 16. Memory and limitations

Two allocation trials on three Large center exact-difficulty requests warmed shared geometry before tracing and reversed policy order. Target-aware peak Python allocations were 604–607 KiB versus 612 KiB for full evaluation. These are instrumented Python allocations for the benchmark and its audits. They exclude native allocations and are separate from latency measurements. [Allocation trials](../benchmarks/phase_08c/memory/memory.csv)

The operational benchmark samples 30 starts per standard size and tier. Wall-clock deadlines and differences in machine load can change how many candidates are available to a request. Work-only comparisons establish acceptance equivalence under fixed deterministic limits. The clustered holdout had one accepted uniform board, so it supports a yield comparison on these requests and a description of observed diversity, with limited evidence about the distribution of uniform EASY layouts. The small solution depth and near-complete openings of clustered candidates limit their usefulness for ordinary play. Construction checks cancellation and deadlines between scoring blocks and around the sort and board construction. The final deadline and certificate gate still apply to every accepted candidate.

Large uniform EASY still rarely succeeds. The full EXPERT progression retains its different cost profile because a conclusive GLOBAL result is required. Runtime evidence remains limited to the configured Windows/Python installation. Physical display scaling, human gameplay checks, and Python 3.10 runtime testing remain open.

## 17. Scope and completion assessment

The technical Phase 8C criteria passed. Target-aware evaluation retained the certified acceptance contract and eliminated measurable work. The optional clustered strategy passed exact classification and independent replay on every accepted benchmark board, with the opening-distribution limitation documented. The original uniform sampler remains the normal product behavior. The branch is ready for Phase 8C review.

## 18. Recommended Phase 8D priorities

1. Measure GUI responsiveness against these new workloads, including longer EXPERT requests and rapid EASY retries. Use matched input-to-status, click-to-board, heartbeat, cancel, and worker-exit measurements.
2. Address main-thread drawing and polling costs using the Phase 8B and 8C baselines. Include flag-change and restart races that invalidate outstanding hint replies.
3. Measure useful new hint moves separately from confirmations of existing flags. Extend the corpus for standard-board CSP and GLOBAL states while keeping verification and the existing staged hint contract.

## 19. Git handoff

Recommended commit message `perf: optimize exact-difficulty board generation`. Review the changes on `feature/phase-08-optimization`. The proposed release version remains `v0.9.0` for the completed Phase 8.

```powershell
git switch feature/phase-08-optimization
git status --short --branch
git add -- README.md minesweeper/board.py minesweeper/candidate_placement.py minesweeper/difficulty.py minesweeper/generation_diagnostics.py minesweeper/generator.py
git add -- tests/test_difficulty.py tests/test_candidate_placement.py benchmarks/phase_08a.py benchmarks/phase_08c.py benchmarks/phase_08c_reuse.py benchmarks/phase_08c reports/PHASE_08C_GENERATION_OPTIMIZATION_REPORT.md
git diff --cached --check
git diff --cached --stat
git commit -m "perf: optimize exact-difficulty board generation"
```
