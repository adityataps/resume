# Resume downloads releases and hosting

## Intent

Make download names useful, release the templater independently, and prepare a stable public URL for only the default resume PDF.

## Approach

Create two real ZIP files: `resumes-<UTC timestamp>-<short commit>.zip` and `resume-templater-v<version>-<UTC timestamp>-<short commit>.zip`. Upload them without another archive wrapper using the existing upload-artifact v7 action. Reuse these exact files as release assets, avoiding different packaging for previews and releases. Each ZIP includes build information and hashes.

Use only `templater/vX.Y.Z` tags for releases, attaching the tool ZIP plus wheel/source distribution. The user explicitly removed resume releases; resume ZIPs remain timestamped Actions artifacts. The user selected Pages updates after each successful main build. Use the stable PDF URL for the current resume.

GitHub Pages can publish the default PDF with an index redirect; an external CDN adds no benefit here. Keep deployment opt-in with the repository variable `PUBLISH_RESUME_PAGES=true`. Publish only `resume.pdf`, a minimal index, and `.nojekyll`. Source, full resume, DOCX, metadata, and packages are excluded from the site. The repository is private; enabling public hosting and configuring Pages require a separate explicit decision. Do not change visibility or create releases in this task.

## Verification

Test archive names/UTC timestamps, file selection and hashes, missing paired outputs, wheel/source version selection, single-layer ZIP contents, and the exact Pages staging allowlist. Run the existing suite and lint, build both profiles and packages, create archives locally, then push and verify the hosted build and uploaded names. Pages remains disabled until approved and configured; document account plan requirements and activation commands.
