# Phase 06 — Desktop Graphical User Interface

## 1. Objective

Provide a playable, responsive Tkinter desktop interface using the existing verified generator, difficulty evaluator, proof checker, and game engine. Keep game state and proof decisions independent of Tk.

## 2. Baseline verification

The clean Phase 6 branch began at `v0.5.0`, commit `16aeec3`. All **272 baseline tests passed in 2.38 seconds** on Windows with Python 3.15.0 and pytest 9.2.0. The roadmap, earlier reports and diagnostic milestone, and the game, generation, limits, difficulty, and CLI entry points were reviewed. Earlier reports and benchmark CSVs were preserved.

The acceptance checks were successful mapped Tk play for the three standard sizes and both modes, correct proof and restart gates, bounded cancellation with stale-result rejection, working controls and themes, a green full suite, and measured rendering and event-loop costs.

## 3. Implementation summary

- Added `python -m minesweeper.desktop` with independent board, logical difficulty, and game-mode controls, custom settings, and two themes.
- Added one cancellable background generation worker, real attempt progress, and retry after timeouts or failed generation.
- Added engine chord reveal, an immutable-layout restart, and a loss-only display snapshot for mines and incorrect flags.
- Added live Tk tests, headless controller and engine tests, a reusable desktop checklist, two real captures, and a mapped-window performance benchmark.

## 4. Files created and modified

| Paths | Change |
| --- | --- |
| `minesweeper/desktop/app.py`, `session.py`, `worker.py` | Tk application, display-independent lifecycle, and generation handoff |
| `minesweeper/desktop/board_view.py`, `theme.py`, `settings.py`, `settings_dialog.py` | Canvas board, presentation, preferences, and validation |
| `minesweeper/desktop/__init__.py`, `__main__.py` | Desktop package and module launcher |
| `minesweeper/game.py`, `cli.py` | Additive game operations and compatible terminal entry point |
| `minesweeper/generator.py`, `difficulty.py`, `solver_limits.py`, `solver_session.py` | Cooperative cancellation and attempt reporting through existing computation |
| `tests/test_desktop_session.py`, `tests/test_desktop_tk.py` | Controller, engine, and real Tk tests |
| `benchmarks/phase_06.py`, `benchmarks/phase_06_performance.csv` | Tk measurement harness and raw results |
| `README.md`, `reports/PHASE_06_REPORT.md`, `reports/PHASE_06_GUI_CHECKLIST.md`, `reports/screenshots/phase_06_*.png` | Launch documentation, acceptance record, checklist, and screenshots |

## 5. GUI architecture

`Application` owns Tk widgets, input bindings, and periodic status refreshes. `GameSession` owns the desktop lifecycle and timer through a small worker interface, with `Game` authoritative for reveal, flags, chord, and win or loss. The Canvas converts scrolled viewport pixels to engine coordinates and paints public cell snapshots. It creates the tile items once per board geometry, updates changed cells after normal moves, and repaints the board when the visible layout or loss overlay changes. Theme palettes control controls, windows, borders, clues, and status. Raised tile edges, numbers, flag glyphs, and distinct loss symbols complement the colors.

Gameplay and verification remain in the existing engine and generator. Active snapshots only contain visible cells and clues. The GUI uses a separate engine display method guarded by `LOST` for the loss overlay. Traditional and CLI public cell reads keep their earlier behavior.

## 6. Application states

| State | Meaning and transitions |
| --- | --- |
| `READY` | Board is covered and flags are allowed. A valid reveal starts `GENERATING` in verified mode or opens the traditional board directly. |
| `GENERATING` | The board ignores play and duplicate requests. Acceptance goes to `PLAYING` or immediate `WON`. Failure or cancellation returns to the previous covered board in `READY`. |
| `PLAYING` | The engine applies reveals, flags, and chords. A terminal engine result moves to `WON` or `LOST`. |
| `WON`, `LOST` | Gameplay input is blocked and the timer stops. New Game and Restart Board remain available. |

New Game discards the layout and advances the local seed stream. Restart opens the stored layout from its recorded first click and initial flags without replaying later player actions or choosing a different start. Restart keeps the verified status of that same start and resets elapsed time. The timer uses a monotonic clock, starts with the playable board, and stays at zero for an immediate win. Mines left is the configured total minus flags placed.

## 7. Generation, cancellation, and closure

The app posts the loading state before dispatching one worker thread. This provides visible feedback before CPU work starts. The worker sends actual attempt numbers and a completion message through a thread-safe queue. Only the main thread polls the queue with Tk's `after` callback and updates widgets. A verified board enters play through the existing generator's successful independent-proof gate. The adoption check also requires consistent dimensions, original flags and first click, a playable or won game, and the requested exact level when one was selected.

Each request has a monotonically increasing identifier. Cancelling, starting a new game, or closing invalidates the pending identifier. The worker checks a cancellation event at candidate boundaries, between capability runs and solver rounds, and in the work budgets used by solving and verification. A cancelled worker publishes no partial board. The app can accept a retry once the single worker has stopped. Closing removes Tk callbacks and widget ownership on the GUI thread and signals the worker. No thread is terminated forcibly.

The default request budget is **100 attempts and five seconds**. Timeout, attempt exhaustion, cancellation, failed candidate verification, and unexpected errors have separate messages. A failure retains the chosen board, difficulty, and flags and lets the player choose a reveal again. The interface displays elapsed generation time and the actual attempt number.

## 8. Game controls

- Left-click reveals. Right-click toggles a flag. Clicking an open clue with the left or middle button chords when the adjacent flag count equals the clue.
- Tab focuses the board, arrow keys move the cell cursor, Enter or Space reveals or chords, and `F` toggles a flag.
- Chord reveals through the ordinary engine operation. Incorrect flags can cause a loss. The final board distinguishes the exploded mine, other exposed mines, and incorrect flags.
- New Game starts covered. Restart Board reuses the opening and layout. Settings changes to theme, cell size, or statistics can apply without replacing the game.

## 9. Settings and themes

Small, Medium, and Large use `BoardPreset`. Custom uses `BoardConfig` and validates before application. The renderer allows up to **48 rows and 64 columns** and scrolls when content exceeds the viewport. Automatic logical tile sizes are 42, 34, or 27 according to the board span, with an optional 18–48 override. Tk's display scale applies to the board and window geometry. These are desktop rendering limits.

Any, Easy, Normal, Hard, and Expert are independent of board size. No-guess is the default. Traditional uses random placement and disables exact difficulty selection. The verified badge appears only when an accepted board has arrived, and the label includes an exact difficulty only when known. Large Easy displays the Phase 5 reliability warning. Large Normal and Expert warn about the budget, and Large Hard notes that verification can take seconds. These are notices and all combinations remain available.

Light and Dark use centralized palettes. Optional settings include a seed, request limits, cell size, and on-screen play statistics. The optional statistics contain the configuration, requested and known verified levels, elapsed play time, successful reveal actions, current flags, outcome, and original generation time. A successful chord is one reveal action. Statistics stay in memory. The accepted layout seed is visible during gameplay so the layout can be reproduced with the recorded opening.

## 10. Screenshots

The captures come from mapped Windows Tk windows after verified generation. The light example shows a Small Any board with a player flag. The dark example shows a verified Large Hard board. [Light capture](screenshots/phase_06_light.png) · [Dark capture](screenshots/phase_06_dark.png)

## 11. Automated tests

- **Mapped Windows Tk with Tcl/Tk 9.0.4:** 302 passed in 4.46 seconds with unraisable exceptions and runtime warnings treated as errors. This includes 30 added checks and all 272 baseline tests.
- **Without the graphical runtime configuration:** 297 passed and five mapped Tk tests skipped in 2.27 seconds. Controller, engine, coordinate, and presentation tests ran without opening a window.
- Tests cover verified adoption, explicit lifecycle states, malformed and stale replies, duplicate requests, cancellation before worker dispatch and inside proof verification, immutable restart, visibility, correct and incorrect chords, timer behavior, mines left, settings validation, and shutdown. Mapped tests also cover each preset, theme changes, repeated settings closure, and simulated 150% Tk scaling.

## 12. Window exercise and manual acceptance

A separate script exercised the real mapped Windows app with Canvas and widget events. It launched and played Small, Medium, and Large, selected and generated all four exact levels, used custom settings and both modes, flagged and unflagged, won and lost through chords, restarted, switched themes, resized, scrolled, retried an attempt failure, cancelled a live request, and closed during real background generation. At 100% Windows display scaling it captured both themes. A mapped integration test drove simulated 150% scaling, including larger cell hit targets and scrolling. Human playthroughs and changing Windows display settings on a physical display remain pending and are marked in the reusable checklist. [Checklist and recorded outcomes](PHASE_06_GUI_CHECKLIST.md)

## 13. Performance measurements

Measured on the same Windows Python 3.15.0 and Tcl/Tk 9.0.4 environment with mapped Tk windows. The viewport ran at approximately 96 DPI. Each rendering and generation case used seven trials. Initial board measures creation and Tk idle flush. Full redraw reuses items. Single-cell update times the renderer following a flag. Flood timing redraws the whole board opened by a zero-mine flood, excluding the engine reveal. Generation uses seed `0`, Any difficulty, and a center start. Times are in milliseconds. P95 is nearest rank. [Raw timing CSV](../benchmarks/phase_06_performance.csv)

| Metric | Small median / P95 | Medium median / P95 | Large median / P95 |
| --- | ---: | ---: | ---: |
| Initial board | 8.26 / 10.44 | 22.08 / 24.86 | 41.17 / 96.37 |
| Full redraw | 3.90 / 6.01 | 10.20 / 10.86 | 25.97 / 116.52 |
| Single-cell update | 0.21 / 0.30 | 0.25 / 0.27 | 0.31 / 1.23 |
| Whole-board flood rendering | 2.51 / 2.88 | 7.22 / 8.89 | 14.89 / 37.06 |
| Click handler through generating status | 0.26 / 0.85 | 0.33 / 0.35 | 0.43 / 0.47 |
| Verified generation core | 4.28 / 4.38 | 31.34 / 35.21 | 137.00 / 170.95 |
| Generation from input to GUI adoption | 11.48 / 35.84 | 53.41 / 57.19 | 193.88 / 215.28 |

Startup to the first Small frame took **92.11 ms median** and **192.25 ms P95** with preconfigured Tcl/Tk. A cold launcher run using bundled script extraction took **735.25 ms** from Python entry to the first frame.

For responsiveness, a timer scheduled every 20 ms continued firing during real generation. In the 16 Large Any intervals the median was **62.37 ms** and P95 **153.22 ms**. In the 12 Large Easy cancellation intervals the median was **65.26 ms** and P95 **201.36 ms**. Very short Small and Medium jobs often completed before the first heartbeat sample. During seven Large Easy cancellation runs, the callback scheduled for 100 ms arrived at **137.01 ms median** and **201.37 ms P95**. Once delivered, it returned the covered board to `READY` in **1.22 ms median** and **1.67 ms P95**, and the worker finished in **1.70 ms median** and **115.90 ms P95**. The measured outliers reflect that the CPU-bound thread and Tk still compete for execution time. The interface remains interactive during the search.

The initial timing pass found expensive initial control updates competing with solver startup. Publishing controls before idle dispatch and avoiding redundant Tk updates lowered the observed Large Any median heartbeat from roughly 132 ms in the preceding pass to 62 ms in the final run. No solver rules or generation proof gates changed to improve timings.

Run the harness with Tcl/Tk available to the interpreter:

```sh
python -m benchmarks.phase_06 --output phase_06_replay.csv
```

This Python installation supplies Tcl/Tk script ZIPs. The desktop launcher can use them automatically if Tk initialization cannot find the scripts. For the direct Tk benchmark and mapped tests, the measured setup pointed `TCL_LIBRARY` and `TK_LIBRARY` to the extracted `tcl_library` and `tk_library` folders. For this installation they came from the matching `libtcl*.zip` and `libtk*.zip` under `sys.base_prefix/tcl`.

## 14. Known limitations

- CPU-heavy generation can add short event-loop delays. The measured callback variance and cooperative worker exit times are reported above.
- Tcl/Tk availability and screen scaling depend on the Python installation and display environment. OS-level non-default display scaling and other desktop platforms were not exercised.
- Preferences are session-local. Optional play statistics describe the current game and are kept in memory.
- Difficulty notices describe measured generation yield, and the optional play statistics do not establish human difficulty.

## 15. Unresolved issues

Human playthroughs and OS-level 125% and 150% Windows scaling checks remain pending in the checklist. No implementation blocker was found on the tested graphical setup.

## 16. Deviations

No Phase 6 feature requirement was deferred. The environment-specific human checks above remain explicit. Tk and its bundled Tcl scripts were used without adding a third-party GUI dependency.

## 17. Phase completion assessment

The desktop implementation passes the automated and mapped-window acceptance criteria. It launches, plays all presets and both modes, preserves proof-gated acceptance and restart, reports failures and cancellation, and leaves the CLI compatible. The measured responsive generation and rendering results, pending human checklist, and unchanged prior artifacts are ready for review.

## 18. Recommended Phase 7 priorities

Build hints on restricted visible snapshots and the existing proof records. Keep player flags separate from verified mine facts. Integrate hint computation with the desktop request lifecycle so hints from a prior board or generation session cannot be displayed.

## 19. Git handoff

Branch `feature/phase-06-gui` is ready for review and an approved fast-forward merge. Proposed version `0.6.0`, tag `v0.6.0`, and commit message `feat: add responsive verified Minesweeper desktop`.

```powershell
git status --short --branch
git add -- README.md minesweeper/cli.py minesweeper/difficulty.py minesweeper/game.py minesweeper/generator.py minesweeper/solver_limits.py minesweeper/solver_session.py minesweeper/desktop
git add -- tests/test_desktop_session.py tests/test_desktop_tk.py benchmarks/phase_06.py benchmarks/phase_06_performance.csv reports/PHASE_06_GUI_CHECKLIST.md reports/PHASE_06_REPORT.md reports/screenshots/phase_06_light.png reports/screenshots/phase_06_dark.png
git diff --cached --check
git commit -m "feat: add responsive verified Minesweeper desktop"
git switch main
git merge --ff-only feature/phase-06-gui
git tag -a v0.6.0 -m "Phase 6 Minesweeper desktop"
```
