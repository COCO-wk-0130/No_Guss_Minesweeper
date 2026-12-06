# No-Guess Minesweeper 1.2.0 for Windows

Extract the ZIP to a folder you can write to, then open `NoGuessMinesweeper.exe`. Keep the `_internal` folder beside the executable. The portable build targets Windows 11 x64 and includes Python and Tcl/Tk. It launches as a standard user.

On first launch, read the scrollable license agreement. Select **Accept** to save your choice and open the game. **Decline** and closing the window exit without saving a choice. The current agreement is remembered in `%LOCALAPPDATA%\NoGuessMinesweeper\license-acceptance.json`. If the agreement changes, you will be asked again. You can also read the full agreement in `LICENSE_AGREEMENT.txt` before launching.

Choose **No-guess** for a board with a complete independently checked logical solution from your first reveal. **Traditional** uses random placement and may require guessing. **Any** is the most reliable choice for a quick verified start. Large Easy rarely succeeds within the default attempt limit, and Large Expert can time out. Retry after a generation failure or try another tier.

- Left-click to reveal a cell. Right-click to flag or unflag it. Click an open number to chord after placing the matching number of adjacent flags.
- Use the arrow keys to move the board cursor, Enter or Space to reveal, and F to flag.
- Select **Hint** or press H to highlight a clue region, explain the reasoning, and show the answer. Escape dismisses the hint. You choose which moves to make.
- **Restart Board** restores the opening of the same layout. **New Game** requests a fresh layout. **Settings** lets you enter a seed, customize the board, and change themes.

Compare the ZIP's SHA-256 with the checksum provided by the release owner using `Get-FileHash -Algorithm SHA256 <zip-file>`. The Windows executable is unsigned. If Windows blocks it, verify where the file came from and contact the release owner.

The project's MIT license is in `LICENSE`. For the bundled runtime documents, see `THIRD_PARTY_NOTICES.md` and `licenses/`. Read `DOWNSTREAM_REDISTRIBUTION.txt` before supplying a copy of the bundle to anyone else.
