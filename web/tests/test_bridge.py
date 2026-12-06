from dataclasses import replace
import json

import pytest

from minesweeper.board import Board, BoardConfig
from minesweeper.game import Game
from minesweeper.solution_trace import TraceVerificationError
from minesweeper.solver import SolverView
from minesweeper.solver_session import view_from_game
from web import bridge
from web.bridge import Session, core_check, handle_json, next_region


def test_operations_and_visible_boundary():
    config = BoardConfig(1, 3, 1)
    session = Session()
    session.game = Game.from_layout(Board(config, frozenset({(0, 0)})), (0, 1))
    session.mode = "traditional"
    initial = session.visible()
    assert initial["cells"] == [
        {"state": "HIDDEN", "clue": None}, {"state": "REVEALED", "clue": 1},
        {"state": "HIDDEN", "clue": None},
    ]
    assert session.execute("chord", {"position": [0, 1]}) == initial
    session.execute("flag", {"position": [0, 0]})
    assert session.execute("status", {})["flags"] == 1
    assert session.execute("chord", {"position": [0, 1]})["state"] == "WON"
    assert session.execute("restart", {}) == initial
    assert session.execute("reveal", {"position": [0, 0]})["state"] == "LOST"


def test_generation_verified_and_failed_request_preserves_game():
    session = Session()
    data = {"size": "SMALL", "position": [4, 4], "seed": 0}
    generated = session.execute("generate", data)
    assert generated["proof"] == "verified"
    assert generated["state"]["cells"][40]["state"] == "REVEALED"
    previous = session.visible()
    assert session.execute("generate", {**data, "max_seconds": 0})["status"] == "EXECUTION_TIMEOUT"
    assert session.visible() == previous
    traditional = session.execute("generate", {**data, "mode": "traditional"})
    assert traditional["proof"] == "not_applicable"
    assert traditional["state"]["cells"][40]["state"] == "REVEALED"


def test_failed_independent_replay_cannot_replace_committed_game(monkeypatch):
    session = Session()
    opening = {"size": "SMALL", "position": [4, 4], "seed": 0}
    previous = session.generate({**opening, "mode": "traditional"})["state"]

    def fail_replay(*args, **kwargs):
        raise TraceVerificationError("Rejected replay fixture")

    monkeypatch.setattr(bridge, "verify_trace", fail_replay)
    result = session.generate(opening)
    assert result["status"] == "PROOF_REPLAY_FAILED"
    assert result["proof"] == "failed"
    assert "state" not in result
    assert session.visible() == previous


def test_game_initializer_blocks_unverified_reveal_and_bad_request_is_serializable():
    session = Session()
    assert session.execute("initialize", {})["state"]["state"] == "READY"
    for operation, data in (("reveal", {"position": [4, 4]}),
                            ("generate", {"position": [-1, 0]}), ("unknown", {})):
        response = json.loads(handle_json(session, json.dumps({"operation": operation, "data": data})))
        assert response["ok"] is False and response["error"]


def test_proof_fixture_rejects_false_claim_without_returning_an_answer():
    result = core_check()
    assert result["fixed_deduction_verified"] and result["bad_proof_rejected"]
    hint = result["hint"]
    assert hint["regions"] == [[(0, 0)]]
    assert set(hint) == {"status", "scope", "regions", "solver_ms", "proof_ms"}


def test_unproven_flags_and_hidden_layout_cannot_change_hint():
    config = BoardConfig(1, 3, 1)
    session = Session()
    for mine in (0, 2):
        session.game = Game.from_layout(Board(config, frozenset({(0, mine)})), (0, 1))
        session.game.flag((0, 0))
        before = session.visible()
        result = session.execute("hint", {})
        assert result["status"] == "no_deduction" and "regions" not in result
        assert session.visible() == before


def test_global_region_groups_separate_frontiers_without_disclosing_hidden_cells():
    config = BoardConfig(1, 7, 2)
    revealed = {(0, 1): 1, (0, 5): 1}
    hidden = frozenset(config.positions()).difference(revealed)
    result = next_region(SolverView(config, revealed, hidden, hidden))
    assert result["status"] == "verified" and result["scope"] == "board"
    assert result["regions"] == [[(0, 1)], [(0, 5)]]
