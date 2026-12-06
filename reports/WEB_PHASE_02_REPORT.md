# Web Demo Phase 2 · Playable Minesweeper

## Human feedback and final scope

Manual testing confirmed that the main gameplay worked. The tester reported that selecting Flag mode did not consistently prevent a left-click from revealing a cell and that hints could be incorrect or misleading. The final desktop demo removes both controls, their event handlers and state, and hint-region styling and status messages. Mobile-specific compatibility is outside the acceptance scope. The page still adapts to a narrower browser window.

The **How to Play** section below the board explains the controls.

- Left-click a covered cell to reveal it.
- Right-click a covered or flagged cell to place or remove a flag. The board intercepts the browser context menu on cells.
- Left-click a revealed number to chord when the adjacent flag count matches that number. This reveals its unflagged neighbors.
- Use the arrow keys to move, Enter or Space to reveal or chord, and F to toggle a flag.

Verified and Traditional modes, all three sizes, exact logical difficulty in Verified mode, first-click safety, timers, mine counts, win and loss, restart, cancellation, and retry remain available. The playable page uses the published Python engine. Verified generation requires independent replay of the solution trace. The separate diagnostics page retains the reasoning-region inspector and proof fixtures, and the published Python hint system is unchanged.

![Revised desktop demo showing a Verified board and How to Play instructions](screenshots/web_phase_02_desktop.png)

## Updated functional verification

The revised player and the separate diagnostics passed in Microsoft Edge 158.0.4370.61 on Windows 11 x64 with the live pinned Pyodide runtime. The Python regression and bridge suite passed all 411 tests.

| Area | Result |
| --- | --- |
| Mouse and keyboard | Left-click revealed covered cells and chorded a revealed number. Right-click flagged and unflagged, and its context menu event was cancelled. Left-click on a flagged cell left it covered. Arrow navigation, Enter and F worked. |
| Removed controls | The Hint, Reveal and Flag buttons and highlight attributes were absent. Pressing H left the board unchanged and sent no worker request. No hint request was sent during the desktop game. The visible instructions matched the tested actions. |
| Game lifecycle | The browser completed a win and a loss. It also exercised safe openings and flood reveal, all three Verified sizes, Traditional mode, exact Normal retry, mine counts, timer start and stop, restart, cancellation, and runtime and generation failure recovery. |
| Independent proof | The browser diagnostics replayed 12 accepted verified fixtures and rejected an intentionally false deduction. A bridge test forced independent trace replay to fail, confirmed the candidate was rejected and verified that the previous game remained intact. |

## Known limitations

- Exact-tier generation can reach its existing time or attempt limit. Retry the same opening, choose another cell, or change settings.
- Runtime and replacement workers need the pinned Pyodide CDN assets. Startup failure offers a retry.
- Session state lives in the current tab. Refreshing ends the game.

## Local rebuild and launch

From the primary repository root, run these PowerShell commands. Stop the previous server first if port 8000 is in use.

```powershell
Set-Location .release/web-demo-worktree
$site = Join-Path '.release' ('web-demo-phase-02-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
python web/build.py (Join-Path $site 'No_Guss_Minesweeper')
python -m http.server 8000 --bind 127.0.0.1 --directory $site
```

Open <http://127.0.0.1:8000/No_Guss_Minesweeper/>. The development tools are at <http://127.0.0.1:8000/No_Guss_Minesweeper/diagnostics.html>. [Desktop controls and test commands](../web/README.md)

## Git status

Phase 1 remains committed as `f6193d3`. Phase 2 and its final adjustments are uncommitted on `feature/web-demo` in the existing web worktree. The changes are in the `web/` files, this report, and the updated desktop screenshot. The `main` branch and `v1.0.0` still point to `c07f836`. The demo is ready for desktop review before any Phase 3 or deployment work.

Recommended commit message is `feat: add a playable browser Minesweeper demo`. From the web worktree, inspect with `git status --short --branch` and `git diff --check`. After commit approval:

```powershell
git add -- web reports/WEB_PHASE_02_REPORT.md reports/screenshots/web_phase_02_desktop.png
git diff --cached --check
git commit -m "feat: add a playable browser Minesweeper demo"
```
