# Web Demo diagnostics

From the root of the web-demo checkout, build a fresh static site and serve its parent directory.

```powershell
python web/build.py .release/web-site/No_Guss_Minesweeper
python -m http.server 8000 --bind 127.0.0.1 --directory .release/web-site
```

Open <http://127.0.0.1:8000/No_Guss_Minesweeper/> in a browser. Python runs only in the Web Worker. The browser needs HTTPS access to the pinned Pyodide CDN assets. The launch command uses developer Python for the local static server. Players only need a browser.

Wait for the runtime status, choose a board and its first-click coordinates, and select **Generate**. The same one-based coordinates drive the board actions. **Check proof fixture** verifies one fixed deduction and rejects a deliberately false claim. **Inspect reasoning region** returns revealed clue positions as zero-based coordinate pairs.

The destination is disposable. Choose a fresh output directory when rebuilding. For a future GitHub Pages workflow use the generated project directory as the static artifact root. All project assets and worker URLs are repository-relative. The only external runtime requests are the upstream Pyodide files. [Runtime notices](THIRD_PARTY_NOTICES.md)

## Development verification

Run the Python bridge checks with `python -m pytest web/tests/test_bridge.py`. For the end-to-end browser check, install Playwright in a development virtual environment and run `python -m pytest -s web/tests/test_browser.py`. The browser test uses installed Edge by default. Set `WEB_DEMO_BROWSER=chromium` to use Playwright's Chromium instead. Browser tests run a temporary loopback static server under a repository subpath and print timing observations.
