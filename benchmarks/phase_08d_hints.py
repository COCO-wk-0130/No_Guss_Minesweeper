"""Match hint policies on immutable views reached through public play."""

import argparse
import csv
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from random import Random
from time import perf_counter
from unittest.mock import patch

from benchmarks import phase_07, phase_08a
from minesweeper import Board, BoardConfig, Game, GameState
from minesweeper import hints
from minesweeper.advanced_solver import SolverCapability, analyze
from minesweeper.hint_presentation import HintLevel, present_hint
from minesweeper.hints import HintOptions, HintStatus, technique_for, verify_hint
from minesweeper.proof_checker import ProofChecker
from minesweeper.solver_limits import SolverLimits
from minesweeper.solver_session import view_from_game


@dataclass(frozen=True)
class PositionCase:
    cohort: str
    case: phase_07.Case
    stage: str
    game: Game
    options: HintOptions = HintOptions()


def alternate_cases():
    """Replay one verified EXPERT request per preset/start using individual moves."""
    path = phase_08a.HERE / "phase_08c" / "holdout" / "holdout_requests.csv"
    selected = set()
    with path.open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            key = row["configuration"], row["start"]
            if key in selected or row["difficulty"] != "EXPERT" or row["status"] != "ACCEPTED":
                continue
            selected.add(key)
            config = BoardConfig(int(row["rows"]), int(row["columns"]), int(row["mines"]))
            first, seed = (int(row["row"]), int(row["column"])), int(row["accepted_seed"])
            layout = Board.generate(config, first, Random(seed))
            evaluation = phase_08a.evaluate_difficulty(layout, first, collect_metrics=False)
            assert evaluation.verified and evaluation.difficulty.name == "EXPERT"
            yield phase_07.Case(layout, key[0], "expert", key[1], first, seed, int(row["seed"]),
                                evaluation.result.rounds)


def alternate_positions(case, reverse):
    game = Game.from_layout(case.layout, case.first)
    confirmed = frozenset()
    checker = ProofChecker(SolverLimits())
    stages = set()
    choose = max if reverse else min
    cohort = "reverse_play" if reverse else "forward_play"
    safe_total = game.config.rows * game.config.columns - game.config.mine_count
    for _ in game.config.positions():
        if game.state is GameState.WON:
            return
        view = view_from_game(game, confirmed)
        round_result = analyze(view)
        assert round_result.result.deductions and not round_result.ambiguous, (case, view, round_result)
        safe, mined = checker.verify_batch(view, round_result.result.deductions, SolverCapability.GLOBAL)
        ratio = len(view.revealed) / safe_total
        stage = "early" if ratio < .35 else "middle" if ratio < .75 else "late"
        candidates = [stage]
        capability = technique_for(round_result.result.deductions[0])
        if capability > SolverCapability.BASIC:
            candidates.append(f"before_{capability.name.lower()}")
        for key in candidates:
            if key not in stages:
                stages.add(key)
                yield PositionCase(cohort, case, key, game)
        # Establish the mine facts, then apply just one safe move from the independently checked batch.
        for cell in sorted(mined):
            game.flag(cell)
        confirmed |= mined
        if safe:
            assert game.reveal(choose(safe)) and game.state is not GameState.LOST
    assert game.state is GameState.WON, case


def positions():
    for cohort, provider in (("phase_07", phase_08a.hint_cases), ("holdout", phase_08a.holdout_hint_cases)):
        for case in provider():
            for stage, game in phase_07.snapshots(case):
                yield PositionCase(cohort, case, stage, game)
    for case in alternate_cases():
        for reverse in (True, False):
            yield from alternate_positions(case, reverse)
    # On this narrow traditional board both ends remain feasible at the same clue.
    config = BoardConfig(1, 3, 1)
    first = (0, 1)
    layout = Board(config, frozenset({(0, 0)}))
    case = phase_07.Case(layout, "custom", "traditional", "edge", first, 0, 0, ())
    yield PositionCase("forced_budget", case, "early", Game.from_layout(layout, first),
                       HintOptions(inference=SolverLimits(max_search_nodes=0)))


def flag_variants(game, layout):
    original = view_from_game(game)
    correct = original.flags or frozenset({min(original.hidden & layout.mines)})
    return original.flags, (("absent", frozenset()), ("correct", correct),
                            ("incorrect", correct | {min(original.hidden - layout.mines)}))


def measure_cases():
    analyze_round = hints._analyze_round
    for position in positions():
        cohort, case, stage, game = position.cohort, position.case, position.stage, position.game
        original, variants = flag_variants(game, case.layout)
        reference = phase_07.reference(view_from_game(game))
        current = original
        for flag_variant, flags in variants:
            phase_07.apply_flags(game, current, flags)
            current = flags
            rounds, work = 0, []

            def counted(view, capability, budget):
                nonlocal rounds
                rounds += 1
                return analyze_round(view, capability, budget)

            class MeasuredChecker(ProofChecker):
                def __init__(self, limits):
                    super().__init__(limits)
                    work.append(self)

            with patch.object(hints, "_analyze_round", counted), patch.object(hints, "ProofChecker", MeasuredChecker):
                start = perf_counter()
                view = view_from_game(game)
                snapshot_ms = (perf_counter() - start) * 1_000
                result = hints.find_hint(view, position.options)
                hint = result.hint
                safe = mined = frozenset()
                explanation_chars = 0
                if hint is not None:
                    present_hint(view, hint, HintLevel.HIGHLIGHT)
                    explanation_chars = len(present_hint(view, hint, HintLevel.ANSWER).text)
                    safe, mined = frozenset(hint.deduction.safe_cells), frozenset(hint.deduction.mine_cells)
            core_ms = (perf_counter() - start) * 1_000
            unchanged = view == view_from_game(game)
            valid = phase_07.audit(case, view, result, reference)
            if hint:
                assert verify_hint(view, hint.steps) == hint
            assert unchanged and valid, (case, view, result)
            assert case.difficulty == "traditional" or not result.proven_ambiguity, (case, view, result)
            primary = work[0] if work else None
            options = position.options
            visible = (view.config, sorted(view.revealed.items()), sorted(view.hidden), sorted(view.flags))
            yield dict(
                sample_id=f"{cohort}/{case.preset}/{case.difficulty}/{case.start}/{case.seed}/{stage}/{flag_variant}",
                visible_id=sha256(repr(visible).encode("utf-8")).hexdigest(),
                cohort=cohort, size=case.preset, difficulty=case.difficulty, start=case.start, seed=case.seed,
                stage=stage, flags=flag_variant, outcome=result.status.name, verified=int(hint is not None),
                safe_reveal=int(bool(safe - flags)), new_flag=int(bool(mined - flags)),
                incorrect_flag=int(bool(safe & flags)),
                existing_flag_only=int(bool(mined) and not safe and mined <= flags),
                technique=hint.technique.name if hint else "", prerequisites=len(hint.steps) - 1 if hint else 0,
                characters=explanation_chars, inference_rounds=rounds,
                verifier_search_nodes=primary.budget.search_nodes if primary else 0,
                verifier_global_work=primary.budget.global_work if primary else 0,
                verifier_subset_steps=primary.subset_steps if primary else 0,
                snapshot_ms=snapshot_ms, inference_ms=result.inference_seconds * 1_000,
                verify_ms=result.verification_seconds * 1_000, flag_ms=result.flag_seconds * 1_000,
                core_ms=core_ms, invalid=int(not valid), mutation=int(not unchanged),
                proven_ambiguity=int(result.proven_ambiguity),
                flag_audit_unresolved=int(getattr(result, "flag_audit_limited",
                                              bool(flags) and result.contradictory_flags is None
                                              and result.status is not HintStatus.LIMIT_REACHED)),
                node_limit=options.inference.max_search_nodes,
            )
        phase_07.apply_flags(game, current, original)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    phase_08a.write_csv(args.output / "hints.csv", measure_cases())
