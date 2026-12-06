# Web Demo Phase 3 · Validation and deployment

The v1.1.0 Web Demo is a public testing version for desktop browsers. Verified and Traditional gameplay use the existing Python engine with Pyodide 314.0.8. The player shows concise mouse and keyboard instructions. The Python desktop and terminal source remains available. The release carries no Windows executable assets.

## Release and deployment

- **Version** · v1.1.0
- **Website** · [Play online](https://coco-wk-0130.github.io/No_Guss_Minesweeper/). GitHub returned this HTTPS URL in its deployment result.
- **Release commit** · `9638d8c079ae6be6fe860263256392b98d8edc5b`
- **Annotated tag** · `v1.1.0` resolves to the exact deployed commit.
- **GitHub release** · [v1.1.0 Web Demo public testing](https://github.com/COCO-wk-0130/No_Guss_Minesweeper/releases/tag/v1.1.0) is published with zero uploaded assets.
- **Deployment** · Build and deploy both succeeded in [run 47603305098](https://github.com/COCO-wk-0130/No_Guss_Minesweeper/actions/runs/47603305098). The workflow builds relevant changes pushed to `main` and supports manual runs from `main`. The build job has read-only contents access, and the deploy job uses Pages and OIDC permissions in the `github-pages` environment. [Workflow](../.github/workflows/web-demo-pages.yml) · [GitHub Pages documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)

## Verification

- The production artifact passed the build validator with 11 files at the site root and 22 core ZIP members checked against source. The MIT, Pyodide and CPython licenses and runtime notices are included. The artifact uses repository-relative project assets and the pinned upstream runtime. It excludes the diagnostic page, tests, reports and packaging files, and blocks diagnostic worker operations. Diagnostics remain available in local builds.
- The desktop preflight exercised safe openings, both modes, the board presets, exact-tier retry, flags and flag protection, chord, timer, mine counter, restart, win, loss, cancellation and runtime recovery. The bridge test for failed independent replay preserves the previous game. The Phase 2 commit is `b39b575`.
- The native, bridge and desktop browser suite passed all 413 checks, including the separately built development diagnostics. The production worker rejected a diagnostic operation. The source and artifact review found no credential patterns, absolute personal paths or screenshot metadata requiring removal.
- A fresh Edge 158.0.4370.61 context opened the public site without authentication and loaded its JavaScript, worker, Python ZIP and pinned Wasm runtime. The browser reached ready without cross-origin isolation or page errors. Both modes generated from their real first clicks. Flagging, flagged-cell protection, unflagging, chording, Restart and New Game worked. The instructions were visible and the removed controls were absent.
- All live static files and ZIP member contents matched the corresponding release-commit files and generated production configuration byte for byte. The license URLs responded successfully. Diagnostic, test, report and packaging paths returned HTTP 404. [GitHub Pages artifact 15967942274](https://github.com/COCO-wk-0130/No_Guss_Minesweeper/actions/runs/47603305098/artifacts/15967942274)

## Known limitations

Exact logical tiers can reach the five-second or 100-attempt budget. Retry or select Any. Runtime startup requires access to jsDelivr, and games are held in the current tab. The public testing scope is desktop browser gameplay.

There are no remaining deployment blockers. The final deployment evidence was committed to `main` after publication. The release tag remains at the exact revision deployed and tested.
