"""Drive the real static player UI and Python worker under a repository subpath."""

from collections import Counter
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
from random import Random
from threading import Thread
from time import perf_counter

import pytest
from playwright.sync_api import expect, sync_playwright

from minesweeper.board import Board, BoardPreset
from web.bridge import Session
from web.build import build, verify_production
from web.tests.test_browser import StaticHandler


PHASE = "#status"
OPENING = (4, 4)
SMALL = BoardPreset.SMALL.config
SEED_GENERATION = """
  const post = Worker.prototype.postMessage;
  window.generationRequests = [];
  window.operations = [];
  Worker.prototype.postMessage = function(message, ...args) {
    window.operations.push(message.operation);
    if (message.operation === "generate") {
      window.generationRequests.push(message.data);
      message = { ...message, data: { ...message.data, seed: 0, ...window.testBudget } };
    }
    return post.call(this, message, ...args);
  };
"""
VISIBLE_CELLS = """Array.from(document.querySelectorAll('.tile'),
    tile => ({state: tile.dataset.state, clue: tile.dataset.clue}))"""


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    parent = tmp_path_factory.mktemp("phase-02-site")
    destination = parent / "No_Guss_Minesweeper"
    build(destination, production=True)
    verify_production(destination)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(StaticHandler, directory=parent))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/No_Guss_Minesweeper/"
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


@pytest.fixture(scope="module")
def engine():
    name = os.environ.get("WEB_DEMO_BROWSER", "msedge")
    with sync_playwright() as pw:
        if name in ("firefox", "webkit"):
            browser = getattr(pw, name).launch()
        else:
            browser = pw.chromium.launch(channel=None if name == "chromium" else name)
        print(f"Browser {name} {browser.version}")
        yield browser, name
        browser.close()


def cell(page, row, column, columns=9):
    return page.locator(f'.tile[data-index="{row * columns + column}"]')


def phase(page, value):
    expect(page.locator(PHASE)).to_have_attribute("data-phase", value, timeout=18_000)


def ready_for_input(page):
    expect(page.locator("#board")).to_have_attribute("aria-busy", "false", timeout=18_000)


def snapshot(page):
    return page.evaluate(VISIBLE_CELLS)


def reference(size, position, *, mode="verified", difficulty="any"):
    result = Session().generate({"size": size, "position": position, "mode": mode,
                                 "difficulty": difficulty, "seed": 0})
    assert result["proof"] == ("verified" if mode == "verified" else "not_applicable")
    assert difficulty == "any" or result["difficulty"] == difficulty
    return [{"state": cell["state"], "clue": "" if cell["clue"] is None else str(cell["clue"])}
            for cell in result["state"]["cells"]]


def request_count(page):
    return page.evaluate("generationRequests.length")


def elapsed_ms(start):
    return round((perf_counter() - start) * 1000, 1)


def screenshot(page, name, filename):
    destination = os.environ.get("WEB_DEMO_SCREENSHOTS")
    if not destination or name != "msedge":
        return
    path = Path(destination) / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=path, full_page=True, animations="disabled")


def test_desktop_complete_games_and_recovery(engine, site):
    browser, name = engine
    context = browser.new_context(viewport={"width": 1365, "height": 900})
    context.add_init_script(SEED_GENERATION)
    page = context.new_page()
    page.clock.install()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    context.route("**/app.js", lambda route: route.abort())
    page.goto(site)
    phase(page, "loading")
    expect(page.get_by_role("button", name="New Game")).to_be_disabled()
    expect(page.locator("#board")).to_have_attribute("aria-busy", "true")
    context.unroute("**/app.js")
    runtime = "**/pyodide.mjs"
    context.route(runtime, lambda route: route.abort())
    page.reload(wait_until="commit")
    phase(page, "load-error")
    expect(page.get_by_role("button", name="Restart")).to_be_disabled()
    expect(page.get_by_role("button", name="New Game")).to_be_disabled()
    expect(page.locator(PHASE)).to_contain_text("Check your connection")
    context.unroute(runtime)
    timings = {}
    start = perf_counter()
    page.get_by_role("button", name="Retry", exact=True).click()
    phase(page, "ready")
    timings["runtime_recovery_ms"] = elapsed_ms(start)
    assert page.request.get(site + "diagnostics.html").status == 404
    assert page.request.get(site + "LICENSE").ok
    assert page.request.get(site + "THIRD_PARTY_NOTICES.md").ok
    mode = page.get_by_label("Mode", exact=True)
    size = page.get_by_label("Board size", exact=True)
    difficulty = page.get_by_label("Logical difficulty", exact=True)
    new_game = page.get_by_role("button", name="New Game")
    retry = page.get_by_role("button", name="Retry", exact=True)
    restart = page.get_by_role("button", name="Restart")
    mines = page.locator("#mine-count")
    timer = page.locator("#timer")
    expect(mode).to_have_value("verified")
    expect(size).to_have_value("SMALL")
    expect(difficulty).to_have_value("any")
    assert page.evaluate("Array.from(document.querySelector('#difficulty').options, o => o.value)") == [
        "any", "easy", "normal", "hard", "expert",
    ]
    expect(page.locator(".tile[data-state=HIDDEN]")).to_have_count(81)
    expect(mines).to_have_text("10")
    expect(timer).to_have_text("00:00")
    assert request_count(page) == 0
    controls = page.get_by_role("region", name="How to Play")
    expect(controls).to_be_visible()
    expect(controls).to_contain_text("Left-click a covered cell to reveal it.")
    expect(controls).to_contain_text("Right-click a covered or flagged cell to place or remove a flag.")
    expect(controls).to_contain_text("by left-clicking a revealed number when the adjacent flag count matches it")
    expect(page.get_by_role("button", name="Hint", exact=True)).to_have_count(0)
    expect(page.get_by_role("button", name="Reveal", exact=True)).to_have_count(0)
    expect(page.get_by_role("button", name="Flag", exact=True)).to_have_count(0)
    heap = context.new_cdp_session(page) if name in ("chromium", "msedge") else None
    heap_at_start = heap.send("Runtime.getHeapUsage")["usedSize"] if heap else None

    start = perf_counter()
    cell(page, *OPENING).click()
    phase(page, "active")
    timings["verified_small_ms"] = elapsed_ms(start)
    opening = snapshot(page)
    assert opening == reference("SMALL", OPENING)
    assert Counter(cell["state"] for cell in opening)["REVEALED"] > 1
    assert all(cell["clue"] == "" for cell in opening if cell["state"] == "HIDDEN")
    expect(timer).to_have_text("00:00")
    operations = page.evaluate("operations.slice()")
    cell(page, *OPENING).press("h")
    assert page.evaluate("operations") == operations
    assert snapshot(page) == opening
    expect(page.locator("[data-region], #board[data-scope]")).to_have_count(0)
    screenshot(page, name, "web_phase_02_desktop.png")
    covered = page.locator(".tile[data-state=HIDDEN]").first
    page.evaluate("""window.addEventListener("contextmenu",
        event => { window.boardContextMenuPrevented = event.defaultPrevented; }, {once: true})""")
    start = perf_counter()
    covered.click(button="right")
    expect(mines).to_have_text("9")
    timings["mouse_flag_ms"] = elapsed_ms(start)
    assert page.evaluate("boardContextMenuPrevented")
    flagged = page.locator(".tile[data-state=FLAGGED]")
    flagged.focus()
    flagged.press("f")
    expect(mines).to_have_text("10")
    assert snapshot(page) == opening
    page.clock.fast_forward(8_000)
    expect(timer).to_have_text("00:08")

    # The current session operations continue to target the committed layout.
    difficulty.select_option("expert")
    size.select_option("LARGE")
    expect(page.locator(".tile")).to_have_count(81)
    start = perf_counter()
    new_game.click()
    expect(page.locator(".tile")).to_have_count(480)
    timings["large_ready_render_ms"] = elapsed_ms(start)
    expect(timer).to_have_text("00:00")
    expect(restart).to_be_disabled()
    start = perf_counter()
    cell(page, 8, 8, 30).click()
    phase(page, "generating")
    expect(timer).to_have_text("00:00")
    expect(new_game).to_be_disabled()
    expect(mode).to_be_disabled()
    page.wait_for_function("generationRequests.length === 2")
    start_cancel = perf_counter()
    page.get_by_role("button", name="Cancel", exact=True).click()
    expect(page.locator(PHASE)).to_contain_text("Generation cancelled")
    timings["cancel_ms"] = elapsed_ms(start_cancel)
    timings["cancelled_wall_ms"] = elapsed_ms(start)
    expect(retry).to_be_visible()
    page.get_by_role("button", name="Resume previous").click()
    phase(page, "active")
    assert snapshot(page) == opening

    # Exhaustion and timeout are injected as request budgets through the real worker.
    size.select_option("SMALL")
    difficulty.select_option("normal")
    new_game.click()
    page.evaluate("window.testBudget = { max_attempts: 1 }")
    cell(page, *OPENING).click()
    expect(page.locator(PHASE)).to_contain_text("within the generation limit", timeout=15_000)
    expect(difficulty).to_have_value("normal")
    expect(page.locator(".tile[data-state=HIDDEN]")).to_have_count(81)
    expect(timer).to_have_text("00:00")
    page.evaluate("window.testBudget = { max_seconds: 0 }")
    retry.click()
    expect(page.locator(PHASE)).to_contain_text("within the generation limit", timeout=15_000)
    assert page.evaluate("generationRequests.at(-1).position") == list(OPENING)
    page.evaluate("window.testBudget = {}")
    start = perf_counter()
    retry.click()
    phase(page, "active")
    timings["exact_tier_retry_ms"] = elapsed_ms(start)
    assert snapshot(page) == reference("SMALL", OPENING, difficulty="normal")
    assert page.evaluate("generationRequests.slice(-3).every(r => r.difficulty === 'normal')")

    for preset, columns, expected_mines, position in (("MEDIUM", 16, 40, (8, 8)), ("LARGE", 30, 99, (8, 8))):
        size.select_option(preset)
        difficulty.select_option("any")
        new_game.click()
        expect(mines).to_have_text(str(expected_mines))
        start = perf_counter()
        cell(page, *position, columns).click()
        phase(page, "active")
        timings[f"verified_{preset.lower()}_ms"] = elapsed_ms(start)
        assert snapshot(page) == reference(preset, position)

    mode.select_option("traditional")
    expect(difficulty).to_be_hidden()
    size.select_option("SMALL")
    before = request_count(page)
    new_game.click()
    assert request_count(page) == before
    expect(page.locator(".tile[data-state=HIDDEN]")).to_have_count(81)
    cell(page, 4, 3).focus()
    cell(page, 4, 3).press("ArrowRight")
    expect(cell(page, *OPENING)).to_be_focused()
    cell(page, *OPENING).press("Enter")
    phase(page, "active")
    assert page.evaluate("generationRequests.at(-1).mode") == "traditional"
    initial = snapshot(page)
    assert initial == reference("SMALL", OPENING, mode="traditional")
    expect(cell(page, 4, 7)).to_have_attribute("data-clue", "1")
    cell(page, 4, 8).click(button="right")
    expect(cell(page, 4, 8)).to_have_attribute("data-state", "FLAGGED")
    cell(page, 4, 8).click()
    ready_for_input(page)
    expect(cell(page, 4, 8)).to_have_attribute("data-state", "FLAGGED")
    cell(page, 4, 8).click(button="right")
    expect(cell(page, 4, 8)).to_have_attribute("data-state", "HIDDEN")
    expect(mines).to_have_text("10")
    cell(page, 4, 8).click(button="right")
    expect(cell(page, 4, 8)).to_have_attribute("data-state", "FLAGGED")
    start = perf_counter()
    cell(page, 4, 7).click()
    expect(cell(page, 5, 8)).to_have_attribute("data-state", "REVEALED")
    timings["chord_ms"] = elapsed_ms(start)
    start = perf_counter()
    restart.click()
    ready_for_input(page)
    timings["restart_ms"] = elapsed_ms(start)
    expect(mines).to_have_text("10")
    assert snapshot(page) == initial
    page.clock.fast_forward(5_000)
    cell(page, 4, 8).click()
    phase(page, "lost")
    expect(cell(page, 4, 8)).to_have_attribute("data-state", "EXPLODED")
    expect(timer).to_have_text("00:05")
    page.clock.fast_forward(8_000)
    expect(timer).to_have_text("00:05")
    lost = snapshot(page)
    expect(cell(page, 0, 0)).to_be_disabled()
    cell(page, 0, 0).click(force=True)
    assert snapshot(page) == lost
    restart.click()
    phase(page, "active")
    expect(timer).to_have_text("00:00")
    assert snapshot(page) == initial

    layout = Board.generate(SMALL, OPENING, Random(0))
    for position in SMALL.positions():
        tile = cell(page, *position)
        if position not in layout.mines and tile.get_attribute("data-state") == "HIDDEN":
            start = perf_counter()
            tile.click()
            expect(tile).to_have_attribute("data-state", "REVEALED")
            timings.setdefault("reveal_ms", elapsed_ms(start))
    phase(page, "won")
    won_time = timer.inner_text()
    page.clock.fast_forward(8_000)
    expect(timer).to_have_text(won_time)
    expect(restart).to_be_enabled()
    assert "hint" not in page.evaluate("operations")
    assert page.evaluate("""async () => {
        const {GameClient} = await import(new URL("client.js", location.href));
        const client = new GameClient();
        try {
            await client.call("core_check");
            return false;
        } catch (error) {
            return error.message === "This operation is unavailable in the public demo.";
        }
    }""")
    assert not errors
    print(json.dumps({
        "desktop_ms": timings, "generations": request_count(page), "live_workers": len(page.workers),
        "main_heap_bytes": [heap_at_start, heap.send("Runtime.getHeapUsage")["usedSize"]] if heap else None,
    }))
    context.close()
