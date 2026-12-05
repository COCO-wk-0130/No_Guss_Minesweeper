"""Launch the desktop application with python -m minesweeper.desktop."""

import os
import sys
import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from .app import Application


def _run(root: tk.Tk) -> int:
    Application(root)
    root.mainloop()
    return 0


def _run_bundled(error: tk.TclError) -> int:
    # Some Python installations supply the Tcl/Tk scripts as matching ZIP archives.
    bundle = Path(sys.base_prefix) / "tcl"
    if "init.tcl" not in str(error) and "tk.tcl" not in str(error):
        raise error
    if any(name in os.environ for name in ("TCL_LIBRARY", "TK_LIBRARY")):
        raise error
    for tcl_zip in sorted(bundle.glob("libtcl*.zip")):
        tk_zip = tcl_zip.with_name(tcl_zip.name.replace("libtcl", "libtk", 1))
        if not tk_zip.is_file():
            continue
        with TemporaryDirectory(prefix="no-guess-tk-") as directory:
            for archive in (tcl_zip, tk_zip):
                with ZipFile(archive) as scripts:
                    scripts.extractall(directory)
            os.environ["TCL_LIBRARY"] = str(Path(directory) / "tcl_library")
            os.environ["TK_LIBRARY"] = str(Path(directory) / "tk_library")
            try:
                return _run(tk.Tk())
            finally:
                os.environ.pop("TCL_LIBRARY", None)
                os.environ.pop("TK_LIBRARY", None)
    raise error


def main() -> int:
    try:
        root = tk.Tk()
    except tk.TclError as error:
        try:
            return _run_bundled(error)
        except (tk.TclError, OSError, BadZipFile) as failure:
            print(f"Could not launch the Tkinter desktop. {failure}", file=sys.stderr)
            return 1
    return _run(root)


if __name__ == "__main__":
    raise SystemExit(main())
