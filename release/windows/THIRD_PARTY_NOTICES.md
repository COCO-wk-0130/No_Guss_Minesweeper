# Bundled runtime notices

The No-Guess Minesweeper source and original application icon are covered by the accompanying MIT `LICENSE`. The bundled third-party software retains its own terms.

| Bundled component | Terms and notices |
| --- | --- |
| CPython 3.13.15 and its standard library | `licenses/CPython-3.13.15.txt` is the pinned interpreter distribution's license. It contains the PSF and historical Python terms. |
| Astral Python Build Standalone Windows build and source patches | Build 20260929 for x86-64 Windows MSVC. `licenses/Python-Build-Standalone-MPL-2.0.txt` contains the upstream build project's terms. Covered source and patches are available from the [corresponding upstream source tag](https://github.com/astral-sh/python-build-standalone/tree/20260929). |
| Tcl and Tk 8.6.15, and bzip2 1.0.8 | The third-party sections of `licenses/CPython-3.13.15.txt` contain their notices. `licenses/Tcl-LibTomMath.txt` contains the bundled Tcl math library's public-domain dedication. |
| Microsoft distributable code | The Windows binary conditions in `licenses/CPython-3.13.15.txt` cover Microsoft code in the Python build. The application-local `VCRUNTIME140.dll` comes from the Visual Studio Community 2026 REDIST directory. |
| OpenSSL 3.5.9 | `licenses/OpenSSL-3.5.9.txt` contains the Apache 2.0 terms. |
| libffi, Expat 2.8.2, zlib 1.3.2 and libmpdec 4.0.0 | `licenses/libffi.txt`, `licenses/Expat-2.8.2.txt`, `licenses/zlib-1.3.2.txt` and `licenses/libmpdec-4.0.0.txt` contain the respective notices and terms for redistribution. |
| liblzma | `licenses/Standalone-liblzma.txt` contains the 0BSD text from the upstream Python build. The XZ licensing overview distinguishes liblzma from the command-line programs, which are absent from this package. |
| Unicode Character Database 15.1.0 | `licenses/Unicode-15.1.0.txt` contains the Unicode License V3 copyright and permission notice. |
| PyInstaller 6.22.3 bootloader | `licenses/PyInstaller-6.22.3-COPYING.txt` is the original wheel's licensing text. The bundling exception permits distribution under the application's license, subject to bundled dependency terms. |

The package uses Windows 11's system Universal C Runtime and API-set forwarders. `BUILD_INFO.json` records the Visual Studio REDIST source, file version, checksum and signature of the unmodified application-local `VCRUNTIME140.dll`.

The `licenses` directory includes the complete original Microsoft Community 2026 and V14 Runtime 2026 license documents. It also includes the published 2015–2022 Runtime terms for reference to the v143 runtime line. The Community 2026 Distributable Code terms and the CPython Windows binary conditions govern the publisher's redistribution of Microsoft code. The runtime use terms describe installation and use rights. [Visual Studio Community 2026 license](https://visualstudio.microsoft.com/license-terms/vs2026-ga-community/) · [Visual Studio 2026 distributable code](https://learn.microsoft.com/en-us/visualstudio/releases/2026/redistribution#visual-c-runtime-files) · [V14 Runtime use terms](https://visualstudio.microsoft.com/license-terms/vs2026-ga-visualcpp-v14-redist-runtime/)

## Microsoft runtime use and redistribution

Read `LICENSE_AGREEMENT.txt` and the bundled Microsoft notices before running the application. The packaged application asks for affirmative agreement before opening the game. `DOWNSTREAM_REDISTRIBUTION.txt` describes the separate obligations for supplying copies of the binary bundle.

Share the official download link for ordinary sharing. Before mirroring, repackaging, or otherwise redistributing binaries containing Microsoft code, establish your authorization under the applicable terms. Keep the covered runtime unmodified with the application. Retain the license documents and copyright, patent and trademark notices. Observe the Microsoft platform restrictions, avoid implying Microsoft endorsement, and obtain the required agreement from your own distributors and external end users to terms protecting Microsoft's code at least as much as the applicable terms. These obligations apply to the bundled Microsoft code, separately from rights under the project's MIT license.

Upstream references are the [standalone build release](https://github.com/astral-sh/python-build-standalone/releases/tag/20260929), [Python 3.13 notices](https://docs.python.org/3.13/license.html), [PyInstaller licensing](https://pyinstaller.org/en/stable/license.html), and [Microsoft Universal CRT deployment](https://learn.microsoft.com/en-us/cpp/windows/universal-crt-deployment).
