# Phase 04 — Verified No-Guess Board Generation

Phase 4 delivers a bounded generator that returns a fresh playable board only after an independent proof checker verifies a complete solution from the player's first reveal. Verified generation is the terminal default. The existing random mode is available with `--random`.

## 1. Baseline and requirements audit

The continuation began from commit `1be932f` on `feature/phase-04-no-guess-generator`. All **226 baseline tests passed** on Windows with Python 3.15.0 and pytest 9.2.0. The original diagnostic report was preserved byte for byte and keeps its original measurements and conditions. [Guess-situation diagnostic milestone](GUESS_SITUATION_DETECTION_REPORT.md)

| Requirement | Audit at start of continuation | Completion evidence |
| --- | --- | --- |
| Receive dimensions, mine count, first-click coordinates, and seed | Complete | The generator preserves the master-to-candidate seed sequence and validates the start. The CLI collects the click before generation. |
| Generate a randomized candidate and reveal its protected start | Complete in the API | The CLI now uses it by default. Preplaced flags are preserved in solver, replay, and player sessions. |
| Run the logical solver using restricted visible information | Complete | Inference remains separate from the fixed layout. Proof checking also receives only a visible snapshot. |
| Store a structured deduction sequence | Complete | The accepted result carries the checked trace, selected seed, and initial flags. |
| Reject unsolved or unverified candidates | Partial | The new checker validates every deduction independently of the production solver. Correct guesses and unsupported advanced evidence fail the check. |
| Accept only a complete solution revealing every safe cell | Additional verification required | Replay must reach `WON` on a fresh session. Every accepted benchmark board was audited against its seed and the returned player game. |
| Return the original fixed layout for play | API complete, CLI integration missing | Verification and gameplay start in separate sessions on the same immutable board with the same first reveal and flags. The random CLI remains available explicitly. |
| Bound attempts and generation time, and clearly report failure | Partial | A default 100 attempts and five-second request budget were measured. Solver and verifier have separate work and time limits. The CLI keeps the unrevealed game available for retry. |
| Preserve rejection and guess-situation diagnostics | Complete | Historical CSVs were preserved. Both new budget policies recorded the same proven ambiguities and the same unresolved search limit. |
| Benchmark center, edge, and corner starts with latency and verification costs | Missing | Two matched 900-request matrices, a work-only replay, and a paired verifier comparison were completed. |

## 2. Independent proof verification

The checker uses the visible clues, confirmed mines from earlier checked rounds, and the unresolved cells. Each batch is checked before any replay move. The replay audits claims against the fixed layout separately, applies only checked safe reveals through the engine, and requires a win. The initial reveal and zero expansion use the existing engine rules. A trace with no deductions passes only when that starting reveal completes the board.

| Technique | Independent check |
| --- | --- |
| Basic | Rebuild each clue equation from adjacent coordinates in the visible snapshot. Check the source clue, confirmed mines, unresolved cells, and remaining count. Zero forces all residual cells safe, and a full count forces them mined. |
| Subset | Walk the provenance graph, tie every original equation back to its visible clue, and verify that each subtraction uses a strict subset. Verify the exact residual cells and count before accepting the claimed values. |
| CSP | Rebuild components with union-find and enumerate them independently using bit-mask substitution, propagation, and branching on the smallest residual equation. Require a feasible witness for the claimed value and exclude its opposite. Cross-check the stored equations, count layers, possible-value masks, and assignment counts. |
| GLOBAL | Recombine independently enumerated component counts using bit-set sums. Account for every possible allocation to unconstrained cells. Cross-check the stored count support and outside allocations, then exclude the opposite value in every globally supported case. |

Because the checker assigns both possible values at each unresolved exact branch and prunes only impossible equations, its support masks record every feasible value. GLOBAL count recombination is exact because components couple only through the total mine count and the outside cells. Each accepted move therefore follows from visible information at the point it is played. If checking times out or exhausts work, the candidate remains unverified and is rejected.

The checker shares the visible snapshot type, coordinate and evidence records, game state and flood-fill implementation, and work-budget accounting with production. Its clue geometry, component grouping, search bookkeeping, and global feasibility calculation are separate from production inference. A defect in the shared engine's visible clues or replay transitions remains a common-mode risk. Board and engine tests, brute-force cross-checks, and the separate seeded-layout audit cover those interfaces. The verifier checks the certificate for the selected start, including any initial flags.

## 3. CLI and limits

`python -m minesweeper` generates only after a valid, unflagged first reveal. On success it opens the verified layout for play. On failure it shows the cause and accepts another `reveal` at the same or a different cell using a fresh retry seed. Traces and unrevealed mine locations stay out of the terminal view. The `--random` option selects traditional placement. The terminal exposes `--max-attempts` and `--generation-seconds`.

The default request has 100 attempts and five seconds for candidate construction, starting reveals, solving, checking, and player-game preparation. Deadline checks are cooperative. An individual engine operation can run past a check interval, and acceptance still requires the deadline to hold after verification. `GenerationOptions.solver_limits` and `verification_limits` have independent work budgets and optional time limits, capped by the remaining request time. The verification work budget covers subset provenance steps, component size, search nodes, and global feasibility operations. `max_seconds=None` enables request-level work-only operation with the default time-free solver and verifier limits. Optional ambiguity summaries run after selection and are measured separately.

## 4. Tests and correctness evidence

The complete suite passed **243 tests in 1.68 seconds**, including 17 added tests. The original CLI loss scenario now explicitly selects traditional random mode to retain its original behavior. End-to-end tests exercise a rejected first click followed by a successful retry, timeouts with the board still covered, flags blocking an initial reveal, and both play modes.

Proof tests replay subset, CSP, and GLOBAL traces with production inference disabled. They reject forged evidence even when every claim agrees with the hidden layout, including a correct guess from an ambiguous opening. A brute-force reference covers 4,032 layout and visible-state pairs on 2 × 3 boards. A separate exhaustive fixture compares all feasible assignments and count-layer masks across 36 small equation systems. Fake-clock tests expire the total budget independently during placement, solving, and verification. Work-limit tests verify that a genuine production solution cannot bypass independent verification limits.

## 5. Generation benchmark

The benchmark used GLOBAL capability and master seeds `0` through `99` for each configuration, starting position, and budget policy. Center was `(rows // 2, columns // 2)`, edge was `(0, columns // 2)`, and corner was `(0, 0)`. Beginner is 9 × 9 with 10 mines, intermediate is 16 × 16 with 40, and expert is 16 × 30 with 99. These are standard board configurations. The default policy used 100 attempts and five seconds. The work-only policy used the same attempt and deterministic computation limits with no request, solver, or verifier wall-clock cutoff.

The benchmark recorded per-candidate rejection, solver and verification time, optional diagnostic cost, per-request attempts and latency, and accepted trace size. It audited each accepted candidate by reconstructing its seeded layout, checking the trace again, and playing that trace on the returned player game. The audit runs outside the generation timing. P95 is the nearest rank. [Group summary](../benchmarks/phase_04_generation_summary.csv) · [Request CSV](../benchmarks/phase_04_generation_requests.csv) · [Candidate CSV](../benchmarks/phase_04_generation_candidates.csv)

### Proposed defaults by configuration and start

Each group accepted 100 of 100 requests. Times are milliseconds.

| Configuration | Start | Candidates | Proven guesses | Mean | Median | P95 | Max | Mean attempts | Max attempts |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Beginner | Center | 108 | 8 | 4.277 | 4.021 | 6.266 | 9.012 | 1.08 | 3 |
| Beginner | Edge | 109 | 9 | 4.521 | 4.219 | 6.812 | 10.931 | 1.09 | 3 |
| Beginner | Corner | 116 | 16 | 4.842 | 4.578 | 7.895 | 10.810 | 1.16 | 3 |
| Intermediate | Center | 141 | 41 | 60.096 | 47.914 | 128.287 | 175.863 | 1.41 | 4 |
| Intermediate | Edge | 158 | 58 | 78.367 | 70.107 | 152.545 | 263.717 | 1.58 | 5 |
| Intermediate | Corner | 159 | 59 | 74.344 | 68.095 | 125.733 | 154.712 | 1.59 | 5 |
| Expert | Center | 532 | 432 | 792.602 | 657.879 | 1894.495 | 2553.746 | 5.32 | 20 |
| Expert | Edge | 689 | 588 | 880.826 | 737.283 | 2252.173 | 3158.159 | 6.89 | 22 |
| Expert | Corner | 832 | 732 | 751.913 | 556.338 | 1912.489 | 2910.808 | 8.32 | 39 |

### Matched policies

| Policy | Requests accepted | Request failure rate | Candidates accepted | Candidate acceptance rate | Proven guess rate per candidate | Mean attempts | Max attempts | Mean ms | Median ms | P95 ms | Max ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 attempts, five seconds | 900 / 900 | 0% | 900 / 2,844 | 31.65% | 68.32% | 3.16 | 39 | 294.643 | 65.414 | 1409.597 | 3158.159 |
| 100 attempts, work only | 900 / 900 | 0% | 900 / 2,844 | 31.65% | 68.32% | 3.16 | 39 | 261.526 | 65.960 | 1259.753 | 2852.466 |

The policies selected the same candidate seed for every request. A fresh work-only process with `PYTHONHASHSEED=37` matched every non-timing field for 90 requests and 340 candidates covering seeds `0` through `9` in every configuration and starting position. These are single-run latencies. The observed difference between the policy timings includes run-to-run variability.

Per policy, there were 1,943 proven-guess rejections and one computational-limit rejection. The limit occurred on expert edge master seed `55`, attempt `8`, and a later candidate verified successfully. The limited candidate stayed unresolved. All other rejection categories, including execution timeouts, invalid deductions, inconsistent constraints, trace-verification failures, and internal errors, recorded zero. **Zero invalid accepted boards** were observed across all 1,800 audits. Accepted traces averaged **31.37 rounds** and **152.61 records** in each policy, with maxima of **104 rounds** and **336 records**.

Run the new matrix from the repository root. Use a separate directory to retain the published results.

```sh
python -m benchmarks.phase_04_generation --output-dir phase_04_generation_replay
python -m benchmarks.phase_04_generation --budget work-only --seed-count 10 --output-dir phase_04_repro_check
```

## 6. Guess-situation analysis and baseline comparison

Candidate non-completion remains distinct from request failure. A stall indicates insufficient capability, and a limit leaves the result unresolved. Only completed GLOBAL proof can establish an unavoidable guess. The ambiguity labels and exact 50/50 symmetry test are unchanged. In the default matrix, all 1,943 proven cases were fully described. There were 594 two-cell cases and 576 exact 50/50 cases. The other counts were 289 three-cell, 1,753 larger component, 300 multiple independent components, 1,676 unconstrained-cell, and 1,539 global-allocation cases. Labels can overlap.

The original 12-attempt, no-wall-deadline center benchmark remains archived. The new center runs reproduced all 749 of its candidate seeds and outcomes through the original attempt prefixes. The old benchmark accepted 293 of 300 center requests. The new runs accepted all 300 center requests, resolving the seven previously capped expert requests through later attempts. The first candidate also reproduced all 300 Phase 3 GLOBAL outcomes. [Original diagnostic summary](../benchmarks/phase_04_summary.csv) · [Original candidate CSV](../benchmarks/phase_04_candidates.csv) · [Original request CSV](../benchmarks/phase_04_requests.csv)

## 7. Verification cost and bottlenecks

| Policy | Total core generation | Solver time | Independent verification | Verification share | Detailed diagnostics | Diagnostic share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Default | 265.18 s | 244.15 s | 18.59 s | 7.01% | 27.97 ms | 0.0106% |
| Work only | 235.37 s | 216.66 s | 16.52 s | 7.02% | 24.22 ms | 0.0103% |

To isolate verifier cost, I ran both the archived production-replay verifier and the independent checker against the same 36 accepted center layouts and traces, 12 per configuration. Each checker ran three times per trace with alternating order. The table reports the mean of each trace's median. The independent checker took about 74% less time on this sample.

| Configuration | Old verification mean | Independent verification mean |
| --- | ---: | ---: |
| Beginner | 3.535 ms | 0.886 ms |
| Intermediate | 23.238 ms | 5.625 ms |
| Expert | 107.029 ms | 28.202 ms |
| **All** | **44.601 ms** | **11.571 ms** |

A separate profile of an 81-round expert trace attributed 159.40 ms of 168.58 ms under instrumentation to copying visible snapshots and 5.05 ms to checking proof batches. The two independent component searches took 0.14 ms. These instrumented timings identify snapshot copying as the bottleneck for that trace. Harder certificates can spend more time in exact search. In the full benchmark, solver time dominated generation and verification accounted for about 7%. All timing samples used full proof checks.

## 8. Files and remaining limitations

| Paths | Change |
| --- | --- |
| `minesweeper/proof_checker.py`, `minesweeper/solution_trace.py` | Independent arithmetic, feasibility, and bounded replay checks |
| `minesweeper/cli.py`, `minesweeper/game.py`, `minesweeper/generator.py` | Default verified play, explicit random mode, flags, retries, and separate limits |
| `tests/test_proof_checker.py`, `tests/test_generator.py`, `tests/test_cli.py` | Proof, reference, deadline, regression, and integrated CLI tests |
| `benchmarks/phase_04.py`, `benchmarks/phase_04_generation.py` | Preserved diagnostic protocol and added the two generation policies |
| `benchmarks/phase_04_generation_requests.csv`, `benchmarks/phase_04_generation_candidates.csv`, `benchmarks/phase_04_generation_summary.csv` | Added the measured expanded benchmark results |
| `README.md`, `reports/PHASE_04_REPORT.md`, `reports/GUESS_SITUATION_DETECTION_REPORT.md` | Updated play and API instructions, final assessment, and preserved milestone report |

Generation is bounded and can fail for settings outside this sample. The five-second and 100-attempt defaults remain experimental. The guarantee applies to each accepted trace and its specified starting state. The benchmark measures the tested Python version, seeds, and first-click policies. Future performance improvements should profile solver workload and snapshot creation first, retaining independent proof checks and separate rejection causes.

## 9. Completion and Git handoff

Every Phase 4 criterion passed. The integrated CLI works in both modes, bounded independent verification checks complete traces, and the full test and benchmark runs found zero invalid accepted boards. No unresolved requirement or deviation was identified. The branch is ready for review and an approved fast-forward merge. Proposed version `0.4.0`, tag `v0.4.0`, and commit message `feat: complete verified no-guess generation`.

Recommended commands after explicit approval for the commit, merge, and tag.

```powershell
git status --short --branch
git add -- README.md minesweeper/cli.py minesweeper/game.py minesweeper/generator.py minesweeper/solution_trace.py minesweeper/proof_checker.py
git add -- tests/test_cli.py tests/test_generator.py tests/test_proof_checker.py benchmarks/phase_04.py benchmarks/phase_04_generation.py
git add -- benchmarks/phase_04_generation_requests.csv benchmarks/phase_04_generation_candidates.csv benchmarks/phase_04_generation_summary.csv reports/PHASE_04_REPORT.md reports/GUESS_SITUATION_DETECTION_REPORT.md
git diff --cached --check
git commit -m "feat: complete verified no-guess generation"
git switch main
git merge --ff-only feature/phase-04-no-guess-generator
git tag -a v0.4.0 -m "Phase 4 verified no-guess generation"
```
