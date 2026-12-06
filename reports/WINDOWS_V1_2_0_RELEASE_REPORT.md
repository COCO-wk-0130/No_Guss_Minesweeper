# Windows v1.2.0 release verification

The owner manually tested the portable 1.2.0-rc.1 preview and confirmed the application and first-launch agreement worked. The tested preview has SHA-256 `7d6f9536094b6b5d84036ad6506c8e270edd8803281102381e8c0f9090b03110`. [Accepted preview and source evidence](WINDOWS_LICENSE_AGREEMENT_REPORT.md)

## Status

The Windows 1.2.0 production build is being prepared from committed source. Public binary distribution remains pending resolution of Microsoft runtime agreement requirements.

## Redistribution review

The Community 2026 license requires agreement to equivalent protections from distributors and external end users. The pinned CPython Windows binary notice repeats that obligation. The REDIST list covers the unmodified application-local DLL subject to the Visual Studio license. Eligibility and provenance are separate from satisfying the distribution conditions. [Visual Studio Community 2026 terms](https://visualstudio.microsoft.com/license-terms/vs2026-ga-community/) · [Official REDIST list](https://learn.microsoft.com/en-us/visualstudio/releases/2026/redistribution#visual-c-runtime-files) · [Pinned CPython Windows binary conditions](https://github.com/python/cpython/blob/v3.13.15/PC/crtlicense.txt)

- **End-user agreement timing.** The reviewed redistribution provisions do not specify whether assent must precede download or startup. The dialog obtains affirmative consent before gameplay, after delivery and initial runtime loading. The 2026 V14 Runtime EULA's acceptance-by-use clause addresses that EULA's own terms. The available evidence does not establish that this public ZIP and prompt meet the separate publisher obligations. [V14 Runtime terms](https://visualstudio.microsoft.com/license-terms/vs2026-ga-visualcpp-v14-redist-runtime/)
- **Downstream distributor agreement.** The bundle describes equivalent protections and directs distributors to obtain separate authorization and agreement. A public GitHub asset may be copied or mirrored without launching the game, so the documentation and end-user dialog do not establish a distributor's explicit assent. A separate agreement and process for authorized downstream distributors remain outstanding. [Downstream redistribution terms](../release/windows/DOWNSTREAM_REDISTRIBUTION.txt)
