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


def screenshot(page, name, filename, *, full_page=True):
    destination = os.environ.get("WEB_DEMO_SCREENSHOTS")
    if not destination or name != "msedge":
        return
    path = Path(destination) / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=path, full_page=full_page, animations="disabled")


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


def test_desktop_right_click_at_cell_boundaries(engine, site):
    browser, _ = engine
    context = browser.new_context(viewport={"width": 1366, "height": 768})
    context.add_init_script(SEED_GENERATION)
    page = context.new_page()
    page.goto(site)
    phase(page, "ready")
    page.get_by_label("Mode", exact=True).select_option("traditional")
    cell(page, *OPENING).click()
    phase(page, "active")
    opening = snapshot(page)
    page.evaluate("""window.addEventListener("contextmenu", event => {
        window.lastBoardMenu = {
            cancelled: event.defaultPrevented,
            index: event.target.closest(".tile")?.dataset.index ?? null,
        };
    })""")

    # Use a covered 2 × 2 block so either side of each mathematical seam is flaggable.
    columns = SMALL.columns
    row, col = next((r, c) for r in range(SMALL.rows - 1) for c in range(columns - 1)
                    if all(opening[(r + dr) * columns + c + dc]["state"] == "HIDDEN"
                           for dr, dc in ((0, 0), (0, 1), (1, 0), (1, 1))))
    anchor = cell(page, row, col).bounding_box()
    x, y, width, height = (anchor[key] for key in ("x", "y", "width", "height"))

    def right_click(x, y):
        page.evaluate("window.lastBoardMenu = null")
        before = page.evaluate("operations.length")
        page.mouse.click(x, y, button="right")
        assert page.evaluate("lastBoardMenu") is not None
        return page.evaluate("lastBoardMenu"), page.evaluate("start => operations.slice(start)", before)

    for point in ((x + width / 2, y + height / 2), (x + width, y + height / 2),
                  (x + width / 2, y + height), (x + width, y + height)):
        menu, operations = right_click(*point)
        assert menu["cancelled"] and menu["index"] is not None, (point, menu)
        assert operations == ["flag"]
        index = int(menu["index"])
        tile = page.locator(f'.tile[data-index="{index}"]')
        expect(tile).to_have_attribute("data-state", "FLAGGED")
        expect(page.locator("#mine-count")).to_have_text("9")
        expected = opening.copy()
        expected[index] = {"state": "FLAGGED", "clue": ""}
        assert snapshot(page) == expected

        unflag_menu, operations = right_click(*point)
        assert unflag_menu == menu and operations == ["flag"]
        expect(tile).to_have_attribute("data-state", "HIDDEN")
        expect(page.locator("#mine-count")).to_have_text("10")
        assert snapshot(page) == opening

    for selector, inside in ((".board-area", True), ("#board-scroll", True), (PHASE, False)):
        box = page.locator(selector).bounding_box()
        menu, operations = right_click(box["x"] + 1, box["y"] + box["height"] / 2)
        assert menu == {"cancelled": inside, "index": None} and operations == []
    assert snapshot(page) == opening
    context.close()


def test_desktop_board_autofit_preserves_game(engine, site):
    browser, name = engine
    viewports = [(1280, 720), (1366, 768), (1920, 1080), (2560, 1440), (2560, 1265)]
    context = browser.new_context(viewport={"width": 1280, "height": 720})
    context.add_init_script(SEED_GENERATION)
    page = context.new_page()
    page.goto(site)
    phase(page, "ready")
    size = page.get_by_label("Board size", exact=True)

    def set_viewport(width, height):
        page.set_viewport_size({"width": width, "height": height})

    def geometry(rows, columns):
        expect(page.locator(".tile")).to_have_count(rows * columns)
        return page.locator("#board").evaluate("""board => {
            const area = board.parentElement;
            const style = getComputedStyle(area);
            const root = document.documentElement;
            const bounds = board.getBoundingClientRect();
            const frame = area.getBoundingClientRect();
            const tile = board.firstElementChild;
            const tileBounds = tile.getBoundingClientRect();
            const tileStyle = getComputedStyle(tile);
            const gridStyle = getComputedStyle(board);
            return {
                width: tileBounds.width, height: tileBounds.height,
                symbol: parseFloat(tileStyle.fontSize),
                availableWidth: area.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight),
                availableHeight: area.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom),
                spacing: [gridStyle.rowGap, gridStyle.columnGap, tileStyle.margin, tileStyle.borderRadius],
                horizontalSeam: tile.nextElementSibling.getBoundingClientRect().left - tileBounds.right,
                verticalSeam: board.children[Number(board.dataset.columns)].getBoundingClientRect().top - tileBounds.bottom,
                boardBounds: [bounds.left, bounds.top, bounds.right, bounds.bottom],
                settingsWidth: document.querySelector(".settings").getBoundingClientRect().width,
                boardFits: bounds.top >= 0 && bounds.left >= 0 &&
                    bounds.bottom <= root.clientHeight && bounds.right <= root.clientWidth &&
                    bounds.top >= frame.top && bounds.bottom <= frame.bottom &&
                    bounds.left >= frame.left && bounds.right <= frame.right &&
                    area.scrollHeight === area.clientHeight && area.scrollWidth === area.clientWidth,
                pageFits: root.scrollHeight === root.clientHeight && root.scrollWidth === root.clientWidth,
            };
        }""")

    def assert_fit(rows, columns):
        dimensions = geometry(rows, columns)
        assert dimensions["boardFits"] and dimensions["pageFits"], json.dumps(dimensions)
        assert dimensions["spacing"] == ["0px"] * 4
        assert dimensions["horizontalSeam"] == pytest.approx(0, abs=0.02)
        assert dimensions["verticalSeam"] == pytest.approx(0, abs=0.02)
        assert dimensions["width"] == pytest.approx(dimensions["height"], abs=0.03)
        assert dimensions["settingsWidth"] <= 236
        assert dimensions["symbol"] == pytest.approx(0.55 * dimensions["width"], abs=0.03)
        assert dimensions["symbol"] >= 12
        # The viewport APIs round the content box to CSS pixels.
        maximum = min(dimensions["availableWidth"] / columns, dimensions["availableHeight"] / rows)
        assert dimensions["width"] == pytest.approx(min(40, maximum), abs=0.1)
        return round(dimensions["width"], 2)

    results = {}
    for width, height in viewports:
        set_viewport(width, height)
        measured = {}
        for preset in BoardPreset:
            size.select_option(preset.name)
            measured[preset.name] = assert_fit(preset.config.rows, preset.config.columns)
        results[f"{width}x{height}"] = measured
        if width >= 1920:
            assert measured == dict.fromkeys(("SMALL", "MEDIUM", "LARGE"), 40)

    large = BoardPreset.LARGE.config
    wide_ready = geometry(large.rows, large.columns)
    assert wide_ready["availableWidth"] >= 1200
    screenshot(page, name, "web_v1.1.1_large_2560x1265.png", full_page=False)
    opening = (8, 15)
    page.get_by_label("Mode", exact=True).select_option("traditional")
    cell(page, *opening, large.columns).click()
    phase(page, "active")
    layout = Board.generate(large, opening, Random(0))
    original = snapshot(page)
    safe = next(pos for pos in large.positions()
                if pos not in layout.mines and original[pos[0] * large.columns + pos[1]]["state"] == "HIDDEN")
    mine = max(layout.mines)
    culprit = cell(page, *mine, large.columns)
    culprit.focus()

    for width, height in reversed(viewports):
        set_viewport(width, height)
        assert_fit(large.rows, large.columns)
        assert snapshot(page) == original
        expect(culprit).to_be_focused()
        expect(page.locator("#mine-count")).to_have_text("99")
        phase(page, "active")
    assert request_count(page) == 1

    def click_center(tile, *, button="left"):
        box = tile.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button=button)

    click_center(culprit, button="right")
    expect(culprit).to_have_attribute("data-state", "FLAGGED")
    expect(page.locator("#mine-count")).to_have_text("98")
    target = cell(page, *safe, large.columns)
    click_center(target)
    expect(target).to_have_attribute("data-state", "REVEALED")
    played = snapshot(page)
    screenshot(page, name, "web_v1.1.1_large_1280x720.png")
    set_viewport(1920, 1080)
    assert_fit(large.rows, large.columns)
    assert snapshot(page) == played
    screenshot(page, name, "web_v1.1.1_large_1920x1080.png")

    set_viewport(900, 520)
    fallback = geometry(large.rows, large.columns)
    assert fallback["width"] == fallback["height"] == 22
    assert not fallback["boardFits"]
    assert snapshot(page) == played
    set_viewport(1366, 768)
    assert_fit(large.rows, large.columns)
    assert snapshot(page) == played
    print(json.dumps({"cell_sizes_css_px": results, "wide_ready_geometry": wide_ready,
                      "minimum_cell_size_css_px": fallback["width"]}))
    context.close()
