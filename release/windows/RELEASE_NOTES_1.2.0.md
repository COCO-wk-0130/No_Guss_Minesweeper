# Windows portable release 1.2.0

Draft for publication after the Windows binary distribution requirements are resolved.

No-Guess Minesweeper 1.2.0 is a standalone portable application for Windows 11 x64. The ZIP contains Python and Tcl/Tk, so it runs without a separate Python installation or administrator privileges.

1. Download `NoGuessMinesweeper-1.2.0-windows-x64.zip` and `SHA256SUMS.txt` from the release assets when available.
2. Run `Get-FileHash -Algorithm SHA256 .\NoGuessMinesweeper-1.2.0-windows-x64.zip` in PowerShell and compare the hash with the checksum file.
3. Extract the ZIP, leave `_internal` beside `NoGuessMinesweeper.exe`, and launch the executable.
4. Review the agreement and select **Accept** to play. Decline or close the window to exit.

The executable is unsigned and may trigger Windows reputation warnings. Exact logical difficulty requests can exhaust their existing generation budget.

The ZIP includes `LICENSE_AGREEMENT.txt`, `DOWNSTREAM_REDISTRIBUTION.txt`, the project's MIT license, and all applicable bundled third-party notices. The agreement for the Windows binary is separate from the MIT license covering the original source. [Source repository](https://github.com/COCO-wk-0130/No_Guss_Minesweeper) · [Play the Web Demo](https://coco-wk-0130.github.io/No_Guss_Minesweeper/)
