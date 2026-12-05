# Desktop GUI Acceptance Checklist

Run `python -m minesweeper.desktop` from the repository root using a graphical Python installation. For each run, record the OS, Python and Tcl/Tk versions, Windows display scaling, screen resolution, and whether the steps used mouse and keyboard or a script. Record Pass, Fail, or Pending in the Manual result column.

The Phase 6 recorded run used mapped Windows Tk windows with Python 3.15.0 and Tcl/Tk 9.0.4 at approximately 96 DPI. Scripted checks sent widget and Canvas events to the running application. The manual column is reserved for a human follow-up.

| Check | Steps and expected result | Phase 6 window result | Manual result |
| --- | --- | --- | --- |
| Launch | Open the desktop launcher. Confirm a covered Small board, Any difficulty, and No-guess mode. | Pass. Launcher mapped a real root, including the bundled Tcl/Tk recovery path. | Pending |
| Small board | Reveal a center tile and play several cells. Wait for the Verified badge and confirm the clue and flag glyphs. | Pass. Seed 0 accepted, first click opened, flag toggled, mine count changed. | Pending |
| Medium board | Select Medium and reveal a first cell. Confirm the 16 × 16 grid and 40-mine counter. | Pass. Medium accepted and opened in a mapped Tk window. | Pending |
| Large board | Select Large and reveal a first cell. Confirm the 16 × 30 grid and 99-mine counter. Resize and scroll to a distant column. | Pass. Large Hard accepted and the board scrolled after resizing. | Pending |
| Logical difficulty | Choose Easy, Normal, Hard, and Expert in turn on Small. Confirm the verified badge identifies each exact category. Select Any and check the generic verified badge. | Pass. Each exact category generated and displayed the matching badge. Any showed the generic badge. | Pending |
| Warnings | Select Large with Easy, Normal, Hard, and Expert. Check that each relevant notice appears and the selection remains available. | Pass in settings/controller tests. The Large Hard notice appears in the dark screenshot. | Pending |
| Traditional mode | Switch to Traditional. Check that the exact difficulty selector is disabled, that left-click opens the board directly, and that the badge identifies traditional play. | Pass. Played a custom traditional board and exercised its chords. | Pending |
| Custom settings | Open Custom, enter a valid width, height, mine count, and seed, and apply. Try an invalid mine count or dimensions and look for a validation message. | Valid 3 × 3 with 3 mines applied in the window. Invalid inputs passed controller tests. Invalid dialog message pending human review. | Pending |
| Flags and mine counter | Right-click a covered square twice. Check the flag glyph and the counter on both operations. | Pass. Both events and counter updates observed. | Pending |
| Chord with correct flags | Open a clue, flag its actual adjacent mines, then click the clue. Covered unflagged neighbors should open. | Pass. Correct chord won a traditional fixture. | Pending |
| Chord with incorrect flags | Make the number of adjacent flags match the clue using the wrong squares, then chord. A mine can explode. Check other mines and wrong flags. | Pass. Actual loss, exploded glyph, remaining mines, and wrong flags observed. | Pending |
| Win and loss | Finish a board and lose a separate one. Confirm action feedback and blocked gameplay after each ending. | Pass. Both terminal states observed; terminal mutation guards passed automated tests. | Pending |
| Timer | Watch the display during generation, after the playable board appears, and after a terminal state. Restart and confirm it resets. | Pass in fake-clock tests and mapped restart/win coverage. Manual visual timing pending. | Pending |
| Restart | Reveal and flag extra cells, then restart. Check the seed and the original revealed and flagged squares. | Pass. Restart returned to the original flags and first reveal in the window. The engine layout identity was tested separately. | Pending |
| New Game | Choose New Game during play and verify the board is covered and the timer is cleared. | Pass in controller tests; board resets also occurred when changing window settings. Button-specific human check pending. | Pending |
| Cancel generation | Request Large Easy, reveal a cell, and cancel once attempts start. Check that the covered board stays available for retry. | Pass. Cancelled real generation after it reported progress. Worker stopped and the board stayed unrevealed. | Pending |
| Retry failed generation | Try a 1 × 3 one-mine board at the center with one allowed attempt. Read the failure, then retry at an end cell. | Pass. Actual failure left a covered board and the retry immediately won. | Pending |
| Themes | Use Settings to switch light and dark while a board is open. Confirm clues, flags, controls, and status remain legible. | Pass. Both themes were captured and the same game remained active during the themed integration test. | Pending |
| Resize and scrolling | Resize the window while a large board is open. Use the scrollbars and check a cell responds at the new viewport offset. | Pass. The mapped large board resized and scrolled. Cell-offset conversion and event routing passed automated tests. | Pending |
| Close during generation | Start a verified search and close the window before it finishes. Check that the window closes and the worker exits. | Pass. Closed a live Tk window during a real verified request and observed the worker finish after cooperative cancellation. | Pending |
| Windows display scaling | Try Windows display scaling at 100%, 125%, and 150%. Relaunch at each setting and check text, hit targets, sizing, and scroll behavior. | Mapped 100% and simulated 150% through the Tk interpreter, including cell interaction, resize, and scrolling. OS-level 125% and 150% checks pending. | Pending |

[Light theme capture](screenshots/phase_06_light.png) · [Dark theme capture](screenshots/phase_06_dark.png)

## Phase 7 hint checks

The scripted column records mapped Tk exercise on Windows with Python 3.15.0 and Tcl/Tk 9.0.4. The human column is for manual play on a physical display.

| Check | Steps and expected result | Phase 7 scripted result | Human result |
| --- | --- | --- | --- |
| Availability | Check Hint while the grid is covered, during generation, during play, and after the game finishes. | Pass. Mapped covered, active, and won states plus automated generation and loss gates. | Pending |
| Progressive levels | Request a hint and advance twice. Check clue outlines and dotted cells, then the explanation, then the ✓ and × answer marks. Inspect the cells to confirm the same deduction persists. | Pass. Mapped advanced cases and keyboard-driven BASIC case. Closures, marker types, and cell state checked by tests. | Pending |
| BASIC | Open the left end of a 1 × 5 board with a mine in the second cell. Open the third cell, flag cells two and four, then request a hint. The clue on the left proves the first mine. The middle clue then proves that the fourth cell is safe. | Pass. Both facts and the prerequisite are displayed at answer level. | Pending |
| SUBSET | Open the center of the 5 × 5 fixture with mines at (1, 1), (1, 3), (1, 5), (3, 1), and (5, 2). Flag (5, 2) and advance through the hint. | Pass. Shows the shared group and residual mine count. | Pending |
| CSP | Open the center of the 5 × 5 fixture with mines at (1, 3), (1, 4), (2, 1), (2, 5), and (3, 1). Flag (2, 1), (2, 5), and (3, 1). | Pass. Shows the compatible assignments and rules out the opposite values on the marked targets. | Pending |
| GLOBAL | Open the center of a 5 × 5, five-mine Traditional board with seed 31. Flag (1, 1), (1, 2), (2, 5), and (5, 2). Open (1, 3), (1, 4), (1, 5), and (4, 1). | Pass. Shows regional mine totals and the effect of the total mine count. | Pending |
| Incorrect flags | In the BASIC example, keep the flag on the fourth cell at level 3. Check the safe symbol and unflag instruction. | Pass. The user flag stays in place. Tests also cover a contradiction that does not identify either flag as wrong. | Pending |
| Traditional ambiguity | Open the center of a 1 × 3 Traditional board with one mine. Request a hint. | Pass. Complete reasoning reports that no guaranteed move exists and displays no answer marks. | Pending |
| Dismissal and keyboard | Press H to request and advance the hint. Use Escape to dismiss. Try the Dismiss Hint button and return focus to the board. | Pass. Mapped keyboard and button checks. | Pending |
| State changes during calculation | Change a flag while the hint is pending. Wait for the earlier reply. | Pass. Scripted worker cancellation and a mapped benchmark with a deliberately delayed valid proof. No stale overlay appears. | Pending |
| Restart and new game | Restart with an answer visible and start a new game with a hint pending. | Pass. Mapped restart cleared the answer. Controller tests rejected the pending reply after a new game. | Pending |
| Light and dark themes | Open a hint, switch themes, and check that marks, text, and the current level are visible in both. | Pass. Mapped overlay colors and panel styling changed while the same conclusion stayed active. | Pending |
| Close with a hint pending | Close the window while a worker is calculating a hint. | Pass. Scripted mapped window close signaled cancellation and the worker exited. | Pending |

Fixture coordinates above use one-based row and column numbering. The test suite constructs fixed layouts for the scripted BASIC, SUBSET, and CSP examples. Physical display scaling and all human hint checks remain pending.

## Phase 8D responsiveness and hint checks

Mapped Windows runs used a 2560 × 1440 desktop at approximately 96 DPI. The recorded trials and acceptance tests drove the mapped Tk application using scripted inputs.

| Check | Scripted result | Human result |
| --- | --- | --- |
| Small, Medium and Large | Verified ANY starts mapped and opened the requested first cell. Large NORMAL, HARD and EXPERT accepted, and Large EASY showed an attempt-limit message on the fixed workload. | Pending |
| Generation cancel and retry | Cancel before idle dispatch left the board covered and allowed a verified retry. Live cancellation kept the board covered, and repeated narrow-board failures returned to the ready state. | Pending |
| Three hint levels and new actions | BASIC, SUBSET, CSP and GLOBAL exercised. The same proof persisted through all levels, and highlight/explain reused Canvas items when geometry matched. Answer marks appeared at the last level. | Pending |
| Flag feedback | Mapped checks distinguished existing-flag confirmation, an individually proved incorrect flag and a collective clash. The collective message had no answer marks. | Pending |
| Traditional ambiguity | The one-mine custom board reported no guaranteed move and displayed no answer marks. | Pending |
| Restart and new game | Restart preserved the opening and original layout. Restart and New Game cleared earlier hint and loss marks. | Pending |
| Theme, keyboard, resize and scrolling | Light and dark overlays repainted, H and Escape worked, and mapped Large and custom boards exercised resize and scrolling. A test changed Tk scaling inside the interpreter. | Pending |
| Close during active work | Measured live generation close and worker exit. Controlled Tk tests closed the window during hint inference and independent verification and confirmed cooperative worker exit. | Pending |

Physical OS scaling, human readability and perceived input responsiveness remain pending. [Phase 8D report](PHASE_08D_GUI_OPTIMIZATION_REPORT.md)

## Phase 8E human acceptance checklist

Run from the project root with `python -m minesweeper.desktop`. Record Windows version, Python and Tcl/Tk version, **physical OS scaling**, and the board size, mode, tier, seed and first click for any issue. Use the scripted seed and coordinates in the earlier tables for repeatable failures and hint examples.

| Check | Procedure | Human result |
| --- | --- | --- |
| Presets, modes and logical tiers | Start Small, Medium and Large in No-guess ANY, then select an exact tier and confirm its verified badge. Switch to Traditional and confirm the board opens directly and exact-tier selection is disabled. | Pending |
| Failure, retry and cancellation | Start Large EASY or EXPERT. Watch the attempt status, cancel during a long request and retry. For repeatable failure use a custom 1 × 3 one-mine board with one attempt, click the center, then retry at an end. | Pending |
| Hint progression and usefulness | Request Highlight, Explain and Show Answer. Check that they discuss the same clues and action. Exercise a new safe reveal, a new mine flag and an existing flag confirmation. Note explanations you cannot follow. | Pending |
| Incorrect and conflicting flags | Use the Phase 7 BASIC fixture to see a proven safe flag, then remove it manually. Check that a collective contradiction asks you to review flags without selecting one. | Pending |
| Input, flags, chording and restart | Reveal and flag by mouse and keyboard, chord a numbered clue with the correct flags, and try H and Escape. Restart and confirm the same opening and seed. Start a new game and confirm the board resets. | Pending |
| Theme, resize and scrolling | Repeat play and hint actions in Light and Dark. Resize the window and scroll a large custom board in both directions. Check that the selected cell and overlays track the viewport. | Pending |
| Physical Windows scaling | Relaunch at 100%, 125% and 150% OS scaling. Check text, hit targets, keyboard focus, scrollbars and all three hint levels at each setting. | Pending |

Phase 8E scripted testing used mapped Windows sessions on three Python runtimes, including the 30-trial GUI benchmark and controlled lifecycle exercises. The human column records only human testing. [Phase 8E validation](PHASE_08E_VALIDATION_REPORT.md)
