# Resume templater

[![Resume build](https://github.com/adityataps/resume/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/adityataps/resume/actions/workflows/build.yml)

[View the default resume PDF](https://adityataps.github.io/resume/Resume_Aditya_Tapshalkar.pdf)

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

The initial content was imported from the Word resume. The default profile places the summary, professional experience, and focused technical skills on page one; research, education, certifications, and recent AI/platform projects occupy page two. `full.yaml` retains alternate experience descriptions, expanded skills, and additional projects. Original files in Documents were not changed. Typography uses Carlito and education/certification dates use the template's common entry layout.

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

### Optional portfolio QR code

Both supplied profiles include `qr_code: ../assets/website-qr.png`, the original custom website QR image. Remove that line to build without it. Like other input paths, the image path resolves relative to the profile; its hash is recorded in build metadata.

The renderer places the square image at 0.9 inches on the right of every page's header, preserving its white border and adding a 0.75-point black outline. The name and contact details align with the left edge of the section headings; the QR sits beside them, 0.35 inches from the top of the page. A 1.3-inch top margin keeps continuation text below the QR. The visible website link remains available. Use a square image with a clear four-module white border, and scan the final PDF and an actual-size print when replacing it.

## Edit the Word template

Open `templates/classic.docx` in Word or LibreOffice. The template controls US Letter page size, margins, repeating headers, page numbers, section rules, entry/date alignment, bullets, and spacing.

Modify the named styles to change appearance:

- `Resume Section First`, `Resume Section`, and `Resume Section New Page`: section headings. The first-heading and new-page styles omit extra top spacing.
- `Resume Role` and `Resume Subtitle`: entry headings and organization lines.
- `Resume Bullet` and `Resume Paragraph`: body layout.
- `Resume Body Text` and `Resume Code`: character styles used for Markdown content.

Keep Jinja placeholders and control tags intact. `{%p ... %}` control tags occupy their own paragraphs and are removed during rendering. Unknown template variables fail instead of becoming blank text. This uses [docxtpl's Word template syntax](https://docxtpl.readthedocs.io/en/latest/).

The first-page header includes `{{ qr_code }}` beside the name; the renderer positions that drawing outside the text flow and copies it into the repeating header with its own image relationship. Keep exactly one placeholder in the separate first-page header when using a QR-enabled profile. Word's separate-first-page setting also affects the footer, so the template includes page-number fields in both footers.

`uv run python scripts/create_template.py` regenerates the original template and **replaces edits to it**. Normal resume builds only read the template.

The template uses [Carlito](assets/fonts/README.md), with its OFL license included. Install the four files in `assets/fonts/` on machines editing the DOCX. LibreOffice for macOS bundles Carlito; the GitHub workflow installs the supplied font files explicitly. Word and LibreOffice can paginate differently, so the released PDF is the reference for the built layout. Renderer versions and font-file hashes are recorded rather than promising identical PDF bytes across machines.

## GitHub previews and releases

The workflow in `.github/workflows/build.yml` runs lint, tests, real PDF rendering checks, both resume builds, and Python package builds. Successful runs provide two downloads in their summary and Artifacts section:

- `resumes-2026-11-30T184530Z-abcdef12.zip`: both profiles' DOCX/PDF files and build metadata.
- `resume-templater-v0.2.1-2026-11-30T184530Z-abcdef12.zip`: the current version's wheel and source archive.

Names use the build's UTC timestamp and short commit hash; the tool ZIP also includes the package version. Each ZIP contains its files directly plus `BUILD_INFO.json` with source revision and file hashes. The uploaded file is the ZIP itself, so downloads have no extra ZIP wrapper. Actions downloads expire according to the repository's artifact retention policy.

To create these ZIPs locally after building both resumes and the package:

```sh
uv run resume build
uv run resume build --profile profiles/full.yaml
uv build
uv run python scripts/package_artifacts.py
```

The ZIPs are written to `dist/archives/`. Packaging selects exactly the default/full profiles, requires distinct output names, verifies each profile's identity and file hashes, and excludes unrelated resume outputs or Python packages left over from older versions. Alternate profile paths can be supplied with `--profile` and `--full-profile`.

Only the templater has tagged GitHub releases. Resume updates use build artifacts and the hosted PDF; they do not create releases.

```sh
# After the desired source is committed and pushed to main:
git tag -a templater/v0.2.1 -m "Resume templater v0.2.1"
git push origin templater/v0.2.1
```

The tag push runs validation, builds the downloads, and creates a release containing the templater ZIP plus its wheel and source archive as separate assets. Find it under the repository's [Releases](https://github.com/adityataps/resume/releases). Do not create the release manually first: the tag workflow creates it after the build succeeds.

The tag must match the version in `pyproject.toml`. For the next version, update that field, run `uv sync` to refresh `uv.lock`, commit/push, and tag the matching version (for example `templater/v0.2.2`). Use patch versions for fixes, minor versions for added functionality, and a major version for incompatible changes. Editing resume content does not require a tool version bump. Existing published releases are not silently overwritten by reruns; use a new version for a new release. Local builds do not publish anything.

The Python wheel contains the CLI; use it with a checkout or your own content/profile/template files. The source archive also includes this project's examples, template, and bundled fonts.

## ATS parsing on pull requests

After a successful PR resume build, `.github/workflows/ats.yml` submits both profiles' PDF and
DOCX artifacts to [HireLayer's Resume Parser](https://hirelayer.co/api-docs/parse-resume). This
runs when a PR is opened or reopened and after new commits. Push builds do not consume parser
credits. Dependabot PRs skip the entire ATS workflow; their ordinary build/tests still run.

The workflow posts one **ATS parsed resume preview** comment with the extracted text and
structured candidate, experience, education, skills and other returned fields for each file.
It creates the new comment before deleting previous comments carrying its hidden marker from
`github-actions[bot]`, preserving human discussion and unrelated bot comments. Long output is
truncated in the comment; download the complete `ats-results-…` JSON artifact from the linked
ATS workflow run (retained for 14 days).

The same comment also links **Default resume PDF** and **Full resume PDF**, uploaded individually
from that PR build without a ZIP wrapper. These are the exact PDFs included in the resume ZIP
and sent to the ATS parser, and their links remain in the comment if parsing fails. GitHub
sign-in is required to open Actions artifacts; downloads expire after 14 days. Each build
attempt has distinct PDF artifact names, and the comment only links the triggering attempt.
Builds predating standalone PDF uploads continue to show their existing ATS-only preview.

One-time setup:

1. Create a [HireLayer free account](https://hirelayer.co/pricing) and generate an API key.
2. Add it as the repository Actions secret **`HIRELAYER_API_KEY`** under **Settings → Secrets
   and variables → Actions**. Never commit the key or put it in a PR comment.
3. Merge this workflow and its scripts into the default branch. GitHub only triggers
   `workflow_run` workflows present there; the PR introducing the workflow cannot exercise it
   before that merge. Open/update a non-Dependabot PR, or rerun an existing successful PR build.

The free plan currently includes 50 credits/month. Each complete build parses four files,
using at most four credits (12 complete runs/month); identical stored files are free on repeat
requests. The workflow supplies file-content IDs for deduplication and retries transient
HTTP failures. Resume files must each be at most 4.5 MB. The free plan stores files and parsed
results with HireLayer; storage-free processing requires its Enterprise plan. See its
[API reference](https://hirelayer.co/api-docs/parse-resume) and
[pricing](https://hirelayer.co/pricing).

Missing credentials, exhausted credits or parser failures produce a comment explaining the
problem and fail the ATS workflow. Resume builds, releases and Pages remain independent.
Choose **Re-run all jobs** in the **ATS resume preview** workflow after fixing configuration,
so the parser runs again instead of reusing the previous failure report. Parsed results are an
extraction preview, not a universal ATS score or a prediction of an employer's decision.

Both jobs run only trusted default-branch scripts, and the downloaded ZIP is read as data,
with file names, sizes, pairs and hashes checked before uploads. The parser job has read
permissions; only the separate comment job has comment write permission. Fork PRs are
resolved through the GitHub API, and old builds/closed PRs are skipped before posting.

Weekly Dependabot version updates are configured in `.github/dependabot.yml` for `uv`
(`pyproject.toml`/`uv.lock`) and GitHub Actions, including pinned action revisions. They activate
when the config reaches the default branch. Dependabot alerts and automated security updates
are separate repository settings and were already enabled when this workflow was added.

## Host the default PDF with GitHub Pages

The default resume is hosted at [Resume_Aditya_Tapshalkar.pdf](https://adityataps.github.io/resume/Resume_Aditya_Tapshalkar.pdf) through GitHub Pages, without a separate CDN account. The hosted filename follows the default profile's `output_name`, giving browser downloads a descriptive filename. The workflow in `.github/workflows/pages.yml` follows successful main builds. The repository variable `PUBLISH_RESUME_PAGES=true` enables updates; setting it to `false` pauses future updates without removing the existing site.

This repository is public and can use GitHub Pages on GitHub Free. Private forks require a qualifying plan for Pages. See [GitHub Pages availability](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) and [Pages publishing](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site).

Configuration for a fork or fresh repository:

1. In repository **Settings → Pages**, choose **GitHub Actions** as the build source.
2. In **Settings → Secrets and variables → Actions → Variables**, create `PUBLISH_RESUME_PAGES` with value `true`.
3. Once **Resume build** has succeeded, run **Publish default resume PDF** from the Actions tab against `main`. Future successful main builds trigger publication automatically.

Only the default profile's PDF, a compatibility copy at `resume.pdf`, a minimal index redirect, and `.nojekyll` are deployed. The full resume, DOCX files, source, and metadata remain outside the site. Deployments are serialized and select the newest successful main build, so a later completion of an older run cannot roll back the PDF, and a newer failing commit does not hide the last successful build. The project PDF URL is `https://adityataps.github.io/resume/Resume_Aditya_Tapshalkar.pdf`; a configured custom domain may change the base URL.

The Pages deployment environment reports the actual site URL. Open the root to redirect to the named PDF, or append the default profile's PDF filename to link directly to it. Existing `resume.pdf` links remain valid aliases. Word and PDF downloads for both profiles remain available as Actions artifacts. To prepare and inspect the exact site contents locally:

```sh
uv run python scripts/prepare_pages.py \
  --archive dist/archives/resumes-<timestamp>-<commit>.zip \
  --output-dir dist/pages-preview
```

If the account cannot use Pages with a private repository, an alternative is a separate public repository containing only these generated site files. The existing source repository does not need to become public.

## Development

```sh
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
uv build
```

Integration tests use controlled sample content to verify page-spanning paragraphs, repeated headers, page numbers, links, and aligned bullets. Both editable profiles are also built as smoke tests. Integration tests skip when LibreOffice is unavailable; CI installs the converter before running them explicitly. Unit tests cover content selection, formatting, bad input, conversion failures/timeouts, stale outputs, publication rollback/locking, page overflow, and build metadata. Tests do not depend on your resume's current wording or a fixed templater version.
