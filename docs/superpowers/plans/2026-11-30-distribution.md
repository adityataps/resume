# Resume Distribution Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement inline, with meaningful tests before product code.

**Goal:** Timestamped resume/tool ZIPs, templater-only tag releases, and opt-in PDF hosting.

**Architecture:** A small packaging helper creates the same two ZIPs used by Actions downloads and Releases. A separate helper stages only the default PDF for a gated Pages job.

**Tech Stack:** Python standard library, existing profile loader, pinned GitHub Actions.

**Spec:** docs/superpowers/specs/2026-11-30-distribution-design.md

## Global Constraints

- Keep existing content generation and all local source files intact.
- No repo visibility changes, public deployment activation, or actual releases without an explicit user decision.
- Continue using the authorized main branch and push verified changes.

## Review Focus

- A ZIP must contain the intended files directly, without a second ZIP wrapper.
- Archive timestamps must unambiguously use UTC, and tool packages must match the installed version.
- Release download steps must preserve the actual ZIP files before extracting individual assets.
- Pages must be opt-in and exclude every file except the default PDF and its index/marker.
- Profile filename changes must not break Pages staging or archive contents.

### Task 1: Archive and Pages helpers

- [x] Write failing tests for filenames, contents/hashes, missing pairs, version selection, default-PDF staging, and unsafe/invalid input.
- [x] Implement `create_archives(dist, *, version, revision, default_pdf, built_at)` and CLI outputs for Actions.
- [x] Implement `prepare_pages(archive, output_dir)` using the archive's default-PDF metadata.
- [x] Run helper tests, full suite, and lint.

### Task 2: Workflow and documentation

- [x] Upload two raw ZIP artifacts and expose their names as build job outputs.
- [x] Trigger releases only for templater tags; preserve the tool ZIP and attach it with its Python packages.
- [x] Add a separate Pages workflow gated by `PUBLISH_RESUME_PAGES=true`, with minimal permissions and deployment serialization.
- [x] Document artifact names, templater version tags, account requirements, public PDF scope, and activation.
- [x] Request one independent review; address important findings with regression tests.
- [ ] Commit/push and verify the hosted build and downloaded artifact contents. Leave Pages activation pending user approval.
