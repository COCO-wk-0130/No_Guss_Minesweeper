"""Entry point for the Windows desktop bundle."""

import sys
from multiprocessing import freeze_support
from pathlib import Path

from minesweeper import version as application_version
from release.windows.acceptance import AGREEMENT_NAME, require_acceptance
from release.windows.version import VERSION


def main():
    freeze_support()
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        if not require_acceptance(Path(__file__).resolve().with_name(AGREEMENT_NAME)):
            return 0
        # Set the packaged display version before importing the desktop.
        application_version.VERSION = VERSION
    from minesweeper.desktop.__main__ import main as play

    return play()


if __name__ == "__main__":
    raise SystemExit(main())
