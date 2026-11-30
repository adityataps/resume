# Markdown Resume Templater Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Build a working Markdown-to-DOCX/PDF resume CLI with imported content and GitHub release workflows.

**Architecture:** Parse Markdown entries and YAML profiles into validated data. Render through an editable docxtpl Word template and convert the generated DOCX through LibreOffice. Keep release artifacts outside source control.

**Tech Stack:** Python >=3.11, uv, docxtpl, python-docx, markdown-it-py, PyYAML, pypdf, pytest, ruff, LibreOffice.

**Spec:** docs/superpowers/specs/2026-11-30-resume-templater-design.md

## Global Constraints

- Both DOCX and PDF are required for the default build.
- Original resume files remain unchanged; imported professional wording is preserved.
- Fonts must be distributable and available in CI.
- No push, merge, or publication during this session.
- Work in the initially empty repository on a feature branch. No unrelated work exists to isolate; no extra worktree is needed.

## Review Focus

- Unknown entry references and duplicate IDs must fail before rendering.
- Unsupported Markdown must fail explicitly rather than silently drop content.
- XML-special characters and nested emphasis/links must survive rendering.
- Failed conversion must not accept an older PDF as a successful build.
- Paths with spaces, profile-relative paths, and page overflow must work or produce clear errors.

### Task 1: Content model and validation

**Files:** pyproject.toml, src/resume_templater/content.py, tests/test_content.py.

**Interfaces:** `load_profile(path: Path) -> Profile`; `load_entries(directory: Path) -> dict[str, Entry]`; `selected_sections(profile, entries) -> list[Section]`. Entry blocks preserve Markdown inline tokens.

- [x] Write tests for selection order, relative paths, malformed/duplicate metadata, missing IDs, unsupported Markdown, and inline structure.
- [x] Run `uv run pytest tests/test_content.py -q`; observe failure before implementing.
- [x] Implement validated profile/entry loading using safe YAML and the Markdown token tree.
- [x] Run the task tests; require all passing. Record progress.

### Task 2: Editable template and DOCX rendering

**Files:** src/resume_templater/render.py, scripts/create_template.py, templates/classic.docx, assets/fonts/, tests/test_render.py, content/, profiles/default.yaml.

**Interfaces:** `render_docx(profile: Profile, entries: dict[str, Entry], destination: Path) -> None`. Context exposes person and ordered sections/entries/blocks.

- [x] Write tests asserting actual rendered text, selection, Unicode/XML escaping, bold/italic, hyperlink relationships, real bullet numbering, and no unfilled placeholders.
- [x] Run `uv run pytest tests/test_render.py -q`; observe failure.
- [x] Generate the Word template; implement rich-text conversion; import source content with emphasis and default selection.
- [x] Run content/render tests; require all passing. Record progress.

### Task 3: CLI and verified PDF builds

**Files:** src/resume_templater/build.py, src/resume_templater/cli.py, tests/test_build.py, tests/test_cli.py.

**Interfaces:** `build(profile_path: Path, output_dir: Path, *, docx_only: bool = False, soffice: str | None = None) -> BuildResult`; CLI `resume build --profile profiles/default.yaml --output-dir dist`.

- [x] Write tests for missing converter, timeout/nonzero exit, stale PDF rejection, metadata hashes, page limit, DOCX-only builds, and CLI error messages.
- [x] Run build/CLI tests and observe failure.
- [x] Implement isolated conversion, PDF validation, provenance, and CLI; locate/download a local LibreOffice runtime without requiring a global install.
- [x] Run the full suite, lint, and an actual paired build. Render and visually inspect all pages. Record progress.

### Task 4: GitHub delivery and user documentation

**Files:** .github/workflows/build.yml, README.md, .gitignore, uv.lock.

- [x] Add tests/build previews and release-by-tag workflows with separate resume/tool tag namespaces.
- [x] Document install/build/edit/template/profile/release workflows and font setup.
- [x] Run `uv run ruff check .`, `uv run pytest -q`, `uv build`, and the real resume build; inspect generated PDFs and package contents.
- [x] Request one independent code review of the completed implementation, address important findings with regression tests, and leave the local feature branch reviewable.
