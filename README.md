# Resume templater

[![Resume build](https://github.com/adityataps/resume/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/adityataps/resume/actions/workflows/build.yml)

Maintain resume content in Markdown and generate an editable Word document plus a PDF from one template. Python fills the Word template; LibreOffice converts that exact document to PDF.

## Try it

Requires Python 3.11+, [uv](https://docs.astral.sh/uv/getting-started/installation/), and [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/).

```sh
# Install project dependencies.
uv sync --locked

# Build the default two-page resume.
uv run resume build

# Include the additional experience details and projects.
uv run resume build --profile profiles/full.yaml
```

On macOS, install LibreOffice with `brew install --cask libreoffice`. On Ubuntu, use `sudo apt-get install libreoffice-writer fontconfig`. This checkout also has a temporary, ignored LibreOffice runtime in `.tools/LibreOffice.app` for the initial trial; the CLI discovers it automatically. That runtime is not part of the repository or release packages.

If LibreOffice is elsewhere, pass `--soffice /path/to/soffice` or set `SOFFICE_BINARY`. Paths containing spaces are supported. To generate Word output while editing without converting it, use `uv run resume build --docx-only`.

A DOCX-only build removes an older PDF with the same output name, so an outdated PDF cannot be mistaken for its companion. Use a separate `--output-dir` if you want to keep an earlier pair while editing.

The default build writes:

```text
dist/Resume_Aditya_Tapshalkar.docx
dist/Resume_Aditya_Tapshalkar.pdf
dist/Resume_Aditya_Tapshalkar.build.json
```

The metadata records selected input hashes, output hashes, dependency and renderer versions, Git commit/dirty state, build time, and PDF page count. The PDF is checked for selected text and the profile's page limit before replacing previous successful output. Generated files in `dist/` are ignored by Git.

Builds targeting the same output name use an exclusive lock. Publication failures restore the previous output set. If a process is forcibly terminated, confirm no build is running before removing the reported `.NAME.lock` directory and rebuilding.

## Edit content

Each file in `content/` is one selectable entry. YAML front matter holds structured fields; Markdown holds paragraphs and achievements:

```markdown
---
id: example-role
title: Senior Engineer
subtitle: Example Company | Atlanta, GA
dates: April 2026 – Present
---

- Built **reliable systems** with Python.
- Worked on *platform tooling* and [open-source projects](https://example.com).
```

IDs must be unique lowercase words separated by hyphens. `title`, `subtitle`, and `dates` are optional; dates require a title to align beside. An entry without a title is useful for summaries, skills, or project bullets.

Supported body Markdown: paragraphs, flat unordered lists, **bold**, *italic*, nested bold/italic emphasis, inline code, links, and line breaks. Headings, tables, images, HTML, ordered lists, and nested lists are deliberately rejected with a readable error. Section headings come from the profile.

The initial content was imported from the current Word resume. The default profile follows the August 2026 PDF's selection; `full.yaml` selects the alternate experience descriptions, expanded skills, and additional projects retained in the Word source. Original files in Documents were not changed. Professional wording was preserved; typography uses Carlito and education/certification dates use the template's common entry layout.

## Tailor a resume with a profile

Copy `profiles/default.yaml`, change its output name, and choose the entry IDs and order for each section:

```yaml
schema_version: 1
template: ../templates/classic.docx
content_dir: ../content
output_name: Resume_Example
max_pages: 2
person:
  name: Example Person
  contact: "[example.com](https://example.com) | person@example.com"
sections:
  - title: Summary
    entries: [summary]
  - title: Professional Experience
    entries: [example-role]
  - title: Research Experience
    page_break_before: true
    entries: [graduate-research]
```

Template and content paths resolve relative to the profile file. The output directory resolves relative to the command's working directory; override it with `--output-dir path/to/output`. Remove `max_pages` for a longer resume, or increase its value. Unknown fields, duplicate IDs/selections, and missing references fail before rendering.

## Edit the Word template

Open `templates/classic.docx` in Word or LibreOffice. The template controls US Letter page size, margins, repeating headers, page numbers, section rules, entry/date alignment, bullets, and spacing.

Modify the named styles to change appearance:

- `Resume Section` and `Resume Section New Page`: section headings.
- `Resume Role` and `Resume Subtitle`: entry headings and organization lines.
- `Resume Bullet` and `Resume Paragraph`: body layout.
- `Resume Body Text` and `Resume Code`: character styles used for Markdown content.

Keep Jinja placeholders and control tags intact. `{%p ... %}` control tags occupy their own paragraphs and are removed during rendering. Unknown template variables fail instead of becoming blank text. This uses [docxtpl's Word template syntax](https://docxtpl.readthedocs.io/en/latest/).

`uv run python scripts/create_template.py` regenerates the original template and **replaces edits to it**. Normal resume builds only read the template.

The template uses [Carlito](assets/fonts/README.md), with its OFL license included. Install the four files in `assets/fonts/` on machines editing the DOCX. LibreOffice for macOS bundles Carlito; the GitHub workflow installs the supplied font files explicitly. Word and LibreOffice can paginate differently, so the released PDF is the reference for the built layout. Renderer versions and font-file hashes are recorded rather than promising identical PDF bytes across machines.

## GitHub previews and releases

The workflow in `.github/workflows/build.yml` runs lint, tests, real PDF rendering checks, both resume builds, and Python package builds. Every successful push or pull request gets downloadable build artifacts in its Actions run.

Use separate tag namespaces after committing the desired source:

```sh
# Publish DOCX, PDF, and metadata for both profiles.
git tag resume/2026-11-30
git push origin resume/2026-11-30

# Publish a Python wheel and source archive for the templater.
git tag templater/v0.1.0
git push origin templater/v0.1.0
```

The tool tag must match the version in `pyproject.toml`. A resume-only edit does not require bumping the templater version. Profile-specific filenames distinguish the default and full resumes. Existing published releases are not silently overwritten by reruns; use a new tag for a new release. Nothing is published by a local build.

The Python wheel contains the CLI; use it with a checkout or your own content/profile/template files. The source archive also includes this project's examples, template, and bundled fonts.

## Development

```sh
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
uv build
```

Integration tests use controlled sample content to verify page-spanning paragraphs, repeated headers, page numbers, links, and aligned bullets. Both editable profiles are also built as smoke tests. Integration tests skip when LibreOffice is unavailable; CI installs the converter before running them explicitly. Unit tests cover content selection, formatting, bad input, conversion failures/timeouts, stale outputs, publication rollback/locking, page overflow, and build metadata. Tests do not depend on your resume's current wording or a fixed templater version.
