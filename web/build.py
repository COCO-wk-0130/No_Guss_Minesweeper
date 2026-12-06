"""Build the static game and diagnostic site from the current checkout."""

import argparse
from pathlib import Path
from shutil import copyfile
from zipfile import ZIP_DEFLATED, ZipFile

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
STATIC = ("index.html", "style.css", "app.js", "board.js", "client.js", "worker.js",
          "diagnostics.html", "diagnostics.css", "diagnostics.js", "THIRD_PARTY_NOTICES.md",
          "PYODIDE_LICENSE.txt", "CPYTHON_LICENSE.txt")
EXCLUDED = {"__main__.py", "cli.py", "hint_presentation.py", "hints.py"}


def build(destination):
    destination.mkdir(parents=True, exist_ok=False)
    for name in STATIC:
        copyfile(WEB / name, destination / name)
    copyfile(ROOT / "LICENSE", destination / "LICENSE")
    with ZipFile(destination / "core.zip", "w", ZIP_DEFLATED) as bundle:
        for path in sorted((ROOT / "minesweeper").glob("*.py")):
            if path.name not in EXCLUDED:
                bundle.write(path, path.relative_to(ROOT).as_posix())
        bundle.write(WEB / "bridge.py", "bridge.py")
        bundle.write(ROOT / "LICENSE", "LICENSE")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="Fresh directory for static assets")
    args = parser.parse_args()
    build(args.destination)
    print(args.destination.resolve())
