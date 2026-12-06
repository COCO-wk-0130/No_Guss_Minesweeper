import hashlib
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from release.windows import runtime_redist as redist


@pytest.fixture
def official_dll(tmp_path, monkeypatch):
    installation = tmp_path / "Visual Studio Community"
    dll = installation / redist.REDIST_PATH
    dll.parent.mkdir(parents=True)
    dll.write_bytes(b"pinned runtime")
    monkeypatch.setattr(redist, "REDIST_SHA256", hashlib.sha256(dll.read_bytes()).hexdigest())
    monkeypatch.setattr(redist, "_community_installations", lambda: [
        {"installationPath": str(installation), "installationVersion": "18.12.12412.261"},
    ])
    return dll


@pytest.fixture
def signature(monkeypatch):
    metadata = {
        "status": "Valid",
        "type": "Catalog",
        "subject": "CN=Microsoft Windows, O=Microsoft Corporation",
        "subject_attributes": "CN=Microsoft Windows\r\nO=Microsoft Corporation\r\n",
        "thumbprint": "validated-thumbprint",
    }
    monkeypatch.setattr(redist, "_authenticode", lambda path: metadata)
    return metadata


@pytest.fixture
def image(monkeypatch):
    # Packaging dependencies are optional for the ordinary source test suite.
    image = SimpleNamespace(
        FILE_HEADER=SimpleNamespace(Machine=0x8664),
        OPTIONAL_HEADER=SimpleNamespace(Magic=0x20B),
        is_dll=lambda: True,
        parse_data_directories=lambda directories: None,
        VS_FIXEDFILEINFO=[SimpleNamespace(FileVersionMS=(14 << 16) | 44, FileVersionLS=35211 << 16)],
    )
    pefile = SimpleNamespace(
        PE=lambda path, fast_load: nullcontext(image),
        PEFormatError=EOFError,
        DIRECTORY_ENTRY={"IMAGE_DIRECTORY_ENTRY_RESOURCE": 2},
    )
    monkeypatch.setitem(sys.modules, "pefile", pefile)
    return image


def test_verified_runtime_returns_provenance_without_local_path(official_dll, image, signature):
    assert redist.verify_runtime(official_dll) == {
        "source": "Visual Studio Community 2026 REDIST",
        "visual_studio_version": "18.12.12412.261",
        "component": redist.VC_COMPONENT,
        "redist_path": redist.REDIST_PATH.as_posix(),
        "architecture": "AMD64",
        "file_version": "14.44.35211.0",
        "sha256": redist.REDIST_SHA256,
        "authenticode_status": "Valid",
        "signature_type": "Catalog",
        "signer": signature["subject"],
        "signer_thumbprint": signature["thumbprint"],
    }


def test_missing_input_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="existing VCRUNTIME140"):
        redist.verify_runtime(tmp_path / redist.DLL_NAME)


def test_identical_bytes_outside_the_installed_redist_are_rejected(official_dll, tmp_path):
    copied = tmp_path / redist.DLL_NAME
    copied.write_bytes(official_dll.read_bytes())
    with pytest.raises(ValueError, match="installed Visual Studio Community 2026 REDIST"):
        redist.verify_runtime(copied)


@pytest.mark.parametrize(("machine", "format_magic", "is_dll"), [
    (0x014C, 0x10B, True), (0xAA64, 0x20B, True),
    (0x8664, 0x10B, True), (0x8664, 0x20B, False),
])
def test_incompatible_pe_is_rejected(official_dll, image, machine, format_magic, is_dll):
    image.FILE_HEADER.Machine = machine
    image.OPTIONAL_HEADER.Magic = format_magic
    image.is_dll = lambda: is_dll
    with pytest.raises(ValueError, match=r"AMD64 PE32\+ DLL"):
        redist.verify_runtime(official_dll)


def test_wrong_version_is_rejected(official_dll, image):
    image.VS_FIXEDFILEINFO[0].FileVersionLS = 35210 << 16
    with pytest.raises(ValueError, match="14.44.35210.0"):
        redist.verify_runtime(official_dll)


def test_wrong_digest_is_rejected(official_dll, image):
    official_dll.write_bytes(b"other bytes")
    with pytest.raises(ValueError, match="Unexpected SHA-256"):
        redist.verify_runtime(official_dll)


@pytest.mark.parametrize(("status", "attributes"), [
    ("HashMismatch", "O=Microsoft Corporation"),
    ("NotSigned", None),
    ("Valid", "O=Unrelated Company"),
])
def test_runtime_requires_a_valid_microsoft_signature(official_dll, image, signature, status, attributes):
    signature.update(status=status, subject_attributes=attributes)
    with pytest.raises(ValueError, match="valid Microsoft Authenticode signature"):
        redist.verify_runtime(official_dll)


def test_replaces_only_runtime_and_keeps_other_windows_rules(official_dll, tmp_path):
    python_root = tmp_path / "python"
    original = ("vcruntime140.dll", str(python_root / redist.DLL_NAME), "BINARY")
    python = ("python313.dll", str(python_root / "python313.dll"), "BINARY")
    extension = ("_tkinter.pyd", str(python_root / "DLLs/_tkinter.pyd"), "EXTENSION")
    system = [("ucrtbase.dll", "system", "BINARY"), ("api-ms-win-example.dll", "system", "BINARY")]
    assert redist.bundle_binaries([python, original, extension, *system], python_root, official_dll) == [
        python, (redist.DLL_NAME, str(official_dll), "BINARY"), extension,
    ]


@pytest.mark.parametrize(("names", "count"), [
    ([], 0), (["vcruntime140.dll", "VCRUNTIME140.DLL"], 2),
    (["vcruntime140.dll", "extra\\VCRUNTIME140.dll"], 2),
])
def test_collected_runtime_must_be_unique(official_dll, tmp_path, names, count):
    entries = [(name, "original", "BINARY") for name in names]
    with pytest.raises(ValueError, match=f"found {count}"):
        redist.bundle_binaries(entries, tmp_path, official_dll)


def test_rejects_wrong_collected_destination(official_dll, tmp_path):
    with pytest.raises(ValueError, match="Unexpected collected entry"):
        redist.bundle_binaries([("extra/vcruntime140.dll", "original", "BINARY")], tmp_path, official_dll)


@pytest.mark.parametrize("name", ["tcl86t.dll", "_tkinter.pyd"])
def test_other_native_dependencies_must_still_come_from_python(official_dll, tmp_path, name):
    entries = [(redist.DLL_NAME, "original", "BINARY"), (name, str(tmp_path / name), "BINARY")]
    with pytest.raises(ValueError, match="outside the selected runtime"):
        redist.bundle_binaries(entries, tmp_path / "python", official_dll)


@pytest.mark.parametrize("locations", [
    (), ("VCRUNTIME140.dll",), ("_internal/VCRUNTIME140.dll", "duplicate/VCRUNTIME140.dll"),
])
def test_output_requires_a_single_runtime_in_internal(official_dll, tmp_path, locations):
    bundle = tmp_path / "bundle"
    for location in locations:
        copy = bundle / location
        copy.parent.mkdir(parents=True)
        copy.write_bytes(official_dll.read_bytes())
    with pytest.raises(ValueError, match="Expected exactly one _internal/"):
        redist.audit_bundled_runtime(bundle)


def test_output_requires_pinned_bytes(official_dll, tmp_path):
    bundle = tmp_path / "bundle"
    bundled_dll = bundle / "_internal" / redist.DLL_NAME
    bundled_dll.parent.mkdir(parents=True)
    bundled_dll.write_bytes(official_dll.read_bytes())
    redist.audit_bundled_runtime(bundle)
    bundled_dll.write_bytes(b"incorrect bytes")
    with pytest.raises(ValueError, match="Unexpected SHA-256"):
        redist.audit_bundled_runtime(bundle)
