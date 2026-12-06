# Web Demo Phase 1 — Compatibility and feasibility

**Phase 1 passed on the tested Windows and Edge configuration.** The diagnostic page runs the unmodified v1.0.0 Python core in a browser worker. Traditional and verified generation, independent proof replay, game operations and solver-region diagnostics passed. The page is a local development tool for the short-term web path. [Launch instructions](../web/README.md)

## Architecture and compatibility

`feature/web-demo` starts at the published commit `c07f836113ecd75820a995c9455941e36596dca9`. The primary Windows-packaging checkout and its two local reports were preserved. The pre-existing web-demo branch pointed at the packaging commit and was preserved as `archive/web-demo-packaging-baseline`. The new branch is checked out in `.release/web-demo-worktree` from the primary workspace.

`web/build.py` builds a static directory and generates a 39 KB ZIP directly from the checkout's Python source. It includes the bridge, project license and top-level Python core modules. The build excludes the terminal launcher, desktop package and three-stage hint modules. The browser loads the ZIP into Pyodide's in-memory filesystem. Vanilla JavaScript sends operation names, parameters and IDs to a module Web Worker using JSON-safe data. The bridge returns player-visible cells and diagnostics. Native source remains the single implementation of the board rules, generator, difficulty classifier, solver and verifier.

Pyodide `314.0.8` is pinned and shipped with CPython 3.14.2. The core uses ordinary standard-library dataclasses, enums, collections, seeded random generation and monotonic timing. Browser generation worked with both a fixed seed and the runtime's system random source. The Python computation uses in-memory game state and the existing cooperative generation and proof limits. Tkinter, desktop worker threads and terminal I/O remain in their native entry points. The browser integration requires no Python threads or multiprocessing. Component and global reasoning can allocate significant search data. Existing work limits and the diagnostic presets bound the cases exercised here. Peak browser memory was outside the measured scope. [Pyodide release](https://github.com/pyodide/pyodide/releases/tag/314.0.8) · [Pyodide worker documentation](https://pyodide.org/en/stable/usage/webworker.html)

The committed game stays in one worker. With a committed game present, a new generation uses a separate candidate worker. Only an independently replay-verified success replaces the committed worker. Failure and cancellation discard the candidate. Termination stops pending WebAssembly work even when Python is busy. Request IDs, worker identity and the page's generation counter prevent a discarded result from updating a newer game. A worker has a 45-second initialization watchdog and a 25-second operation watchdog. The default core generation budget remains five seconds and 100 attempts. The browser uses ordinary workers without cross-origin isolation.

For a live hint, the bridge takes a detached visible snapshot, clears unproven flag assumptions, requests one solver analysis round and independently checks its first deduction. It returns revealed clue coordinates, grouped by frontier for global reasoning, with board scope for mine-total deductions. The response omits hidden coordinates and the proven action. Covered cells expose no hidden clue count. Unverified, ambiguous and terminal snapshots provide no highlight. The live hint leaves the game state untouched.

## Functional verification

| Area | Method and key edge case | Result |
| --- | --- | --- |
| Initialization and serialization | Real Edge loaded the application, module worker, Wasm, stdlib and core ZIP at a repository subpath. Structured round trips used nested visible cells and both coordinates. | Passed |
| Game rules | Browser generated a first-click-safe Traditional board, toggled a flag, rejected revealing a flag, chorded a known safe neighbor and restarted the same opening. A native fixed layout also covered a win and loss. | Passed |
| Verified boards and difficulty | Three trials each on Small, Medium and Large ANY and Small exact Normal. Each accepted trace was independently replayed. Small Normal with a one-attempt budget returned ATTEMPT_LIMIT. | Passed |
| Solver and proof checker | Fixed visible fixtures verified a BASIC deduction, rejected a deliberately false proof and verified a GLOBAL deduction across two disconnected clue regions in Edge. | Passed |
| Hint boundary | Browser inspected a live region and compared the game's snapshot before and after. Native fixtures tested an ambiguous visible state with identical clues from two different layouts and an unproven flag. | Passed |
| Responsiveness and cancellation | Measured main-thread timer activity while the worker processed Large boards. Cancelled a posted Large Expert request and compared the full previous state before and after cancellation. | Passed |
| Errors and recovery | Invalid coordinates returned a controlled error. Zero time budget returned EXECUTION_TIMEOUT. Both time and attempt failure preserved the committed game. A subsequent Traditional request succeeded. | Passed |
| Native regression | Full existing Python suite with mapped Tk on CPython 3.13.15, plus focused bridge checks. Engine, terminal and desktop sources match the published baseline. | Passed |

The browser harness prints timing observations and checks network requests. It uses a temporary static server and a real browser without fetching replacement runtime files through test interception. [Browser test](../web/tests/test_browser.py) · [Focused bridge tests](../web/tests/test_bridge.py)

## Measured performance

Edge `158.0.4370.61` ran headless on a Windows 11 x64 build 26300 host with an Intel Core i7-14700 and 28 logical processors. Browser conditions were a fresh context, loopback HTTP for project files, live jsDelivr HTTPS for the unmodified runtime and ordinary browser caching thereafter. Native comparison used CPython 3.15.0 on the same host. Times are milliseconds. Browser rows are medians of three fixed-seed trials. Native wall time is one same-input observation per case.

| Board and tier | Attempts | Browser generation | Solver | Candidate verification | Extra replay | Browser worker | Browser round trip | Native wall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Small ANY | 1 | 5.4 | 3.7 | 1.0 | 0.9 | 6.6 | 977.8 | 8.2 |
| Medium ANY | 1 | 36.9 | 29.8 | 5.9 | 5.9 | 43.4 | 1,014.5 | 22.9 |
| Large ANY | 3 | 114.9 | 93.5 | 18.2 | 18.8 | 134.7 | 1,100.1 | 75.7 |
| Small NORMAL | 11 | 26.5 | 20.5 | 1.3 | 1.2 | 27.9 | 997.8 | 15.5 |

Initial readiness took **1,587.9 ms**, including 1,511.5 ms for Pyodide loading, 3.9 ms for the core download and 63.1 ms to unpack and import the Python modules. Generation includes the core's internal verification. Worker time also includes the additional replay and serialization. Full round trips generally include startup of a new candidate worker to preserve cancellation isolation. A ready idle worker handles the first request without that replacement cost.

Large runs recorded 13–14 main-thread timer callbacks during solver work, with a longest observed callback gap of 10.9 ms at a 10 ms target interval. This is an event-loop sample, rather than a rendering benchmark. The live hint's solver and proof steps took 0.2 ms and 0.1 ms. Cancellation settled in 0.1 ms from the cancellation call, after it was scheduled 25 ms after posting work. Recovery to a Traditional board took 960.3 ms with replacement startup. These observations characterize this desktop test environment.

## Distribution and licensing

The actual browser run used `/No_Guss_Minesweeper/` and loaded all project files relative to that path. Runtime traffic consisted of Pyodide's pinned ES modules, Wasm, lockfile and standard-library ZIP. Wasm loaded with cross-origin isolation disabled. A future GitHub Pages workflow can run the static builder and upload its output directory as the Pages artifact. Pages setup and live hosting are outside Phase 1. [GitHub Pages project paths](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) · [Static artifact workflow](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)

The site and core ZIP retain the project's MIT license. The site includes the original Pyodide MPL-2.0 and CPython license texts and links to the exact Pyodide source and Emscripten terms. The diagnostic page requests the unmodified upstream runtime from the CDN and loads no additional wheels. The reviewed architecture has no identified distribution blocker. Self-hosting the runtime later would require carrying its upstream terms and checking the exact files selected. [Runtime notices](../web/THIRD_PARTY_NOTICES.md)

## Deliverables and Phase 2 readiness

- `web/index.html`, `style.css` and `app.js` provide the diagnostic page. `client.js` handles the request lifecycle and `worker.js` loads and calls Pyodide.
- `web/bridge.py` adapts the Python game, proof and solver APIs. `web/build.py` makes the static directory. `web/README.md` documents local launch and tests.
- `web/tests/` covers targeted bridge behavior and actual browser execution. `web/*LICENSE.txt` and `web/THIRD_PARTY_NOTICES.md` provide runtime terms and source references.

**Ready for Phase 2 development.** The main observed delay is replacement-worker startup. The two-worker approach may increase peak memory on constrained devices. Exact-tier cases can still exhaust their budget. Firefox, Safari, mobile performance, long sessions and an actual Pages deployment remain unverified. The proposed next phase can implement board interactions and visual clue-region highlighting, then measure worker startup and memory on slower hardware before optimizing.

Recommended commit message `feat: validate the Python core in a Pyodide web worker`.
