import { GameClient } from "./client.js";

const client = new GameClient();
const form = document.querySelector("#options");
const runtime = document.querySelector("#runtime");
const status = document.querySelector("#operation-status");
const board = document.querySelector("#board");
const output = document.querySelector("#result");
const generateButton = form.querySelector("button[type='submit']");
const cancelButton = document.querySelector("#cancel");
const retryButton = document.querySelector("#retry");
const operations = [...form.querySelectorAll("[data-operation]")];
let phase = "loading";
let game = false;
let generation = 0;

function controls() {
  generateButton.disabled = phase !== "ready";
  cancelButton.disabled = phase !== "generating";
  for (const button of operations) {
    const isStandalone = ["initialize", "core_check"].includes(button.dataset.operation);
    button.disabled = phase !== "ready" || (!isStandalone && !game);
  }
}

async function start() {
  phase = "loading";
  controls();
  retryButton.hidden = true;
  runtime.textContent = "Loading Python in a worker…";
  try {
    const info = await client.initialize();
    runtime.textContent = `Pyodide ${info.version} · Python ${info.python} · Runtime ${Math.round(info.runtimeMs)} ms · Core download ${Math.round(info.bundleMs)} ms · Core initialization ${Math.round(info.moduleMs)} ms`;
    status.textContent = "Ready.";
    phase = "ready";
  } catch (error) {
    runtime.textContent = `Initialization failed. ${error.message}`;
    retryButton.hidden = false;
  }
  controls();
}

function inputs() {
  const data = new FormData(form);
  const config = { mode: data.get("mode"), size: data.get("size"), difficulty: data.get("difficulty"),
    position: [Number(data.get("row")) - 1, Number(data.get("column")) - 1] };
  if (data.get("seed") !== "") {
    const seed = Number(data.get("seed"));
    if (!Number.isSafeInteger(seed)) throw new Error("Seed must be an integer in JavaScript's safe range.");
    config.seed = seed;
  }
  return config;
}

function show(result, elapsed) {
  const state = result.cells ? result : result.state?.cells ? result.state : null;
  if (state) {
    game = true;
    const cells = state.cells.map(cell => cell.clue ?? ({
      HIDDEN: "·", FLAGGED: "F", EXPLODED: "X", MINE: "*", WRONG_FLAG: "!"
    })[cell.state]);
    const rows = [];
    for (let row = 0; row < state.rows; row++) {
      rows.push(cells.slice(row * state.columns, (row + 1) * state.columns).join(" "));
    }
    board.textContent = rows.join("\n");
  }
  const details = state
    ? { ...result, ...(result.cells ? { cells: undefined } : { state: { ...state, cells: undefined } }) }
    : result;
  output.textContent = JSON.stringify({ ...details, round_trip_ms: elapsed }, null, 2);
  status.textContent = typeof details.status === "string" ? details.status : "Operation completed.";
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (phase !== "ready") return;
  phase = "generating";
  controls();
  const revision = ++generation;
  const startTime = performance.now();
  status.textContent = "Preparing the generation worker…";
  try {
    const result = await client.generate(inputs(), () => {
      status.textContent = "Generating in the worker…";
    });
    if (revision === generation) show(result, performance.now() - startTime);
  } catch (error) {
    if (revision === generation) status.textContent = error.message;
  } finally {
    if (revision === generation) {
      phase = "ready";
      controls();
    }
  }
});

cancelButton.addEventListener("click", () => {
  if (!client.cancel()) return;
  generation++;
  phase = "ready";
  status.textContent = "Generation cancelled.";
  controls();
});
retryButton.addEventListener("click", start);
for (const button of operations) {
  button.addEventListener("click", async () => {
    phase = "working";
    controls();
    const startTime = performance.now();
    try {
      show(await client.call(button.dataset.operation, inputs()), performance.now() - startTime);
    } catch (error) {
      status.textContent = error.message;
    } finally {
      phase = "ready";
      controls();
    }
  });
}

start();
