# Repository Guidelines

## Project Structure & Module Organization

- `src/resume_templater/`: CLI, content/profile validation, Word rendering, and verified PDF builds.
- `content/`: Markdown entries with YAML front matter; `profiles/`: section selection and output names.
- `templates/classic.docx`: editable layout; `assets/fonts/`: Carlito fonts and their license.
- `scripts/`: template regeneration, ZIP packaging, and Pages staging/selection helpers.
- `tests/`: pytest unit and LibreOffice integration tests. `.github/workflows/` handles builds, templater releases, and PDF hosting.
- `dist/`: generated documents, metadata, packages, and ZIPs; keep it untracked.

## Build, Test, and Development Commands

Use Python 3.11+ and `uv`. PDF generation also requires LibreOffice.

- `uv sync --locked`: install pinned runtime and development dependencies.
- `uv run resume build`: produce the default DOCX, PDF, and build metadata.
- `uv run resume build --profile profiles/full.yaml`: build the full profile.
- `uv run pytest -q`: run all tests; unavailable LibreOffice tests skip automatically.
- `uv run ruff check .` and `uv run ruff format --check .`: validate lint and formatting. Use `uv run ruff format .` to format.
- `uv build`: create the wheel and source distribution.
- `uv run python scripts/package_artifacts.py`: package previously built resumes and Python distributions into timestamped ZIPs.

## Coding Style & Naming Conventions

Use four-space indentation, a 100-character line limit, and Python 3.11-compatible syntax. Prefer type hints at module boundaries, `snake_case` functions/modules, and `PascalCase` classes. Follow Ruff's configured rules. Content IDs use unique lowercase-hyphenated names; profiles must have distinct `output_name` values.

## Testing Guidelines

Name files `test_*.py` and functions `test_*`. Add focused regression tests for changed behavior using controlled fixtures and `tmp_path`; avoid assertions tied to editable resume wording. Run renderer tests with `uv run pytest -q -m integration`. For layout changes, inspect every rendered PDF page as well as extracted text.

## Commit & Pull Request Guidelines

Follow existing concise prefixes: `feat:`, `fix:`, and `docs:`. PRs should explain the problem, resulting behavior, and verification commands; link relevant issues. Include before/after page previews for layout changes. Preserve professional claims unless a content change is requested.

## Releases & Publishing

Release only `templater/vX.Y.Z` tags matching `pyproject.toml`; refresh `uv.lock` after version changes. Resume updates do not create releases. Pages must publish only the default PDF, redirect index, and `.nojekyll`. Keep credentials, `.venv/`, `.tools/`, caches, and generated artifacts out of commits.
