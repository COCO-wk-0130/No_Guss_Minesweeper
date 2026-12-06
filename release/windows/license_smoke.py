"""Exercise the first-launch dialog on an extracted Windows candidate."""

from contextlib import contextmanager
from hashlib import sha256
import json
import shutil
import subprocess
from time import perf_counter, sleep

from minesweeper.desktop.theme import LIGHT
from minesweeper.version import APP_EXECUTABLE
from release.windows.acceptance import AGREEMENT_NAME, DIALOG_TITLE, RECORD_NAME
from release.windows.desktop_smoke import (
    capture, check, click, click_position, focus, mouse_event, painted_region, play_through, process_details,
    sanitized_environment, send_message, set_cursor, window_for, window_position, windows,
)


@contextmanager
def launch_candidate(bundle, profile, cwd):
    command = [str(bundle / f"{APP_EXECUTABLE}.exe")]
    env = sanitized_environment()
    env["LOCALAPPDATA"] = str(profile)
    env.update(HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1",
               ALL_PROXY="http://127.0.0.1:1", NO_PROXY="")
    process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL)
    try:
        yield process, command
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)


def mapped_agreement(process, command):
    window, _ = window_for(process, command, (), False, DIALOG_TITLE)
    assert process.pid not in windows().values(), "The game appeared before acceptance"
    check(window_position(window, -1, 0, 0, 0, 0, 0x0013))
    focus(window)
    painted_region(window, (.84, .87, .99, .99), LIGHT.accent, minimum=300)
    return window


def click_choice(window, *, accept):
    focus(window)
    click(click_position(window, .925 if accept else .822, .94))


def close_normally(process, window):
    check(send_message(window, 0x0010, 0, 0))
    assert process.wait(timeout=10) == 0


def digest_for(path):
    return sha256(path.read_bytes()).hexdigest()


def check_license_dialog(bundle, temporary, cwd, screenshots):
    profiles = temporary / "license profiles"
    profiles.mkdir()
    path = profiles / "accepted" / APP_EXECUTABLE / RECORD_NAME
    assert not path.exists()
    with launch_candidate(bundle, profiles / "accepted", cwd) as (process, command):
        window = mapped_agreement(process, command)
        details = process_details(process.pid, bundle)
        assert not details["elevated"]
        first = capture(window)
        if screenshots:
            capture(window, client_only=True).save(screenshots / "windows_license_agreement.png")
        point = click_position(window, .5, .5)
        check(set_cursor(point.x, point.y))
        mouse_event(0x0800, 0, 0, -480, 0)
        reading = tuple(round(value * size) for value, size in zip((.1, .27, .9, .82), first.size * 2))
        deadline = perf_counter() + 3
        while capture(window).crop(reading).tobytes() == first.crop(reading).tobytes():
            assert perf_counter() < deadline, "Scrolling did not change the visible agreement text"
            sleep(.03)
        click_choice(window, accept=True)
        game, _ = window_for(process, command, (), False)
        saved = json.loads(path.read_text(encoding="utf-8"))
        assert saved["accepted"] is True
        assert saved["agreement_sha256"] == digest_for(bundle / AGREEMENT_NAME)
        gameplay = play_through(game, None)
        close_normally(process, game)

    with launch_candidate(bundle, profiles / "accepted", cwd) as (process, command):
        game, _ = window_for(process, command, (), False)
        assert process.pid not in windows(DIALOG_TITLE).values()
        close_normally(process, game)

    original_record = path.read_bytes()
    updated = temporary / "QA agreement change"
    shutil.copytree(bundle, updated)
    terms = updated / "_internal" / AGREEMENT_NAME
    terms.write_bytes(terms.read_bytes() + b"\nQA-only agreement change.\n")
    with launch_candidate(updated, profiles / "accepted", cwd) as (process, command):
        close_normally(process, mapped_agreement(process, command))
    assert path.read_bytes() == original_record

    for action in ("decline", "close", "corrupt"):
        profile = profiles / action
        record = profile / APP_EXECUTABLE / RECORD_NAME
        if action == "corrupt":
            record.parent.mkdir(parents=True)
            record.write_bytes(b"not valid acceptance data")
        with launch_candidate(bundle, profile, cwd) as (process, command):
            window = mapped_agreement(process, command)
            if action == "decline":
                click_choice(window, accept=False)
                assert process.wait(timeout=10) == 0
            else:
                close_normally(process, window)
        if action == "corrupt":
            assert record.read_bytes() == b"not valid acceptance data"
        else:
            assert not record.exists()

    blocked = profiles / "not a directory"
    blocked.write_bytes(b"")
    with launch_candidate(bundle, blocked, cwd) as (process, command):
        window = mapped_agreement(process, command)
        click_choice(window, accept=True)
        message, _ = window_for(process, command, (), False, "Could not save acceptance")
        assert process.pid not in windows().values()
        check(send_message(message, 0x0010, 0, 0))
        close_normally(process, window)
    assert not (blocked / APP_EXECUTABLE / RECORD_NAME).exists()
    return {
        "first_launch": "agreement mapped before game", "agreement_scrollable": True,
        "accept": "saved matching hash and opened gameplay", "subsequent_launch": "game without dialog",
        "decline": "exited without a record", "close": "exited without a record",
        "missing_record": "agreement displayed", "corrupt_record": "agreement displayed",
        "changed_agreement": "agreement displayed against old acceptance",
        "write_failure": "visible error and no gameplay", "unreachable_proxy_gameplay": gameplay,
        "elevated": details["elevated"], "runtime": details["bundled_runtime"],
    }, profiles / "accepted"
