# No-Guess Minesweeper 1.0.0 — Python source release

This release provides the completed MIT-licensed Python reference implementation. Download a GitHub-generated source archive or clone the `v1.0.0` tag. From the source directory, use Python 3.10 or later and run `python -m minesweeper.desktop` with Tkinter, or `python -m minesweeper` for terminal play.

- Verified mode provides a complete independently checked solution whenever generation succeeds. Traditional mode uses random placement and may require guessing.
- Choose a preset or custom board, select an exact logical difficulty, and use keyboard or mouse controls, progressive hints, restart, and reproducible layout seeds.
- A request can exhaust its generation budget. Any is the most reliable starting tier. Large Easy and Large Expert can require retries.

The standalone Windows binary is deferred because Microsoft runtime redistribution requirements remain unresolved. The planned Godot version will use GDScript, official Windows and web exports, and a simpler solver-region hint.

[Setup and controls](https://github.com/COCO-wk-0130/No_Guss_Minesweeper/blob/v1.0.0/README.md) · [Source validation](https://github.com/COCO-wk-0130/No_Guss_Minesweeper/blob/v1.0.0/reports/PHASE_09_SOURCE_REPORT.md) · [Godot roadmap](https://github.com/COCO-wk-0130/No_Guss_Minesweeper/blob/v1.0.0/ROADMAP.md#future-godot-migration)
