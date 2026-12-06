# Web Demo v1.1.2 · Board cell gaps

Cells now meet edge to edge. The board has zero row and column gaps, and square cells use the existing borders and inset effects to stay distinct. The rendered board area cancels the browser's context-menu event, including its padding. Right-clicking a tile toggles that tile's flag. Right-clicking the frame changes no cell. The browser menu remains available outside the board.

## Before and after

Both captures show the same seeded Large board and flag in Edge at a 1920 × 1080 browser viewport.

- [Before · v1.1.1 with 2 px gaps](screenshots/web_v1.1.2_before.png)
- [After · v1.1.2 with no gaps](screenshots/web_v1.1.2_after.png)

At the preferred 40 px cell size, the Large grid changed from 1258 × 670 to 1200 × 640 CSS pixels. A real right-click between cells in v1.1.1 reached no tile and left the context-menu event uncancelled. At the corresponding seam in the patch, the event reached one tile, cancelled the menu, and toggled its flag.

## Focused verification

- Real right-clicks at a cell center, horizontal and vertical edges, and a four-cell corner each sent exactly one flag operation. The board snapshot showed only the clicked cell changed. A second click unflagged it. Frame clicks suppressed the menu without sending an operation, and a click outside the board left the menu event uncancelled.
- The desktop play test confirmed left-click reveal, chord, and flagged-cell protection, plus normal play and recovery. An active Large game retained its visible state and focused tile through resizing.
- Edge 158, Playwright Firefox 159, and Playwright WebKit 27.2 passed the boundary and auto-fit checks. Edge also passed the gameplay and bridge regressions. The production validator checked all 11 deployment files and 22 core ZIP entries.

All three presets fit without board scrolling at every listed desktop viewport. The table shows Edge measurements in CSS pixels.

| Viewport | Small cell | Medium cell | Large cell |
| --- | ---: | ---: | ---: |
| 1280 × 720 | 40.00 | 24.30 | 24.30 |
| 1366 × 768 | 40.00 | 27.30 | 27.30 |
| 1920 × 1080 | 40.00 | 40.00 | 40.00 |
| 2560 × 1265 | 40.00 | 40.00 | 40.00 |
| 2560 × 1440 | 40.00 | 40.00 | 40.00 |

The minimum cell size is still 22 CSS pixels. Very short or narrow windows can scroll at that minimum.

## Local manual testing

The project owner manually tested the revised layout and right-click behavior locally, confirmed both worked correctly, and approved public release.

From the primary repository root, build a fresh preview and serve it on port 8002.

```powershell
Set-Location .release/web-demo-worktree
$site = Join-Path '.release' ('web-demo-v112-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
python web/build.py --production (Join-Path $site 'No_Guss_Minesweeper')
python web/build.py --verify-production (Join-Path $site 'No_Guss_Minesweeper')
python -m http.server 8002 --bind 127.0.0.1 --directory $site
```

Open <http://127.0.0.1:8002/No_Guss_Minesweeper/>. Start a Large game and right-click a covered cell near its edges and corners. Check that one flag toggles and the board menu stays closed. Right-click the frame and then outside the board to compare menu behavior. Resize the browser and verify that your flags and revealed cells stay in place.

## Release verification

The final targeted Edge and bridge suite passed all 10 checks, and the production build validated all 11 deployment files and 22 core ZIP members. The public deployment and browser validation are pending.
