# Markdown resume templater

Approved direction: Python, Markdown content, an editable Word template, and paired DOCX/PDF output. The user approved this direction with “LGTM. let's try it”.

## Intent

Maintain resume wording in Git-friendly Markdown and generate a resume resembling the supplied single-column, US Letter reference. Produce the PDF from the generated DOCX, using LibreOffice. Preserve the source wording and Markdown emphasis; do not rewrite professional claims.

## Approaches

- Python + docxtpl + LibreOffice: selected because editable DOCX and PDF are both required. One Word layout drives both outputs.
- Python + Pandoc + Typst: good for text-based PDF layouts, but would require a separate Word layout.
- TypeScript: useful for a future web editor, with no benefit for this initial local CLI.

## First version

- Python >=3.11 package with an argparse CLI, managed with uv.
- One Markdown file per content entry, with YAML front matter for a stable ID, optional title, subtitle, and dates. Body supports paragraphs, flat bullets, bold, italic, inline code, and links. Unsupported structure fails with a useful error.
- A YAML profile provides name/contact information, template/content paths, output name, and ordered sections with selected entry IDs. Paths resolve relative to the profile.
- A generated but editable Word template preserves the reference's visual structure: centered repeating name/contact header, ruled section headings, date tabs, real Word bullets, and page-number footer. Use bundled OFL-licensed Carlito fonts for portable rendering.
- Import the main resume content into Markdown, keeping alternate content in the library without duplicating it in the default output. The default profile follows the August 2026 two-page selection.
- Build DOCX, convert that exact file through LibreOffice with an isolated temporary user profile, validate nonempty extractable PDF text and optional maximum pages, and write build metadata including input/output hashes and tool versions.
- Fail clearly when LibreOffice is unavailable; support explicit DOCX-only builds for editing/debugging.
- GitHub Actions runs lint/tests, builds previews on pushes/PRs, and attaches DOCX/PDF/metadata on resume tags. Tool tags produce Python packages. Do not publish or push during this session.

## Boundaries

No web UI, automated rewriting, job scraping, or exact cross-renderer pixel parity. No changes to the original files in Documents. Font substitution from the reference is an intentional portability choice. Date strings remain authored text.

## Verification

Test content/profile validation, Markdown emphasis/links/escaping, content selection, conversion failures, and PDF page limits. Build the actual imported resume; render every resulting page and inspect layout, header/footer, page breaks, bullets, and text completeness. Leave generated deliverables in ignored dist/.
