from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from threading import Thread
from time import perf_counter

from playwright.sync_api import sync_playwright

from web.bridge import Session
from web.build import build


class StaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


CASES = [
    {"size": "SMALL", "difficulty": "any", "position": [4, 4], "seed": 0},
    {"size": "MEDIUM", "difficulty": "any", "position": [8, 8], "seed": 0},
    {"size": "LARGE", "difficulty": "any", "position": [8, 8], "seed": 0},
    {"size": "SMALL", "difficulty": "normal", "position": [4, 4], "seed": 0},
]


def test_actual_browser_under_repository_subpath(tmp_path):
    site = tmp_path / "No_Guss_Minesweeper"
    build(site)
    (site / "test-host.html").write_text("<!doctype html><title>Worker test</title>", encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(StaticHandler, directory=tmp_path))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    root = f"http://127.0.0.1:{server.server_port}/No_Guss_Minesweeper/"
    try:
        with sync_playwright() as pw:
            channel = os.environ.get("WEB_DEMO_BROWSER", "msedge")
            browser = pw.chromium.launch(channel=None if channel == "chromium" else channel)
            context = browser.new_context()
            browser_version = browser.version
            requests = []
            context.on("request", lambda request: requests.append(request.url))
            page = context.new_page()
            page.goto(root + "test-host.html")
            measured = page.evaluate(
                """async cases => {
                  const {GameClient} = await import(new URL('client.js', location.href));
                  const client = new GameClient();
                  const started = performance.now();
                  const boot = await client.initialize();
                  const coldMs = performance.now() - started;
                  const fixture = await client.call('core_check');
                  const check = (condition, detail) => { if (!condition) throw new Error(detail); };
                  const withoutTiming = result => JSON.stringify(result, (k, v) =>
                    k.endsWith('_ms') ? undefined : v);
                  const runs = [];
                  for (let pass = 0; pass < 3; pass++) {
                    for (const params of cases) {
                      let posted, previous, maxGap = 0, ticks = 0;
                      const timer = setInterval(() => {
                        if (posted === undefined) return;
                        const now = performance.now();
                        maxGap = Math.max(maxGap, now - previous);
                        previous = now;
                        ticks++;
                      }, 10);
                      const begin = performance.now();
                      let result;
                      try {
                        result = await client.generate(params, () => { posted = previous = performance.now(); });
                      } finally {
                        clearInterval(timer);
                      }
                      check(result.proof === 'verified', JSON.stringify(result));
                      const {state, ...metrics} = result;
                      runs.push({pass, size: params.size, requested: params.difficulty, ...metrics,
                        wall_ms: performance.now() - begin, max_gap_ms: maxGap, ticks});
                    }
                  }
                  const state = await client.call('visible');
                  const stateBefore = withoutTiming(state);
                  const hint = await client.call('hint');
                  check(hint.status === 'verified' && hint.regions.length, 'Expected a live clue region');
                  const revealed = new Set(state.cells.flatMap((cell, index) =>
                    cell.state === 'REVEALED' ? [String([Math.floor(index / state.columns), index % state.columns])] : []));
                  check(hint.regions.flat().every(clue => revealed.has(String(clue))), 'Hint exposed a covered cell');
                  check(!('safe_cells' in hint) && !('mine_cells' in hint), 'Hint exposed a deduction answer');
                  check(withoutTiming(await client.call('visible')) === stateBefore, 'Hint mutated the board');
                  let cancelledAt, cancelOutcome;
                  try {
                    await client.generate({size:'LARGE', difficulty:'expert', position:[8,8], seed:0}, () => {
                      setTimeout(() => {
                        cancelledAt = performance.now();
                        client.cancel();
                      }, 25);
                    });
                  } catch (error) {
                    cancelOutcome = error.name;
                  }
                  check(cancelOutcome === 'AbortError', 'Long request was not cancelled');
                  const cancelMs = performance.now() - cancelledAt;
                  check(withoutTiming(await client.call('visible')) === stateBefore, 'Cancel modified committed state');
                  const timeout = await client.generate({...cases[0], max_seconds: 0});
                  check(timeout.status === 'EXECUTION_TIMEOUT', 'Core timeout did not return controlled status');
                  check(withoutTiming(await client.call('visible')) === stateBefore, 'Timeout modified committed state');
                  const exhausted = await client.generate({...cases[3], max_attempts: 1});
                  check(exhausted.status === 'ATTEMPT_LIMIT', 'Exact-tier failure degraded to another tier');
                  check(withoutTiming(await client.call('visible')) === stateBefore, 'Exhaustion modified committed state');
                  let invalid = false;
                  try { await client.call('reveal', {position: [-1, 0]}); }
                  catch (error) { invalid = Boolean(error.message); }
                  check(invalid, 'Invalid coordinates did not return an error');
                  const recoveryStart = performance.now();
                  const traditional = await client.generate({...cases[0], mode: 'traditional'});
                  const recoveryMs = performance.now() - recoveryStart;
                  check(traditional.proof === 'not_applicable', 'Traditional generation failed');
                  const initial = traditional.state;
                  // In this seeded fixture (4,7) is a clue with one adjacent mine at (4,8).
                  const position = [4, 8], target = 4 * initial.columns + 8;
                  const flagged = await client.call('flag', {position});
                  check(flagged.cells[target].state === 'FLAGGED', 'Flag was not applied');
                  check((await client.call('status')).flags === 1, 'Status did not expose the flag count');
                  check((await client.call('reveal', {position})).cells[target].state === 'FLAGGED', 'Reveal opened a flag');
                  const chorded = await client.call('chord', {position: [4, 7]});
                  check(chorded.cells[5 * initial.columns + 8].state === 'REVEALED', 'Chord did not open a safe neighbor');
                  check(withoutTiming(await client.call('restart')) === withoutTiming(initial), 'Restart changed the opening');
                  return {boot, coldMs, fixture, runs, hint, cancelMs, recoveryMs, timeout: timeout.status,
                    exactTierExhaustion: exhausted.status, traditionalState: initial, browser: navigator.userAgent};
                }""", CASES)
            page.close()
            page = context.new_page()
            page.goto(root + "diagnostics.html")
            page.get_by_text("Pyodide 314.0.8", exact=False).wait_for()
            page.get_by_role("button", name="Check proof fixture").click()
            page.locator("#result").get_by_text("bad_proof_rejected", exact=False).wait_for()
            page.get_by_label("Mode").select_option("traditional")
            page.get_by_role("button", name="Generate", exact=True).click()
            page.locator("#operation-status").get_by_text("ACCEPTED", exact=True).wait_for()
            assert page.locator("#board").inner_text() != "No board yet."
            assert not page.evaluate("crossOriginIsolated")
            browser.close()
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()

    assert measured["fixture"]["bad_proof_rejected"]
    assert measured["fixture"]["hint"]["regions"] == [[[0, 0]]]
    assert measured["fixture"]["global_hint"]["regions"] == [[[0, 1]], [[0, 5]]]
    assert any(run["ticks"] >= 3 for run in measured["runs"] if run["size"] == "LARGE")
    assert all(run["difficulty"] == "normal" for run in measured["runs"] if run["requested"] == "normal")
    assert all(url.startswith((root, "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/")) for url in requests)
    assert any(url.endswith(".wasm") for url in requests)
    assert any(url == root + "core.zip" for url in requests)
    native = []
    for params in CASES:
        start = perf_counter()
        result = Session().generate(params)
        assert result.pop("state")["cells"]
        assert result["proof"] == "verified"
        native.append({"size": params["size"], "requested": params["difficulty"],
                       "wall_ms": (perf_counter() - start) * 1000, **result})
    assert Session().generate({**CASES[0], "mode": "traditional"})["state"] == measured.pop("traditionalState")
    print(json.dumps({"browser_channel": channel, "browser_version": browser_version,
                      "native": native, "network_resources": sorted(set(requests)), **measured}, indent=2))
