const INDEX_URL = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
let handle;

async function initialize() {
  try {
    const start = performance.now();
    const { loadPyodide } = await import(new URL("pyodide.mjs", INDEX_URL).href);
    const runtime = await loadPyodide({ indexURL: INDEX_URL });
    const runtimeMs = performance.now() - start;
    const download = await fetch(new URL("core.zip", import.meta.url));
    if (!download.ok) throw new Error(`Could not load core.zip (HTTP ${download.status}).`);
    const bundle = await download.arrayBuffer();
    const bundleMs = performance.now() - start - runtimeMs;
    const importStart = performance.now();
    runtime.unpackArchive(bundle, "zip");
    runtime.runPython(`
import sys
from bridge import Session, handle_json
from web_config import DIAGNOSTICS
_session = Session(diagnostics=DIAGNOSTICS)
def _request(message):
    return handle_json(_session, message)
`);
    handle = runtime.globals.get("_request");
    postMessage({ type: "ready", version: runtime.version, python: runtime.runPython("sys.version.split()[0]"),
      runtimeMs, bundleMs, moduleMs: performance.now() - importStart });
  } catch (error) {
    postMessage({ type: "initError", error: error.message });
  }
}

self.onmessage = ({ data: { id, operation, data } }) => {
  try {
    if (!handle) throw new Error("Python is still loading.");
    const start = performance.now();
    const response = JSON.parse(handle(JSON.stringify({ operation, data })));
    postMessage({ type: "result", id, ...response, workerMs: performance.now() - start });
  } catch (error) {
    console.error(error);
    postMessage({ type: "result", id, ok: false, error: "Unexpected Python execution failure. See the developer console." });
  }
};

initialize();
