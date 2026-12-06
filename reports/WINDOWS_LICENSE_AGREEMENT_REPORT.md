# Windows first-launch license agreement

**The owner manually accepted Windows 1.2.0-rc.1.** This historical working-tree preview was based on `19705daea8ebee9dfd152909969cf5fc031c7e46` on `feature/windows-license-agreement`. The owner confirmed that the portable candidate and first-launch agreement worked correctly. The packaged launcher requires explicit acceptance before opening the game. [Windows 1.2.0 production report](WINDOWS_V1_2_0_RELEASE_REPORT.md)

## Candidate

- [Portable Windows x64 ZIP](../../windows-1.2.0-rc.1-20261206-150059/NoGuessMinesweeper-1.2.0-rc.1-windows-x64-preview.zip) · 11,991,448 bytes
- SHA-256 `7d6f9536094b6b5d84036ad6506c8e270edd8803281102381e8c0f9090b03110` · [Checksum file](../../windows-1.2.0-rc.1-20261206-150059/SHA256SUMS.txt)
- [Build measurements](../../windows-1.2.0-rc.1-20261206-150059/measurements.json) · [Agreement screenshot from the extracted executable](screenshots/windows_license_agreement.png)

The unsigned one-directory application reuses the packaging work from `75d4131`, CPython 3.13.15 standalone build `20260929`, Tcl/Tk 8.6.15, PyInstaller 6.22.3, and the frozen QA probe. The manifest marks the uncommitted inputs and records 64 source-file hashes. The historical candidates remain in place. The original and final Phase 9 ZIP checksums were rechecked.

## Agreement, records, and runtime

The offline Tk dialog displays the full agreement with a scrollbar and **Accept** and **Decline**. It displays the MIT and component notices, including the original PyInstaller bundling exception, the CPython Windows binary conditions and Tcl/Tk notices, and readable copies of the Microsoft documents. The ZIP contains the complete original notices and separate downstream terms. The source MIT license keeps its original permissions. [Binary agreement](../release/windows/BINARY_AGREEMENT.txt) · [Downstream terms](../release/windows/DOWNSTREAM_REDISTRIBUTION.txt) · [Component notices](../release/windows/THIRD_PARTY_NOTICES.md) · [Pinned CPython notice](https://github.com/python/cpython/blob/v3.13.15/PC/crtlicense.txt) · [PyInstaller terms](https://pyinstaller.org/en/stable/license.html)

An explicit Accept atomically saves the agreement SHA-256, affirmative status, and UTC timestamp in `%LOCALAPPDATA%\NoGuessMinesweeper\license-acceptance.json`. Changing the agreement bytes changes the required hash. The root copy and packaged copy of `LICENSE_AGREEMENT.txt` both match manifest hash `89c62bd43529397d8d8881f13f9a50c69756627bbb4c0d6f307ae08d9c422890`.

The build verified the installed Visual Studio Community 2026 REDIST copy and its Microsoft catalog signature before use. The AMD64, PE32+ `VCRUNTIME140.dll` is version `14.44.35211.0` with SHA-256 `d5e4d9a3e835fa679450145d6a7d94e36573a509317111904d9b3712c30d9066`. The archived DLL matches the installed source byte for byte. The smoke test confirmed Python, Tcl/Tk, and this DLL loaded from the extracted candidate. [Community 2026 terms](https://visualstudio.microsoft.com/license-terms/vs2026-ga-community/) · [Official REDIST list](https://learn.microsoft.com/en-us/visualstudio/releases/2026/redistribution#visual-c-runtime-files) · [V14 Runtime terms](https://visualstudio.microsoft.com/license-terms/vs2026-ga-visualcpp-v14-redist-runtime/)

## Verification

- The 437-test source suite passed. Three source and three frozen QA runs matched the preserved Phase 9 outcomes for board layouts, proof replay, hints, retry, restart, cancellation, and worker shutdown.
- The extracted executable showed the scrollable agreement before gameplay. Accept created a matching record and opened the game. Decline and window close exited without saving. A valid record skipped the dialog. Missing and corrupt records re-prompted. A separate copy with changed agreement text re-prompted against a valid prior record. A deliberately blocked record path displayed an error and kept gameplay closed.
- Five source desktop and five extracted executable launches exited normally. The extracted game revealed a board and opened hints as a standard user. Agreement acceptance, reveal, and hint also passed with an unreachable proxy.
- The terminal entry point and production web build were checked. The archive passed ZIP integrity checks and its original notice documents matched the input bytes.

## Manual testing

From the primary repository root, use a non-elevated PowerShell. Close the app between launches. These commands isolate the acceptance record from your normal Windows profile.

```powershell
$zip = Get-Item -LiteralPath '.release/windows-1.2.0-rc.1-20261206-150059/NoGuessMinesweeper-1.2.0-rc.1-windows-x64-preview.zip'
$expected = ((Get-Content -LiteralPath (Join-Path $zip.DirectoryName 'SHA256SUMS.txt') -TotalCount 1) -split '\s+')[0]
if ((Get-FileHash -LiteralPath $zip.FullName -Algorithm SHA256).Hash -ine $expected) { throw 'ZIP checksum mismatch' }
$test = Join-Path $env:TEMP ('NoGuess-license-test-' + [guid]::NewGuid().ToString('N'))
Expand-Archive -LiteralPath $zip.FullName -DestinationPath $test
$exe = Join-Path $test 'NoGuessMinesweeper/NoGuessMinesweeper.exe'
$previous = $env:LOCALAPPDATA
try {
    $env:LOCALAPPDATA = Join-Path $test 'isolated-profile'
    # Decline or close the first launch.
    Start-Process -FilePath $exe -Wait
    Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA 'NoGuessMinesweeper/license-acceptance.json')
    # Accept on the next launch, then play and close.
    Start-Process -FilePath $exe -Wait
    # Confirm this launch opens the game directly.
    Start-Process -FilePath $exe -Wait
} finally {
    $env:LOCALAPPDATA = $previous
}
```

The first `Test-Path` should return `False`. Repeat the procedure on a disconnected standard-user Windows 11 x64 machine by disconnecting after checksum verification. The network-denied test sandbox could not initialize Tcl, so a fully disconnected Windows run remains pending. Keep `_internal` beside the executable. The unsigned build may trigger Windows reputation warnings.

## Build reproduction and release status

Use the pinned AMD64 CPython 3.13.15 build `20260929`, an environment with [the build pins](../requirements-build.txt), and the verified installed REDIST source. From the primary repository root, the existing build environment can reproduce the preview in fresh directories.

```powershell
Set-Location .release/windows-license-worktree
$runner = Join-Path $env:TEMP 'phase9-build-313/Scripts/python.exe'
$dll = 'C:/Program Files/Microsoft Visual Studio/18/Community/VC/Redist/MSVC/14.44.35112/x64/Microsoft.VC143.CRT/vcruntime140.dll'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& $runner -m release.windows.build --approved-revision 19705daea8ebee9dfd152909969cf5fc031c7e46 --vcruntime-dll $dll --output "../windows-1.2.0-rc.1-$stamp" --screenshots "../windows-license-evidence-$stamp" --preview
```

This preview remains evidence of the owner's manual acceptance. The production report records verification of the separately built 1.2.0 archive and the two remaining Microsoft agreement questions. [Production verification](WINDOWS_V1_2_0_RELEASE_REPORT.md)
