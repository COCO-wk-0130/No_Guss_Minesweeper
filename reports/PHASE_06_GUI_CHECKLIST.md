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
