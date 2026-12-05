"""Fixed-candidate and operational generation audits for the release candidate."""

import argparse
from collections import Counter
from dataclasses import replace
from itertools import islice
from pathlib import Path
from random import Random
from time import perf_counter

from benchmarks import phase_08a as reference
from benchmarks.phase_08_reference import adjacent, coordinates
from minesweeper import Board, BoardConfig, Game
from minesweeper.advanced_solver import SolverCapability
from minesweeper.desktop.settings import MAX_COLUMNS, MAX_ROWS
from minesweeper.difficulty import Difficulty
from minesweeper.generation_diagnostics import (
    CORRECTNESS_FAILURES,
    DiagnosticLimits,
    describe_ambiguity,
    visible_progress,
)
from minesweeper.generator import GenerationOptions, GenerationStatus, generate
from minesweeper.proof_checker import ProofChecker
from minesweeper.solution_trace import invalid_claim_count, verify_trace
from minesweeper.solver_limits import LimitReached
from minesweeper.solver_session import SolverStatus, solve, view_from_game


def fixed_samples():
    reference_cases = list(reference.standard_samples(solver=True))
    for case_index in range(0, len(reference_cases), 3):
        historic, *regression = reference_cases[case_index:case_index + 3]
        yield historic
        for sample in regression:
            yield reference.Sample(sample.configuration, sample.config, sample.start, sample.first,
                                   sample.seed, "regression")
        for seed in Random(830_501 + case_index).sample(range(2**30, 2**31), 297):
            yield reference.Sample(historic.configuration, historic.config, historic.start, historic.first,
                                   seed, "fixed_holdout")
    custom = (
        ("single", (1, 1, 0)), ("horizontal", (1, 13, 5)), ("vertical", (13, 1, 5)),
        ("rectangle", (6, 11, 15)), ("empty", (5, 7, 0)), ("dense", (4, 6, 23)),
        ("fallback", (5, 5, 20)), ("desktop_max", (MAX_ROWS, MAX_COLUMNS, 390)),
        ("large_engine", (52, 72, 390)), ("small_rectangle", (3, 5, 5)),
    )
    for index, (name, dims) in enumerate(custom):
        config = BoardConfig(*dims)
        for i, seed in enumerate(Random(830_601 + index).sample(range(2**30, 2**31), 30)):
            start, first = starts(config)[i % 3]
            yield reference.Sample(name, config, start, first, seed, "custom_holdout")


def starts(config):
    return (("center", (config.rows // 2, config.columns // 2)),
            ("edge", (0, config.columns // 2)), ("corner", (0, 0)))


def audit_layout(layout, sample):
    config, first = sample.config, sample.first
    assert layout.config == config and len(layout.mines) == config.mine_count, sample
    cells = coordinates(config.rows, config.columns)
    protected = {cell for cell in cells if cell == first or adjacent(cell, first)}
    if len(cells) - len(protected) < config.mine_count:
        protected = {first}
    assert not (protected & layout.mines), sample
    return len(protected)


def fixed_proof_check(check):
    try:
        check(reference.LIMITS)
        return False, ""
    except LimitReached:
        extended = replace(reference.LIMITS, max_search_nodes=1_000_000, max_global_work=1_000_000)
        try:
            check(extended)
            return True, ""
        except LimitReached as error:
            return True, error.kind.name


def fixed_case(sample):
    layout = Board.generate(sample.config, sample.first, Random(sample.seed))
    protected = audit_layout(layout, sample)
    records, invalid, solver_times = [], 0, []
    winner = ambiguity = None
    default_verifier_limit, verifier_limit = False, ""
    verify_ms = ambiguity_verify_ms = diagnostics_ms = 0.0
    for tier in SolverCapability:
        game = Game.from_layout(layout, sample.first)
        began = perf_counter()
        run = solve(game, tier, limits=reference.LIMITS)
        solver_times.append((perf_counter() - began) * 1000)
        invalid += invalid_claim_count(layout, run.rounds)
        assert not invalid and run.status in (SolverStatus.SOLVED, SolverStatus.STALLED,
                                              SolverStatus.AMBIGUOUS, SolverStatus.LIMIT_REACHED), (sample, tier, run)
        records.append(run.status.name)
        if run.status is SolverStatus.SOLVED:
            began = perf_counter()
            default_verifier_limit, verifier_limit = fixed_proof_check(
                lambda limits: verify_trace(layout, sample.first, run.rounds, tier, limits=limits))
            verify_ms = (perf_counter() - began) * 1000
            if not verifier_limit:
                winner = tier
            break
        if run.status is SolverStatus.AMBIGUOUS:
            assert tier is SolverCapability.GLOBAL and run.ambiguity_proof is not None, sample
            began = perf_counter()
            terminal_view = view_from_game(game, run.confirmed_mines)
            default_verifier_limit, verifier_limit = fixed_proof_check(
                lambda limits: ProofChecker(limits).verify_ambiguity(terminal_view, run.ambiguity_proof))
            ambiguity_verify_ms = (perf_counter() - began) * 1000
            if verifier_limit:
                break
            began = perf_counter()
            ambiguity = describe_ambiguity(run, DiagnosticLimits(max_components=2_000))
            diagnostics_ms = (perf_counter() - began) * 1000
            break
    revealed, unresolved = visible_progress(sample.config, game, run)
    minimum = Difficulty.for_capability(winner).name if winner is not None and all(
        outcome == SolverStatus.STALLED.name for outcome in records[:-1]) else ""
    return dict(
        sample.fields(), layout_id=reference.layout_id(layout), protected_cells=protected,
        status=SolverStatus.LIMIT_REACHED.name if verifier_limit else run.status.name,
        inference_status=run.status.name, verifier_default_limit=int(default_verifier_limit),
        verifier_limit=verifier_limit,
        minimum=minimum, sufficient=winner.name if winner is not None else "", evaluations=len(records),
        capability_outcomes=";".join(records), proof_id=reference.stable_digest(run.rounds),
        ambiguity_id=reference.stable_digest(run.ambiguity_proof) if ambiguity else "",
        classes=";".join(item.name for item in ambiguity.classifications) if ambiguity else "",
        fifty_fifty_pairs=len(ambiguity.exact_fifty_fifty_pairs) if ambiguity else 0,
        components=ambiguity.ambiguous_components if ambiguity else 0,
        component_sizes=";".join(map(str, ambiguity.component_sizes)) if ambiguity else "",
        assignment_counts=";".join(map(str, ambiguity.feasible_assignment_counts)) if ambiguity else "",
        outside=ambiguity.unconstrained_cells if ambiguity else 0,
        diagnostics_complete=ambiguity.complete if ambiguity else "",
        revealed=revealed, completion=revealed / (sample.config.rows * sample.config.columns - sample.config.mine_count),
        unresolved=unresolved, terminal_limit=run.limit_kind.name if run.limit_kind else "",
        limiting_capabilities=records.count(SolverStatus.LIMIT_REACHED.name),
        solver_ms=sum(solver_times), terminal_solver_ms=solver_times[-1],
        verify_ms=verify_ms, ambiguity_verify_ms=ambiguity_verify_ms, diagnostics_ms=diagnostics_ms,
        invalid_deductions=invalid, verifier_failures=0,
    )


def generation_samples(suite):
    groups = tuple(sample for sample in reference.standard_samples() if sample.cohort == "historical")
    exact = tuple(tier for tier in Difficulty if tier is not Difficulty.ANY)
    tiers, count = ((Difficulty.ANY,), 100) if suite == "any" else (exact, 20)
    seed_pool = Random(8_532 if suite == "any" else 8_533).sample(range(2**31, 2**32),
                                                                len(groups) * len(tiers) * count)
    seeds = iter(seed_pool)
    for case in groups:
        for tier in tiers:
            for _ in range(count):
                yield reference.Sample(case.configuration, case.config, case.start, case.first, next(seeds),
                                       "operational_holdout"), tier


def operational_case(sample, tier):
    options = GenerationOptions(difficulty=tier)
    start = perf_counter()
    result = generate(sample.config, sample.first, sample.seed, options=options)
    outer_ms = (perf_counter() - start) * 1000
    accepted = result.accepted
    invalid = [r for r in result.candidates if r.rejection in CORRECTNESS_FAILURES]
    assert not invalid and result.status not in (GenerationStatus.CORRECTNESS_FAILURE, GenerationStatus.CANCELLED), (
        sample, tier, result)
    layout_id, proof_id, audit_ms = "", "", 0.0
    if accepted:
        start = perf_counter()
        layout, _ = reference.audit_accepted(sample, tier, result)
        audit_layout(layout, sample)
        assert accepted.placement_strategy is options.placement_strategy
        assert view_from_game(accepted.game.restart()) == view_from_game(accepted.game)
        if tier is not Difficulty.ANY:
            fresh = solve(Game.from_layout(layout, sample.first, initial_flags=accepted.initial_flags),
                          tier.capability, limits=reference.LIMITS)
            assert fresh.status is SolverStatus.SOLVED and fresh.rounds == accepted.trace, (sample, tier, fresh)
        layout_id, proof_id = reference.layout_id(layout), reference.stable_digest(accepted.trace)
        audit_ms = (perf_counter() - start) * 1000
    rejected = Counter(item.rejection.name for item in result.candidates if item.rejection)
    return dict(
        sample.fields(), difficulty=tier.name, policy=options.effective_evaluation_policy.value,
        status=result.status.name, attempts=len(result.candidates), accepted_seed=accepted.candidate_seed if accepted else "",
        layout_id=layout_id, proof_id=proof_id, core_ms=result.generation_seconds * 1000, outer_ms=outer_ms,
        audit_ms=audit_ms, solve_ms=1_000 * sum(r.solver_seconds for r in result.candidates),
        verification_ms=1_000 * sum(r.verification_seconds for r in result.candidates),
        evaluations=sum(len(r.difficulty_outcomes) if tier is not Difficulty.ANY else int(r.solver_status is not None)
                        for r in result.candidates),
        below=rejected["DIFFICULTY_BELOW"], above=rejected["DIFFICULTY_ABOVE"],
        unclassified=rejected["TARGET_CAPABILITY_INSUFFICIENT"], ambiguity=rejected["PROVEN_UNAVOIDABLE_GUESS"],
        computational_limits=rejected["COMPUTATIONAL_LIMIT"], timeouts=rejected["EXECUTION_TIMEOUT"],
        unresolved_difficulty=rejected["DIFFICULTY_UNRESOLVED"],
        invalid_accepted=0, wrong_difficulty=0,
        rejections=";".join(f"{key}={n}" for key, n in sorted(rejected.items())),
        candidate_sequence_id=reference.stable_digest(tuple(
            (r.candidate_seed, r.solver_status, r.rejection, r.evaluated_difficulty) for r in result.candidates)),
    )


def progress(rows):
    for index, row in enumerate(rows, 1):
        if index % 100 == 0:
            print(f"Audited {index} records", flush=True)
        yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--suite", choices=("fixed", "any", "exact"), required=True)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    rows = (map(fixed_case, fixed_samples()) if args.suite == "fixed" else
            (operational_case(sample, tier) for sample, tier in generation_samples(args.suite)))
    args.output.mkdir(parents=True, exist_ok=True)
    reference.write_csv(args.output / f"{args.suite}.csv", progress(islice(rows, args.limit)))


if __name__ == "__main__":
    main()
