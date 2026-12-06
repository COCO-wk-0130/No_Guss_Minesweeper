class Connection {
  constructor() {
    this.worker = new Worker(new URL("worker.js", import.meta.url), { type: "module" });
    this.sequence = 0;
    this.ready = new Promise((resolve, reject) => {
      this.rejectReady = reject;
      this.bootTimer = setTimeout(() => this.close(new Error("Pyodide initialization timed out.")), 45_000);
      this.worker.onmessage = ({ data }) => {
        if (this.closed) return;
        if (data.type === "ready") {
          clearTimeout(this.bootTimer);
          resolve(data);
        } else if (data.type === "initError") {
          this.close(new Error(data.error));
        } else if (data.type === "result" && this.pending?.id === data.id) {
          const { resolve, reject, timer } = this.pending;
          this.pending = null;
          clearTimeout(timer);
          if (data.ok) resolve({ ...data.result, worker_ms: data.workerMs });
          else reject(new Error(data.error));
        }
      };
      this.worker.onerror = () => this.close(new Error("The Python worker stopped unexpectedly."));
      this.worker.onmessageerror = () => this.close(new Error("The Python worker sent an unreadable response."));
    });
  }

  async call(operation, data, onStart) {
    await this.ready;
    if (this.closed) throw new Error("Worker is closed.");
    if (this.pending) throw new Error("Wait for the current operation.");
    const id = ++this.sequence;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => this.close(new Error("Browser operation timed out.")), 25_000);
      this.pending = { id, resolve, reject, timer };
      this.worker.postMessage({ id, operation, data });
      onStart?.();
    });
  }

  close(error = new DOMException("Generation cancelled.", "AbortError")) {
    if (this.closed) return;
    this.closed = true;
    this.worker.terminate();
    clearTimeout(this.bootTimer);
    this.rejectReady(error);
    if (this.pending) {
      clearTimeout(this.pending.timer);
      this.pending.reject(error);
      this.pending = null;
    }
  }
}

export class GameClient {
  initialize() {
    if (!this.active || this.active.closed) {
      this.active = new Connection();
      this.hasGame = false;
    }
    return this.active.ready;
  }

  async call(operation, data = {}) {
    if (operation === "generate") throw new Error("Use generate() for cancellable board creation.");
    if (this.candidate) throw new Error("Wait for generation or cancel it.");
    const active = this.activeWorker();
    await active.ready;
    if (this.candidate || active !== this.active) throw new Error("The session changed before the operation ran.");
    const result = await active.call(operation, data);
    if (active !== this.active) throw new Error("The session changed during the operation.");
    if (operation === "initialize") this.hasGame = true;
    return result;
  }

  async generate(data, onStart) {
    if (this.candidate) throw new Error("Wait for generation or cancel it.");
    const worker = this.hasGame && !this.active.closed ? new Connection() : this.activeWorker();
    this.candidate = worker;
    try {
      const result = await worker.call("generate", data, onStart);
      if (worker !== this.candidate) throw new DOMException("Generation cancelled.", "AbortError");
      if (result.status === "ACCEPTED") {
        if (this.active !== worker) this.active.close();
        this.active = worker;
        this.hasGame = true;
      }
      return result;
    } finally {
      if (this.candidate === worker) this.candidate = null;
      if (this.active !== worker) worker.close();
    }
  }

  activeWorker() {
    this.initialize();
    return this.active;
  }

  cancel() {
    if (!this.candidate) return false;
    this.candidate.close();
    this.candidate = null;
    return true;
  }
}
