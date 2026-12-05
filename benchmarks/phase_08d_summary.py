"""Summarize Phase 8D observations and check matched correctness results."""

import argparse
import csv
import math
from collections import Counter
from itertools import groupby
from pathlib import Path
from statistics import mean, median

from benchmarks.phase_08a import write_csv


def read_rows(path):
    with path.open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


def grouped(rows, field):
    key = lambda row: row[field]
    return ((value, list(items)) for value, items in groupby(sorted(rows, key=key), key))


def summarize(variant, group, rows, fields):
    for field in fields:
        values = sorted(float(row[field]) for row in rows if row.get(field, "") != "")
        if values:
            yield dict(variant=variant, group=group, metric=field, n=len(values), mean=mean(values),
                       median=median(values), p95=values[math.ceil(.95 * len(values)) - 1], maximum=values[-1])


def hint_summaries(root):
    policies = {v: read_rows(root / v / "hints.csv") for v in ("baseline", "optimized")}
    observed = [[(r["sample_id"], r["visible_id"]) for r in rows] for rows in policies.values()]
    assert observed[0] == observed[1] and len(observed[0]) == len(set(observed[0]))
    timings, groups = [], []
    for variant, rows in policies.items():
        partitions = [(("all", "all"), rows)]
        for name in ("size", "difficulty", "stage", "cohort", "flags"):
            partitions.extend(((name, group), samples) for group, samples in grouped(rows, name))
        for (name, group), samples in partitions:
            counts = Counter(r["outcome"] for r in samples)
            techniques = Counter(r["technique"] for r in samples)
            sums = {key: sum(int(r[key]) for r in samples) for key in (
                "verified", "safe_reveal", "new_flag", "incorrect_flag", "existing_flag_only",
                "proven_ambiguity", "flag_audit_unresolved", "invalid", "mutation",
            )}
            assert sums["invalid"] == sums["mutation"] == 0
            groups.append(dict(variant=variant, category=name, group=group, requests=len(samples), **sums,
                               contradictions=counts["CONTRADICTORY_ASSUMPTIONS"], limits=counts["LIMIT_REACHED"],
                               **{key: techniques[key] for key in ("BASIC", "SUBSET", "CSP", "GLOBAL")}))
            label = f"hints/{name}/{group}"
            timings.extend(summarize(variant, label, samples, (
                "snapshot_ms", "inference_ms", "verify_ms", "flag_ms", "core_ms", "inference_rounds",
                "verifier_search_nodes", "verifier_global_work", "verifier_subset_steps",
            )))
            verified = [r for r in samples if int(r["verified"])]
            timings.extend(summarize(variant, label, verified, ("prerequisites", "characters")))
    return timings, groups


def gui_summaries(root):
    exact = {"large_easy", "large_normal", "large_hard", "large_expert"}
    for variant in ("baseline", "polling", "optimized", "thread", "process"):
        process_trial = variant in ("thread", "process")
        folder = root / ("process" if process_trial else variant)
        if not folder.exists():
            continue
        jobs = read_rows(folder / ("jobs.csv" if process_trial else "gui_jobs.csv"))
        heartbeat = read_rows(folder / ("heartbeat.csv" if process_trial else "gui_heartbeat.csv"))
        if process_trial:
            jobs = [r for r in jobs if r["mode"] == variant]
            heartbeat = [r for r in heartbeat if r["mode"] == variant]
        job_fields = [f for f in jobs[0] if f.endswith("_ms") and f != "heartbeat_ms_requested"]
        labels = [
            ("all", jobs), ("hint", [r for r in jobs if r["name"].startswith("hint_")]),
            ("basic", [r for r in jobs if r["hint_technique"] == "BASIC"]),
            ("advanced", [r for r in jobs if r["hint_technique"] not in ("", "BASIC")]),
            ("exact_large", [r for r in jobs if r["name"] in exact]),
            ("any", [r for r in jobs if r["name"].endswith("_any")]),
        ]
        for name, rows in [*labels, *grouped(jobs, "name")]:
            yield from summarize(variant, f"gui/{name}", rows, job_fields)
        for name, rows in [("all", heartbeat), ("exact_large", [r for r in heartbeat if r["name"] in exact]),
                           *grouped(heartbeat, "name")]:
            yield from summarize(variant, f"heartbeat/{name}", rows, ("interval_ms",))
        if process_trial:
            continue
        for configuration, rows in grouped(read_rows(folder / "gui_render.csv"), "configuration"):
            for operation, samples in grouped(rows, "operation"):
                yield from summarize(variant, f"render/{configuration}/{operation}", samples, ("milliseconds",))
        if (folder / "gui_idle.csv").exists():
            yield from summarize(variant, "gui/idle", read_rows(folder / "gui_idle.csv"),
                                 ("wall_ms", "cpu_ms", "polls"))
    if (root / "process").exists():
        runtime = read_rows(root / "process/runtime.csv")
        transfers = read_rows(root / "process/transfer.csv")
        yield from summarize("process", "process/runtime", runtime, tuple(k for k in runtime[0] if k != "trial"))
        fields = tuple(k for k in transfers[0] if k not in ("name", "trial"))
        for name, rows in [("all", transfers), *grouped(transfers, "name")]:
            yield from summarize("process", f"process/transfer/{name}", rows, fields)


def verify_regressions(root):
    archived = Path(__file__).parent
    comparisons = (
        ("phase_08a", "reference", ("engine_sweep.csv", "reference.csv", "paths.csv")),
        ("phase_08c/final_matched", "generation_regression", (
            "full_requests.csv", "full_candidates.csv", "target_aware_requests.csv",
            "target_aware_candidates.csv", "equivalence.csv",
        )),
    )
    for baseline, current, files in comparisons:
        for name in files:
            old, new = read_rows(archived / baseline / name), read_rows(root / current / name)
            assert len(old) == len(new) and old[0].keys() == new[0].keys(), name
            keys = [k for k in old[0] if k != "seconds" and not k.endswith("_ms")]
            assert all(all(a[k] == b[k] for k in keys) for a, b in zip(old, new)), name
            yield dict(baseline=baseline, workload=name, rows=len(new), non_timing_fields=len(keys), matched=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    timings, groups = hint_summaries(args.root)
    write_csv(args.root / "hint_groups.csv", groups)
    write_csv(args.root / "timings.csv", [*timings, *gui_summaries(args.root)])
    write_csv(args.root / "regression.csv", verify_regressions(args.root))


if __name__ == "__main__":
    main()
