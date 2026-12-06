"""Test the packaged-only startup boundary and the local acceptance record."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import pytest

from minesweeper import version as application_version
from release.windows import acceptance, launch
from release.windows.version import VERSION


def test_acceptance_is_local_and_bound_to_current_agreement(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    record = acceptance.record_path()
    assert record == tmp_path / "NoGuessMinesweeper" / "license-acceptance.json"
    assert not acceptance.has_accepted(record, "first")
    acceptance.save_acceptance(record, "first")
    payload = json.loads(record.read_text(encoding="utf-8"))
    assert payload.keys() == {"agreement_sha256", "accepted", "accepted_at"}
    assert payload["accepted"] is True and payload["agreement_sha256"] == "first"
    assert datetime.fromisoformat(payload["accepted_at"]).utcoffset() == timezone.utc.utcoffset(None)
    assert acceptance.has_accepted(record, "first")
    assert not acceptance.has_accepted(record, "second")


@pytest.mark.parametrize("payload", [
    b"\xff", b"{", b"[]", b"null",
    b'{"agreement_sha256":"first","accepted":1,"accepted_at":"2026-12-06T12:00:00+00:00"}',
    b'{"agreement_sha256":"first","accepted":true,"accepted_at":"2026-12-06T12:00:00"}',
    b'{"agreement_sha256":"first","accepted":true,"accepted_at":"broken"}',
])
def test_malformed_record_prompts_again(tmp_path, payload):
    record = tmp_path / acceptance.RECORD_NAME
    record.write_bytes(payload)
    assert not acceptance.has_accepted(record, "first")


def test_failed_replace_preserves_existing_record(tmp_path, monkeypatch):
    record = tmp_path / acceptance.RECORD_NAME
    acceptance.save_acceptance(record, "first")

    def deny_replace(*args):
        raise PermissionError("Test write failure")

    monkeypatch.setattr(Path, "replace", deny_replace)
    with pytest.raises(PermissionError):
        acceptance.save_acceptance(record, "second")
    assert acceptance.has_accepted(record, "first")
    assert not acceptance.has_accepted(record, "second")
    assert list(tmp_path.iterdir()) == [record]


def test_only_frozen_windows_launcher_requires_acceptance(monkeypatch):
    from minesweeper.desktop import __main__ as desktop

    events = []
    monkeypatch.setattr(launch, "freeze_support", lambda: None)
    monkeypatch.setattr(desktop, "main", lambda: events.append("game") or 0)
    monkeypatch.setattr(application_version, "VERSION", "source-version")
    monkeypatch.setattr(launch, "require_acceptance", lambda _: events.append("dialog") or False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert launch.main() == 0 and events == ["game"]
    assert application_version.VERSION == "source-version"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert launch.main() == 0 and events == ["game", "dialog"]
    assert application_version.VERSION == "source-version"

    monkeypatch.setattr(launch, "require_acceptance", lambda _: events.append("accepted") or True)
    assert launch.main() == 0 and events == ["game", "dialog", "accepted", "game"]
    assert application_version.VERSION == VERSION
