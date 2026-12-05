"""Summarize release validation and check archived deterministic results."""

import argparse
from collections import Counter
from math import sqrt
from pathlib import Path

from benchmarks.phase_08a import write_csv
from benchmarks.phase_08b import MATCH_KEYS, read_rows as matched_rows
from benchmarks.phase_08d_summary import grouped, read_rows, summarize


def wilson(successes, total):
    z = 1.959963984540054
    p = successes / total
    z_squared = z * z
    center = p + z_squared / (2 * total)
    margin = z * sqrt((p * (1 - p) + z_squared / (4 * total)) / total)
    denominator = 1 + z_squared / total
    return max(0.0, (center - margin) / denominator), min(1.0, (center + margin) / denominator)


def operational_summary(suite, rows):
    groups = [("all", "all", "all", rows)]
    for size, by_size in grouped(rows, "configuration"):
        for difficulty, by_tier in grouped(by_size, "difficulty"):
            groups.append((size, difficulty, "all", by_tier))
            groups.extend((size, difficulty, start, items) for start, items in grouped(by_tier, "start"))
    timings, totals = [], []
    for size, difficulty, start, samples in groups:
        successful = [row for row in samples if row["status"] == "ACCEPTED"]
        failures = [row for row in samples if row["status"] != "ACCEPTED"]
        statuses = Counter(row["status"] for row in failures)
        candidate_attempts = sum(int(row["attempts"]) for row in samples)
        count, won = len(samples), len(successful)
        assert candidate_attempts > 0 and all(int(r["attempts"]) <= 100 for r in samples)
        low, high = wilson(won, count)
        totals.append(dict(
            suite=suite, configuration=size, difficulty=difficulty, start=start, requests=count, accepted=won,
            success_rate=won / count, lower_95=low, upper_95=high, candidate_attempts=candidate_attempts,
            candidate_yield=won / candidate_attempts, attempt_limit=statuses["ATTEMPT_LIMIT"],
            request_timeout=statuses["EXECUTION_TIMEOUT"],
            **{key: sum(int(row[key]) for row in samples) for key in (
                "below", "above", "unclassified", "ambiguity", "computational_limits", "timeouts",
                "unresolved_difficulty", "evaluations", "invalid_accepted", "wrong_difficulty",
            )},
        ))
        fields = ("attempts", "core_ms", "outer_ms", "solve_ms", "verification_ms")
        for label, part in (("all", samples), ("accepted", successful), ("failed", failures)):
            timings.extend(summarize(suite, f"{size}/{difficulty}/{start}/{label}", part, fields))
        timings.extend(summarize(suite, f"{size}/{difficulty}/{start}/accepted", successful, ("audit_ms",)))
    return totals, timings


def fixed_summary(rows):
    standard = ("small", "medium", "large")
    classifications = ("TWO_CELL", "THREE_CELL", "LARGER_COMPONENT", "MULTIPLE_INDEPENDENT_COMPONENTS",
                       "UNCONSTRAINED_CELLS", "GLOBAL_ALLOCATIONS", "OTHER")
    groups = [("all", rows), ("standard", [r for r in rows if r["configuration"] in standard]),
              ("custom", [r for r in rows if r["configuration"] not in standard]),
              *grouped(rows, "configuration"), *grouped(rows, "cohort")]
    totals, timings = [], []
    for name, samples in groups:
        statuses = Counter(row["status"] for row in samples)
        minimum = Counter(row["minimum"] for row in samples)
        ambiguity = [r for r in samples if r["status"] == "AMBIGUOUS"]
        categories = Counter(category for row in ambiguity for category in row["classes"].split(";"))
        pairs = [int(r["fifty_fifty_pairs"]) for r in ambiguity]
        totals.append(dict(
            group=name, identities=len(samples), distinct_layouts=len({r["layout_id"] for r in samples}),
            wins=statuses["SOLVED"], ambiguity=statuses["AMBIGUOUS"], limits=statuses["LIMIT_REACHED"],
            verifier_default_limits=sum(int(r["verifier_default_limit"]) for r in samples),
            fifty_fifty_identities=sum(pair > 0 for pair in pairs), fifty_fifty_pairs=sum(pairs),
            **{tier: minimum[tier] for tier in ("EASY", "NORMAL", "HARD", "EXPERT")},
            **{key.lower(): categories[key] for key in classifications},
        ))
        timings.extend(summarize("fixed", name, samples, ("solver_ms", "terminal_solver_ms", "unresolved", "completion")))
        timings.extend(summarize("fixed", name, ambiguity, ("ambiguity_verify_ms", "diagnostics_ms")))
        timings.extend(summarize("fixed", name, [r for r in samples if r["sufficient"]], ("verify_ms",)))
    return totals, timings


def gui_timings(archive, output):
    for label, directory in (
        ("8d_baseline", archive / "phase_08d/baseline"), ("8d_retained", archive / "phase_08d/optimized"),
        ("8e_before_pool", output / "gui"), ("8e_release", output / "gui_final"),
    ):
        if not (directory / "gui_jobs.csv").exists():
            continue
        jobs = read_rows(directory / "gui_jobs.csv")
        renders = read_rows(directory / "gui_render.csv")
        heartbeat = read_rows(directory / "gui_heartbeat.csv")
        exact = {"large_easy", "large_normal", "large_hard", "large_expert"}
        groups = [
            ("startup", jobs), ("hints", [r for r in jobs if r["name"].startswith("hint_")]),
            ("basic_hints", [r for r in jobs if r["hint_technique"] == "BASIC"]),
            ("advanced_hints", [r for r in jobs if r["hint_technique"] not in ("", "BASIC")]),
            ("large_exact", [r for r in jobs if r["name"] in exact]),
            *grouped(jobs, "name"),
        ]
        for name, samples in groups:
            yield from summarize(label, name, samples, [k for k in jobs[0] if k.endswith("_ms")])
        for name, samples in grouped(renders, "configuration"):
            for operation, points in grouped(samples, "operation"):
                yield from summarize(label, f"{name}/{operation}", points, ("milliseconds",))
        for name, samples in [("large_exact", [r for r in heartbeat if r["name"] in exact]),
                              *grouped(heartbeat, "name")]:
            yield from summarize(label, name, samples, ("interval_ms",))
        if (directory / "gui_idle.csv").exists():
            yield from summarize(label, "idle", read_rows(directory / "gui_idle.csv"), ("polls", "cpu_ms", "wall_ms"))
    for name in ("gui.csv", "gui_repeat.csv"):
        ancestor = read_rows(archive / "phase_08a" / name)
        for group, rows in grouped(ancestor, "configuration"):
            for metric, points in grouped(rows, "metric"):
                yield from summarize(f"8a_{name[:-4]}", f"{group}/{metric}", points, ("milliseconds",))
    for label, path in (("8e_before_pool", output / "lifecycle/custom_scroll.csv"),
                        ("8e_release", output / "lifecycle_final/custom_scroll.csv")):
        if path.exists():
            yield from summarize(label, "custom_scroll", read_rows(path), ("milliseconds",))


def deterministic(archive, output):
    for legacy in ("phase_08a", "phase_08b/combined"):
        for workload, keys in MATCH_KEYS.items():
            left = matched_rows(archive / legacy / f"{workload}.csv", keys)
            right = matched_rows(output / "regression/legacy" / f"{workload}.csv", keys)
            assert left.keys() == right.keys(), (legacy, workload)
            changed = [(key, k) for key in left for k in left[key].keys() & right[key].keys()
                       if left[key][k] != right[key][k]]
            fields = {k for _, k in changed}
            allowed = {"proof_id", "prerequisites", "existing_flag_only", "safe_reveal", "technique", "new_flag",
                       "incorrect_flag", "status", "flag_conflict"}
            assert not fields or workload == "hints" and fields <= allowed, (legacy, workload, changed[:10])
            yield dict(reference=legacy, repeat="legacy", file=workload, matching_keys=len(right),
                       changed_rows=len({key for key, _ in changed}), differing_fields=";".join(sorted(fields)))
    for directory, path in (("phase_08c/final_matched", archive / "phase_08c/final_matched"),
                            ("hash123", output / "regression/hash123")):
        for name in ("full_requests", "target_aware_requests", "full_candidates", "target_aware_candidates",
                     "equivalence"):
            old = read_rows(path / f"{name}.csv")
            new = read_rows(output / "regression/hash719" / f"{name}.csv")
            assert len(old) == len(new) and old[0].keys() == new[0].keys()
            keys = [key for key in old[0] if not key.endswith("_ms")]
            assert all(all(a[key] == b[key] for key in keys) for a, b in zip(old, new)), (directory, name)
            yield dict(reference=directory, repeat="hash719", file=name, matching_keys=len(new), changed_rows=0,
                       differing_fields="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root
    archive = Path(__file__).resolve().parent
    fixed = read_rows(root / "boards/fixed.csv")
    assert len(fixed) == len({r["sample_id"] for r in fixed}) == 3_000
    assert all(not int(r["invalid_deductions"]) and not int(r["verifier_failures"]) for r in fixed)
    totals, timings = fixed_summary(fixed)
    write_csv(root / "fixed_summary.csv", totals)
    operational = []
    for suite, count in (("any", 900), ("exact", 720)):
        rows = read_rows(root / f"boards/{suite}.csv")
        assert len(rows) == len({r["seed"] for r in rows}) == count
        assert all(not int(r["invalid_accepted"]) and not int(r["wrong_difficulty"]) for r in rows)
        totals, duration = operational_summary(suite, rows)
        operational.extend(totals)
        timings.extend(duration)
    write_csv(root / "operational_summary.csv", operational)
    write_csv(root / "regression_comparison.csv", deterministic(archive, root))
    timings.extend(gui_timings(archive, root))
    for corpus in ("hints", "targeted_global"):
        if (root / f"play/{corpus}.csv").exists():
            rows = read_rows(root / f"play/{corpus}.csv")
            assert all(not int(row["invalid"]) and not int(row["mutation"]) for row in rows)
            for name, samples in [("all", rows), *grouped(rows, "configuration")]:
                timings.extend(summarize(corpus, name, samples,
                                         ("core_ms", "verify_ms", "flag_ms", "repeat_verify_ms", "prerequisites",
                                          "characters")))
    write_csv(root / "timings.csv", timings)


if __name__ == "__main__":
    main()
