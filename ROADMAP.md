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

- Publish a complete README with installation and execution instructions, architecture documentation, algorithm explanations, benchmark results, and known limitations.
- Include screenshots, package the desktop executable, and prepare the version 1.0 release.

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
