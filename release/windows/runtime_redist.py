"""Verify the pinned Microsoft runtime used by the Windows release."""

import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import subprocess


DLL_NAME = "VCRUNTIME140.dll"
REDIST_PATH = Path("VC/Redist/MSVC/14.44.35112/x64/Microsoft.VC143.CRT/vcruntime140.dll")
REDIST_VERSION = "14.44.35211.0"
REDIST_SHA256 = "d5e4d9a3e835fa679450145d6a7d94e36573a509317111904d9b3712c30d9066"
COMMUNITY_PRODUCT = "Microsoft.VisualStudio.Product.Community"
VC_COMPONENT = "Microsoft.VisualStudio.Component.VC.14.44.17.14.x86.x64"
DLL_INPUT_ENV = "NO_GUESS_VCRUNTIME_DLL"


def _community_installations():
    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    command = [str(vswhere), "-products", COMMUNITY_PRODUCT, "-version", "[18.0,19.0)",
               "-requires", VC_COMPONENT, "-format", "json", "-utf8"]
    return json.loads(subprocess.check_output(command, encoding="utf-8-sig", timeout=20))


def _pe_metadata(path):
    import pefile

    try:
        with pefile.PE(str(path), fast_load=True) as image:
            machine = image.FILE_HEADER.Machine
            if machine != 0x8664 or image.OPTIONAL_HEADER.Magic != 0x20B or not image.is_dll():
                raise ValueError("The official runtime must be an AMD64 PE32+ DLL")
            image.parse_data_directories(
                directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]]
            )
            versions = getattr(image, "VS_FIXEDFILEINFO", [])
            if len(versions) != 1:
                raise ValueError("The official runtime must have a fixed PE file version")
            version = versions[0]
            parts = (version.FileVersionMS >> 16, version.FileVersionMS & 0xFFFF,
                     version.FileVersionLS >> 16, version.FileVersionLS & 0xFFFF)
            return ".".join(map(str, parts))
    except pefile.PEFormatError as error:
        raise ValueError("The official runtime is not a valid PE file") from error


def _authenticode(path):
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # Pass the path as data, including when it contains spaces or PowerShell metacharacters.
    env = dict(os.environ, NO_GUESS_SIGNATURE_INPUT=str(path))
    script = """
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Import-Module "$PSHOME/Modules/Microsoft.PowerShell.Security/Microsoft.PowerShell.Security.psd1"
Import-Module "$PSHOME/Modules/Microsoft.PowerShell.Utility/Microsoft.PowerShell.Utility.psd1"
$signature = Get-AuthenticodeSignature -LiteralPath $env:NO_GUESS_SIGNATURE_INPUT
$certificate = $signature.SignerCertificate
$attributes = if ($certificate) {
    $certificate.SubjectName.Decode(
        [System.Security.Cryptography.X509Certificates.X500DistinguishedNameFlags]::UseNewLines
    )
}
[pscustomobject]@{
    status = [string]$signature.Status
    type = [string]$signature.SignatureType
    subject = $certificate.Subject
    subject_attributes = $attributes
    thumbprint = $certificate.Thumbprint
} | ConvertTo-Json -Compress
"""
    command = [str(powershell), "-NoProfile", "-NonInteractive", "-Command", script]
    return json.loads(subprocess.check_output(command, env=env, encoding="utf-8-sig", timeout=30))


def _verify_hash(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != REDIST_SHA256:
        raise ValueError(f"Unexpected SHA-256 for {DLL_NAME}")


def verify_runtime(path):
    """Verify the explicit REDIST input and return portable build metadata."""
    path = path.resolve()
    if path.name.casefold() != DLL_NAME.casefold() or not path.is_file():
        raise ValueError(f"Provide an existing {DLL_NAME} as the official runtime input")
    installation = next(
        (item for item in _community_installations()
         if path == Path(item["installationPath"]).resolve() / REDIST_PATH),
        None,
    )
    if installation is None:
        raise ValueError(f"Use {DLL_NAME} from the installed Visual Studio Community 2026 REDIST directory")

    version = _pe_metadata(path)
    if version != REDIST_VERSION:
        raise ValueError(f"Expected {DLL_NAME} file version {REDIST_VERSION}, found {version}")
    _verify_hash(path)
    signature = _authenticode(path)
    attributes = (signature["subject_attributes"] or "").splitlines()
    if signature["status"] != "Valid" or "O=Microsoft Corporation" not in attributes:
        raise ValueError(f"{DLL_NAME} must have a valid Microsoft Authenticode signature")
    return {
        "source": "Visual Studio Community 2026 REDIST",
        "visual_studio_version": installation["installationVersion"],
        "component": VC_COMPONENT,
        "redist_path": REDIST_PATH.as_posix(),
        "architecture": "AMD64",
        "file_version": version,
        "sha256": REDIST_SHA256,
        "authenticode_status": signature["status"],
        "signature_type": signature["type"],
        "signer": signature["subject"],
        "signer_thumbprint": signature["thumbprint"],
    }


def bundle_binaries(entries, python_root, official_dll):
    """Keep the existing Windows runtime checks and replace the sole CRT entry."""
    entries = [entry for entry in entries
               if not entry[0].lower().startswith(("api-ms-win-", "ext-ms-win-"))
               and entry[0].lower() != "ucrtbase.dll"]
    matches = [i for i, (name, _, _) in enumerate(entries)
               if PureWindowsPath(name).name.casefold() == DLL_NAME.casefold()]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one collected {DLL_NAME}, found {len(matches)}")
    index = matches[0]
    name, _, typecode = entries[index]
    if PureWindowsPath(name) != PureWindowsPath(DLL_NAME) or typecode != "BINARY":
        raise ValueError(f"Unexpected collected entry for {DLL_NAME}: {name} ({typecode})")

    for position, (name, origin, _) in enumerate(entries):
        if position == index:
            continue
        if PureWindowsPath(name).suffix.lower() in (".dll", ".pyd") and not Path(origin).resolve().is_relative_to(python_root):
            raise ValueError(f"Unexpected native dependency outside the selected runtime: {name}")
    entries[index] = (DLL_NAME, str(official_dll), "BINARY")
    return entries


def audit_bundled_runtime(bundle):
    """Confirm the onedir output contains only the pinned application-local DLL."""
    copies = [path for path in bundle.rglob("*")
              if path.is_file() and path.name.casefold() == DLL_NAME.casefold()]
    if copies != [bundle / "_internal" / DLL_NAME]:
        raise ValueError(f"Expected exactly one _internal/{DLL_NAME} in {bundle}")
    _verify_hash(copies[0])
