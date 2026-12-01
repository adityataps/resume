# Page Balance Implementation Plan

**Goal:** Balance the two-page resume, focus skills, strengthen recent projects, and
repeat the bordered QR.

**Spec:** `docs/superpowers/specs/2026-11-30-page-balance-design.md`

Use the existing Markdown/profile/Word pipeline inline. Keep generated previews and
documents in ignored `dist/`. Preserve research wording and page-two section order.

- [x] Extend the existing DOCX/PDF QR checks to both headers/pages and observe the
  expected failures before changing the renderer.
- [x] Update summary, focused skills, projects, and profile selections.
- [x] Copy the outlined QR with a valid image relationship and unique drawing ID.
- [x] Adjust role/bullet spacing in the saved template and template generator.
- [x] Reproduce continuation-page QR overlap with the existing paragraph integration
  test, then reserve a 1.3-inch top margin in the template and generator.
- [x] Update the README for the new profile selection and repeating QR behavior.
- [x] Build both profiles, inspect every rendered page, and verify page boundaries,
  section order, image geometry, links, and selected content.
- [x] Run the full test suite, Ruff lint/format, and diff checks.
- [x] Prepare the verified changes for commit and push, following the established workflow.

## Verification

- Default profile: two pages; complete professional experience and focused skills on
  page one; Research, Education, Certifications, then Projects on page two.
- Default body ends at 723.7 pt and 690.6 pt, below the 756 pt body limit.
- Full profile: three pages; bordered QR clear of text on every page.
- QR rendering and continuation-page overlap checks were observed failing before
  their respective implementation fixes and pass in the final suite.
- `uv run pytest -q`: 80 passed, dependency deprecation warnings only.
- Ruff lint/format and `git diff --check`: passed.
- Every final PDF page visually inspected; before/after previews and layout report
  are retained in ignored `dist/review/page-balance/`.
