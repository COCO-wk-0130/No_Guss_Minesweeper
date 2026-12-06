"""Translate browser requests to the existing Python game and proof APIs."""

import json
from dataclasses import replace
from random import SystemRandom
from time import perf_counter

from minesweeper.advanced_solver import SolverCapability, analyze
from minesweeper.board import BoardConfig, BoardPreset
from minesweeper.candidate_placement import construct_candidate
from minesweeper.constraint_search import ComponentProof
from minesweeper.constraints import Constraint
from minesweeper.difficulty import Difficulty
from minesweeper.game import CellState, Game, GameState
from minesweeper.generator import GenerationOptions, generate
from minesweeper.global_constraints import GlobalProof
from minesweeper.proof_checker import ProofChecker, ProofError
from minesweeper.solution_trace import TraceVerificationError, verify_trace
from minesweeper.solver import SolverView
from minesweeper.solver_limits import LimitReached, SolverLimits
from minesweeper.solver_session import view_from_game


def clue_region(equations):
    """Collect revealed clue positions from independently checked equations."""
    pending = list(equations)
    seen, sources = set(), set()
    while pending:
        equation = pending.pop()
        if id(equation) in seen:
            continue
        seen.add(id(equation))
        sources.update(clue.source for clue in equation.clues)
        if equation.parents:
            pending.extend(equation.parents)
    return sorted(sources)


def next_region(view):
    view = replace(view, flags=frozenset())
    start = perf_counter()
    analysis = analyze(view, limits=SolverLimits(max_seconds=2))
    timing = {"solver_ms": (perf_counter() - start) * 1000}
    records = analysis.result.deductions
    if analysis.limit or analysis.result.contradiction or not records:
        status = "limited" if analysis.limit else "contradiction" if analysis.result.contradiction else "no_deduction"
        return {"status": status, **timing}
    record = records[0]
    start = perf_counter()
    try:
        ProofChecker(SolverLimits(max_seconds=2)).verify_batch(view, (record,), SolverCapability.GLOBAL)
    except (LimitReached, ProofError):
        return {"status": "unverified", **timing, "proof_ms": (perf_counter() - start) * 1000}
    timing["proof_ms"] = (perf_counter() - start) * 1000
    evidence = record.evidence
    if isinstance(evidence, GlobalProof):
        regions = [clue_region(item.component.constraints) for item in evidence.components]
        return {"status": "verified", "scope": "board", "regions": regions, **timing}
    if isinstance(evidence, ComponentProof):
        clues = clue_region(evidence.component.constraints)
    elif isinstance(evidence, Constraint):
        clues = clue_region((evidence,))
    else:
        clues = [record.source] if record.source is not None else []
    if not clues:
        return {"status": "no_region", **timing}
    return {"status": "verified", "scope": "clues", "regions": [clues], **timing}


def core_check():
    """Check a fixed visible deduction and an intentionally false claim."""
    view = SolverView(BoardConfig(1, 3, 1), {(0, 0): 1, (0, 2): 1}, frozenset({(0, 1)}))
    record = analyze(view).result.deductions[0]
    checker = ProofChecker(SolverLimits())
    safe, mines = checker.verify_batch(view, (record,), SolverCapability.GLOBAL)
    if safe or mines != {(0, 1)}:
        raise ValueError("Unexpected result for a fixed visible deduction.")
    invalid = replace(record, safe_cells=record.mine_cells, mine_cells=())
    try:
        checker.verify_batch(view, (invalid,), SolverCapability.GLOBAL)
    except ProofError:
        config = BoardConfig(1, 7, 2)
        revealed = {(0, 1): 1, (0, 5): 1}
        hidden = frozenset(config.positions()).difference(revealed)
        return {"fixed_deduction_verified": True, "bad_proof_rejected": True, "hint": next_region(view),
                "global_hint": next_region(SolverView(config, revealed, hidden))}
    raise ValueError("The proof checker accepted an intentionally false claim.")


class Session:
    def __init__(self, *, diagnostics=True):
        self.game = None
        self.mode = None
        self.diagnostics = diagnostics

    def settings(self, data):
        config = BoardPreset[data.get("size", "SMALL")].config
        mode = data.get("mode", "verified")
        if mode not in ("traditional", "verified"):
            raise ValueError("Choose Traditional or Verified mode.")
        return config, mode

    def status(self):
        game = self.game
        return {"state": game.state.name, "mode": self.mode, "rows": game.config.rows,
                "columns": game.config.columns, "mine_count": game.config.mine_count,
                "flags": game.flags_placed}

    def visible(self):
        cells = []
        for position in self.game.config.positions():
            cell = self.game.display_cell_at(position)
            cells.append({"state": cell.state.name, "clue": cell.adjacent_mines})
        return {**self.status(), "cells": cells}

    def generate(self, data):
        config, mode = self.settings(data)
        position = tuple(data["position"])
        config.validate_position(position)
        seed = data.get("seed")
        if seed is None:
            seed = SystemRandom().getrandbits(64)
        if type(seed) is not int:
            raise ValueError("Seed must be an integer.")
        start = perf_counter()
        if mode == "traditional":
            game = Game(config, seed=seed)
            game.reveal(position)
            self.game, self.mode = game, mode
            return {"status": "ACCEPTED", "proof": "not_applicable", "state": self.visible(),
                    "generation_ms": (perf_counter() - start) * 1000}
        options = GenerationOptions(difficulty=Difficulty(data.get("difficulty", "any")),
                                    max_attempts=data.get("max_attempts", 100),
                                    max_seconds=data.get("max_seconds", 5))
        result = generate(config, position, seed, options=options)
        metrics = {"status": result.status.name, "attempts": len(result.candidates),
                   "generation_ms": result.generation_seconds * 1000,
                   "solver_ms": sum(record.solver_seconds for record in result.candidates) * 1000,
                   "verification_ms": sum(record.verification_seconds for record in result.candidates) * 1000}
        accepted = result.accepted
        if accepted is None:
            return {**metrics, "proof": "not_available"}
        proof_start = perf_counter()
        layout = construct_candidate(config, position, accepted.candidate_seed, accepted.placement_strategy)
        try:
            verify_trace(layout, position, accepted.trace, result.candidates[-1].capability,
                         limits=SolverLimits(max_seconds=5))
        except (TraceVerificationError, LimitReached):
            return {**metrics, "status": "PROOF_REPLAY_FAILED", "proof": "failed"}
        self.game, self.mode = accepted.game, mode
        return {**metrics, "proof": "verified", "replay_ms": (perf_counter() - proof_start) * 1000,
                "difficulty": accepted.difficulty.value if accepted.difficulty else None, "state": self.visible()}

    def execute(self, operation, data):
        if not self.diagnostics and operation not in ("presets", "generate", "reveal", "flag", "chord", "restart"):
            raise ValueError("This operation is unavailable in the public demo.")
        if operation == "core_check":
            return core_check()
        if operation == "presets":
            return {
                preset.name: {"rows": preset.config.rows, "columns": preset.config.columns,
                              "mine_count": preset.config.mine_count}
                for preset in BoardPreset
            }
        if operation == "initialize":
            config, mode = self.settings(data)
            self.game, self.mode = Game(config), mode
            return {"status": "READY", "state": self.visible()}
        if operation == "generate":
            return self.generate(data)
        game = self.game
        if game is None:
            raise ValueError("Initialize or generate a game first.")
        if operation == "status":
            return self.status()
        if operation == "visible":
            return self.visible()
        if operation == "restart":
            self.game = game.restart()
        elif operation == "hint":
            if game.state is not GameState.ACTIVE:
                return {"status": "no_deduction"}
            return next_region(view_from_game(game))
        elif operation in ("reveal", "flag", "chord"):
            position = tuple(data["position"])
            if operation == "reveal":
                if game.state is GameState.READY and self.mode == "verified":
                    raise ValueError("Generate a verified board before revealing a cell.")
                game.reveal(position)
            elif operation == "chord":
                game.chord(position)
            elif game.cell_at(position).state is CellState.FLAGGED:
                game.unflag(position)
            else:
                game.flag(position)
        else:
            raise ValueError("Unknown operation.")
        return self.visible()


def handle_json(session, message):
    try:
        request = json.loads(message)
        if not isinstance(request, dict) or not isinstance(request.get("data"), dict):
            raise ValueError("Expected an operation and its parameters.")
        result = session.execute(request["operation"], request["data"])
        return json.dumps({"ok": True, "result": result})
    except KeyError as error:
        return json.dumps({"ok": False, "error": f"Unknown or missing selection: {error}."})
    except (TypeError, ValueError, OverflowError) as error:
        return json.dumps({"ok": False, "error": str(error)})
