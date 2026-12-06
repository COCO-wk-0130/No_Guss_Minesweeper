# Web Demo Phase 3 · Validation and deployment

The v1.1.0 Web Demo is a public testing version for desktop browsers. Verified and Traditional gameplay use the existing Python engine with Pyodide 314.0.8. The player shows concise mouse and keyboard instructions. The Python desktop and terminal source remains available. The release carries no Windows executable assets.

## Release and deployment

- **Version** · v1.1.0
- **Website** · https://coco-wk-0130.github.io/No_Guss_Minesweeper/ (planned URL pending deployment verification)
- **Release** · Pending live browser verification
- **Deployment** · The workflow builds relevant changes pushed to `main` and also supports manual runs from `main`. It validates the site before upload. The build job has read-only contents access, and the deploy job uses Pages and OIDC permissions in the `github-pages` environment. [Workflow](../.github/workflows/web-demo-pages.yml) · [GitHub Pages documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)

## Verification

- The production artifact passed the build validator with 11 files at the site root and 22 core ZIP members checked against source. The MIT, Pyodide and CPython licenses and runtime notices are included. The artifact uses repository-relative project assets and the pinned upstream runtime. It excludes the diagnostic page, tests, reports and packaging files, and blocks diagnostic worker operations. Diagnostics remain available in local builds.
- The desktop preflight exercised safe openings, both modes, the board presets, exact-tier retry, flags and flag protection, chord, timer, mine counter, restart, win, loss, cancellation and runtime recovery. The bridge test for failed independent replay preserves the previous game. The Phase 2 commit is `b39b575`.
- The native, bridge and desktop browser suite passed, including the separately built development diagnostics. The production worker rejected a diagnostic operation. The source and artifact review found no credential patterns, absolute personal paths or screenshot metadata requiring removal.
- Public desktop browser verification is pending a successful workflow run.

## Known limitations

Exact logical tiers can reach the five-second or 100-attempt budget. Retry or select Any. Runtime startup requires access to jsDelivr, and games are held in the current tab. The public testing scope is desktop browser gameplay.
