# No-Guess Minesweeper Roadmap

## Objective

Build a desktop Minesweeper game that accepts a board only when a sequence of sound logical deductions can reveal every safe cell from the selected starting position. Use deterministic algorithms and seeded randomness. Machine learning, reinforcement learning, language models, and external AI services are outside the project.

Generate after the player's first reveal. Guarantee that the first cell is safe and prefer the in-bounds portion of its 3 × 3 neighborhood when the mine count permits it. Keep mine locations fixed once a board is selected. Probability alone never justifies a reveal.

Use Python for the engine and algorithms, Tkinter for the initial desktop interface, pytest for automated tests, Git for version control, CSV for benchmark data, and Markdown for documentation and reports. Keep the engine, solver, generator, difficulty evaluator, hints, and interfaces in separate modules. Keep runtime dependencies to a minimum.

## Phase 1 — Core Game Engine

- Define board and cell data structures with validated dimensions, mine counts, and coordinates.
- Place mines using reproducible random seeds, protect the first click, and calculate adjacent mine counts.
- Implement reveal, flag, unflag, and iterative flood fill. Track the game lifecycle and detect wins and losses.
- Provide a minimal terminal interface and comprehensive engine tests independent of the interface. Cover corners, edges, invalid inputs, protected starting areas, flagged cells, repeated operations, and seeded reproducibility.
- Record verification and design decisions in [the Phase 1 report](reports/PHASE_01_REPORT.md).

## Phase 2 — Basic Logical Solver

- Define a restricted board view with revealed counts, logically confirmed mines, board dimensions, and the known total mine count.
- Deduce guaranteed mines and safe squares from individual clues. Iterate until no further deductions are available.
- Record deductions in a structured format, detect invalid or contradictory constraints, and distinguish solved, stalled, and inconsistent states.
- Test deductions and contradictions on manually constructed board configurations.

## Phase 3 — Advanced Logical Solver

- Represent clues as mathematical constraints. Analyze overlaps, derive subset deductions, and simplify constraints.
- Decompose the constraint graph into connected components. Solve components exactly under configurable computational limits.
- Apply the remaining global mine count and identify cells that have the same value in every valid arrangement.
- Report unresolved work if exhaustive reasoning reaches a limit. Only a completed proof can justify a reveal.
- Compare advanced deductions with independently generated reference cases.

## Phase 4 — No-Guess Board Generator

1. Receive dimensions, mine count, first-click coordinates, and seed.
2. Generate a randomized candidate and reveal its protected start in a validation session.
3. Run the solver through its restricted view and record the deduction sequence.
4. Reject any candidate without a verified complete solution from that start. Accept a candidate only after every safe square has been revealed through the starting reveal and sound deductions.
5. Keep the original board state for the player and store the structured solution trace.

Bound generation with configurable attempt and execution-time limits. Report failure when no verified board is found within those limits.

## Phase 5 — Difficulty Evaluation

- Measure dimensions, mine density, techniques required, deduction count and depth, maximum component size, constraint-solving complexity, and use of global mine-count deductions.
- Evaluate the minimum sufficient solver capability from the specified starting state and keep board size and mine density separate. Require exact classification and independent proof verification for difficulty-specific generation. Benchmark logical metrics before considering any numerical score.

| Initial category | Required reasoning |
| --- | --- |
| EASY | BASIC |
| NORMAL | SUBSET |
| HARD | CSP |
| EXPERT | GLOBAL |

## Phase 6 — Desktop Interface

- Build an interactive Tkinter board with left-click reveal and right-click flagging.
- Add a mine counter, timer, difficulty selection, custom boards, new game, and restart.
- Show generation progress and win and loss notifications. Support light and dark themes.
- Keep generation from blocking the interface and retain the engine's independence from Tkinter.

## Phase 7 — Explainable Hints

1. Highlight the area relevant to the deduction.
2. Explain the logic that applies there.
3. Identify the guaranteed safe cell or mine.

Reuse the solver with visible information. Treat player flags as assumptions and report a contradiction when those assumptions conflict with the clues.

## Phase 8 — Validation, Benchmarking, and Optimization

- Automate reproducible CSV benchmarks using fixed seeds for beginner, intermediate, advanced, expert, and custom boards.
- Measure total generation time, candidate acceptance rate, solver completion rate and execution time, generation attempts, deductions by technique, maximum component size, difficulty distribution, invalid deductions, and trace-verification failures.
- Where feasible, independently verify traces and compare advanced deductions with brute-force solutions on small boards. Test thousands of generated boards.
- Establish the guarantee from deduction soundness and the acceptance rule. Use empirical checks to detect implementation errors and collect baselines before optimizing.
- Record the 8A baseline, 8B solver and verifier improvements, 8C generation policy, 8D desktop and hint improvements, and 8E release-candidate validation in the [consolidated Phase 8 report](reports/PHASE_08_REPORT.md).
- Review the `v0.9.0` candidate and the [Phase 8E validation report](reports/PHASE_08E_VALIDATION_REPORT.md) before approving the branch merge or any tag. Complete the human desktop checklist and confirm the intended platform support before public release.

## Phase 9 — Release

- Publish version 1.0.0 as the completed MIT-licensed Python reference implementation for desktop and terminal play. Include setup, controls, limitations, development tests and source validation. [Source release validation](reports/PHASE_09_SOURCE_REPORT.md)
- Preserve the original Windows packaging work and candidate evidence locally. The Windows 1.2.0 package adds first-launch acceptance to the portable ZIP. Public binary distribution remains pending confirmation of the acceptable end-user agreement timing and a process for downstream distributors to agree to equivalent protections. [Windows release report](reports/WINDOWS_V1_2_0_RELEASE_REPORT.md)

## Web Demo — Public testing

- Phase 1 validated running the Python core in a pinned Pyodide worker. Phase 2 delivered complete desktop-browser gameplay and concise mouse and keyboard instructions. [Compatibility report](reports/WEB_PHASE_01_REPORT.md) · [Playable demo report](reports/WEB_PHASE_02_REPORT.md)
- Phase 3 adds the production build and GitHub Pages workflow for public testing. [Play online](https://coco-wk-0130.github.io/No_Guss_Minesweeper/) · [Deployment evidence](reports/WEB_PHASE_03_REPORT.md)
- The Python reference remains available for source-based desktop and terminal play. The browser demo is a separate delivery step from the future Godot migration.

## Future Godot migration

Use Godot Standard Edition, GDScript and matching official export templates for Windows and web. Validate the Compatibility Renderer on both targets. Keep Python as a reference implementation and development-time verification tool. The exported game will run natively in Godot without a Python runtime, integration plugin, backend process, PyInstaller or unnecessary native or proprietary dependencies. Prioritize correctness, licensing clarity, deployment reliability, maintainability, performance, cross-platform compatibility and player experience. [Godot Windows export](https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_windows.html) · [Godot web export](https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_web.html)

### Scope and hints

Migrate board representation, game rules and sessions, BASIC and SUBSET reasoning, component CSP search, global constraints, verified generation, independent proof checking, logical difficulty and essential controls. Rebuild the GUI for Godot. Review optional Python features for player value before carrying them forward.

On a hint request, snapshot the visible state, invoke the game solver, independently verify its next valid deduction, and highlight the relevant clue region or regions without revealing the deduction's answer. Pass only visible facts and logically established mines to the solver. Player flags are unproven annotations. Exclude hidden layouts and generation-time solution traces from live hint inputs. A hint leaves game state untouched, clears after a board change, supports disconnected and globally constrained regions, and shows no highlight when there is no verified deduction. Preserve internal traces for testing and debugging. The Godot UI uses a single highlight action. Text explanations, answer reveals, staged progression, separate hint deduction and ranking, and incorrect-flag diagnosis stay with the Python reference.

### Functional verification

Share fixed layouts, visible snapshots, expected deductions and outcomes between Python and GDScript. Compare both with the functional specification and independent or exhaustive oracles. Use parameterized fixtures, small-board exhaustive checks and randomized invariant tests where useful. Identical seeds need not yield identical boards unless a shared random-number implementation is adopted. Check integer precision and overflow in counts and seeds, ordering and equality in collections, random generation, and scheduling and cancellation on Windows and the web.

| Requirement | Verification method | Expected behavior and edge cases | Godot result |
| --- | --- | --- | --- |
| Game rules and session transitions | Fixed replay fixtures and invariants | Reveal, flags, chord, flood, win, loss and restart preserve state rules. Cover incorrect flags, repeated moves and terminal states. | Pending |
| Layout, dimensions and opening | Parameterized layouts and randomized counts | Validate board bounds and mine totals. First reveal is safe even on narrow or dense boards. | Pending |
| Verified no-guess generation | Independently replay the winning proof for accepted layouts | Every accepted start has a verified solution. Cover rejected, stalled, ambiguous and budget-limited candidates. | Pending |
| Solver and global constraints | Exhaustive small-layout oracle and fixed BASIC, SUBSET, CSP and GLOBAL cases | Forced cells are sound across feasible assignments. Cover inconsistent, disconnected, unconstrained and globally ambiguous states. | Pending |
| Proof verification and difficulty | Independent proof replay and altered-proof cases | Reject invalid deductions and assign the weakest established sufficient tier. Cover incomplete lower-tier searches. | Pending |
| Hint regions and player state | Visible snapshots, independent proof checks and non-mutation assertions | Highlight all and only the supported reasoning regions. Cover wrong flags, no deduction, disconnected regions and stale highlights. | Pending |
| Failure and cancellation | Limit fixtures and interrupted sessions | Keep the board ready for retry on generation failure. Discard stale results and stop work on cancellation. | Pending |
| GUI and controls | Scripted paths and human play on native and web builds | Check input focus, keyboard navigation, scaling, layout and responsive updates on representative boards. | Pending |
| Performance and exports | Repeatable generation and frame-response measurements, clean-machine and browser runs | Check difficult boards and repeated games. Verify offline Windows launch, browser compatibility and actual export dependencies and notices. | Pending |

### Delivery phases

1. **Export feasibility.** Create a minimal Godot project, verify Windows and web exports, inspect actual dependencies and license notices, and confirm a repeatable distribution path before substantial migration.
2. **Core logic migration.** Migrate engine, solver, generator, difficulty and proof checker. Establish independent functional coverage and shared fixtures.
3. **Game interface and features.** Implement the Godot GUI, essential controls and solver-region hint. Prepare an early playable web build.
4. **Validation and release.** Verify gameplay, proof correctness, performance and responsiveness. Complete human acceptance, export both targets and publish the verified artifacts.

Work in large phase-sized batches. Migration validation tracks functional coverage and fault detection.

## Engineering and Phase Completion

- The engine owns ground truth. The solver receives only information available to the player. Keep player assumptions, logically proven mines, revealed safe cells, unknown cells, and hidden ground truth distinct. Tests may use ground truth to check deductions.
- At the start of each phase, inspect existing files and dependencies, plan the work, and define measurable acceptance criteria. Preserve working behavior and unrelated files. Obtain approval for scope changes.
- Keep functions and classes focused, type public interfaces, document non-obvious behavior, handle invalid inputs explicitly, and avoid global mutable state.
- Write tests alongside implementation, run the complete suite, and fix failures. Report actual measurements and disclose design decisions, assumptions, limitations, unresolved problems, and deviations.
- Write `reports/PHASE_XX_REPORT.md` with the objective, implementation, changed files, architecture and algorithms, test results, applicable benchmark results, known limitations, unresolved issues, deviations, recommended next steps, and completion assessment. Wait for approval before starting the next phase.

## Git and Version Control

- Use Git throughout development. Inspect Git status before modifying files, work on a separate feature branch for each phase, and keep `main` stable and functional.
- Preserve existing commits, branches, and version tags. Rewriting Git history and force-pushing are prohibited.
- Review staged files and update `.gitignore` as needed to keep caches, virtual environments, temporary files, and sensitive information out of commits.
- Follow Semantic Versioning. Increment the minor version for completed development phases and the patch version for bug fixes. Prepare the planned `1.0.0` release in Phase 9.
- Run the complete test suite before recommending a merge. Finish the phase report before recommending a version tag. Obtain explicit approval before committing, merging, creating tags, or pushing.
- At the end of each phase, provide a recommended commit message, a changed-file summary, automated test results, a recommended version, recommended Git commands, and a merge-readiness assessment. Stop and wait for approval.
