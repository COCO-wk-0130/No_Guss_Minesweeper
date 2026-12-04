# Phase 05 — Logical Difficulty and Verified Generation

## 1. Objective

Measure the lowest sufficient solver capability for a specified layout and starting state, and let players request that exact logical difficulty while retaining independent proof verification.

## 2. Baseline verification

Work began on a clean `main` at `v0.4.0` (`a3f0aed`). The full baseline passed **243 tests in 1.83 seconds** on Windows with Python 3.15.0 and pytest 9.2.0. The roadmap, previous reports, diagnostic milestone, generator, solver sessions, proof checker, and CLI were reviewed. Earlier benchmark CSVs and phase reports were preserved. A work-only ANY replay matched 27 archived Phase 4 requests and 109 candidate outcomes, including selected seeds and rejections.

Acceptance evidence was defined as matching all four minimum-capability fixtures, preserving bounds after incomplete weaker runs, using independent verification on every accepted trace, reproducing archived baseline outcomes, and measuring all 12 standard size and target combinations with zero incorrect or invalid acceptances.

## 3. Implementation summary

- Added physical presets, a progressive evaluator, structured outcome and trace measurements, and exact difficulty requests.
- Added typed rejection reasons for candidates below or above the target and for unresolved minimum capability. Existing limit and proven-guess diagnostics remain available.
- Added `--difficulty any|easy|normal|hard|expert` to the verified CLI and kept the original ANY generation path.
- Evaluated separate fixed-candidate, generation-request, and metric-calibration datasets. The inference and independent proof-checking algorithms are the Phase 4 implementations.

## 4. Files created and modified

| Paths | Change |
| --- | --- |
| `minesweeper/difficulty.py`, `minesweeper/difficulty_metrics.py` | Capability evaluation, structured results, and trace metrics |
| `minesweeper/board.py`, `minesweeper/__init__.py` | Standard physical board presets |
| `minesweeper/generator.py`, `minesweeper/generation_diagnostics.py` | Exact selection, bounded retries, and candidate diagnostics |
| `minesweeper/solver_limits.py`, `minesweeper/solution_trace.py` | Shared deadline clipping and ground-truth audit of solver output |
| `minesweeper/cli.py`, `README.md`, `ROADMAP.md` | Difficulty selection and its documentation |
| `tests/test_difficulty.py`, `tests/test_cli.py` | Fixed-layout, acceptance, clock, diagnostics, and CLI tests |
| `benchmarks/phase_05.py`, `benchmarks/phase_05_*.csv` | Benchmark harness and six CSVs for raw data, summaries, and calibration |
| `reports/PHASE_05_REPORT.md` | Measurements, interpretation, and Git handoff |

## 5. Physical and logical difficulty

`BoardConfig` represents dimension and mine count. `BoardPreset` supplies small (9 × 9 with 10 mines), medium (16 × 16 with 40), and large (16 × 30 with 99). Arbitrary valid `BoardConfig` values are custom configurations. Logical labels are independent of these presets.

| Category | Lowest sufficient solver capability |
| --- | --- |
| EASY | BASIC |
| NORMAL | SUBSET |
| HARD | CSP |
| EXPERT | GLOBAL |

The labels refer to the shipped solving policy, selected reveal, and initial player flags. ANY is a selection option for a verified board of any category.

## 6. Classification algorithm

`evaluate_difficulty` creates a fresh session on the same immutable layout for each successive capability. It stops at the first successful capability. The result is exact when every enacted weaker run ended in `STALLED`. A limited weaker run means the winning capability supplies an upper bound only. The evaluator never infers the minimum from the techniques in a single stronger trace. It records each attempted capability, its terminal status, elapsed solve time, rounds, search nodes, and limit subtype or contradiction.

The public evaluator independently verifies a winning trace by default, including a winning trace used only as an upper bound. `verified` indicates that the proof check completed. The evaluator separates confirmed classifications, limits, proven ambiguity, invalid or inconsistent states, proof-verification failures, and unexpected internal errors. Only completed GLOBAL analysis can establish unavoidable ambiguity. Original flags stay available as player assumptions. No session mutates the player's game or the layout.

## 7. Metrics and definitions

| Measurement | Unit and denominator |
| --- | --- |
| Mine density | Mine count divided by all cells |
| Initial reveal count and ratio | Safe cells opened by the first reveal and flood fill. Ratio divides by the number of safe cells. |
| Deduction rounds | Nonempty applied proof batches in the selected solver run |
| Proof records by technique | Structured records, including separate proofs of the same cell from different clues. CSP and GLOBAL counts are record counts. |
| Distinct safe and mine claims | Unique coordinates asserted for each value across the trace. These count explicit claims, including a target that an earlier reveal in its batch may open by flood fill. |
| Advanced count and ratio | SUBSET, CSP, and GLOBAL records divided by all proof records for the ratio. The ratio is zero for an empty trace. |
| Available forced moves | Distinct safe and mine claims in each selected batch. An observed completed stall or ambiguity contributes a final zero. An interrupted round contributes no artificial zero. |
| Bottlenecks | Rounds with one total claim, one safe choice, or mine-only claims. Calibration ratios divide by applied rounds and omit empty traces. |
| Maximum component size | Variables in the largest component considered by exact search, including a component that hit a limit. Zero indicates that exact component search was unused. |
| Maximum subset depth | Longest chain of subtractions in the recorded provenance, with a source clue at depth zero |
| Solver work | Node visits, feasible leaves examined, and counts of evaluated and completed components, summed over selected-run component evaluations. Each capability also records its node and round count. |
| Time | Seconds for classification and independent verification. Classification includes solving, snapshot work and optional metrics rather than adding the solver time again. |

The proof, choice, component, and work measurements describe the chosen trace or searched intermediate states. They depend on the solver's technique and round-selection policy. They neither count all logically available moves nor estimate human play time. The confirmed minimum compares separate runs. Optional trace measurements (`collect_metrics=False` to skip them) took **0.067 ms per fixed candidate** on average. Collecting them launched no extra search.

## 8. Difficulty-specific generation

The generator retains Phase 4's placement, seed progression, first-click protection, game preparation, and verification gate. For a specific target it evaluates each candidate in isolated sessions, rejects proven mismatches and unresolved labels, and reuses the exact winning trace if the candidate matches. Only that candidate proceeds to independent proof verification under its minimum capability. The player receives a fresh session on the same checked layout. The generator separates ordinary mismatch rejections from correctness failures. A distinct `capability` override applies to ANY mode only, since exact classification requires the complete capability progression.

The one request deadline covers placement, all capability runs, verification, and player preparation. Each run receives the smaller of its own time budget and remaining request time. The CLI keeps the requested level, dimensions, and mine count when retrying. Explicit `--random --difficulty any` retains traditional play. An exact target with `--random` is rejected during argument parsing.

## 9. Automated tests

The full suite passed **272 tests in 2.39 seconds**, including all 243 baseline tests and 29 Phase 5 tests. Fixed layouts exercise all four minima, an incomplete weaker run with a verified upper bound, different first reveals, initial flags, and physical edge cases. Fake-clock tests cover expiration in each of BASIC, SUBSET, CSP, and GLOBAL using decreasing budgets on the same deadline. Tests cover deterministic selection, ordinary mismatches in both directions, ambiguous and inconsistent boards, independent verification failure, guessing diagnostics, no fallback, and CLI mode compatibility.

## 10. Benchmark A — Fixed-candidate distribution

Each of the nine preset and starting-position groups evaluated seeds `0`–`99` and a disjoint holdout of seeds `1000`–`1019`. Starts were center `(rows // 2, columns // 2)`, top edge `(0, columns // 2)`, and top-left corner `(0, 0)`. Evaluation used deterministic Phase 4 work limits and independently verified winning traces. It did not retry. The 300 matched center results agreed with the minimum determined from the Phase 3 per-capability outcomes. Counts below use 100 matched candidates per row. Latency includes verification where a run solved. [Raw candidates](../benchmarks/phase_05_distribution.csv) · [Distribution summary](../benchmarks/phase_05_distribution_summary.csv)

| Preset | Start | EASY | NORMAL | HARD | EXPERT | Proven ambiguous | Median ms | P95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Small | Center | 63 | 15 | 5 | 10 | 7 | 2.775 | 12.603 |
| Small | Edge | 61 | 25 | 2 | 4 | 8 | 3.144 | 10.028 |
| Small | Corner | 54 | 31 | 0 | 2 | 13 | 3.529 | 10.759 |
| Medium | Center | 26 | 22 | 12 | 13 | 27 | 39.341 | 96.694 |
| Medium | Edge | 15 | 27 | 8 | 14 | 36 | 35.479 | 101.687 |
| Medium | Corner | 13 | 35 | 4 | 5 | 43 | 32.229 | 85.884 |
| Large | Center | 1 | 7 | 3 | 5 | 84 | 179.316 | 318.511 |
| Large | Edge | 0 | 4 | 9 | 3 | 84 | 130.673 | 359.389 |
| Large | Corner | 0 | 2 | 4 | 1 | 93 | 51.050 | 313.589 |

| Cohort | Candidates | EASY | NORMAL | HARD | EXPERT | Proven ambiguous | Computational-limit / unclassified |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Matched | 900 | 233 (25.9%) | 168 (18.7%) | 47 (5.2%) | 57 (6.3%) | 395 (43.9%) | 0 / 0 |
| Holdout | 180 | 52 (28.9%) | 27 (15.0%) | 10 (5.6%) | 11 (6.1%) | 80 (44.4%) | 0 / 0 |

The large-board groups had one EASY among 360 candidates across both cohorts. The holdout also uncovered one small-corner HARD, a combination with zero examples in the corresponding matched group. Rare-category rates are estimates for these seed sets.

## 11. Benchmark B — Exact difficulty generation

The pilot used three fixed requests per combination, seeds `0`–`2`. It accepted 30 of 36 requests. The expansion added seeds `3`–`7` and accepted 51 of 60. All 96 requests retained the defaults of **100 attempts and five seconds**. Start rotates center, top edge, and top-left corner by `seed % 3`, yielding three center, three edge, and two corner requests per combination. The benchmark separately audited the returned game and its seeded layout, replayed the accepted trace, and checked the minimum using direct fresh solves and independent verification at the target capability. [Request CSV](../benchmarks/phase_05_generation_requests.csv) · [Candidate CSV](../benchmarks/phase_05_generation_candidates.csv) · [Generation summary](../benchmarks/phase_05_generation_summary.csv)

The candidate rate columns use all attempts in a row. A mismatch can be either below or above the target. Each unsuccessful request in this run reached the deadline. All combinations had zero candidate computational-work exhaustion and zero correctness failures.

| Preset | Target | Accepted / requests | Candidates | Candidate acceptance | Mismatch | Proven guess | Candidate timeout |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Small | EASY | 8 / 8 | 11 | 72.73% | 27.27% | 0% | 0% |
| Small | NORMAL | 8 / 8 | 51 | 15.69% | 78.43% | 5.88% | 0% |
| Small | HARD | 8 / 8 | 186 | 4.30% | 88.17% | 7.53% | 0% |
| Small | EXPERT | 8 / 8 | 68 | 11.76% | 79.41% | 8.82% | 0% |
| Medium | EASY | 8 / 8 | 28 | 28.57% | 42.86% | 28.57% | 0% |
| Medium | NORMAL | 8 / 8 | 20 | 40.00% | 35.00% | 25.00% | 0% |
| Medium | HARD | 8 / 8 | 171 | 4.68% | 67.84% | 27.49% | 0% |
| Medium | EXPERT | 8 / 8 | 54 | 14.81% | 59.26% | 25.93% | 0% |
| Large | EASY | 0 / 8 | 280 | 0% | 10.36% | 86.79% | 2.86% |
| Large | NORMAL | 4 / 8 | 198 | 2.02% | 8.59% | 87.37% | 2.02% |
| Large | HARD | 8 / 8 | 160 | 5.00% | 5.00% | 90.00% | 0% |
| Large | EXPERT | 5 / 8 | 209 | 2.39% | 7.18% | 89.00% | 1.44% |

| Preset | Target | Mean ms | Median ms | P95 ms | Max ms | Mean attempts | Max attempts |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Small | EASY | 5.11 | 3.09 | 15.50 | 15.50 | 1.38 | 3 |
| Small | NORMAL | 24.08 | 13.30 | 82.60 | 82.60 | 6.38 | 15 |
| Small | HARD | 98.22 | 51.00 | 307.80 | 307.80 | 23.25 | 74 |
| Small | EXPERT | 34.15 | 33.35 | 67.82 | 67.82 | 8.50 | 15 |
| Medium | EASY | 119.44 | 99.09 | 287.44 | 287.44 | 3.50 | 8 |
| Medium | NORMAL | 84.12 | 64.81 | 206.23 | 206.23 | 2.50 | 7 |
| Medium | HARD | 752.38 | 605.05 | 1564.49 | 1564.49 | 21.38 | 39 |
| Medium | EXPERT | 260.13 | 294.03 | 496.21 | 496.21 | 6.75 | 13 |
| Large | EASY | 5000.70 | 5000.61 | 5001.37 | 5001.37 | 35.00 | 47 |
| Large | NORMAL | 3356.00 | 4225.17 | 5001.49 | 5001.49 | 24.75 | 49 |
| Large | HARD | 2890.87 | 2951.39 | 4467.38 | 4467.38 | 20.00 | 39 |
| Large | EXPERT | 3649.96 | 4267.85 | 5001.22 | 5001.22 | 26.13 | 44 |

P95 uses nearest rank, so it equals the maximum for eight requests. Cooperative timeout handling can finish returning the failure just after five seconds. Across 1,436 candidates, there were 81 accepts, 391 below-target mismatches, 106 above-target mismatches, 843 proven guesses, and 15 timeouts. The request success rate was **84.38%** and the candidate acceptance rate **5.64%**. The audits found **zero incorrect accepted classifications and zero invalid accepted boards**. The CSVs retain per-candidate classification, solver, verification, and diagnostic times and per-request audit information.

For the separate work-only check, seeds `2001`–`2003` exercised all 12 combinations with six attempts each and no deadline. Two processes with `PYTHONHASHSEED=17` and `37` matched all 36 request rows and 154 candidate rows outside timing. These replay settings are distinct from the five-second benchmark. Reproduce from the repository root using the benchmark environment above.

```sh
python -m benchmarks.phase_05 --output-dir phase_05_replay
python -m benchmarks.phase_05 --suite generation --work-only --generation-seed-start 2001 --generation-seeds 3 --pilot-count 3 --max-attempts 6 --output-dir phase_05_work_replay
```

## 12. Guess-situation analysis

Fixed sampling proved ambiguity in 475 of 1,080 candidates. Exact-target requests encountered proven ambiguity in 843 of 1,436 candidate attempts. The denominators differ because requests stop when they match a particular tier or reach a budget. All 843 had complete diagnostic descriptions. Of those, 244 had a two-cell pattern, 239 had a certified exact 50/50, and 744 had a larger ambiguous component. These categories can overlap. A separate 15 candidates timed out in targeted generation and remained unresolved. None was described as a proved guess.

## 13. Benchmark C — Metric calibration

Medians below combine matched and holdout fixed candidates with exact verified labels. The calibration CSV includes nearest-rank P10 and P90, minimum, and maximum for each metric and physical preset. [Calibration CSV](../benchmarks/phase_05_calibration.csv)

| Tier | Boards | Rounds | Rounds per 100 safe cells | Distinct claims | Advanced record ratio P10 / median / P90 | Peak searched component | Subset depth | Single-safe-choice round ratio |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| EASY | 285 | 8 | 9.86 | 32 | 0% / 0% / 0% | 0 | 0 | 14.3% |
| NORMAL | 195 | 20 | 12.68 | 119 | 2.3% / 7.1% / 26.8% | 0 | 3 | 12.5% |
| HARD | 57 | 26 | 13.65 | 141 | 0.8% / 6.3% / 15.2% | 18 | 3 | 15.2% |
| EXPERT | 68 | 20 | 11.11 | 121 | 0.8% / 4.1% / 14.1% | 3 | 2 | 13.5% |

- **Rounds and board size.** Spearman rank correlation of tier with raw rounds was 0.532 pooled, 0.331 small, 0.231 medium, and 0.009 large. Pooling rounds per 100 safe cells reduced the tier correlation to 0.272. The one large EASY had 201 explicit safe targets and 300 distinct claims. The 19 small EXPERT boards had median counts of 21 and 31 respectively.
- **Advanced work and component sizes.** Advanced record ratios vary within each tier. The NORMAL, HARD, and EXPERT bands overlap. The largest searched component reached 40 cells for HARD and 34 for EXPERT. A global total can resolve a board with a small frontier, so maximum component size primarily describes the search performed.
- **Bottlenecks.** Single-safe-choice rounds describe the player's next available explicit targets under the tested policy. Their pooled rank correlation with tier was 0.021, and the median shares were nonmonotonic. They add trace context without providing a tier threshold.
- **Numerical score.** Raw distinct claims correlated with board area at 0.885. Normalizing claims per 100 safe cells still gave 0.754. These size effects, the overlapping advanced ratios, and the tier exceptions provide insufficient support for a weighted scalar. The capability label remains primary and this phase introduces no numerical formula.

## 14. Performance bottlenecks

Across all 96 targeted requests, core time was **130.20 s**, including **129.27 s** in difficulty evaluation and **0.69 s** in independent verification. Evaluation included **128.36 s** of solving. Detailed diagnostics ran separately in **4.48 ms** total. Restarting weaker sessions and classifying repeated rejected candidates accounted for most of the cost.

A separate profile of the large EXPERT layout with top-edge start and seed `39` recorded 1,523 ms under instrumentation. Four solver runs cumulatively used 1,380 ms. Across solving and verification the profile recorded 312 visible snapshot copies (597 ms cumulative), and solver clue normalization accounted for 493 ms. Independent verification took 138 ms and two component searches took 0.26 ms. These inclusive instrumented times identify a bottleneck on this layout. Other boards can require more exact search. Changes to that path should retain the same classification and proof gates.

## 15. Recommended supported combinations

Offer all four exact choices on small and medium configurations. All eight sampled requests for each succeeded, including the relatively rare HARD candidates. For large boards, large HARD worked in all eight requests and still had a median near three seconds. Treat large NORMAL and EXPERT as budget-sensitive options given four and five successes respectively. Large EASY is impractical under the sampled defaults. To prioritize the large layout, offer ANY explicitly. To prioritize an exact EASY board, offer small or medium explicitly. The generator keeps the player's selection on failure.

## 16. Known limitations

Categories are exact for the supported solver policy and the specified starting state under completed searches. Their interpretation as human difficulty requires human-player evidence. Trace counts depend on batching, techniques, and flood fill. Wall-clock timing varies by hardware and can affect how many retries finish. Eight requests per size and tier are a bounded operational sample. Rare categories and extreme custom boards need broader measurement before setting release defaults.

## 17. Unresolved issues

Reliable large EASY selection under the current default budget was not demonstrated. This is an observed yield limitation of the sampled requests. No implementation issue remains open in the requested scope.

## 18. Deviations

None. The numerical score was optional and was not adopted after calibration. The 100-attempt, five-second budget remained unchanged for the main generation benchmark.

## 19. Completion assessment

Phase 5 meets the acceptance criteria. All tests passed, classification and selection reproduced under fixed work limits, and every accepted benchmark board passed both minimum-capability and independent proof audits. Scarce targets fail within the configured budget and preserve the no-guess guarantee.

## 20. Recommended Phase 6 priorities

Expose physical size and logical difficulty separately in the desktop UI. Run generation away from the GUI event loop, support cancellation and retry, and present timeout and mismatch outcomes clearly. Use the same verified generation API and keep experimental performance measurements separate from the player's difficulty label.

## 21. Git handoff

Branch `feature/phase-05-logical-difficulty` is ready for review and an approved fast-forward merge. Recommended version `0.5.0`, proposed tag `v0.5.0`, and commit message `feat: evaluate and generate verified logical difficulty levels`.

Run the following commands after explicit approval for the commit, merge, and tag.

```powershell
git status --short --branch
git add -- README.md ROADMAP.md minesweeper/__init__.py minesweeper/board.py minesweeper/cli.py minesweeper/difficulty.py minesweeper/difficulty_metrics.py minesweeper/generator.py minesweeper/generation_diagnostics.py minesweeper/solution_trace.py minesweeper/solver_limits.py
git add -- tests/test_cli.py tests/test_difficulty.py benchmarks/phase_05.py benchmarks/phase_05_*.csv reports/PHASE_05_REPORT.md
git diff --cached --check
git commit -m "feat: evaluate and generate verified logical difficulty levels"
git switch main
git merge --ff-only feature/phase-05-logical-difficulty
git tag -a v0.5.0 -m "Phase 5 verified logical difficulty"
```
