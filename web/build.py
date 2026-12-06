"""Build the static game and diagnostic site from the current checkout."""

import argparse
from pathlib import Path
from shutil import copyfile
from zipfile import ZIP_DEFLATED, ZipFile

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
PUBLIC = ("index.html", "style.css", "app.js", "board.js", "client.js", "worker.js",
          "THIRD_PARTY_NOTICES.md", "PYODIDE_LICENSE.txt", "CPYTHON_LICENSE.txt")
DIAGNOSTICS = ("diagnostics.html", "diagnostics.css", "diagnostics.js")
EXCLUDED = {"__main__.py", "cli.py", "hint_presentation.py", "hints.py"}
PRODUCTION_CONFIG = b"DIAGNOSTICS = False\n"


def core_sources():
    sources = {path.relative_to(ROOT).as_posix(): path
               for path in sorted((ROOT / "minesweeper").glob("*.py")) if path.name not in EXCLUDED}
    return {**sources, "bridge.py": WEB / "bridge.py", "LICENSE": ROOT / "LICENSE"}


def build(destination, *, production=False):
    destination.mkdir(parents=True, exist_ok=False)
    for name in PUBLIC if production else PUBLIC + DIAGNOSTICS:
        copyfile(WEB / name, destination / name)
    copyfile(ROOT / "LICENSE", destination / "LICENSE")
    with ZipFile(destination / "core.zip", "w", ZIP_DEFLATED) as bundle:
        for name, path in core_sources().items():
            bundle.write(path, name)
        bundle.writestr("web_config.py", PRODUCTION_CONFIG if production else b"DIAGNOSTICS = True\n")


def verify_production(destination):
    public_sources = {**{name: WEB / name for name in PUBLIC}, "LICENSE": ROOT / "LICENSE"}
    expected_names = {*public_sources, "core.zip"}
    entries = list(destination.iterdir())
    if {entry.name for entry in entries} != expected_names or any(
        entry.is_symlink() or not entry.is_file() for entry in entries
    ):
        raise ValueError("The production site has missing or unexpected deployment files.")
    for name, source in public_sources.items():
        if (destination / name).read_bytes() != source.read_bytes():
            raise ValueError(f"Deployment file does not match source: {name}")

    expected_core = {name: path.read_bytes() for name, path in core_sources().items()}
    expected_core["web_config.py"] = PRODUCTION_CONFIG
    with ZipFile(destination / "core.zip") as bundle:
        if sorted(bundle.namelist()) != sorted(expected_core):
            raise ValueError("The core archive has missing, duplicate or unexpected entries.")
        for name, content in expected_core.items():
            if bundle.read(name) != content:
                raise ValueError(f"Core archive entry does not match source: {name}")
    return len(expected_names), len(expected_core)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="Static site directory (must be fresh when building)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--production", action="store_true", help="Build the public player without diagnostics")
    modes.add_argument("--verify-production", action="store_true", help="Check the production files against source")
    args = parser.parse_args()
    if args.verify_production:
        files, members = verify_production(args.destination)
        print(f"Verified {files} deployment files and {members} core archive entries.")
    else:
        build(args.destination, production=args.production)
        print(args.destination.resolve())
