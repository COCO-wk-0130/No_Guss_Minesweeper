"""Replay alternative wins and audit current-state hints on their visible views."""

import argparse
import csv
import json
from collections import defaultdict
from itertools import cycle
from pathlib import Path
from random import Random
from time import perf_counter

from benchmarks import phase_07, phase_08a as reference, phase_08d_hints
from benchmarks.phase_08_audit import AuditFailure, require
from minesweeper import Board, BoardConfig, Game, GameState
from minesweeper.advanced_solver import SolverCapability, analyze
from minesweeper.desktop.hint_session import HintSession
from minesweeper.desktop.worker import HintFinished
from minesweeper.difficulty import Difficulty
from minesweeper.hint_presentation import HintLevel
from minesweeper.hints import HintOptions, HintStatus, find_hint, technique_for, verify_hint
from minesweeper.proof_checker import ProofChecker
from minesweeper.solution_trace import verify_trace
from minesweeper.solver_limits import SolverLimits
from minesweeper.solver_session import SolverStatus, solve, view_from_game


class PassiveHintWorker:
    def submit_hint(self, request):
        return True


def selected_layouts(path, operational):
    grouped = defaultdict(list)
    with path.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if row["cohort"] != "fixed_holdout" or not row["minimum"]:
                continue
            grouped[row["configuration"], row["start"], row["minimum"]].append(row)
    # Large EASY is too rare to assume the fixed-candidate set covers it.
    with operational.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if row["configuration"] == "large" and row["difficulty"] == "EASY" and row["status"] == "ACCEPTED":
                grouped["large", row["start"], "EASY"].append(dict(row, seed=row["accepted_seed"], minimum="EASY"))
    order = sorted(grouped)
    rng = Random(83_514)
    selected, seen = [], set()
    for group in order:
        rng.shuffle(grouped[group])

    def choose(group):
        while grouped[group]:
            row = grouped[group].pop()
            if row["layout_id"] not in seen:
                seen.add(row["layout_id"])
                selected.append(row)
                return

    for key in order:
        choose(key)
    extra_expert = [key for key in order if key[0] in ("medium", "large") and key[2] == "EXPERT"]
    for key in cycle(extra_expert + order):
        if len(selected) == 50:
            break
        assert any(grouped.values()), "Fewer than 50 distinct verified layouts"
        choose(key)
    return selected


def reconstruct(row):
    config = BoardConfig(int(row["rows"]), int(row["columns"]), int(row["mines"]))
    first, seed = (int(row["row"]), int(row["column"])), int(row["seed"])
    layout = Board.generate(config, first, Random(seed))
    assert reference.layout_id(layout) == row["layout_id"]
    tier = Difficulty[row["minimum"]]
    for capability in SolverCapability:
        result = solve(Game.from_layout(layout, first), capability, limits=SolverLimits())
        if capability is tier.capability:
            assert result.status is SolverStatus.SOLVED
            verify_trace(layout, first, result.rounds, capability)
            break
        assert result.status is SolverStatus.STALLED
    return phase_07.Case(layout, row["configuration"], tier.value, row["start"], first, seed, seed, result.rounds)


def hint_rows(case, game, cohort, stage, options=HintOptions()):
    original = view_from_game(game)
    layouts = phase_07.reference(original)
    initial_flags, variants = phase_08d_hints.flag_variants(game, case.layout)
    current = initial_flags
    for flag_set, flags in variants:
        phase_07.apply_flags(game, current, flags)
        current = flags
        session = HintSession(PassiveHintWorker(), options)
        began = perf_counter()
        assert session.request(game)
        request = session.pending
        view = request.view
        result = find_hint(view, options)
        elapsed = (perf_counter() - began) * 1_000
        hint = result.hint
        verified_game = case.difficulty != "traditional"
        session.accept(HintFinished(request.request_id, request.game_id, request.revision, result),
                       active=True, verified=verified_game)
        valid = phase_07.audit(case, view, result, layouts)
        require(valid and result.status is not HintStatus.INTERNAL_ERROR,
                "Hint status or deduction failed the independent audit.", view, result)
        require(not verified_game or not result.proven_ambiguity,
                "Verified board reached proven ambiguity.", view, result)
        safe = mined = frozenset()
        characters = replay_ms = 0.0
        if hint:
            began = perf_counter()
            assert verify_hint(view, hint.steps) == hint
            replay_ms = (perf_counter() - began) * 1_000
            highlight = session.presentation
            assert highlight.level is HintLevel.HIGHLIGHT and not (highlight.safe or highlight.mines)
            assert session.advance()
            explanation = session.presentation
            assert explanation.level is HintLevel.EXPLAIN and not (explanation.safe or explanation.mines)
            assert session.advance() and not session.advance()
            answer = session.presentation
            assert answer.level is HintLevel.ANSWER and session._finish.result.hint is hint
            assert (highlight.clues, highlight.area) == (explanation.clues, explanation.area) == (answer.clues, answer.area)
            safe, mined = frozenset(hint.deduction.safe_cells), frozenset(hint.deduction.mine_cells)
            established_mines = frozenset(cell for step in hint.steps for cell in step.mine_cells)
            assert answer.safe == safe and answer.mines == established_mines
            characters = len(session.message)
        unchanged = view_from_game(game) == view
        require(unchanged, "Hint handling changed the game.", view, result)
        yield dict(
            cohort=cohort, configuration=case.preset, difficulty=case.difficulty, start=case.start,
            seed=case.seed, first=case.first, layout_id=reference.layout_id(case.layout), stage=stage,
            visible_id=reference.stable_digest((view.config, sorted(view.revealed.items()),
                                                sorted(view.hidden), sorted(view.flags))),
            revealed=len(view.revealed), hidden=len(view.hidden), flags=flag_set,
            flag_count=len(flags), status=result.status.name,
            verified=int(hint is not None), technique=hint.technique.name if hint else "",
            safe_reveal=int(bool(safe - flags)), new_flag=int(bool(mined - flags)),
            incorrect_flag=int(bool(safe & flags)), existing_flag_only=int(bool(mined) and not safe and mined <= flags),
            prerequisites=len(hint.steps) - 1 if hint else 0, characters=int(characters),
            confirmed_in_snapshot=len(view.confirmed_mines), proven_ambiguity=int(result.proven_ambiguity),
            flag_audit=("LIMIT" if result.flag_audit_limited else
                        str(result.contradictory_flags).upper() if result.contradictory_flags is not None else "SKIPPED"),
            inference_ms=result.inference_seconds * 1_000, verify_ms=result.verification_seconds * 1_000,
            flag_ms=result.flag_seconds * 1_000, core_ms=elapsed, repeat_verify_ms=replay_ms,
            enumerated_layouts=len(layouts) if layouts is not None else "", invalid=int(not valid),
            mutation=int(not unchanged), proof_id=reference.stable_digest(hint.steps) if hint else "",
        )
    phase_07.apply_flags(game, current, initial_flags)


def play(case, policy, hint_results, *, global_only=False, random_seed_shift=0):
    game = Game.from_layout(case.layout, case.first)
    opening = view_from_game(game)
    rng = Random(case.seed + 54 + random_seed_shift)
    confirmed, stages = set(), set()
    moves = []
    rounds = removals = false_flags = 0
    status = "WON"
    total_safe = game.config.rows * game.config.columns - game.config.mine_count
    evidence = None
    started = perf_counter()
    while game.state is GameState.ACTIVE:
        view = view_from_game(game, confirmed)
        result = analyze(view)
        if result.limit:
            status = "UNRESOLVED"
            evidence = result.limit
            break
        require(not result.ambiguous and bool(result.result.deductions) and not result.result.contradiction,
                "Alternate path stalled or reached ambiguity on an independently verified board.",
                view, dict(seed=case.seed, path=policy, first=case.first, moves=moves, analysis=result))
        safe, mined = ProofChecker(SolverLimits()).verify_batch(view, result.result.deductions, SolverCapability.GLOBAL)
        require(case.layout.mines.isdisjoint(safe) and mined <= case.layout.mines,
                "Alternate path was offered an invalid move.", view, result)
        progress = len(view.revealed) / total_safe
        stage = ("early" if progress < .35 else "middle" if progress < .75 else "late")
        selected_stage = f"before_{technique_for(result.result.deductions[0]).name.lower()}"
        checkpoint = ("early_checkpoint" if .23 <= progress < .35 else
                      "middle_checkpoint" if .55 <= progress < .75 else
                      "late_checkpoint" if .90 <= progress < 1 else "")
        new_stages = [key for key in (selected_stage, stage, checkpoint)
                      if key and key != "before_basic" and key not in stages]
        if global_only and selected_stage == "before_global":
            hint_results.extend(hint_rows(case, game, "targeted_large_alternate",
                                          f"order_{random_seed_shift}_round_{rounds}"))
        elif not global_only and new_stages:
            hint_results.extend(hint_rows(case, game, f"path_{policy}", new_stages[0]))
            stages.update(new_stages)
        ordered = sorted(mined, reverse=policy == "last")
        if policy == "random":
            rng.shuffle(ordered)
        for cell in ordered:
            if game.flag(cell):
                moves.append(("flag", cell))
        confirmed.update(mined)
        if safe:
            candidates = sorted(safe)
            choice = (candidates[0] if policy == "first" else candidates[-1] if policy == "last"
                      else rng.choice(candidates))
            if policy != "first" and rounds % 5 == 0 and game.flag(choice):
                moves.append(("flag", choice))
                false_flags += 1
            if game.unflag(choice):
                moves.append(("unflag", choice))
                removals += 1
            require(bool(game.reveal(choice)) and game.state is not GameState.LOST,
                    "A verified safe move could not be applied.", view, (case, policy, moves, result))
            moves.append(("reveal", choice))
        rounds += 1
        assert rounds <= game.config.rows * game.config.columns, (case, policy)
    restart = game.restart()
    assert restart._board is case.layout and view_from_game(restart) == opening, (case, policy)
    return dict(configuration=case.preset, difficulty=case.difficulty, start=case.start,
                first=case.first, seed=case.seed, layout_id=reference.layout_id(case.layout), policy=policy,
                status=status, rounds=rounds, false_flags=false_flags, removed_flags=removals,
                outcome_detail=evidence or "", moves=json.dumps(moves, separators=(",", ":")),
                milliseconds=(perf_counter() - started) * 1_000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixed", type=Path, required=True)
    parser.add_argument("--exact", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    paths, hints = [], []
    try:
        for row in selected_layouts(args.fixed, args.exact):
            case = reconstruct(row)
            for policy in ("first", "last", "random"):
                paths.append(play(case, policy, hints))
            if len(paths) % 30 == 0:
                print(f"Replayed {len(paths)} alternate paths", flush=True)
        for position in phase_08d_hints.positions():
            hints.extend(hint_rows(position.case, position.game, position.cohort, position.stage, position.options))
        targeted = list(targeted_global(args.fixed))
    except AuditFailure as failure:
        (args.output / "audit_failure.txt").write_text(str(failure), encoding="utf-8")
        raise
    reference.write_csv(args.output / "alternate.csv", paths)
    reference.write_csv(args.output / "hints.csv", hints)
    reference.write_csv(args.output / "targeted_global.csv", targeted)


def targeted_global(fixed_path):
    """Probe positions reached by playing a verified certificate on standard boards."""
    with fixed_path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    for preset in ("medium", "large"):
        cases = [row for row in rows if row["configuration"] == preset and row["minimum"] == "EXPERT"]
        Random(83_630).shuffle(cases)
        for row in cases[:128]:
            case = reconstruct(row)
            game = Game.from_layout(case.layout, case.first)
            confirmed = frozenset()
            for index, batch in enumerate(case.trace, 1):
                view = view_from_game(game, confirmed)
                if technique_for(batch[0]) is SolverCapability.GLOBAL:
                    yield from hint_rows(case, game, "targeted_certificate", f"round_{index}")
                safe, mines = ProofChecker(SolverLimits()).verify_batch(view, batch, SolverCapability.GLOBAL)
                for cell in sorted(mines):
                    game.flag(cell)
                confirmed |= mines
                for cell in sorted(safe):
                    game.reveal(cell)
            assert game.state is GameState.WON, case
        if preset == "large":
            for row in cases[:64]:
                case = reconstruct(row)
                for seed_shift in (191, 347):
                    additional = []
                    play(case, "random", additional, global_only=True, random_seed_shift=seed_shift)
                    yield from additional


if __name__ == "__main__":
    main()
