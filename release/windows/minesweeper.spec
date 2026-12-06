# -*- mode: python ; coding: utf-8 -*-
"""Windows PyInstaller specification for a portable desktop bundle."""

import os
import sys
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

windows = Path(SPECPATH)
source = windows.parents[1]
sys.path.insert(0, str(source))
from minesweeper.version import APP_EXECUTABLE, APP_NAME
from release.windows.acceptance import AGREEMENT_NAME
from release.windows.runtime_redist import DLL_INPUT_ENV, bundle_binaries, verify_runtime
from release.windows.version import FILE_VERSION, VERSION

variant = os.environ.get("NO_GUESS_BUILD_VARIANT", "onedir")
if variant not in ("onedir", "onefile", "probe"):
    raise ValueError(f"Unexpected build variant: {variant}")
runtime_input = os.environ.get(DLL_INPUT_ENV)
if not runtime_input:
    raise ValueError("Provide the official runtime through the build driver's --vcruntime-dll option")
official_dll = Path(runtime_input).resolve()
verify_runtime(official_dll)

probe = variant == "probe"
name = f"{APP_EXECUTABLE}-QA" if probe else APP_EXECUTABLE
icon = source / "minesweeper/desktop/app.ico"
info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=FILE_VERSION, prodvers=FILE_VERSION, mask=0x3F, flags=0,
                      OS=0x40004, fileType=0x1, subtype=0, date=(0, 0)),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("FileDescription", APP_NAME),
            StringStruct("FileVersion", VERSION),
            StringStruct("InternalName", name),
            StringStruct("OriginalFilename", name + ".exe"),
            StringStruct("ProductName", APP_NAME),
            StringStruct("ProductVersion", VERSION),
        ])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

data_files = [(str(icon), "minesweeper/desktop")]
if not probe:
    agreement = Path(os.environ["NO_GUESS_AGREEMENT"]).resolve(strict=True)
    if agreement.name != AGREEMENT_NAME:
        raise ValueError("Provide the build driver's generated license agreement")
    data_files.append((str(agreement), "."))

analysis = Analysis(
    [str(windows / ("packaged_probe.py" if probe else "launch.py"))],
    pathex=[str(source)],
    datas=data_files,
    excludes=["PIL", "pytest", "benchmarks", "tests"],
)
analysis.binaries = bundle_binaries(analysis.binaries, Path(sys.base_prefix).resolve(), official_dll)
modules = PYZ(analysis.pure)
options = dict(name=name, console=probe, upx=False, icon=str(icon), version=info, uac_admin=False)

if variant == "onefile":
    exe = EXE(modules, analysis.scripts, analysis.binaries, analysis.datas, [], **options)
else:
    exe = EXE(modules, analysis.scripts, [], exclude_binaries=True, **options)
    bundle = COLLECT(exe, analysis.binaries, analysis.datas, name=name, upx=False)
