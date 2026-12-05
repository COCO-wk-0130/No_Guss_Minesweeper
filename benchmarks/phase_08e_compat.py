"""Run tests and installed-source smoke checks in clean Python environments."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch


def desktop_smoke():
    from importlib.metadata import distributions
    import tkinter as tk

    from minesweeper.desktop import __main__ as launcher
    from minesweeper.desktop.app import Application
    from minesweeper.desktop.session import AppState
    from minesweeper.desktop.settings import Settings
    from minesweeper.desktop.worker import GenerationWorker
    from minesweeper.hints import verify_hint
    from minesweeper.solver_session import view_from_game

    environment = {}

    def mapped(root):
        worker = GenerationWorker(defer_start=True)
        app = Application(root, Settings(seed=0), worker=worker)

        def until(done):
            deadline = monotonic() + 6
            while not done() and monotonic() < deadline:
                root.update()
                sleep(.002)
            assert done(), app.session.status

        try:
            root.update()
            assert root.winfo_ismapped()
            environment.update(tcl=root.tk.call("info", "patchlevel"), tk=root.tk.call("package", "present", "Tk"))
            app._reveal((4, 4))
            until(lambda: app.session.state is not AppState.GENERATING)
            assert app.session.verified and app.session.state is AppState.PLAYING
            view = view_from_game(app.session.game)
            app.hint_button.invoke()
            until(lambda: app.session.hints.pending is None)
            hint = app.session.hints._finish.result.hint
            assert verify_hint(view, hint.steps) == hint
            app.hint_button.invoke()
            app.hint_button.invoke()
            assert app.session.hints.statistics.highest_level == 3
            assert view_from_game(app.session.game) == view
            board = app.session.game._board
            safe = next(cell for cell in view.hidden if cell not in board.mines)
            app._reveal(safe)
            app._restart()
            assert app.session.game._board is board and view_from_game(app.session.game) == view
            app._new_game()
            app._reveal((4, 4))
            assert app.session.state is AppState.GENERATING
            app._cancel()
            root.update()
            assert app.session.state is AppState.READY and not worker.busy and not app.session.verified
        finally:
            app.close()
        return 0

    with patch.object(launcher, "_run", mapped):
        assert launcher.main() == 0
    dependencies = {item.metadata["Name"]: item.version for item in distributions()}
    print(json.dumps(dict(python=sys.version.split()[0], tcl_module=tk.TclVersion,
                          dependencies=dependencies, **environment), sort_keys=True))


def run_python(executable, arguments, cwd, env, *, stdin=None):
    return subprocess.run([str(executable), *arguments], cwd=cwd, env=env, text=True, input=stdin,
                          encoding="utf-8", capture_output=True, timeout=120, check=False)


def check_environment(executable, output):
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONUTF8="1")
    env.pop("PYTHONPATH", None)
    identity = run_python(executable, ["-c", "import sys; print(sys.version.split()[0])"], root, env)
    assert identity.returncode == 0, identity.stderr
    version = identity.stdout.strip()
    if not version.startswith("3.15."):
        env.pop("TCL_LIBRARY", None)
        env.pop("TK_LIBRARY", None)
    target = run_python(executable, ["-c", "import sysconfig; print(sysconfig.get_path('purelib'))"], root, env)
    assert target.returncode == 0, target.stderr
    # This source-based project has no installable release artifact. Stage the runtime modules
    # in a dedicated virtual environment before launching from outside the checkout.
    install = Path(target.stdout.strip())
    shutil.copytree(root / "minesweeper", install / "minesweeper", dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__"))
    tests = run_python(executable, ["-m", "pytest", "-q", "-ra", "-p", "no:cacheprovider",
                                    "-W", "error::pytest.PytestUnraisableExceptionWarning",
                                    "-W", "error::RuntimeWarning"], root, env)
    (output / f"pytest_{version}.txt").write_text(tests.stdout + tests.stderr, encoding="utf-8")
    print(f"Python {version}: {tests.stdout.strip().splitlines()[-1]}", flush=True)
    with TemporaryDirectory(prefix="phase8e-installed-smoke-") as directory:
        cli = run_python(executable, ["-m", "minesweeper", "--rows", "1", "--columns", "1",
                                     "--mines", "0", "--seed", "0"], directory, env, stdin="reveal 1 1\n")
        desktop = run_python(executable, [str(Path(__file__).resolve()), "--smoke"], directory, env)
    assert cli.returncode == 0 and "won" in cli.stdout.lower(), (cli.stdout, cli.stderr)
    assert desktop.returncode == 0, (desktop.stdout, desktop.stderr)
    row = json.loads(desktop.stdout.strip())
    row.update(cli_verified_win=True, desktop_verified_generation=True, desktop_verified_hint=True,
               desktop_restart=True, desktop_cancellation=True, tests_exit_code=tests.returncode)
    (output / f"runtime_{version}.json").write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
    assert tests.returncode == 0 and "skipped" not in tests.stdout, tests.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--python", type=Path, nargs="+")
    args = parser.parse_args()
    if args.smoke:
        desktop_smoke()
        return
    args.output.mkdir(parents=True, exist_ok=True)
    for executable in args.python:
        check_environment(executable, args.output)


if __name__ == "__main__":
    main()
