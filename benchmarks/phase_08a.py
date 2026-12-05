"""Reproduce the pre-optimization solver, generator, hint, and desktop baseline."""

import argparse
import csv
import hashlib
import json
import os
import platform
import subprocess
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from random import Random
from time import perf_counter

from benchmarks import phase_07
from benchmarks.phase_08_audit import AuditFailure, alternate_play, exact_state_sweep, require
from benchmarks.phase_08_reference import adjacent, coordinates, engine_sweep
from minesweeper import Board, BoardConfig, BoardPreset, Game, GameState, Position
from minesweeper.advanced_solver import SolverCapability
from minesweeper.difficulty import Difficulty, evaluate_difficulty
from minesweeper.generation_diagnostics import CORRECTNESS_FAILURES, DiagnosticLimits, describe_ambiguity
from minesweeper.generator import GenerationOptions, GenerationStatus, generate
from minesweeper.hint_presentation import HintLevel, present_hint
from minesweeper.hints import HintOptions, find_hint
from minesweeper.proof_checker import ProofChecker
from minesweeper.solution_trace import invalid_claim_count, verify_trace
from minesweeper.solver_limits import SolverLimits
from minesweeper.solver_session import SolverStatus, solve, view_from_game


HERE = Path(__file__).resolve().parent
LIMITS = SolverLimits()
DIAGNOSTICS = DiagnosticLimits(max_seconds=None)
WORK_ATTEMPTS = 8
HOLDOUT_CANDIDATE_SEEDS = {
    ("large", "center"): 1147212859924743313,
    ("large", "corner"): 2411295642638442767,
}


@dataclass(frozen=True)
class Sample:
    configuration: str
    config: BoardConfig
    start: str
    first: Position
    seed: int
    cohort: str

    @property
    def sample_id(self) -> str:
        return f"{self.configuration}/{self.start}/{self.seed}"

    def fields(self) -> dict:
        return dict(sample_id=self.sample_id, configuration=self.configuration, cohort=self.cohort,
                    rows=self.config.rows, columns=self.config.columns, mines=self.config.mine_count,
                    start=self.start, row=self.first[0], column=self.first[1], seed=self.seed)


def standard_samples(*, solver: bool = False):
    for preset in BoardPreset:
        config = preset.config
        for index, (start, first) in enumerate((
            ("center", (config.rows // 2, config.columns // 2)),
            ("edge", (0, config.columns // 2)), ("corner", (0, 0)),
        )):
            yield Sample(preset.name.lower(), config, start, first, index, "historical")
            yield Sample(preset.name.lower(), config, start, first, 81_001 + index, "holdout")
            if solver:
                yield Sample(preset.name.lower(), config, start, first, 81_011 + index, "holdout")


def custom_samples():
    for name, dims, first in (
        ("single", (1, 1, 0), (0, 0)), ("narrow", (1, 9, 5), (0, 4)),
        ("rectangle", (6, 11, 17), (0, 5)), ("dense", (3, 5, 14), (1, 2)),
        ("empty", (5, 7, 0), (0, 0)),
    ):
        yield Sample(name, BoardConfig(*dims), "custom", first, 81_021, "custom")


def stable_digest(fields) -> str:
    return hashlib.sha256(repr(fields).encode("utf-8")).hexdigest()[:16]


def layout_id(layout: Board) -> str:
    return stable_digest((layout.config, sorted(layout.mines)))


def trace_id(trace) -> str:
    return stable_digest(tuple(tuple((step.technique.name, step.safe_cells, step.mine_cells) for step in batch)
                               for batch in trace))


def solver_rows(*, detailed: bool = False):
    for sample in (*standard_samples(solver=True), *custom_samples()):
        layout = Board.generate(sample.config, sample.first, Random(sample.seed))
        for capability in SolverCapability:
            game = Game.from_layout(layout, sample.first)
            started = perf_counter()
            run = solve(game, capability, limits=LIMITS)
            solver_ms = (perf_counter() - started) * 1000
            invalid = invalid_claim_count(layout, run.rounds)
            assert invalid == 0 and run.status not in (SolverStatus.INCONSISTENT, SolverStatus.NOT_STARTED), (
                sample, capability, run,
            )
            verified_ms = diagnostic_ms = ambiguity_verify_ms = 0.0
            odds = sizes = ""
            if run.status is SolverStatus.SOLVED:
                started = perf_counter()
                verify_trace(layout, sample.first, run.rounds, capability, limits=LIMITS)
                verified_ms = (perf_counter() - started) * 1000
            elif run.status is SolverStatus.AMBIGUOUS:
                started = perf_counter()
                ProofChecker(LIMITS).verify_ambiguity(view_from_game(game, run.confirmed_mines), run.ambiguity_proof)
                ambiguity_verify_ms = (perf_counter() - started) * 1000
                started = perf_counter()
                detail = describe_ambiguity(run, DIAGNOSTICS)
                diagnostic_ms = (perf_counter() - started) * 1000
                odds, sizes = len(detail.exact_fifty_fifty_pairs), ";".join(map(str, detail.component_sizes))
            row = dict(sample.fields(), capability=capability.name, layout_id=layout_id(layout),
                       status=run.status.name, rounds=len(run.rounds), deductions=len(run.deductions),
                       trace_id=trace_id(run.rounds), revealed=len(view_from_game(game).revealed),
                       search_nodes=sum(component.nodes for component in run.component_results),
                       assignments=sum(component.assignments_examined for component in run.component_results),
                       max_component=max((len(part.component.variables) for part in run.component_results), default=0),
                       solver_ms=solver_ms, verify_ms=verified_ms, ambiguity_verify_ms=ambiguity_verify_ms,
                       diagnostics_ms=diagnostic_ms,
                       fifty_fifty_pairs=odds, ambiguous_sizes=sizes, invalid=invalid)
            if detailed:
                row.update(
                    proof_id=stable_digest(run.rounds),
                    search_id=stable_digest(tuple((part.component, part.proof, part.nodes, part.assignments_examined,
                                                   part.limit, part.limit_kind) for part in run.component_results)),
                    ambiguity_id=stable_digest(run.ambiguity_proof), confirmed_id=stable_digest(sorted(run.confirmed_mines)),
                )
            yield row


def audit_accepted(sample: Sample, difficulty: Difficulty, result, *, layout: Board | None = None) -> tuple[Board, float]:
    started = perf_counter()
    accepted = result.accepted
    if layout is None:
        layout = Board.generate(sample.config, sample.first, Random(accepted.candidate_seed))
    view = view_from_game(accepted.game)
    require(layout == accepted.game._board and accepted.game.restart()._board is accepted.game._board,
            "Returned or restarted game differs from the seeded layout.", view)
    neutral = Game.from_layout(layout, sample.first, initial_flags=accepted.initial_flags)
    require(view_from_game(neutral) == view, "Returned opening state differs from the seed replay.", view)
    cells = coordinates(sample.config.rows, sample.config.columns)
    protected = {cell for cell in cells if cell == sample.first or adjacent(cell, sample.first)}
    if len(cells) - len(protected) < sample.config.mine_count:
        protected = {sample.first}
    require(not (layout.mines & protected), "Accepted layout violates first-click protection.", view)
    capability = difficulty.capability or SolverCapability.GLOBAL
    verify_trace(layout, sample.first, accepted.trace, capability, limits=LIMITS,
                 initial_flags=accepted.initial_flags)
    if difficulty is not Difficulty.ANY:
        require(accepted.difficulty is difficulty, "Accepted board has a different difficulty label.", view)
        for weaker in SolverCapability:
            if weaker >= capability:
                break
            weak = solve(neutral.restart(), weaker, limits=LIMITS)
            require(weak.status is SolverStatus.STALLED, "The minimum capability was not established.",
                    view, weak)
    return layout, (perf_counter() - started) * 1000


def generation_rows(budgets: tuple[str, ...], diagnostics: bool, *, detailed: bool = False, samples=None):
    requests, candidates, paths = [], [], []
    samples = tuple(samples) if samples is not None else (*standard_samples(), *custom_samples())
    for budget in budgets:
        for sample in samples:
            difficulties = tuple(Difficulty) if sample.cohort != "custom" else (Difficulty.ANY, Difficulty.EASY)
            for difficulty in difficulties:
                request_id = f"{budget}/{sample.sample_id}/{difficulty.name}"
                attempts, seconds = (100, 5.0) if budget == "default" else (WORK_ATTEMPTS, None)
                options = GenerationOptions(max_attempts=attempts, max_seconds=seconds, difficulty=difficulty,
                                            detailed_diagnostics=diagnostics, diagnostic_limits=DIAGNOSTICS)
                wall_started = perf_counter()
                result = generate(sample.config, sample.first, sample.seed, options=options)
                wall_ms = (perf_counter() - wall_started) * 1000
                assert result.status is not GenerationStatus.CORRECTNESS_FAILURE, (request_id, result.candidates[-1])
                accepted = result.accepted
                try:
                    layout, audit_ms = audit_accepted(sample, difficulty, result) if accepted else (None, 0.0)
                except AuditFailure as error:
                    error.snapshot.update(request_id=request_id, candidate_seed=accepted.candidate_seed,
                                          capability=str(difficulty.capability), limits=asdict(LIMITS))
                    raise
                rejected = Counter(item.rejection.name for item in result.candidates if item.rejection)
                requests.append(dict(
                    sample.fields(), request_id=request_id, budget=budget, difficulty=difficulty.name,
                    attempt_cap=attempts, deadline_seconds=seconds, detailed_diagnostics=int(diagnostics),
                    status=result.status.name, attempts=len(result.candidates),
                    candidate_seed=accepted.candidate_seed if accepted else "",
                    layout_id=layout_id(layout) if layout else "", trace_id=trace_id(accepted.trace) if accepted else "",
                    solver_ms=1000 * sum(c.solver_seconds for c in result.candidates),
                    verify_ms=1000 * sum(c.verification_seconds for c in result.candidates), audit_ms=audit_ms,
                    core_ms=result.generation_seconds * 1000, wall_ms=wall_ms,
                    diagnostics_ms=result.diagnostic_seconds * 1000,
                    proven_guess=rejected["PROVEN_UNAVOIDABLE_GUESS"],
                    mismatch=rejected["DIFFICULTY_ABOVE"] + rejected["DIFFICULTY_BELOW"],
                    limits=rejected["COMPUTATIONAL_LIMIT"], timeouts=rejected["EXECUTION_TIMEOUT"],
                    unclassified=rejected["DIFFICULTY_UNRESOLVED"], invalid_accepted=0, incorrect_difficulty=0,
                ))
                if detailed:
                    requests[-1]["proof_id"] = stable_digest(accepted.trace) if accepted else ""
                for record in result.candidates:
                    ambiguity = record.ambiguity
                    outcomes = record.difficulty_outcomes
                    assert record.rejection not in CORRECTNESS_FAILURES, (request_id, record)
                    candidates.append(dict(
                        request_id=request_id, attempt=record.attempt, candidate_seed=record.candidate_seed,
                        capability=record.capability.name, status=record.solver_status.name if record.solver_status else "",
                        rejection=record.rejection.name if record.rejection else "", detail=record.detail or "",
                        classification=record.difficulty_status.name if record.difficulty_status else "",
                        evaluated_difficulty=record.evaluated_difficulty.name if record.evaluated_difficulty else "",
                        difficulty_outcomes=";".join(f"{part.capability.name}={part.status.name}" for part in outcomes),
                        capability_evaluations=len(outcomes) if difficulty is not Difficulty.ANY else "",
                        search_nodes=sum(part.search_nodes for part in outcomes) if outcomes else "",
                        deduction_rounds=sum(part.deduction_rounds for part in outcomes) if outcomes else "",
                        revealed=record.revealed_safe_cells, unresolved=record.unresolved_cells,
                        ambiguity_complete=int(ambiguity.complete) if ambiguity else "",
                        ambiguity_classes=";".join(item.name for item in ambiguity.classifications) if ambiguity else "",
                        fifty_fifty_pairs=len(ambiguity.exact_fifty_fifty_pairs) if ambiguity else "",
                        solver_ms=record.solver_seconds * 1000, verify_ms=record.verification_seconds * 1000,
                        evaluation_ms=record.difficulty_evaluation_seconds * 1000,
                        diagnostics_ms=record.diagnostic_seconds * 1000, diagnostic_error=record.diagnostic_error or "",
                    ))
                    if detailed:
                        candidates[-1]["ambiguity_id"] = stable_digest(ambiguity) if ambiguity else ""
                if (budget == "default" and layout and accepted.trace and difficulty is Difficulty.ANY
                        and sample.cohort != "holdout"):
                    paths.append(path_row(sample, layout, accepted, request_id))
    return requests, candidates, paths


def path_row(sample: Sample, layout: Board, accepted, request_id: str) -> dict:
    view = view_from_game(accepted.game)
    canonical = Game.from_layout(layout, sample.first)
    expected = []
    for batch in accepted.trace:
        for cell in sorted({cell for item in batch for cell in item.safe_cells}):
            if canonical.reveal(cell):
                expected.append(cell)
    wrong_flag = max(view.hidden - layout.mines)
    try:
        observed = alternate_play(layout, sample.first, initial_flags=frozenset({wrong_flag}))
    except AuditFailure as error:
        error.snapshot.update(request_id=request_id, candidate_seed=accepted.candidate_seed, opening=sample.first,
                              capability="GLOBAL", limits=asdict(LIMITS), path="reverse_order")
        raise
    actions = observed.pop("actions")
    return dict(sample.fields(), request_id=request_id, candidate_seed=accepted.candidate_seed,
                layout_id=layout_id(layout), wrong_flag=str(wrong_flag), different_path=int(actions != expected),
                canonical_action_count=len(expected), alternate_action_count=len(actions),
                alternate_action_id=stable_digest(actions), **observed)


def write_csv(path: Path, rows) -> None:
    items = list(rows)
    if not items:
        return
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(items[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(items)
    print(f"{path.name}: {len(items)} rows", flush=True)


def compare_work_replay(baseline: Path, repeat: Path) -> list[dict]:
    """Compare work-only records across processes and diagnostic policies."""
    reports = []
    for filename in ("generation.csv", "candidates.csv"):
        simplified = []
        for directory in (baseline, repeat):
            with (directory / filename).open(newline="", encoding="utf-8") as stream:
                rows = {}
                for row in csv.DictReader(stream):
                    if not row["request_id"].startswith("work/"):
                        continue
                    identity = row["request_id"], row.get("attempt", "")
                    rows[identity] = {
                        key: value for key, value in row.items()
                        if not key.endswith("_ms") and not key.startswith(("diagnostic_", "ambiguity_"))
                        and key not in ("detailed_diagnostics", "fifty_fifty_pairs")
                    }
            simplified.append(rows)
        left, right = simplified
        different = [key for key in sorted(left.keys() | right.keys()) if left.get(key) != right.get(key)]
        reports.append(dict(file=filename, baseline_rows=len(left), repeated_rows=len(right),
                            different_rows=len(different), first_difference=str(different[0]) if different else ""))
    return reports


def reference_suite(output):
    started = perf_counter()
    counts = engine_sweep()
    write_csv(output / "engine_sweep.csv", [dict(counts, seconds=perf_counter() - started)])
    cases = ((1, 3, False), (1, 5, False), (2, 2, False), (2, 3, True), (3, 2, False), (3, 3, False))
    write_csv(output / "reference.csv", (exact_state_sweep(r, c, confirmations=f) for r, c, f in cases))


def hint_cases():
    yield from phase_07.recorded_cases()
    yield from phase_07.traditional_cases()
    yield phase_07.global_reference_case()


def holdout_hint_cases():
    # Freeze the candidates accepted by the operational baseline.
    for sample in standard_samples():
        if sample.cohort != "holdout":
            continue
        seed = HOLDOUT_CANDIDATE_SEEDS.get((sample.configuration, sample.start), sample.seed)
        board = Board.generate(sample.config, sample.first, Random(seed))
        evaluation = evaluate_difficulty(board, sample.first, collect_metrics=False)
        assert evaluation.verified and evaluation.difficulty is not None
        yield phase_07.Case(board, sample.configuration, evaluation.difficulty.value, sample.start, sample.first,
                            seed, sample.seed, evaluation.result.rounds)


def hint_rows(case, cohort, *, detailed: bool = False, options: HintOptions = HintOptions()):
    for stage, game in phase_07.snapshots(case):
        original = view_from_game(game)
        reference = phase_07.reference(original)
        correct = original.flags or frozenset({min(original.hidden & case.layout.mines)})
        incorrect = correct | {min(original.hidden - case.layout.mines)}
        current = original.flags
        for variant, flags in (("absent", frozenset()), ("correct", correct), ("incorrect", incorrect)):
            phase_07.apply_flags(game, current, flags)
            current = flags
            started = perf_counter()
            view = view_from_game(game)
            snapshot_ms = (perf_counter() - started) * 1000 if detailed else 0.0
            result = find_hint(view, options)
            safe = mined = frozenset()
            if result.hint:
                present_hint(view, result.hint, HintLevel.HIGHLIGHT)
                safe = frozenset(result.hint.deduction.safe_cells)
                mined = frozenset(result.hint.deduction.mine_cells)
            elapsed = perf_counter() - started
            unchanged = view == view_from_game(game)
            valid = phase_07.audit(case, view, result, reference)
            require(valid and unchanged, "Hint validity or snapshot immutability audit failed.", view, result)
            if cohort == "holdout" or case.difficulty != "traditional":
                require(not result.proven_ambiguity, "A verified board returned proven ambiguity.", view, result)
            hint = result.hint
            row = dict(
                sample_id=f"{cohort}/{case.preset}/{case.difficulty}/{case.start}/{case.seed}/{stage}/{variant}",
                cohort=cohort, configuration=case.preset, difficulty=case.difficulty, start=case.start,
                seed=case.seed, master_seed=case.master_seed, row=case.first[0], column=case.first[1],
                layout_id=layout_id(case.layout), stage=stage, flags=variant, flag_count=len(flags),
                revealed=len(view.revealed), status=result.status.name, technique=hint.technique.name if hint else "",
                safe_reveal=int(bool(safe - flags)), new_flag=int(bool(mined - flags)),
                incorrect_flag=int(bool(safe & flags)),
                existing_flag_only=int(bool(mined) and not safe and mined <= flags),
                prerequisites=len(hint.steps) - 1 if hint else 0, invalid=int(not valid), mutation=int(not unchanged),
                proven_ambiguity=int(result.proven_ambiguity), reference_layouts=len(reference) if reference else "",
                inference_ms=result.inference_seconds * 1000, verify_ms=result.verification_seconds * 1000,
                flag_ms=result.flag_seconds * 1000, core_ms=elapsed * 1000,
            )
            if detailed:
                row.update(snapshot_ms=snapshot_ms, proof_id=stable_digest(hint.steps) if hint else "",
                           flag_conflict=result.contradictory_flags)
            yield row
        phase_07.apply_flags(game, current, original.flags)


def hint_suite(output):
    historical = (row for case in hint_cases() for row in hint_rows(case, "phase_07"))
    holdout = (row for case in holdout_hint_cases() for row in hint_rows(case, "holdout"))
    write_csv(output / "hints.csv", (*historical, *holdout))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "phase_08a")
    parser.add_argument("--suite", choices=("all", "solve", "generation", "reference", "hints", "gui", "profile"),
                        default="all")
    parser.add_argument("--budget", choices=("both", "default", "work"), default="both")
    parser.add_argument("--no-diagnostics", action="store_true")
    parser.add_argument("--compare-work", type=Path, help="Compare this replay with the supplied baseline directory.")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE, text=True).strip()
    env = dict(revision=revision, platform=platform.platform(), python=platform.python_version(),
               architecture=platform.machine(), logical_processors=os.cpu_count(),
               hash_seed=os.environ.get("PYTHONHASHSEED", ""), suite=args.suite, budget=args.budget,
               diagnostics=int(not args.no_diagnostics), subset_checks=LIMITS.max_subset_checks,
               component_size=LIMITS.max_component_size, search_nodes=LIMITS.max_search_nodes,
               global_work=LIMITS.max_global_work, diagnostic_components=DIAGNOSTICS.max_components)
    write_csv(args.output / f"metadata_{args.suite}.csv", [env])
    try:
        if args.suite in ("all", "reference"):
            reference_suite(args.output)
        if args.suite in ("all", "solve"):
            write_csv(args.output / "solver.csv", solver_rows())
        if args.suite in ("all", "generation"):
            budgets = ("default", "work") if args.budget == "both" else (args.budget,)
            requests, candidates, paths = generation_rows(budgets, not args.no_diagnostics)
            write_csv(args.output / "generation.csv", requests)
            write_csv(args.output / "candidates.csv", candidates)
            write_csv(args.output / "paths.csv", paths)
            if args.compare_work:
                comparison = compare_work_replay(args.compare_work, args.output)
                write_csv(args.output / "reproducibility.csv", comparison)
                if any(row["different_rows"] or not row["baseline_rows"] for row in comparison):
                    raise RuntimeError("Work-only generation replay did not match the baseline.")
        if args.suite in ("all", "hints"):
            hint_suite(args.output)
        if args.suite in ("all", "gui"):
            from benchmarks.phase_08_gui import gui_suite

            gui_suite(args.output, hint_cases(), write_csv)
        if args.suite in ("all", "profile"):
            from benchmarks.phase_08_profile import profile_suite

            profile_suite(args.output, write_csv)
    except AuditFailure as error:
        evidence = json.dumps(error.snapshot, sort_keys=True)
        write_csv(args.output / "audit_failure.csv", [dict(message=str(error), evidence=evidence)])
        raise


if __name__ == "__main__":
    main()
