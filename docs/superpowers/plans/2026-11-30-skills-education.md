# Skills and Education Implementation Plan

**Goal:** Add relevant skill breadth, restore reference education formatting, and mark
Clanker Gauntlet as parked below the benchmarking project.

**Spec:** `docs/superpowers/specs/2026-11-30-skills-education-design.md`

- [x] Read and visually compare the user's August 12/17, 2026 resume references.
- [x] Restore selected skills and reorder/relabel Clanker Gauntlet.
- [x] Express compact education using existing Markdown formatting in both profiles.
- [x] Build both profiles; verify all text, page boundaries, project order, education
  indentation/date alignment, and QR clearance; inspect every rendered page.
- [x] Run the existing test suite, Ruff lint/format, and diff checks.
- [x] Prepare verified source changes for commit and push; use the hosted PDF link.

## Verification

- Default: two pages; all experience and five skills rows on page one. Body ends at
  739.9 pt and 668.6 pt, within the 756 pt body limit.
- Full: three pages; all final pages of both profiles visually inspected.
- Degree text, coursework, and honors align at the same 54 pt left position; both
  graduation dates align at 576 pt and share their degree's baseline.
- Clanker follows the benchmark project and displays Parked in both profiles.
- QR images remain clear of text on every page.
- `uv run pytest -q`: 80 passed; Ruff lint/format and diff checks passed.
- Reference and final page previews plus layout details are retained in ignored
  `dist/review/skills-education/`.
