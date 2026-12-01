# Experience Condensation Implementation Plan

> **For agentic workers:** Use the existing repository content/build workflow inline.

**Goal:** Apply the approved bullets and keep professional experience entirely on page one.

**Architecture:** Update four Markdown entries; retain the existing profiles and template.
Build both profiles through the existing verified DOCX-to-PDF pipeline.

**Tech Stack:** Markdown/YAML, resume-templater, LibreOffice, PyMuPDF.

**Spec:** `docs/superpowers/specs/2026-11-30-experience-condensation-design.md`

## Constraints and review focus

- Preserve approved claims, dates, role titles, and quantified achievements.
- Evals wording describes design leadership, reflecting the latest Obsidian notes.
- Default output: two pages, all four professional roles and their bullets on page one.
- Research starts page two; compare its content against the previous PDF.
- Expanded experience entries remain available; both profiles must still build.

## Task 1: Update and verify resume content

- [x] Replace bullets in `content/finastra.md`, `content/global-payments.md`,
  `content/apptega.md`, and `content/eightfold.md` with the approved copy.
- [x] Add a 0.75-point black vector outline in `src/resume_templater/render.py` and
  describe the outline in `README.md`; preserve QR image bytes and page geometry.
- [x] Run `uv run resume build` and `uv run resume build --profile profiles/full.yaml`.
- [x] Verify page count, every professional entry and bullet on page one, and Research
  Experience at the start of page two using extracted PDF text.
- [x] Render and inspect every page of both outputs; compare before/after page previews.
- [x] Run the existing test suite (including renderer integration tests), Ruff checks,
  and review the final diff. Use rendered PDF geometry to check the QR outline.
- [x] Deliver the default PDF and page-two suggestions; leave publishing separate.

## Verification results

- Default: two pages; all four professional roles and nine bullets are on page one.
- Final experience bullet ends at 598.6 pt, above the 756 pt body limit.
- Page-two extracted text matches the previous default PDF.
- QR outline: four black 0.75-point strokes; original embedded image is preserved.
- Full profile: three pages, retaining expanded Apptega/Eightfold content.
- `uv run pytest -q`: 80 passed (dependency deprecation warnings only).
- Ruff lint/format and `git diff --check`: passed.
- Previews and verification details: ignored `dist/review/experience-refresh/`.
