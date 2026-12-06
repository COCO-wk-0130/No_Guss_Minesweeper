# Changelog

## 1.2.0 — Windows portable production candidate

- Build a standalone Windows x64 portable ZIP with bundled Python, Tcl/Tk, and the verified Microsoft runtime.
- Ask for explicit first-launch acceptance and keep the acceptance record on the Windows account. Include original notices and separate downstream distribution terms in the ZIP.
- Prepare the Windows package for local validation. Public binary distribution remains pending review of the Microsoft runtime agreement requirements.

## 1.1.2 — Board interaction fix

- Remove gaps between board cells and suppress the browser context menu across the board. Right-click on a cell still toggles only that cell's flag.

## 1.1.1 — Desktop board layout fix

- Give Large boards more desktop width while keeping settings compact. Preserve the preferred 40-pixel cells when space permits, and scale square cells and symbols as needed on tighter viewports. Resize during play without resetting the game.

## 1.1.0 — Web Demo public testing

- Add a playable desktop-browser demo with Verified No-Guess and Traditional modes, three board sizes, and exact logical difficulty selection in Verified mode.
- Support mouse and keyboard play, first-click protection, restart, cancellation, and retry. Independently replay a logical solution before accepting a Verified board.
- Build the GitHub Pages site from source with pinned Pyodide and bundled license notices. Keep compatibility diagnostics available in local development builds.
- Continue distributing the Python desktop and terminal reference as source. Exact-tier browser generation can reach its budget.

## 1.0.0 — Python source release

- Publish the MIT-licensed Python desktop and terminal reference implementation.
- Add an application icon and About dialog to the source desktop.
- Refresh generation notices for Large Easy and Small Hard and add release screenshots and acceptance checks.
- Defer Windows executable distribution while Microsoft runtime redistribution requirements remain unresolved.
- Record the future Godot and GDScript migration, including a solver-region hint design and independent cross-language validation.

## 0.9.0

- Add independent layout enumeration and flood-fill checks, deterministic proof replay, and large generation and hint audits.
- Cache immutable geometry and capture visible solver snapshots in bulk.
- Skip stronger solver capabilities when exact-tier rejection can already be established. Retain full diagnostics for detailed classification.
- Batch verified hint prerequisites, report flag-audit limits, and reduce existing-flag-only answers.
- Poll Tk workers adaptively and reuse Canvas items to speed board redraw.
- Validate Windows source behavior on Python 3.10.21, 3.13.15, and 3.15.0.
- Keep clustered placement experimental and API-only. Keep the desktop thread worker.

## 0.7.0 and earlier

- Build the immutable seeded board engine, first-click protection, flags, chord reveal, flood fill, and terminal play.
- Implement BASIC deductions, SUBSET logic, component CSP search, and GLOBAL mine-count reasoning.
- Generate verified boards through independent winning-trace replay and distinguish proven ambiguity from incomplete search.
- Add exact logical difficulty evaluation and preset and custom boards.
- Add the desktop interface with two themes, keyboard controls, timer, restart, verified and Traditional modes, and cooperative cancellation.
- Add three-level explainable hints, proved incorrect-flag feedback, and independent hint verification.
