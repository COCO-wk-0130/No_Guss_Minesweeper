# Phase 9 — Python source release validation

Version 1.0.0 releases the MIT-licensed Python implementation. This branch preserves the tested game modules from the completed Phase 9 revision and adds the source documentation and roadmap. The local packaging branch retains the Windows build scripts, redistribution work, candidates and evidence. The Windows executable release is deferred because the Microsoft runtime redistribution requirements remain unresolved.

## Functional coverage

| Area | Verification | Important edge cases | Result |
| --- | --- | --- | --- |
| Board, game and terminal session | Seeded fixtures, state-transition tests and terminal input/output assertions | First-click protection on constrained boards, flood and chord behavior, wrong flags, repeat actions, restart, win and loss | Passed |
| Logical solver | Fixed deductions, constraint and global-model checks, and independent exhaustive reference cases | Inconsistency, ambiguous components, globally forced cells, unconstrained cells and incomplete searches | Passed |
| Generation and difficulty | Independently replay accepted proofs and compare requested difficulty with minimum sufficient solver capabilities | Failed and ambiguous candidates, attempt limits, deterministic construction, exact-tier rejection and verifier failures | Passed |
| Python hints and proof checker | Visible-state fixtures, independently checked hint proofs and action non-mutation checks | Incorrect flags, unsupported or stale hints, and ambiguity or resource limits | Passed |
| Desktop and responsiveness | Mapped Tk integration and session tests | Keyboard, scrolling, hints, failure, retry, cancellation and worker shutdown | Passed |

On Windows 11 x64 with CPython 3.13.15, all 404 source tests passed with mapped Tk. The Phase 8 reports document independent exhaustive checks, replay, holdout samples and earlier Python 3.10.21 and 3.15.0 validation. [Phase 8 validation](PHASE_08_REPORT.md) · [Phase 8E report](PHASE_08E_VALIDATION_REPORT.md)

## Source and history review

The release was prepared from the approved Phase 8 baseline and retains the completed Phase 9 game modules, project license and source screenshots. A targeted audit reviewed the 445 candidate paths and 479 reachable historical blobs for credentials, local profile paths, unnecessary contact information in files, and generated or sensitive artifacts. It found no matches. Git history retains its existing author and committer identity. The audit was pattern-based and also reviewed the included screenshot content.

## Known limitations and open risks

- A verified board has a complete checked logical solution from the accepted start. Generation may return a budget failure. Traditional boards may require guessing, and player mistakes can still cause a loss.
- Large Easy and Large Expert are sensitive to the request budget, especially with exact tier selection. Large searches can delay GUI callbacks. Some advanced Python hint explanations are long. Logical tiers measure solver requirements rather than player skill.
- This source-release validation used Windows. Desktop behavior on other operating systems and human difficulty calibration remain open. Windows and web export compatibility for the future Godot version will be validated during migration. [Godot roadmap](../ROADMAP.md#future-godot-migration)
