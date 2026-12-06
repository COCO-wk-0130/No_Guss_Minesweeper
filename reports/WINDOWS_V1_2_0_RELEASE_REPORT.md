# Windows v1.2.0 release verification

The Windows x64 production ZIP passed local verification. Public binary distribution is on hold pending resolution of the Microsoft runtime agreement requirements. The Windows v1.2.0 tag, GitHub release, and public asset checks are pending.

## Production artifact

| Item | Result |
| --- | --- |
| Build source | `87c79e0b7c0377ad7fbccdacc2166791e0ebbe80` |
| Checkout | Clean before and after the build. Preview mode disabled. |
| ZIP | `NoGuessMinesweeper-1.2.0-windows-x64.zip`, 11,992,077 bytes, 973 file entries |
| ZIP SHA-256 | `731732f6c49786f62ad224f2f822da56165fee07f58085b870de6c9078fbb768` |
| Build environment | Windows 11 x64 build 26300, CPython 3.13.15 standalone build `20260929`, Tcl/Tk 8.6.15, PyInstaller 6.22.3 one-directory |
| Windows executable | AMD64, unsigned, file version and product version 1.2.0 |
| Agreement SHA-256 | `13ca31abe9ef26e34a5d8f771b7c86997b855ab40ec407023b53243367adf5a9` |

Local evidence is under `.release/windows-1.2.0-production-20261206-152936/` and screenshots are under `.release/windows-1.2.0-evidence-20261206-152936/`. The archive matched the generated checksum. The archive's `BUILD_INFO.json` identifies the exact source revision, agrees with all 65 build-input hashes and records the packaging dependencies, runtime and agreement provenance. A first production run timed out while automating the Accept click. A fresh build from the same clean revision completed the packaged checks and produced the selected artifact. The earlier output and historical candidates were preserved.

## Verification

- All 437 automated tests passed. Three source runs and three frozen QA runs agreed on layouts, proofs, difficulty classifications and hints. All fixed outcomes also matched the owner-tested RC and Phase 9 reference. The QA probe is kept separate from the shipping ZIP.
- The shipping EXE launched from the extracted ZIP on a system-only PATH and a separate working directory, without administrator rights. Five packaged launches and five source launches succeeded. The extracted EXE played a Verified game and exercised hints. It loaded its bundled Python, Tcl/Tk and Microsoft runtime.
- First launch presented the scrollable agreement before gameplay. Accept opened the game and saved the matching hash. Repeat launch recognized consent. Missing, corrupt and outdated records triggered the agreement. Decline and window close exited without saving consent. A failed record write displayed an error and kept gameplay closed.
- The root and displayed agreement copies are identical. The production agreement adds the Windows 1.2.0 heading to the RC text and changes its hash, so consent for the RC requires renewal. The 21 runtime DLLs and extension modules match the accepted RC byte for byte.
- The portable app and QA probe use the same verified AMD64 `VCRUNTIME140.dll` from Visual Studio Community 2026 REDIST, MSVC directory 14.44.35112. The runtime version is 14.44.35211.0, SHA-256 `d5e4d9a3e835fa679450145d6a7d94e36573a509317111904d9b3712c30d9066`, with valid Microsoft Corporation catalog Authenticode on the validation host. The ZIP preserves the project MIT license, binary agreement, downstream terms, all 16 original notice files and the runtime-supplied notices. [Component notices](../release/windows/THIRD_PARTY_NOTICES.md)
- The owner manually accepted the portable 1.2.0-rc.1 preview and its first-launch agreement. Its verified SHA-256 is `7d6f9536094b6b5d84036ad6506c8e270edd8803281102381e8c0f9090b03110`. The checks against the final archive were automated. [Owner acceptance and historical RC](WINDOWS_LICENSE_AGREEMENT_REPORT.md)
- Gameplay and hints passed with unreachable proxy endpoints. A fully disconnected Windows GUI test remains pending because a usable disconnected test environment was unavailable. The build host testing also leaves clean-machine testing of this exact archive pending.
- The Python implementation, Web Demo, Pages workflow and MIT license have no source differences from the previous public baseline. Fresh Edge verified that Pages still serves matching v1.1.2 bytes from `0b4819afbe0c6c05a7d0cc3837139c02c3a600fc`. Verified and Traditional play, flagging, restart and chording worked without page errors. [Public Web Demo](https://coco-wk-0130.github.io/No_Guss_Minesweeper/)

## Redistribution review

The Community 2026 license requires agreement to equivalent protections from distributors and external end users. The pinned CPython Windows binary notice repeats that obligation. The REDIST list covers the unmodified application-local DLL subject to the Visual Studio license. Eligibility and provenance are separate from the publisher's distribution conditions. [Visual Studio Community 2026 terms](https://visualstudio.microsoft.com/license-terms/vs2026-ga-community/) · [Official REDIST list](https://learn.microsoft.com/en-us/visualstudio/releases/2026/redistribution#visual-c-runtime-files) · [Pinned CPython Windows binary conditions](https://github.com/python/cpython/blob/v3.13.15/PC/crtlicense.txt)

- **End-user agreement timing.** The reviewed redistribution provisions leave the required timing unspecified. The dialog obtains affirmative consent before gameplay, after delivery and initial runtime loading. The V14 Runtime EULA's acceptance-by-use provision governs that EULA's own terms. The available evidence leaves open whether the proposed public ZIP and prompt satisfy the separate publisher obligations. [V14 Runtime terms](https://visualstudio.microsoft.com/license-terms/vs2026-ga-visualcpp-v14-redist-runtime/)
- **Downstream distributor agreement.** The bundle describes equivalent protections and directs distributors to obtain separate authorization and agreement. A public GitHub asset can be copied or mirrored without running the game. The documentation and end-user dialog leave a distributor's explicit agreement unverified. A separate agreement and process for authorized distributors remain outstanding. [Downstream redistribution terms](../release/windows/DOWNSTREAM_REDISTRIBUTION.txt) · [GitHub release download links](https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases)

The executable remains unsigned and may trigger Windows reputation warnings. The existing public source releases and Web Demo remain available. The Windows release notes are ready for review. [Draft release notes](../release/windows/RELEASE_NOTES_1.2.0.md)
