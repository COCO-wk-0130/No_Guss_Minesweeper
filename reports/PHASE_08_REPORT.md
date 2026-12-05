# Phase 8 — Validation, benchmarking, and optimization

Phase 8 takes the verified Minesweeper desktop from `v0.7.0` through the proposed `v0.9.0` release candidate. It preserves the independent proof gate for accepted boards and hints, immutable mine layouts, exact difficulty selection and visible-state ownership. The release candidate is **conditionally ready for approval**. Human acceptance and confirmation of the platforms intended for public release remain open.

## Five stages

| Stage | Delivered |
| --- | --- |
| 8A | Reproducible seeded solver, generation, hint and GUI baselines. Independent complete-layout enumeration, coordinate-distance and flood-fill oracles, proof audit, and alternate play. [Baseline report](PHASE_08A_BASELINE_REPORT.md) |
| 8B | Immutable bounded geometry reuse and bulk visible snapshots. Matched proofs and work counters across geometry-only, snapshot-only and combined runs. [Solver optimization report](PHASE_08B_SOLVER_OPTIMIZATION_REPORT.md) |
| 8C | Target-aware exact-difficulty early exit, with full-diagnostic policy retained. Uniform default verified. Clustered placement isolated as an API opt-in. [Generation optimization report](PHASE_08C_GENERATION_OPTIMIZATION_REPORT.md) |
| 8D | Batched verified prerequisites, flag-audit feedback, adaptive polling and Canvas reuse. Windows process-worker experiment measured separately from the production thread architecture. [GUI optimization report](PHASE_08D_GUI_OPTIMIZATION_REPORT.md) |
| 8E | Expanded candidate, request, gameplay, hint and compatibility audits. A targeted Canvas fix bounds the grid item pool during repeated board-size changes. [Release validation report](PHASE_08E_VALIDATION_REPORT.md) |

## Matched performance

Percentages use the earlier value from each stated matched comparison. The 8B and 8C experiments used their own paired runs under fixed work, so cross-stage wall-clock totals have different timing conditions.

| Area | Matched finding |
| --- | --- |
| Geometry and snapshots | On the 8B fresh baseline, geometry alone improved the solver median by 21.9%. The combined geometry and snapshot changes improved the pooled solver median by 33.9% and independent replay median by 37.8%. |
| Fixed-work generation | In the 8B matched request matrix the combined optimization reduced core time from 27.16 to 17.55 seconds, down 35.4%. Large candidate solver time fell from 22.07 to 14.27 seconds, with the same 491 attempted layouts and 59 acceptances. |
| Exact selection | Target-aware evaluation ran 871 exact capability passes compared with 1,226 in full mode, down 29.0%. It skipped 7,856 solver rounds and 58,956 search nodes. Classification time fell 39.3% and 50.2% in paired order reversals. Both policies selected the same accepted seeds, layouts and ordered certificates. |
| Hint usefulness | The 831-position 8D match reduced flag-only hints from 146 to 66 (54.8%). Safe-reveal hints rose from 98 to 177, and individual incorrect-flag proofs from 5 to 21. Explanations averaged 432 characters versus 498 with a longer advanced tail. |
| Hint display | The fresh 8D BASIC P95 fell from 102.43 to 44.51 ms. Advanced P95 fell from 219.43 to 45.23 ms. The 30-trial 8E run on the same fixed workloads measured 36.72 ms BASIC and 39.11 ms advanced P95. |
| Canvas | A repeated unchanged Large redraw fell from 19.20 to 0.29 ms median in 8D. A custom restart fell from 33.29 to 1.40 ms. 8E confirmed the gain and audited memory during custom size changes. |
| Idle and long jobs | Idle polling fell from a median 24 to three polls per roughly 750 ms. Long generation still delayed Tk callbacks at the 15 ms requested heartbeat cadence. The process experiment lowered the paired long-job heartbeat P95 from 95.71 to 16.88 ms. |

The 8B cache retained up to eight immutable shapes. It trades bounded geometry memory for fewer allocations and repeated adjacency calculations. Matched profile working-set high water was 32.13 MiB for its fresh baseline and 31.36 MiB combined. In Phase 8E the Canvas item pool reduced working-set growth from 189.48 to 8.16 MiB over 300 identical size changes, a 95.7% reduction. [Solver results](PHASE_08B_SOLVER_OPTIMIZATION_REPORT.md) · [Generation policy results](PHASE_08C_GENERATION_OPTIMIZATION_REPORT.md) · [Desktop results](PHASE_08E_VALIDATION_REPORT.md)

## Operational reliability and correctness

On the archived 100-request matrix with a five-second deadline, Phase 8A accepted 84, 8B accepted 92, and 8C accepted 90. These counts are operational measurements. Timeouts allow different numbers of candidates to be examined. The fixed-work replay separately established deterministic equivalence.

The independent release cohorts are substantially larger. ANY accepted **900/900**, with a **99.57–100% Wilson 95% interval**, and exact tiers accepted **643/720**. Large EASY accepted 4/60 and Large EXPERT accepted 45/60 within the default budget. All **1,543 accepted layouts** passed independent proof, opening and restart audits. No incorrect exact classification or invalid accepted board was observed.

The exhaustive reference audit reproduced **24,790 layout-state pairs**, **50,151 forced-variable checks**, **12,218 independently verified proof batches**, **611 checked ambiguity states** and **145 exact 50/50 checks**. The larger fixed audit evaluated **3,000 identities** and independently verified **1,660 wins**. All **150 alternate paths** won. The **3,675 primary hint requests** and **612 targeted probes** showed zero unsupported hints or unintended mutations. The lifecycle exercises recorded zero stale publications, orphaned workers or unhandled background exceptions. [Raw release benchmark evidence](../benchmarks/phase_08e/) · [Deterministic comparison](../benchmarks/phase_08e/regression_comparison.csv)

## Experiments and decisions

- **Opening-view sharing.** The adapter reused 46 of 73 captures and saved roughly 4–7 ms across 1.3–2.3 s runs. Timing gains varied by pass, and the adapter required extra state plumbing.
- **Solver-session continuation.** A single solver continuing into stronger capability would change the meaning of separately budgeted difficulty evaluation and proof order. Fresh starts preserve the independently audited exact-tier definition.
- **Clustered placement.** The experimental Large EASY holdout accepted 24/24 clustered requests and 1/24 uniform requests. Clustered layouts often showed almost all safe cells immediately, exposing a substantially different play experience. It stays API opt-in.
- **Immediate GUI dispatch.** Measured dispatch cost was small. The app keeps idle dispatch so pending-state publication precedes background work.
- **Production process workers.** The isolated warm process improved heartbeat and cancellation timing during long jobs. It added a roughly 153 ms cold start and 32.4 MiB child working set. Paired total generation and hint latencies stayed similar. Threads remain the production worker.
- **Unlimited diagnostic collection.** Optional details reuse proven GLOBAL evidence under a component budget. The fixed release audit retried one independent proof under a higher explicit work cap. The operational budgets stayed fixed.

## Release conditions

Windows runtime validation covers Python 3.10.21, 3.13.15 and 3.15.0, with 404 tests on each. Complete human checks for responsiveness, hint readability, interaction and physical display scaling. Establish further OS evidence for any platforms named as supported. Large exact difficulty limitations should appear in the release notes. The [desktop checklist](PHASE_06_GUI_CHECKLIST.md) and [Phase 8E assessment](PHASE_08E_VALIDATION_REPORT.md) record these conditions. Executable packaging and distribution remain Phase 9 work.

## Git handoff

Recommended commit message `fix: bound Canvas allocations and validate v0.9.0`. Proposed annotated prerelease tag `v0.9.0-rc.1` and target version `v0.9.0`. Review Phase 8 on `feature/phase-08-optimization` with `main` at `v0.7.0`.

After approval to commit:

```powershell
git status --short --branch
git diff --check
git add -- README.md ROADMAP.md minesweeper/desktop/board_view.py tests/test_desktop_tk.py benchmarks/phase_08e_boards.py benchmarks/phase_08e_compat.py benchmarks/phase_08e_lifecycle.py benchmarks/phase_08e_play.py benchmarks/phase_08e_summary.py benchmarks/phase_08e reports/PHASE_06_GUI_CHECKLIST.md reports/PHASE_08E_VALIDATION_REPORT.md reports/PHASE_08_REPORT.md
git diff --cached --check
git commit -m "fix: bound Canvas allocations and validate v0.9.0"
```

After separate approval for the release-candidate tag:

```powershell
git tag -a v0.9.0-rc.1 -m "No-Guess Minesweeper v0.9.0 release candidate"
```

After reviewing the release conditions and obtaining explicit merge and final-tag approvals:

```powershell
git switch main
git merge --ff-only feature/phase-08-optimization
git tag -a v0.9.0 -m "No-Guess Minesweeper v0.9.0"
```
