"""Build, test, and archive a local Windows x64 distribution."""

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tkinter
from importlib import metadata
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile

import pefile

from minesweeper.version import APP_EXECUTABLE, APP_NAME
from release.windows.acceptance import AGREEMENT_NAME
from release.windows.desktop_smoke import launch_once, sanitized_environment
from release.windows.license_smoke import check_license_dialog
from release.windows.runtime_redist import DLL_INPUT_ENV, audit_bundled_runtime, verify_runtime
from release.windows.version import FILE_VERSION, VERSION


ROOT = Path(__file__).resolve().parents[2]
WINDOWS = ROOT / "release/windows"
SPEC = WINDOWS / "minesweeper.spec"
BUILD_PYTHON = (3, 13, 15)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True, encoding="utf-8").strip()


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def source_snapshot():
    candidates = [
        *ROOT.joinpath("minesweeper").rglob("*.py"), *ROOT.joinpath("minesweeper").rglob("*.ico"),
        *WINDOWS.rglob("*.py"), *WINDOWS.rglob("*.spec"), *WINDOWS.rglob("*.txt"),
        *WINDOWS.rglob("*.md"), ROOT / "LICENSE", ROOT / "requirements-build.txt",
        *WINDOWS.joinpath("notices").glob("*.docx"),
    ]
    return {path.relative_to(ROOT).as_posix(): sha256(path) for path in sorted(candidates)}


def build_pins():
    pins = {}
    for row in (ROOT / "requirements-build.txt").read_text(encoding="utf-8").splitlines():
        if row and not row.startswith("#"):
            name, version = row.split("==", 1)
            actual = metadata.version(name)
            if actual != version:
                raise ValueError(f"{name} {version} required, found {actual}")
            pins[name] = version
    return pins


def run(command, *, cwd=ROOT, env=None, timeout=180):
    result = subprocess.run([str(arg) for arg in command], cwd=cwd, env=env, timeout=timeout,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(f"Step exited with code {result.returncode}\n{result.stdout}")
    return result.stdout


def freeze(output, variant, official_dll):
    env = sanitized_environment()
    env["PYTHONUTF8"] = "1"
    env["NO_GUESS_BUILD_VARIANT"] = variant
    env[DLL_INPUT_ENV] = str(official_dll)
    env["NO_GUESS_AGREEMENT"] = str(output / AGREEMENT_NAME)
    env["PYINSTALLER_CONFIG_DIR"] = str(output / "pyinstaller-cache")
    log = run([sys.executable, "-m", "PyInstaller", "--clean", "--log-level", "INFO",
               "--distpath", output / ("portable" if variant == "onedir" else variant),
               "--workpath", output / "work" / variant, SPEC], env=env)
    (output / f"pyinstaller_{variant}.log").write_text(log, encoding="utf-8")


def package_metadata(executable):
    with pefile.PE(str(executable)) as image:
        assert image.FILE_HEADER.Machine == 0x8664, "An x64 image is required"
        fixed = image.VS_FIXEDFILEINFO[0]
        major, minor, patch, revision = FILE_VERSION
        assert fixed.FileVersionMS == (major << 16 | minor)
        assert fixed.FileVersionLS == (patch << 16 | revision)
        entry = image.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_SECURITY"]]
        return dict(bits=64, file_version=VERSION, signed=bool(entry.Size), bytes=executable.stat().st_size)


def save_json(path, payload):
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def license_sources():
    sources = {path.name: path for path in sorted((WINDOWS / "notices").iterdir())}
    sources[f"CPython-{platform.python_version()}.txt"] = Path(sys.base_prefix) / "LICENSE.txt"
    pyinstaller = metadata.distribution("pyinstaller")
    copying, = (path for path in pyinstaller.files if path.name == "COPYING.txt")
    sources[f"PyInstaller-{pyinstaller.version}-COPYING.txt"] = pyinstaller.locate_file(copying)
    return sources


def readable_notice(path):
    if path.suffix != ".docx":
        return path.read_text(encoding="utf-8-sig")
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with ZipFile(path) as document:
        root = ElementTree.fromstring(document.read("word/document.xml"))
    inline = {namespace + "tab": "\t", namespace + "br": "\n"}
    return "\n".join("".join((node.text or "") if node.tag == namespace + "t" else inline.get(node.tag, "")
                             for node in paragraph.iter()) for paragraph in root.iter(namespace + "p"))


def prepare_agreement(path, sources):
    ordered_names = (
        "Microsoft-Visual-Cpp-V14-Runtime-2026.docx", f"CPython-{platform.python_version()}.txt",
        f"PyInstaller-{metadata.version('pyinstaller')}-COPYING.txt",
    )
    documents = [("Project MIT license", ROOT / "LICENSE"),
                 ("Downstream Binary Redistribution", WINDOWS / "DOWNSTREAM_REDISTRIBUTION.txt")]
    documents.extend((name, sources[name]) for name in ordered_names)
    documents.extend((name, file) for name, file in sorted(sources.items()) if name not in ordered_names)
    intro = (WINDOWS / "BINARY_AGREEMENT.txt").read_text(encoding="utf-8")
    sections = [f"{APP_NAME} for Windows {VERSION}\n\n{intro}"]
    for title, file in documents:
        text = readable_notice(file)
        if not text.strip():
            raise ValueError(f"Missing license text: {file.name}")
        sections.append(f"{title}\n{'=' * len(title)}\n\n{text}")
    path.write_text("\n\n".join(sections), encoding="utf-8", newline="\n")


def add_documentation(portable, agreement, sources):
    for file in (ROOT / "LICENSE", WINDOWS / "QUICK_START.md", WINDOWS / "THIRD_PARTY_NOTICES.md",
                 WINDOWS / "DOWNSTREAM_REDISTRIBUTION.txt", agreement):
        shutil.copy2(file, portable / file.name)
    notices = portable / "licenses"
    notices.mkdir()
    for name, file in sources.items():
        shutil.copy2(file, notices / name)


def create_archive(portable, destination):
    with ZipFile(destination, "x", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for file in sorted(portable.rglob("*")):
            if file.is_file():
                archive.write(file, file.relative_to(portable.parent).as_posix())


def audit_contents(portable):
    files = [path for path in portable.rglob("*") if path.is_file()]
    names = {p.name.lower() for p in files}
    required = {"init.tcl", "tk.tcl", "_tkinter.pyd", "python313.dll", "tcl86t.dll", "tk86t.dll", "license",
                AGREEMENT_NAME.lower(), "downstream_redistribution.txt"}
    assert names >= required, required - names
    assert not any(name.startswith(("api-ms-win-", "ext-ms-win-")) or name == "ucrtbase.dll" for name in names)
    assert not ({"pyinstaller", "pytest", "packaged_probe.py", "requirements-build.txt", ".git"} & names)
    exe = portable / f"{APP_EXECUTABLE}.exe"
    # The release entry point must not contain the separate QA program.
    from PyInstaller.archive.readers import CArchiveReader
    members = CArchiveReader(str(exe)).toc
    assert "launch" in members and "packaged_probe" not in members
    assert sha256(portable / AGREEMENT_NAME) == sha256(portable / "_internal" / AGREEMENT_NAME)
    binaries = sorted(p.name for p in files if p.suffix.casefold() in (".pyd", ".dll"))
    private_paths = [item for path in (ROOT, Path.home()) for rendering in {str(path), path.as_posix()}
                     for item in (rendering.encode("utf-8"), rendering.encode("utf-16-le"))]
    for file in files:
        data = file.read_bytes()
        assert not any(path in data for path in private_paths), f"Private build path in {file.name}"
    return dict(files=len(files), extracted_bytes=sum(file.stat().st_size for file in files), binaries=binaries)


def frozen_checks(output, archive, compare, screenshots):
    env = sanitized_environment()
    env["PYTHONUTF8"] = "1"
    source, frozen = [], []
    for _ in range(3):
        source.append(json.loads(run([sys.executable, "-m", "release.windows.packaged_probe"], env=env)))
    observations = []
    with TemporaryDirectory(prefix="No Guess 測試 ") as directory:
        independent = Path(directory)
        cwd = independent / "separate working directory"
        cwd.mkdir()
        with ZipFile(archive) as zipped:
            assert zipped.testzip() is None
            zipped.extractall(independent)
        portable = independent / APP_EXECUTABLE
        QA = f"{APP_EXECUTABLE}-QA"
        shutil.copytree(output / "probe" / QA, independent / "standalone QA")
        probe = independent / "standalone QA" / f"{QA}.exe"
        for _ in range(3):
            frozen.append(json.loads(run([probe], env=env, cwd=cwd)))
        assert all(item["runtime"]["frozen"] for item in frozen)
        assert all(item["runtime"][key] == source[0]["runtime"][key]
                   for item in frozen for key in ("python", "tcl", "tk"))
        outcomes = source[0]["outcomes"]
        assert all(item["outcomes"] == outcomes for item in [*source, *frozen])

        tests, accepted_profile = check_license_dialog(portable, independent, cwd, screenshots)
        launches = [
            ("source", [str(Path(sys.base_prefix) / "python.exe"), "-m", "minesweeper.desktop"], ROOT, None),
            ("onedir", [str(portable / f"{APP_EXECUTABLE}.exe")], cwd, portable),
        ]
        if compare:
            onefile = independent / f"{APP_EXECUTABLE}-single.exe"
            shutil.copy2(output / "onefile" / f"{APP_EXECUTABLE}.exe", onefile)
            launches.append(("onefile", [str(onefile)], cwd, None))
        for name, command, run_directory, origin in launches:
            for trial in range(5):
                # Screen-based checks exercise the normal shipping entry point.
                image = screenshots / "phase_09_packaged_verified.png" if screenshots and name == "onedir" and trial == 0 else None
                measured = launch_once(command, run_directory, distribution=origin, onefile=name == "onefile",
                                       play=trial == 0 and name in ("onedir", "onefile"), screenshot=image,
                                       local_appdata=accepted_profile if name != "source" else None)
                observations.append(dict(mode=name, trial=trial + 1, **measured))
    return dict(source_probe=source, frozen_probe=frozen, executable_launches=observations, license_dialog=tests,
                unicode_extraction=True, separate_working_directory=True, system_only_path=True)


def build(args):
    if platform.system() != "Windows" or platform.machine().upper() not in ("AMD64", "X86_64"):
        raise ValueError("Build on Windows x64")
    if sys.version_info[:3] != BUILD_PYTHON:
        raise ValueError("Build with the validated CPython 3.13.15 runtime")
    pins = build_pins()
    official_dll = args.vcruntime_dll.resolve()
    runtime_provenance = verify_runtime(official_dll)
    head = git("rev-parse", "HEAD")
    approved = git("rev-parse", args.approved_revision + "^{commit}")
    status = git("status", "--porcelain", "--untracked-files=normal")
    if args.preview:
        if run(["git", "merge-base", approved, head]).strip() != approved:
            raise ValueError("The preview must descend from the approved source")
    elif status or head != approved:
        raise ValueError("Build the release from a clean checkout of the approved commit, or use --preview")
    snapshot = source_snapshot()
    source_id = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    sources = license_sources()
    agreement = output / AGREEMENT_NAME
    prepare_agreement(agreement, sources)
    env = sanitized_environment()
    env["PYTHONUTF8"] = "1"
    with TemporaryDirectory(prefix="ng-tests-") as scratch:
        test_log = run([sys.executable, "-m", "pytest", "-q", "-ra", "-p", "no:cacheprovider",
                        "--basetemp", Path(scratch) / "pytest",
                        "-W", "error::pytest.PytestUnraisableExceptionWarning", "-W", "error::RuntimeWarning"], env=env)
    assert " passed " in test_log and " skipped" not in test_log, test_log
    (output / "pytest.txt").write_text(test_log, encoding="utf-8")
    print(test_log.strip().splitlines()[-1], flush=True)
    freeze(output, "onedir", official_dll)
    freeze(output, "probe", official_dll)
    if args.compare_single_file:
        freeze(output, "onefile", official_dll)
    portable = output / "portable" / APP_EXECUTABLE
    audit_bundled_runtime(portable)
    audit_bundled_runtime(output / "probe" / f"{APP_EXECUTABLE}-QA")
    add_documentation(portable, agreement, sources)
    executable = portable / f"{APP_EXECUTABLE}.exe"
    runtime_build = Path(sys.base_prefix) / "BUILD"
    details = dict(version=VERSION, commit=head, approved_baseline=approved, working_tree_changes=bool(status),
                   source_sha256=source_id, files_sha256=snapshot, preview=args.preview,
                   platform=platform.platform(), architecture=platform.machine(), python=platform.python_version(),
                   python_build=runtime_build.read_text(encoding="utf-8").strip() if runtime_build.is_file() else None,
                   tcl=tkinter.Tcl().call("info", "patchlevel"),
                   build_dependencies=pins, pyinstaller_mode="onedir", executable=package_metadata(executable),
                   license_agreement={"name": AGREEMENT_NAME, "sha256": sha256(agreement)},
                   vcruntime=runtime_provenance)
    save_json(portable / "BUILD_INFO.json", details)
    contents = audit_contents(portable)
    suffix = "-preview" if args.preview else ""
    archive = output / f"{APP_EXECUTABLE}-{VERSION}-windows-x64{suffix}.zip"
    create_archive(portable, archive)
    checks = frozen_checks(output, archive, args.compare_single_file, args.screenshots)
    assert source_snapshot() == snapshot and git("rev-parse", "HEAD") == head, "Source changed during the build"
    if not args.preview:
        assert not git("status", "--porcelain", "--untracked-files=normal")
    archive_hash = sha256(archive)
    (output / "SHA256SUMS.txt").write_text(f"{archive_hash}  {archive.name}\n", encoding="ascii")
    save_json(output / "measurements.json", dict(build=details, contents=contents, tests=test_log.strip().splitlines()[-1],
              archive=dict(name=archive.name, bytes=archive.stat().st_size, sha256=archive_hash),
              onefile=(package_metadata(output / "onefile" / f"{APP_EXECUTABLE}.exe") if args.compare_single_file else None),
              **checks))
    print(f"{archive.name}\nSHA-256 {archive_hash}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved-revision", required=True)
    parser.add_argument("--output", type=Path, required=True, help="New output directory for build products")
    parser.add_argument("--vcruntime-dll", type=Path, required=True,
                        help="Pinned vcruntime140.dll from the Visual Studio Community 2026 REDIST directory")
    parser.add_argument("--preview", action="store_true", help="Allow and mark a local working-tree validation build")
    parser.add_argument("--compare-single-file", action="store_true", help="Measure an internal comparison executable")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots = args.screenshots.resolve()
        args.screenshots.mkdir(parents=True, exist_ok=True)
    build(args)


if __name__ == "__main__":
    main()
