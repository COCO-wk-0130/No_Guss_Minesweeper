import { BoardView } from "./board.js";
import { GameClient } from "./client.js";

const byId = id => document.getElementById(id);
const mode = byId("game-mode");
const size = byId("board-size");
const difficulty = byId("difficulty");
const status = byId("status");
const client = new GameClient();
const board = new BoardView(byId("board"), play);

let phase = "loading";
let presets, prepared, committed, failedPosition;
let busy = false;
let generationId = 0;

const settings = () => ({ mode: mode.value, size: size.value, difficulty: difficulty.value });
const canPlay = () => phase === "game" && committed.snapshot.state === "ACTIVE";
const canPrepare = () => Boolean(presets) && !busy && phase !== "generating";
const failureMessages = new Set(["ATTEMPT_LIMIT", "EXECUTION_TIMEOUT"]);

function render() {
  const ready = phase === "ready";
  const game = phase === "game";
  const active = canPlay();
  const snapshot = game ? committed.snapshot : presets?.[prepared.size];
  byId("settings").disabled = !canPrepare();
  byId("new-game").disabled = !canPrepare();
  byId("difficulty-setting").hidden = mode.value !== "verified";
  difficulty.disabled = mode.value !== "verified";
  byId("settings-note").hidden = !game;
  byId("restart").disabled = !game || busy;
  byId("cancel").hidden = phase !== "generating";
  byId("retry").hidden = phase !== "load-error" && !(ready && failedPosition);
  byId("resume").hidden = !ready || !committed;
  byId("mine-count").textContent = snapshot ? snapshot.mine_count - (snapshot.flags ?? 0) : "—";
  updateClock();
  board.render(snapshot, (ready || active) && !busy, busy || phase === "loading" || phase === "generating");
}

function announce(message) {
  status.dataset.phase = phase === "game" ? committed.snapshot.state.toLowerCase() : phase;
  status.textContent = message;
  render();
}

function updateClock() {
  const clock = phase === "game" ? committed.clock : null;
  const elapsed = clock ? clock.elapsed + (clock.started === null ? 0 : performance.now() - clock.started) : 0;
  const seconds = Math.floor(elapsed / 1000);
  const text = [Math.floor(seconds / 60), seconds % 60].map(value => String(value).padStart(2, "0")).join(":");
  if (byId("timer").textContent !== text) byId("timer").textContent = text;
}

function pauseClock() {
  const clock = committed?.clock;
  if (clock && clock.started !== null) {
    clock.elapsed += performance.now() - clock.started;
    clock.started = null;
  }
}

function prepare() {
  if (!canPrepare()) return;
  pauseClock();
  phase = "ready";
  prepared = settings();
  failedPosition = null;
  announce("Choose a cell to start.");
}

function showGame(message) {
  phase = "game";
  failedPosition = null;
  const state = committed.snapshot.state;
  if (state === "ACTIVE") committed.clock.started ??= performance.now();
  else pauseClock();
  announce(message || {
    ACTIVE: "Game in progress.",
    WON: "You won! Every safe cell is revealed.",
    LOST: "You hit a mine. Restart to try this board again.",
  }[state]);
}

async function initialize() {
  phase = "loading";
  announce("Loading the game…");
  try {
    await client.initialize();
    presets = await client.call("presets");
    for (const option of size.options) {
      const { rows, columns } = presets[option.value];
      option.textContent = `${option.textContent} · ${rows} × ${columns}`;
    }
    prepare();
  } catch (error) {
    console.error(error);
    phase = "load-error";
    announce("The game couldn’t load. Check your connection and retry.");
  }
}

async function generate(position) {
  const id = ++generationId;
  phase = "generating";
  failedPosition = position;
  announce(prepared.mode === "verified" ? "Generating and verifying a board…" : "Generating a board…");
  try {
    const result = await client.generate({ ...prepared, position });
    if (id !== generationId) return;
    if (result.status === "ACCEPTED") {
      committed = { snapshot: result.state, clock: { elapsed: 0, started: null } };
      showGame();
      return;
    }
    phase = "ready";
    if (failureMessages.has(result.status)) {
      announce("No verified board matched these settings within the generation limit. Retry or change settings.");
    } else {
      console.error("Generation failed", result.status);
      announce("The board couldn’t be verified. Retry or change settings.");
    }
  } catch (error) {
    if (id !== generationId) return;
    console.error(error);
    phase = "ready";
    announce("The board couldn’t be generated. Check your connection and retry.");
  }
}

function cancel() {
  if (phase !== "generating") return;
  generationId++;
  client.cancel();
  phase = "ready";
  announce("Generation cancelled. Retry or select another cell.");
}

function play(action, position, state) {
  if (busy) return;
  if (phase === "ready" && action === "reveal") {
    void generate(position);
    return;
  }
  if (!canPlay()) return;
  const operation = action === "reveal" && state === "REVEALED" ? "chord" : action;
  void gameAction(operation, { position });
}

async function gameAction(operation, data) {
  if (busy || phase !== "game") return;
  busy = true;
  render();
  try {
    const result = await client.call(operation, data);
    busy = false;
    const previous = committed.snapshot;
    committed.snapshot = result;
    if (operation === "restart") {
      committed.clock = { elapsed: 0, started: null };
    }
    const changed = operation === "restart" || result.state !== previous.state ||
      result.cells.some((cell, index) => cell.state !== previous.cells[index].state);
    if (changed) {
      showGame();
    } else {
      render();
    }
  } catch (error) {
    console.error(error);
    busy = false;
    committed = null;
    prepare();
    announce("The game stopped unexpectedly. Choose a cell to start again.");
  }
}

byId("settings").addEventListener("change", () => {
  if (phase === "ready") prepare();
  else render();
});
byId("new-game").addEventListener("click", () => {
  prepare();
  board.tiles[board.focusIndex]?.focus({ preventScroll: true });
});
byId("restart").addEventListener("click", () => gameAction("restart"));
byId("cancel").addEventListener("click", cancel);
byId("retry").addEventListener("click", () => {
  if (phase === "load-error") void initialize();
  else if (phase === "ready" && failedPosition) void generate(failedPosition);
});
byId("resume").addEventListener("click", () => {
  if (phase !== "ready" || !committed) return;
  showGame();
  board.tiles[board.focusIndex]?.focus({ preventScroll: true });
});
setInterval(updateClock, 200);
document.addEventListener("visibilitychange", updateClock);
void initialize();
