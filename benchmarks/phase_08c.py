"""Compare exact-generation policies on fixed Phase 8B IDs and seeded holdouts."""

import argparse
import csv
import gc
import os
import platform
from itertools import combinations
import subprocess
import tracemalloc
from collections import Counter
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from benchmarks import phase_08a as baseline
from benchmarks.phase_08b import source_digest
from minesweeper.candidate_placement import PlacementStrategy, construct_candidate
from minesweeper.difficulty import Difficulty, evaluate_difficulty
from minesweeper.generation_diagnostics import CORRECTNESS_FAILURES
from minesweeper.generator import EvaluationPolicy, GenerationOptions, GenerationStatus, generate
from minesweeper.solver_session import view_from_game


HERE = Path(__file__).resolve().parent


def holdout_samples(count):
    for sample in baseline.standard_samples():
        if sample.cohort != "historical":
            continue
        for offset in range(count):
            yield replace(sample, seed=92_000 + offset * 3 + sample.seed, cohort="independent_holdout")


def cases(samples, *, tiers=None):
    for sample in samples:
        requested = tiers
        if requested is None:
            requested = (Difficulty.ANY, Difficulty.EASY) if sample.cohort == "custom" else tuple(Difficulty)
        for tier in requested:
            yield sample, tier


def measure(case_list, policy, budget, *, progress=False, strategy=PlacementStrategy.UNIFORM, diversity=None):
    requests, candidates = [], []
    attempts, deadline = (100, 5.0) if budget == "default" else (8, None)
    for index, (sample, tier) in enumerate(case_list, 1):
        request_id = f"{budget}/{sample.sample_id}/{tier.name}"
        options = GenerationOptions(
            difficulty=tier, evaluation_policy=policy, max_attempts=attempts, max_seconds=deadline,
            detailed_diagnostics=True, diagnostic_limits=baseline.DIAGNOSTICS,
            placement_strategy=strategy,
        )
        started = perf_counter()
        result = generate(sample.config, sample.first, sample.seed, options=options)
        wall_ms = (perf_counter() - started) * 1000
        assert result.status is not GenerationStatus.CORRECTNESS_FAILURE, (request_id, result.candidates[-1])
        accepted = result.accepted
        layout, audit_ms = None, 0.0
        if accepted:
            reconstructed = construct_candidate(sample.config, sample.first, accepted.candidate_seed, strategy)
            assert accepted.placement_strategy is strategy
            layout, audit_ms = baseline.audit_accepted(sample, tier, result, layout=reconstructed)
            if diversity is not None:
                diversity.append((sample, accepted, layout))
        reasons = Counter(item.rejection.name for item in result.candidates if item.rejection)
        full_trace = accepted.trace if accepted else ()
        capability_count = sum(len(item.difficulty_outcomes) for item in result.candidates)
        requests.append(dict(
            sample.fields(), request_id=request_id, budget=budget, difficulty=tier.name, policy=policy.value,
            placement=strategy.value, construction_ms=1000 * sum(item.construction_seconds for item in result.candidates),
            max_attempts=attempts, max_seconds=deadline, status=result.status.name, attempts=len(result.candidates),
            accepted_seed=accepted.candidate_seed if accepted else "",
            layout_id=baseline.layout_id(layout) if layout else "",
            proof_id=baseline.stable_digest(full_trace) if accepted else "",
            evaluations=capability_count, classification_ms=1000 * sum(
                item.difficulty_evaluation_seconds for item in result.candidates),
            solver_ms=1000 * sum(item.solver_seconds for item in result.candidates),
            verify_ms=1000 * sum(item.verification_seconds for item in result.candidates), audit_ms=audit_ms,
            core_ms=result.generation_seconds * 1000, outer_ms=wall_ms,
            diagnostic_ms=result.diagnostic_seconds * 1000,
            early_stalls=reasons["TARGET_CAPABILITY_INSUFFICIENT"], guesses=reasons["PROVEN_UNAVOIDABLE_GUESS"],
            limits=reasons["COMPUTATIONAL_LIMIT"] + reasons["DIFFICULTY_UNRESOLVED"],
            candidate_timeouts=reasons["EXECUTION_TIMEOUT"], invalid_accepted=0, wrong_difficulty=0,
        ))
        for candidate in result.candidates:
            assert candidate.rejection not in CORRECTNESS_FAILURES, (request_id, candidate)
            assert not candidate.diagnostic_error, (request_id, candidate)
            ambiguity = candidate.ambiguity
            outcomes = candidate.difficulty_outcomes
            if candidate.proven_unavoidable_guess:
                assert candidate.capability.name == "GLOBAL" and candidate.solver_status.name == "AMBIGUOUS"
                assert ambiguity is not None
            candidates.append(dict(
                request_id=request_id, attempt=candidate.attempt, candidate_seed=candidate.candidate_seed,
                capability=candidate.capability.name, status=candidate.solver_status.name if candidate.solver_status else "",
                rejection=candidate.rejection.name if candidate.rejection else "",
                classified=candidate.evaluated_difficulty.name if candidate.evaluated_difficulty else "",
                classification=candidate.difficulty_status.name if candidate.difficulty_status else "",
                outcome_sequence=";".join(f"{part.capability.name}={part.status.name}" for part in outcomes),
                evaluations=len(outcomes), rounds=sum(part.deduction_rounds for part in outcomes),
                search_nodes=sum(part.search_nodes for part in outcomes),
                revealed=candidate.revealed_safe_cells, unresolved=candidate.unresolved_cells,
                ambiguity_classes=";".join(item.name for item in ambiguity.classifications) if ambiguity else "",
                fifty_fifty_pairs=len(ambiguity.exact_fifty_fifty_pairs) if ambiguity else "",
                ambiguity_id=baseline.stable_digest(ambiguity) if ambiguity else "",
                classification_ms=candidate.difficulty_evaluation_seconds * 1000,
                construction_ms=candidate.construction_seconds * 1000,
                solver_ms=candidate.solver_seconds * 1000, verify_ms=candidate.verification_seconds * 1000,
                diagnostic_ms=candidate.diagnostic_seconds * 1000,
            ))
        if progress and index % 15 == 0:
            print(f"{policy.value} {budget}: {index} requests", flush=True)
    return requests, candidates


def save(output, name, results):
    requests, candidates = results
    baseline.write_csv(output / f"{name}_requests.csv", requests)
    baseline.write_csv(output / f"{name}_candidates.csv", candidates)


def compare(full, target):
    full_requests, full_candidates = full
    target_requests, target_candidates = target
    for left, right in zip(full_requests, target_requests, strict=True):
        for field in ("request_id", "status", "accepted_seed", "layout_id", "proof_id"):
            assert left[field] == right[field], (field, left, right)
    rows = []
    for left, right in zip(full_candidates, target_candidates, strict=True):
        assert (left["request_id"], left["attempt"], left["candidate_seed"]) == (
            right["request_id"], right["attempt"], right["candidate_seed"],
        )
        assert bool(left["rejection"]) == bool(right["rejection"]), (left, right)
        expected = left["outcome_sequence"].split(";") if left["outcome_sequence"] else []
        observed = right["outcome_sequence"].split(";") if right["outcome_sequence"] else []
        assert expected[:len(observed)] == observed, (left, right)
        if left["rejection"] != right["rejection"]:
            assert right["rejection"] in ("TARGET_CAPABILITY_INSUFFICIENT", "DIFFICULTY_UNRESOLVED"), (left, right)
        rows.append(dict(
            request_id=left["request_id"], attempt=left["attempt"], candidate_seed=left["candidate_seed"],
            full_rejection=left["rejection"], target_rejection=right["rejection"],
            evaluations_saved=left["evaluations"] - right["evaluations"],
            rounds_saved=left["rounds"] - right["rounds"], search_nodes_saved=left["search_nodes"] - right["search_nodes"],
        ))
    return rows


def compare_phase_08b(full):
    requests, candidates = full
    path = HERE / "phase_08b" / "combined"
    with (path / "generation.csv").open(encoding="utf-8", newline="") as stream:
        for old, new in zip(csv.DictReader(stream), requests, strict=True):
            assert old["candidate_seed"] == str(new["accepted_seed"]), (old, new)
            for field in ("request_id", "status", "layout_id", "proof_id"):
                assert old[field] == new[field], (field, old, new)
    with (path / "candidates.csv").open(encoding="utf-8", newline="") as stream:
        for old, new in zip(csv.DictReader(stream), candidates, strict=True):
            for field in ("request_id", "attempt", "candidate_seed", "rejection", "ambiguity_id"):
                assert old[field] == str(new[field]), (field, old, new)


def memory_rows():
    selected = tuple(cases((sample for sample in baseline.standard_samples()
                            if sample.configuration == "large" and sample.start == "center"
                            and sample.cohort == "historical"),
                           tiers=(Difficulty.EASY, Difficulty.NORMAL, Difficulty.EXPERT)))
    # Warm the shared geometry outside the allocation probe for both policies.
    for sample, _ in selected:
        construct_candidate(sample.config, sample.first, sample.seed)
    order = tuple(EvaluationPolicy)
    for trial, policies in enumerate((order, order[::-1]), 1):
        for policy in policies:
            gc.collect()
            tracemalloc.start()
            try:
                measure(selected, policy, "work")
                retained, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            yield dict(trial=trial, policy=policy.value, requests=len(selected), traced_retained_bytes=retained,
                       traced_peak_bytes=peak)


def measure_diversity(diversity, strategy):
    for sample, accepted, layout in diversity:
        view = view_from_game(accepted.game)
        config = sample.config
        frontier = {near for clue in view.revealed for near in config.neighbors(clue) if near in view.hidden}
        pair_count = sum(near in layout.mines for mine in layout.mines for near in config.neighbors(mine)) // 2
        shape = min(
            tuple(sorted((config.rows - 1 - r if flip_rows else r, config.columns - 1 - c if flip_cols else c)
                         for r, c in layout.mines))
            for flip_rows in (False, True) for flip_cols in (False, True)
        )
        yield dict(
            sample_id=sample.sample_id, start=sample.start, placement=strategy.value, seed=accepted.candidate_seed,
            layout_id=baseline.layout_id(layout), reflection_id=baseline.stable_digest(shape),
            opening_ratio=len(view.revealed) / (config.rows * config.columns - config.mine_count),
            opening_frontier=len(frontier), adjacent_mine_pairs=pair_count, rounds=len(accepted.trace),
            advanced_records=sum(not item.technique.name.startswith("GUARANTEED_")
                                 for batch in accepted.trace for item in batch),
        )


def placement_study(output, count, *, development):
    offset = 94_000 if development else 97_000
    samples = tuple(
        replace(sample, cohort="placement_development" if development else "placement_holdout",
                seed=offset + index * 3 + sample.seed)
        for sample in baseline.standard_samples()
        if sample.configuration == "large" and sample.cohort == "historical"
        for index in range(count)
    )
    spatial = []
    for strategy in PlacementStrategy:
        accepted_layouts = []
        measured = measure(tuple(cases(samples, tiers=(Difficulty.EASY,))), EvaluationPolicy.TARGET_AWARE,
                           "work" if development else "default", strategy=strategy, diversity=accepted_layouts)
        save(output, strategy.value, measured)
        baseline.write_csv(output / f"{strategy.value}_diversity.csv",
                           measure_diversity(accepted_layouts, strategy))
        for (left, _, layout_a), (right, _, layout_b) in combinations(accepted_layouts, 2):
            if left.start == right.start:
                spatial.append(dict(placement=strategy.value, start=left.start, left=left.sample_id,
                                    right=right.sample_id,
                                    mine_fraction_changed=len(layout_a.mines ^ layout_b.mines)
                                    / (2 * layout_a.config.mine_count)))
    baseline.write_csv(output / "spatial_variation.csv", spatial)
    if development:
        fixed = []
        for strategy in PlacementStrategy:
            for sample in samples:
                layout = construct_candidate(sample.config, sample.first, sample.seed, strategy)
                result = evaluate_difficulty(layout, sample.first, collect_metrics=False)
                assert result.rejection not in CORRECTNESS_FAILURES, (sample, result)
                fixed.append(dict(sample_id=sample.sample_id, placement=strategy.value,
                                  layout_id=baseline.layout_id(layout), status=result.status.name,
                                  difficulty=result.difficulty.name if result.difficulty else "",
                                  independently_verified=int(result.verified)))
        baseline.write_csv(output / "fixed_candidate_classification.csv", fixed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("matched", "operational", "holdout", "operational-control", "memory",
                                            "placement-development", "placement-holdout"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--order", choices=("full-first", "target-first"), default="full-first")
    parser.add_argument("--holdouts-per-start", type=int, default=8)
    args = parser.parse_args()
    if args.holdouts_per_start < 1:
        parser.error("--holdouts-per-start must be positive")
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE, text=True).strip()
    baseline.write_csv(output / f"metadata_{args.suite}.csv", [
        dict(suite=args.suite, base_revision=revision, platform=platform.platform(), python=platform.python_version(),
             production_sha256=source_digest(), hash_seed=os.environ.get("PYTHONHASHSEED", ""), order=args.order,
             holdouts_per_start=args.holdouts_per_start),
    ])
    if args.suite == "memory":
        baseline.write_csv(output / "memory.csv", memory_rows())
        return
    if args.suite in ("placement-development", "placement-holdout"):
        placement_study(output, args.holdouts_per_start, development=args.suite == "placement-development")
        return
    if args.suite == "operational-control":
        controls = tuple(cases((sample for sample in baseline.standard_samples() if sample.configuration == "large"),
                               tiers=(Difficulty.ANY, Difficulty.EXPERT)))
        runs = {policy: ([], []) for policy in EvaluationPolicy}
        for index, case in enumerate(controls):
            policies = tuple(EvaluationPolicy)
            if index % 2:
                policies = policies[::-1]
            for policy in policies:
                request_rows, candidate_rows = measure((case,), policy, "default")
                runs[policy][0].extend(request_rows)
                runs[policy][1].extend(candidate_rows)
        for policy, measured in runs.items():
            save(output, policy.value, measured)
        return
    samples = (*baseline.standard_samples(), *baseline.custom_samples())
    if args.suite == "matched":
        policies = list(reversed(tuple(EvaluationPolicy))) if args.order == "full-first" else list(EvaluationPolicy)
        runs = {}
        for policy in policies:
            runs[policy] = measure(tuple(cases(samples)), policy, "work", progress=True)
            save(output, policy.value, runs[policy])
        compare_phase_08b(runs[EvaluationPolicy.FULL])
        baseline.write_csv(output / "equivalence.csv", compare(runs[EvaluationPolicy.FULL],
                                                               runs[EvaluationPolicy.TARGET_AWARE]))
    else:
        if args.suite == "holdout":
            samples = tuple(holdout_samples(args.holdouts_per_start))
        results = measure(tuple(cases(samples)), EvaluationPolicy.TARGET_AWARE, "default", progress=True)
        save(output, args.suite, results)


if __name__ == "__main__":
    main()
