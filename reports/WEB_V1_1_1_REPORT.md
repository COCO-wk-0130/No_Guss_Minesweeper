# Web Demo v1.1.1 · Board auto-fit

The human testing screenshot showed horizontal clipping with room on both sides. Applying the released v1.1.0 stylesheet in a local Edge build at 2560 × 1265 reproduced it. The application measured 1076 CSS pixels wide, with a 778-pixel board scroll area. A Large board at the preferred 40-pixel cell size spans 1258 pixels including gaps. Only 18 columns and part of the 19th were visible.

The Large layout now expands the shell to 1680 pixels when the viewport has room. The settings panel stays at 236 pixels, and Small and Medium use the more compact shell. The board keeps its preferred 40-pixel squares whenever the remaining width and height accommodate them. It shrinks toward a 22-pixel minimum on tighter viewports, scaling numbers and symbols with the cells. The browser recalculates the layout from the rendered board area's dimensions, including the space the surrounding controls and padding take up. [CSS container units](https://developer.mozilla.org/en-US/docs/Web/CSS/Guides/Containment/Container_queries#container_query_length_units)

## Desktop verification

All three presets fit without a page or board scrollbar at each listed viewport in Edge 158, Playwright Firefox 159, and Playwright WebKit 27.2. These are browser CSS viewport dimensions. The table shows the measured Edge cell widths and heights in CSS pixels.

| Viewport | Small | Medium | Large |
| --- | ---: | ---: | ---: |
| 1280 × 720 | 40.00 | 22.42 | 22.42 |
| 1366 × 768 | 40.00 | 25.42 | 25.42 |
| 1920 × 1080 | 40.00 | 40.00 | 40.00 |
| 2560 × 1440 | 40.00 | 40.00 | 40.00 |
| 2560 × 1265 | 40.00 | 40.00 | 40.00 |

At 2560 × 1265 the corrected application measured 1596 pixels wide, with a 1298-pixel board scroll area. The 1258 × 670 board ran from viewport coordinates (778, 341.63) to (2036, 1011.63). All 480 cells were fully visible, and the board had zero overflow on either axis.

The browser test switches through each preset and checks square dimensions, symbol scaling, and the board bounds against both the viewport and its scroll area. It resizes an active Large game through all five viewports, compares the visible state and focused tile, confirms there is no new generation request, and flags and reveals using mouse coordinates after resizing. The full Python and browser regression suite passed all 414 checks with Edge. The separate Firefox and WebKit checks passed.

At 900 × 520 the Large board uses its 22 CSS pixel minimum cell size and scrolls. The minimum Large grid needs 718 × 382 CSS pixels inside the board area, before surrounding controls and padding. Use a viewport of at least 1280 × 720 for the tested desktop experience. Higher browser zoom or larger text can reduce the available area.

[Large board before the first move at 2560 × 1265](screenshots/web_v1.1.1_large_2560x1265.png) · [Active game at 1280 × 720](screenshots/web_v1.1.1_large_1280x720.png) · [Same game after resizing to 1920 × 1080](screenshots/web_v1.1.1_large_1920x1080.png)

## Local acceptance

The project owner manually tested the revised desktop layout locally and confirmed that the Large board visibility issue was resolved. Public v1.1.1 release was approved after this check.

From the primary repository root, build a fresh preview and serve it on port 8001.

```powershell
Set-Location .release/web-demo-worktree
$site = Join-Path '.release' ('web-demo-v111-wide-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
python web/build.py --production (Join-Path $site 'No_Guss_Minesweeper')
python web/build.py --verify-production (Join-Path $site 'No_Guss_Minesweeper')
python -m http.server 8001 --bind 127.0.0.1 --directory $site
```

Open <http://127.0.0.1:8001/No_Guss_Minesweeper/>. With the browser window wide, select Large and check that all 30 columns and 16 rows are visible at the normal cell size. Generate a board, place a flag, then narrow and widen the window. Confirm the same flag and clues remain and reveal another cell. Select Small or Medium and choose New Game to check the more compact layout.

## Release verification

The final targeted Edge and bridge regression run passed all nine checks. The production validator verified all 11 deployment files and 22 core archive entries. The staged review covered the nine intended source, test, and report files, including screenshot metadata. The Python core and Pages workflow match the pre-patch revision.

- **Deployed revision** · `76c1074add667df162140dc00ca3a9c9075f941c`
- **Workflow** · Build and deploy succeeded. [Pages run 47605890480](https://github.com/COCO-wk-0130/No_Guss_Minesweeper/actions/runs/47605890480)
- **Website** · [No-Guess Minesweeper](https://coco-wk-0130.github.io/No_Guss_Minesweeper/)
- **Release** · [v1.1.1 — Desktop Board Layout Fix](https://github.com/COCO-wk-0130/No_Guss_Minesweeper/releases/tag/v1.1.1) was published after the live check. The annotated `v1.1.1` tag resolves to the deployed revision. The release has zero uploaded assets.

A fresh Edge 158.0.4370.61 session confirmed that the public site serves the exact release revision. Small and Medium kept the compact shell. All 480 Large cells fit without scrolling at all five viewports in the table, with 40-pixel cells at 1920 × 1080 and both 2560-pixel-wide viewports. Public resizing preserved the active board and tile focus. Reveal, flag, unflag, flagged-cell protection, chord, Restart and New Game worked. Both game modes loaded without page errors. The public assets and Python ZIP members matched the release commit and production configuration.

Very narrow or short windows can still require board scrolling at the 22 CSS pixel minimum. The browser needs access to jsDelivr to load Pyodide, and exact-tier generation can still reach its existing budget.
