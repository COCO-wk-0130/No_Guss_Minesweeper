"""Isolated spawn-process experiment. The desktop application uses its thread worker."""

import argparse
import multiprocessing as mp
import pickle
import struct
import subprocess
from dataclasses import replace
from pathlib import Path
from time import perf_counter, process_time

from benchmarks.phase_08a import write_csv
from benchmarks.phase_08d_gui import measure_job, milliseconds, scenarios
from minesweeper import BoardConfig
from minesweeper.desktop.worker import (
    GenerationFinished,
    GenerationProgress,
    GenerationRequest,
    GenerationWorker,
    HintFinished,
    HintRequest,
)
from minesweeper.difficulty import Difficulty
from minesweeper.generator import GenerationOptions, GenerationStatus
from minesweeper.hints import HintOptions, HintResult, HintStatus, verify_hint
from minesweeper.solution_trace import verify_trace
from minesweeper.solver import SolverView


def encode_request(request):
    if isinstance(request, HintRequest):
        view = request.view
        snapshot = (view.config, dict(view.revealed), view.hidden, view.flags, view.confirmed_mines)
        return replace(request, view=None), snapshot
    return request, None


class ReplyPipe:
    header = struct.Struct("ddd")

    def __init__(self, connection):
        self.connection = connection
        self.cpu = 0.0

    def put(self, message):
        computed = perf_counter()
        data = pickle.dumps(message, protocol=pickle.HIGHEST_PROTOCOL)
        self.connection.send_bytes(self.header.pack(computed, perf_counter(), process_time() - self.cpu) + data)


def run_worker(connection, cancelled):
    worker = GenerationWorker()
    worker._queue = ReplyPipe(connection)
    connection.send(None)
    with connection:
        while (encoded := connection.recv_bytes()):
            began = perf_counter()
            submitted, (request, view) = pickle.loads(encoded)
            if view is not None:
                request = replace(request, view=SolverView(*view))
            elif request.options.max_seconds is not None:
                remaining = max(0.0, request.options.max_seconds - (perf_counter() - submitted))
                request = replace(request, options=replace(request.options, max_seconds=remaining))
            connection.send((began, perf_counter()))
            worker._queue.cpu = process_time()
            if isinstance(request, HintRequest):
                worker._run_hint(request, cancelled)
            else:
                worker._run(request, cancelled)


class Cancellation:
    def __init__(self, context):
        self.shared = context.Value("b", 0, lock=False)

    def is_set(self):
        return bool(self.shared.value)


class ProcessBackend:
    def __init__(self):
        ctx = mp.get_context("spawn")
        self.cancelled = Cancellation(ctx)
        self.pipe, child = ctx.Pipe()
        self.process = ctx.Process(target=run_worker, args=(child, self.cancelled))
        started = perf_counter()
        self.process.start()
        child.close()
        try:
            if not self.pipe.poll(10):
                raise RuntimeError("Spawned worker did not become ready")
            self.pipe.recv()
        except (EOFError, OSError, RuntimeError):
            self.close()
            raise
        self.startup_ms = milliseconds(started, perf_counter())

    def close(self):
        start = perf_counter()
        try:
            if self.process.is_alive():
                try:
                    self.pipe.send_bytes(b"")
                except OSError:
                    pass
                self.process.join(2)
            if self.process.is_alive():
                self.process.terminate()
            self.process.join(2)
            assert not self.process.is_alive()
            self.exit_code = self.process.exitcode
        finally:
            self.pipe.close()
            self.process.close()
        return milliseconds(start, perf_counter())

    def windows_memory(self):
        command = (f'$sampledWorker=Get-Process -Id {self.process.pid}; '
                   '"$($sampledWorker.WorkingSet64),$($sampledWorker.PeakWorkingSet64)"')
        raw = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive",
                                       "-Command", command], text=True)
        return tuple(map(int, raw.strip().split(",")))


class ProcessJob(GenerationWorker):
    """Implements the same GUI-side dispatch and reply protocol for one window."""

    def __init__(self, backend, marks):
        self.backend, self.marks = backend, marks
        self.pending = self.active = None
        self.closed = self.acknowledged = False

    @property
    def busy(self):
        if self.closed:
            self.poll()
        return self.active is not None or self.pending is not None

    def submit(self, request):
        if self.closed or self.busy:
            return False
        self.pending = request
        return True

    submit_hint = submit

    def dispatch(self):
        if self.pending is None:
            return
        self.active, self.pending = self.pending, None
        self.acknowledged = False
        start = perf_counter()
        self.backend.cancelled.shared.value = 0
        data = pickle.dumps((start, encode_request(self.active)), protocol=pickle.HIGHEST_PROTOCOL)
        self.marks["request_encode_ms"] = milliseconds(start, perf_counter())
        self.marks["request_bytes"] = len(data)
        try:
            self.backend.pipe.send_bytes(data)
        except OSError:
            pass  # poll reports a failed worker through the normal request identity

    def poll(self):
        pipe, messages = self.backend.pipe, []
        while self.active is not None:
            try:
                if not pipe.poll():
                    if self.backend.process.is_alive():
                        break
                    messages.append(self._process_failure())
                    break
                start = perf_counter()
                data = pipe.recv_bytes()
            except (EOFError, OSError):
                messages.append(self._process_failure())
                break
            if not self.acknowledged:
                self.marks["worker_begin"], decoded_at = pickle.loads(data)
                self.marks["request_decode_ms"] = milliseconds(self.marks["worker_begin"], decoded_at)
                self.acknowledged = True
                continue
            computed, serialized, cpu = ReplyPipe.header.unpack_from(data)
            message = pickle.loads(data[ReplyPipe.header.size:])
            messages.append(message)
            if not isinstance(message, GenerationProgress):
                self.active = None
                self.marks["worker_end"] = self.marks["enqueued"] = computed
                self.marks["result_encode_ms"] = milliseconds(computed, serialized)
                self.marks["result_wait_ms"] = milliseconds(serialized, start)
                self.marks["child_cpu_ms"] = cpu * 1_000
                self.marks["result_read_decode_ms"] = milliseconds(start, perf_counter())
                self.marks["result_bytes"] = len(data)
        return messages

    def _process_failure(self):
        request, self.active = self.active, None
        detail = "Experimental process worker exited before replying."
        if isinstance(request, HintRequest):
            return HintFinished(request.request_id, request.game_id, request.revision,
                                HintResult(HintStatus.INTERNAL_ERROR, detail=detail))
        return GenerationFinished(request.request_id, error=detail)

    def cancel(self):
        self.pending = None
        if self.active is not None:
            self.backend.cancelled.shared.value = 1

    def close(self):
        self.closed = True
        self.cancel()


def verify_protocol(backend):
    def complete(job, request):
        assert job.submit(request)
        start = perf_counter()
        job.dispatch()
        received = []
        while job.busy and backend.pipe.poll(5):
            received.extend(job.poll())
        assert not job.busy
        return received[-1], milliseconds(start, perf_counter())

    job = ProcessJob(backend, {})
    config = BoardConfig(1, 5, 1)
    request = GenerationRequest(10, config, (0, 0), 0, frozenset(), GenerationOptions())
    result, generation_ms = complete(job, request)
    direct = GenerationWorker()
    direct._run(request, backend.cancelled)
    reference = direct.poll()[-1].result
    assert result.request_id == 10 and result.result.status is reference.status is GenerationStatus.ACCEPTED
    a, b = result.result.accepted, reference.accepted
    assert (a.trace, a.candidate_seed, a.difficulty) == (b.trace, b.candidate_seed, b.difficulty)
    assert a.game._board == b.game._board
    verify_trace(a.game._board, (0, 0), a.trace)

    view = SolverView(config, {(0, 0): 1, (0, 2): 1}, frozenset({(0, 1), (0, 3), (0, 4)}))
    request = HintRequest(11, 22, 33, view, HintOptions())
    reply, hint_ms = complete(job, request)
    assert (reply.request_id, reply.game_id, reply.revision) == (11, 22, 33)
    assert verify_hint(view, reply.result.hint.steps) == reply.result.hint

    expired = GenerationRequest(12, config, (0, 0), 0, frozenset(), GenerationOptions(max_seconds=0))
    assert complete(job, expired)[0].result.status is GenerationStatus.EXECUTION_TIMEOUT
    return generation_ms, hint_ms


def verify_unexpected_exit():
    backend = ProcessBackend()
    try:
        job = ProcessJob(backend, {})
        request = GenerationRequest(15, BoardConfig(16, 30, 99), (8, 15), 2, frozenset(),
                                    GenerationOptions(difficulty=Difficulty.EXPERT))
        assert job.submit(request)
        job.dispatch()
        backend.process.terminate()
        backend.process.join(2)
        messages = job.poll()
        assert not job.busy and messages[-1].request_id == 15 and messages[-1].error
    finally:
        cleanup = backend.close()
    return cleanup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=6)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    jobs, beats, runtimes, transfers = [], [], [], []
    workloads = [item for item in scenarios() if item[0] in
                 {"small_any", "large_easy", "large_expert", "cancel_generation", "close_generation"}
                 or item[2] is not None]
    for trial in range(args.trials):
        backend = ProcessBackend()
        try:
            warm_generation, warm_hint = verify_protocol(backend)
            startup = backend.startup_ms
            for name, settings, fixture, action in workloads[::(-1 if trial % 2 else 1)]:
                def make_worker(marks):
                    transfer_marks.append(marks)
                    return ProcessJob(backend, marks)

                transfer_marks = []
                for mode in (("thread", "process") if trial % 2 == 0 else ("process", "thread")):
                    factory = make_worker if mode == "process" else None
                    result, intervals = measure_job(name, settings, fixture, action, trial, worker_factory=factory)
                    jobs.append(dict(result, mode=mode))
                    beats.extend(dict(name=name, trial=trial, mode=mode, interval_ms=x) for x in intervals)
                fields = ("request_bytes", "request_encode_ms", "request_decode_ms", "result_bytes",
                          "result_encode_ms", "result_wait_ms", "result_read_decode_ms", "child_cpu_ms")
                transfers.append(dict(name=name, trial=trial, **{k: transfer_marks[0].get(k, "") for k in fields}))
            current, peak = backend.windows_memory()
        finally:
            shutdown = backend.close()
        assert backend.exit_code == 0
        runtimes.append(dict(trial=trial, startup_ms=startup, shutdown_ms=shutdown,
                             worker_rss=current, worker_peak_rss=peak, warm_generation_ms=warm_generation,
                             warm_hint_ms=warm_hint))
        print(f"Process trial {trial + 1}/{args.trials}", flush=True)
    failed_reap = verify_unexpected_exit()
    for name, rows in (("jobs", jobs), ("heartbeat", beats), ("transfer", transfers), ("runtime", runtimes),
                       ("failure", [dict(inflight_failure_propagated=True, children_reaped=True,
                                         parent_cleanup_ms=failed_reap)])):
        write_csv(args.output / f"{name}.csv", rows)


if __name__ == "__main__":
    mp.freeze_support()
    main()
