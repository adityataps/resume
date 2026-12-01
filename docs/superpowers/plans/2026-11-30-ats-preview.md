# ATS Preview Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Parse built PR resumes with HireLayer and maintain one current ATS comment.

**Architecture:** A trusted `workflow_run` consumes the existing resume ZIP. A read-only job
validates and parses documents; a separate write-capable job publishes results after checking
PR freshness. Standard-library scripts keep this separate from the distributed CLI.

**Tech Stack:** Python 3.11+, GitHub Actions, gh CLI, HireLayer v4, pytest.

**Spec:** `docs/superpowers/specs/2026-11-30-ats-preview-design.md`

## Global Constraints

- Python 3.11+, standard library scripts, existing action SHA pins, no new runtime dependencies.
- No resume content/layout changes, no templater release.
- Skip Dependabot by PR author; never execute PR code in privileged jobs.
- HIRELAYER_API_KEY is supplied only by the repository Actions secret.

## Review Focus

- Fork run payloads can omit the PR association: resolve open PRs using trusted GitHub data.
- Older builds and closed PRs must not publish over current results.
- Prior marked human comments must never be deleted.
- Corrupt/oversized archives must fail before any provider upload.
- Provider errors, missing secrets and long Unicode output must remain reviewable.

### Task 1: Parse verified resume artifacts

**Files:** `scripts/ats_report.py`, `tests/test_ats_report.py`.

**Interfaces:** `read_resumes(archive: Path) -> dict[str, bytes]`,
`parse_resume(filename: str, data: bytes, api_key: str) -> dict`,
`create_report(archive: Path, api_key: str) -> dict`,
`render_comment(report: dict, build_url: str, results_url: str) -> str`.

- [x] Write tests for verified paired files, corrupt hashes, path traversal, size limits,
  multipart authentication, provider errors, missing credentials and bounded escaped output.
- [x] Run the focused tests and observe failure before implementing.
- [x] Implement validation, API requests and report rendering, then pass focused tests.

### Task 2: Select the PR and replace ATS comments

**Files:** `scripts/ats_pr.py`, `tests/test_ats_pr.py`.

**Interfaces:** `select_pull_request(run: dict, repository: str) -> dict | None`,
`publish_comment(pr_number: int, head_sha: str, report: dict, repository: str,
build_url: str, results_url: str) -> bool`. CLI subcommands `select` and `comment` consume
the workflow event and report respectively; use `gh api` with JSON stdin for writes.

- [x] Write tests for matching run provenance, fork fallback, pagination, stale/closed/
  Dependabot exclusions, unrelated comment preservation and publication failure handling.
- [x] Observe focused failures, implement the GitHub boundary, then pass focused tests.

### Task 3: Wire CI and Dependabot, document setup and verify

**Files:** `.github/workflows/ats.yml`, `.github/dependabot.yml`, `README.md`.

- [x] Add serialized two-job workflow using existing pinned actions; upload full report JSON.
- [x] Add weekly uv and GitHub Actions updates; document setup, quota, storage and failures.
- [x] Run `uv run pytest -q`, Ruff lint/format and actionlint, plus real resume builds and
  archive inspection. Expected: checks pass; live API is verified only if credentials exist.
- [x] Obtain a fresh code review, address material findings and commit the feature branch.

## Verification record

- 122 pytest tests passed, including all five LibreOffice integration tests (converter added
  to PATH for discovery). Ruff lint and format checks passed; `git diff --check` passed.
- Default two-page and full three-page resumes built; wheel/source packaging succeeded;
  ATS archive validation read all four real documents successfully.
- actionlint 1.7.12 passed with the narrow exception
  `-ignore 'unexpected key "queue" for "concurrency" section'`. GitHub's current
  [concurrency documentation](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)
  supports `queue: max`; this prevents pending current runs from being evicted by older ones.
- Independent review found five material issues: queue eviction, PR association reuse, rerun
  ZIP selection, archive bounds and comment bounds. All were addressed. Regression tests for
  the script findings were observed failing before fixes, then passed with the full suite.
  Queue syntax is configuration verified against primary documentation. The README also
  explains using Re-run all jobs after resolving a provider error.
- HIRELAYER_API_KEY was confirmed in repository secret metadata after the user saved it.
  Its value was not read. Live provider output remains unverified: GitHub requires this
  workflow and its scripts on the default branch before workflow_run will trigger it.
