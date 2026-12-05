# Phase 07 — Explainable Hint System

## 1. Objective

Give a player one verified logical deduction from the current visible board. Present it in three stages and leave cell actions to the player. Support verified and traditional play.

## 2. Baseline verification

The working tree was clean on `feature/phase-07-hints` at Phase 6 commit `71a6ae2`, tagged `v0.6.0`. The configured Windows Tk baseline passed all **302 tests in 4.00 seconds**. The roadmap, preceding phase reports, and guess-situation report established the existing snapshot, solution proof, difficulty, and worker contracts. Previous benchmark files and phase reports were preserved. The desktop checklist was extended with Phase 7 checks.

The acceptance checks were all baseline and added tests passing with mapped Tk, three levels for all four techniques, independent checks of every guaranteed conclusion and every ambiguity claim, zero invalid outcomes or mutations in the benchmark, zero stale overlays, and measured timings for inference, verification, and the GUI. Performance targets were evaluated separately from correctness.

## 3. Implementation summary

- Added bounded hint inference and selection using the existing solver escalation order.
- Extended independent proof checking to cover partial mine-confirmation sequences, exact ambiguity, and a feasibility check on player flag assumptions.
- Added a progressive Canvas overlay and keyboard controls. The existing single worker handles hint and generation requests.
- Added local hint statistics, correctness tests, and a reproducible benchmark with raw CSV.

## 4. Files created and modified

| Area | Files |
| --- | --- |
| Inference and presentation | `minesweeper/hints.py`, `minesweeper/hint_presentation.py` |
| Independent verification | `minesweeper/proof_checker.py` |
| Desktop | `minesweeper/desktop/hint_session.py`, `session.py`, `worker.py`, `app.py`, `board_view.py` |
| Tests | `tests/test_hints.py`, `tests/test_desktop_hints.py`, `tests/test_desktop_tk.py` |
| Benchmarks | `benchmarks/phase_07.py`, `phase_07_hints.csv`, `phase_07_gui.csv` |
| Documentation | `README.md`, `reports/PHASE_06_GUI_CHECKLIST.md`, `reports/PHASE_07_REPORT.md` |

## 5. Hint architecture

The desktop copies the public visible cells into an immutable `SolverView` before submitting a request. Inference receives dimensions, total mine count, visible clues, covered positions, and player flags. It accepts a snapshot and strips any incoming confirmed-mine assertions. Hints use neither layout objects nor the generator's solution trace. Inference, verification, and explanation generation run without Tk dependencies.

The worker returns a typed outcome with separate inference, proof-checking, flag-audit, and elapsed times. It distinguishes a verified hint, a proven incorrect flag, collectively contradictory flags, complete ambiguity, a resource limit, unsupported deductions at the selected capability, an unavailable state, cancellation, and an unexpected error.

## 6. Progressive hint design

| Level | Player sees |
| --- | --- |
| 1 · Highlight | Solid outlines around the contributing clues and dotted outlines around relevant covered cells. The marks carry no target values. |
| 2 · Explain | The same region and a plain-English description of its clue relationships, mine counts, or feasibility reasoning. |
| 3 · Answer | The same proof with ✓ on guaranteed safe cells and × on confirmed mines. The text explains the forced conclusions and calls out any safe target that still has a flag. |

The same verified proof supplies all levels. The answer panel scrolls for longer explanations. The board renders the overlay as separate Canvas items and uses symbols and line patterns in both themes.

## 7. Deduction selection policy

Inference tries BASIC, SUBSET, CSP, and GLOBAL in that order, up to the configured capability. Within a technique, it prefers a deduction that proves a flagged cell safe, then a deduction with a safe target or an unflagged mine. It considers proof size and the number of involved cells, then breaks ties with row-major coordinates and the ordered target lists.

When the chosen proof only confirms already flagged mines, the service can establish those facts and continue. The default allows four prerequisite records and one final record. This bounds the explanation and repeated inference work. If inference stalls after obtaining a verified mine confirmation, it can present that confirmation. Player game actions and the board's original difficulty classification are independent of this selection policy.

## 8. Independent proof verification

`ProofChecker.verify_batch` reconstructs premises from current open clues and proves each selected conclusion. Each prerequisite only confirms mines and must verify before those mines can appear in a later proof. No intervening clue reveal is simulated. SUBSET follows the stored parent equations. CSP rebuilds the relevant component and enumerates feasibility independently with bit masks. GLOBAL additionally recomputes possible whole-board count allocations. The checker validates the clue sources used in exact-proof explanations and checks that claim counts fit the mine budget.

Ambiguity requires a complete GLOBAL allocation with a feasible witness and no forced cell in any component or the unconstrained region. Verification repeats that check independently. A proof limit or a rejected proof yields no guaranteed-move hint. The winning-trace verifier still requires a complete winning replay for generator acceptance.

## 9. Player flag handling

Ordinary flags remain unresolved variables during inference and verification. A flag can influence which useful proof the service selects. Its value enters the proof only after an independent logical confirmation. The flag-audit budget separately checks whether all flags can be mines in a single valid layout. A collective contradiction can be reported without naming a specific cell. When a verified deduction proves a flagged cell safe, the answer marks it as safe and instructs the player to remove the flag manually. A feasible flag set may still include incorrect flags.

## 10. Explanation examples

Coordinates in the panel are one-based.

- **BASIC.** A 1 clue has one hidden neighbor and still needs a mine, so that neighbor must contain a mine. A second 1 clue next to the confirmed mine needs zero more, so its other hidden neighbors are safe.
- **SUBSET.** A larger group needs one mine in three cells. It includes a smaller group that needs one mine in two of the same cells. Subtract the shared cells and their mine. The remaining cell needs zero mines and is safe. At answer level the panel shows the actual clue sources and derived groups.
- **CSP.** Several clues constrain the same region. The panel gives the feasible arrangement count, grouped by mine total. Setting a marked target to its opposite value leaves zero arrangements satisfying the clues.
- **GLOBAL.** A region may allow two different mine totals from its clues. If only one total can be combined with the other regions and the cells away from the clues, an opposite target value that needs the excluded total is impossible. The panel shows the applicable local totals and the totals that remain feasible across the board.

## 11. Desktop integration

Use **Hint** or `H` during play. The same control advances to **Explain Hint** and **Show Answer**. Use **Dismiss Hint** or Escape to clear it. The controller invalidates a hint on any visible reveal, chord, flag change, restart, or new game. A hint button stays disabled before the first reveal, during generation, and after a win or loss.

Each request carries a request ID, game ID, and visible-state revision. Results have to match all three and arrive during active play. A shared worker serializes generation and hint jobs. Cancellation signals are checked in inference and verification. The UI shows a pending message, applies results on the GUI thread, and stops polling on shutdown.

Optional end-of-game statistics record accepted requests, successful verified hints, the highest level viewed, answer-level views, techniques actually shown, computation time from current completed replies, and unresolved or interrupted requests. Counters reset on restart or a new game and stay in memory. A cancelled computation whose reply is discarded contributes to the interrupted count. No telemetry or human-difficulty score was added.

## 12. Automated tests

**341 passed in 5.52 seconds**, including every baseline test and 39 Phase 7 tests, with mapped Tk and unraisable exceptions and runtime warnings treated as errors. Verification used Windows 11 AMD64, Python 3.15.0, pytest 9.2.0, and mapped Tcl/Tk 9.0.4. One earlier run skipped a Tk case after an intermittent interpreter startup error. The focused mapped rerun and the final full run executed all cases. The fixture collects released callbacks on the Tk thread before creating another root.

Tests cover all techniques, deterministic selection, proof prerequisites, forged proof and provenance rejection, same-view layouts with different hidden mines, absent traces, flag feasibility, insufficient capability, inference and verification limits, cancellation, and injected failures. Small positions have an independent brute-force reference. Controller tests use fake workers and a fake clock. Mapped Tk tests exercise the actual controls, answer overlays, both themes, board mutation, and worker shutdown.

## 13. Manual GUI results

The mapped script exercised the three levels, all four techniques, incorrect flags, genuine traditional ambiguity, dismissal, keyboard controls, theme changes, restarting with a visible answer, changing a flag during calculation, and closing during a live hint request. Human gameplay and physical display scaling have yet to be checked. [Desktop acceptance checklist](PHASE_06_GUI_CHECKLIST.md#phase-7-hint-checks)

## 14. Benchmark results

Run from the repository root with a graphical Python installation.

```powershell
python -m benchmarks.phase_07 --gui
```

The sample uses 31 reconstructed Phase 5 accepted candidates, one for each available preset, exact difficulty, and start combination. Each is reclassified and independently verified before sampling. Small and Medium cover all four categories at center, edge, and corner. Large covers Normal and Expert at center and edge, and Hard at all three starts. Large Easy and the remaining Large corner combinations had no accepted record in the source corpus. One verified 5 × 5 Expert example supplies the focused GLOBAL case. The five traditional boards include one historically ambiguous candidate per preset and two 1 × 3 reference games.

The harness replays actual public game moves. It samples the opening, the first crossings of 45% and 80% of remaining safe-cell progress where the game is still active, the first transition to each advanced technique, and the traditional stall. For each of 158 snapshots it runs absent, correct, and incorrect flag variants as actual flag actions. The incorrect variant uses a hidden safe flag chosen in row-major order, irrespective of which hint the solver can prove. This is a repeated-measures sample of 37 boards. [Raw request CSV](../benchmarks/phase_07_hints.csv)

| Configuration | Boards | Requests | BASIC | SUBSET | CSP | GLOBAL | No verified move hint |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Small | 13 | 162 | 89 | 22 | 16 | 0 | 35 |
| Medium | 13 | 171 | 136 | 9 | 4 | 0 | 22 |
| Large | 8 | 114 | 102 | 2 | 6 | 0 | 4 |
| Reference | 3 | 27 | 8 | 0 | 1 | 2 | 16 |
| **Total** | **37** | **474** | **335** | **33** | **27** | **2** | **77** |

The sample returned **397 verified hints**, including **4 proven incorrect-flag hints**. It returned **69 collective flag contradictions**, **8 proven-ambiguity outcomes**, and **0 computational-limit outcomes or internal errors**. Four additional requests independently established ambiguity while reporting contradictory flags as the primary outcome. No verified board request established unavoidable ambiguity. Some traditional stall snapshots still had provable mine confirmations from the player's current view.

The benchmark found **0 invalid outcomes** and **0 mutations caused by hints**. It checked every returned deduction against the fixed layout outside the hint system and ran an independent brute-force visible-state reference for 87 requests where at most 20,000 combinations were possible. This reference checked deductions, ambiguity, and flag-assumption feasibility.

All timings below are milliseconds. P95 uses the nearest rank. End-to-end core time includes visible snapshot capture, inference, verification, flag audit, and producing the highlight presentation.

| Technique | Requests | Inference mean / median / P95 / max | Verification mean / median / P95 / max | Core total mean / median / P95 / max |
| --- | ---: | --- | --- | --- |
| BASIC | 335 | 1.992 / 0.980 / 7.993 / 14.859 | 0.123 / 0.060 / 0.485 / 0.595 | 2.774 / 1.417 / 9.309 / 28.037 |
| SUBSET | 33 | 0.295 / 0.140 / 1.834 / 1.870 | 0.046 / 0.015 / 0.215 / 0.228 | 0.533 / 0.304 / 2.467 / 2.483 |
| CSP | 27 | 0.455 / 0.241 / 1.209 / 1.210 | 0.246 / 0.144 / 0.715 / 0.749 | 0.990 / 0.684 / 2.708 / 2.738 |
| GLOBAL | 2 | 0.734 / 0.734 / 0.809 / 0.809 | 0.166 / 0.166 / 0.193 / 0.193 | 0.980 / 0.980 / 1.057 / 1.057 |
| All outcomes | 474 | 1.756 / 0.651 / 7.930 / 14.971 | 0.121 / 0.060 / 0.485 / 0.749 | 2.423 / 1.072 / 9.082 / 28.037 |

The 11 mapped live trials measured **21.1–61.3 ms** from request to BASIC display and **21.6–67.4 ms** for advanced hints. All BASIC core requests met 50 ms. The mapped Large BASIC trial exceeded 50 ms. Every sampled advanced live trial met 500 ms. Live callback gaps peaked at **19.1 ms** on a requested 5 ms heartbeat. The workers usually finished before an in-flight heartbeat could run. A separate stress trial repeated 40 real CSP hint computations inside one job to measure sustained overlap. It used **99.0 ms** of worker wall time and had a **67.5 ms** maximum heartbeat gap. This stress workload is excluded from normal request latency. A delayed reply experiment rejected one stale reply and displayed **0 stale overlays**. [Raw GUI CSV](../benchmarks/phase_07_gui.csv)

## 15. Performance bottlenecks

Repeated BASIC inference on Large states with verified prerequisites was slower than many of the sampled advanced proofs. The flag assumption audit took up to 19.8 ms. GUI scheduling and drawing dominated the sampled click-to-display costs. The existing 25 ms poll, Tk timer scheduling, and Canvas rendering all contribute. The repeated-CSP trial shows that longer Python CPU bursts can still delay callbacks.

## 16. Known limitations

- Hint scope is the current view. The bounded prerequisite policy can return a mine confirmation for an already flagged cell before finding a new playable move. All of the standard-preset benchmark's `before_global` cases returned simpler hints or flagged a collective assumption conflict. The two selected GLOBAL hints came from the small verified reference fixture.
- A separate flag audit can exhaust its own budget. A verified deduction can still be displayed, with the unassessed flag set left without a consistency conclusion.
- The benchmark covers one first accepted candidate per available Phase 5 combination and a small number of mapped trials. It does not establish a population-wide latency distribution or human difficulty rating.
- The CLI still offers the existing gameplay and generation modes. Progressive presentation is implemented in the desktop UI.

## 17. Unresolved issues

Human hint readability, keyboard comfort, and OS-level physical display scaling remain pending. A complete ambiguity finding on a verified game would be unexpected and would merit a reproducible board-state investigation. None occurred in the verified corpus.

## 18. Deviations from requirements

The report records one miss against the provisional 50 ms BASIC click-to-display target and the size of the measured GUI sample. Human checks remain pending as recorded in the checklist. The working branch includes a targeted verified GLOBAL fixture because the standard sample did not select GLOBAL under the default prerequisite bound.

## 19. Phase completion assessment

The technical acceptance criteria passed. Both play modes remain functional, the generator still requires independently verified winning traces, and the hint checks reported zero invalid conclusions, zero mutations, and zero displayed stale results. The branch is ready for review and an approved fast-forward merge. Human acceptance and the provisional latency miss remain documented.

## 20. Recommended Phase 8 optimization priorities

1. Profile whole-board visible-state scans, repeated prerequisite searches, verification, and the flag feasibility audit separately, especially on Large Expert replays.
2. Benchmark reducing hint display latency and Python worker contention against the mapped heartbeat results.
3. Expand the fixed corpus to more late-game verified boards, initial flag patterns, Large corners, custom configurations, and budget-limited requests. Track which hints offer new moves after validating existing flags.

## 21. Git handoff

Recommended commit message `feat: add explainable verified Minesweeper hints`. Proposed version `0.7.0`, tag `v0.7.0`. Run these commands only after approval.

```powershell
git switch feature/phase-07-hints
git status --short --branch
git add -- README.md minesweeper/hints.py minesweeper/hint_presentation.py minesweeper/proof_checker.py minesweeper/desktop/app.py minesweeper/desktop/board_view.py minesweeper/desktop/hint_session.py minesweeper/desktop/session.py minesweeper/desktop/worker.py
git add -- tests/test_hints.py tests/test_desktop_hints.py tests/test_desktop_tk.py benchmarks/phase_07.py benchmarks/phase_07_hints.csv benchmarks/phase_07_gui.csv reports/PHASE_06_GUI_CHECKLIST.md reports/PHASE_07_REPORT.md
git diff --cached --check
git diff --cached --stat
git commit -m "feat: add explainable verified Minesweeper hints"
git switch main
git merge --ff-only feature/phase-07-hints
git tag -a v0.7.0 -m "Phase 7 explainable hints"
```
