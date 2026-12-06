# No-Guess Minesweeper web demo

## Run locally

From the root of the `feature/web-demo` checkout, run these PowerShell commands. Each build uses a fresh timestamped directory. If a server is already running on port 8000, stop it before restarting.

```powershell
$site = Join-Path '.release' ('web-demo-phase-02-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
python web/build.py (Join-Path $site 'No_Guss_Minesweeper')
python -m http.server 8000 --bind 127.0.0.1 --directory $site
```

Open <http://127.0.0.1:8000/No_Guss_Minesweeper/>. Players need a browser with Web Workers and WebAssembly and HTTPS access to the pinned Pyodide CDN for runtime initialization. Python is required on the machine that builds or serves the files with the commands above. The statically served demo uses repository-relative URLs and requires no server-side game service.

## Play

The defaults are **Verified No-Guess**, **Small**, and **Any** logical difficulty. Choose **Traditional** for ordinary first-click-safe play, which can require guessing. Both modes offer Small (9 × 9, 10 mines), Medium (16 × 16, 40 mines), and Large (16 × 30, 99 mines). Verified mode accepts a board only after its logical solution trace is independently replayed. Easy, Normal, Hard, and Expert request an exact reasoning tier. Logical difficulty describes the reasoning required and can be selected independently of board size.

1. Choose a covered cell to generate the board and make your first reveal. Flags are available once the board opens.
2. Reveal all safe cells to win. The mine counter is total mines minus placed flags. The timer starts on the successful first reveal and stops when the game ends.
3. **New Game** prepares a fresh board using the selected settings. **Restart** replays the original opening on the same layout, with the timer reset. Changes to settings during play apply when you select **New Game**.
4. **Cancel** stops pending generation. **Retry** uses the same settings and first cell. You can also choose another cell, change settings, or resume the previous game when available.

| Input | Reveal and chord | Flag and unflag |
| --- | --- | --- |
| Mouse | Left-click a covered cell to reveal. Left-click a revealed number to reveal its unflagged neighbors when the adjacent flag count matches that number. | Right-click a covered or flagged cell. |
| Keyboard | Tab to the board. Use arrow keys to move, then Enter or Space to reveal or chord. | Press F on a covered or flagged cell. |

The demo is scoped to desktop browser gameplay. Exact-tier generation can reach its attempt or time limit. You can retry or change settings. Sessions live in the current tab, and refreshing ends the session. [Phase 2 report](../reports/WEB_PHASE_02_REPORT.md)

## Diagnostics and tests

Open <http://127.0.0.1:8000/No_Guss_Minesweeper/diagnostics.html> for the Phase 1 compatibility tools. Coordinates in the diagnostic form start at 1. It includes a fixed proof fixture, visible-board output, solver-region inspection, and internal timings. [Runtime notices](THIRD_PARTY_NOTICES.md)

In a Python development environment with pytest and Playwright installed, run:

```powershell
python -m pytest web/tests/test_bridge.py
python -m pytest -s web/tests/test_browser.py web/tests/test_playable.py
```

The end-to-end checks use locally installed Microsoft Edge by default and run a temporary loopback server. For Playwright Chromium, install it with `python -m playwright install chromium` and set `$env:WEB_DEMO_BROWSER = 'chromium'`. For Firefox or WebKit, install the relevant Playwright browser and set `WEB_DEMO_BROWSER` to `firefox` or `webkit`, then run `python -m pytest -s web/tests/test_playable.py`. To save the desktop screenshot during the Edge run, set `$env:WEB_DEMO_SCREENSHOTS = 'reports/screenshots'`.
