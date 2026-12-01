# PR PDF downloads

The user requested augmenting CI to build the PDF and add it to a PR comment, then opening
another PR. Both profile PDFs are already built and verified. Reuse those exact files.

Upload each PDF individually with the existing pinned upload-artifact action and
`archive: false`, retaining it for 14 days. Stage copies named
`default-<run_id>-<run_attempt>.pdf` and `full-<run_id>-<run_attempt>.pdf` to avoid collisions
on reruns. Packaging exposes the selected profile PDF filenames as step outputs.

The existing trusted ATS selector locates those PDFs only in the triggering build attempt,
constructs GitHub artifact URLs from numeric IDs and passes them to the comment job. Add the
two links near the top of the existing marked ATS comment, including failure reports. Preserve
the existing freshness checks, bot-only cleanup, Dependabot exclusion and permission separation.
Legacy builds without standalone PDFs continue to produce their existing ATS comment.

Alternatives: a ZIP link requires extra extraction; uploading comment attachments has no
documented REST endpoint; publishing PR PDFs through Pages would broaden hosting permissions
and conflict with the default-resume-only publication policy. Standalone artifact links are
the implementation choice. GitHub sign-in and unexpired artifacts are required.

No content/layout changes, parser requests, new dependencies, releases or extra comments.
Test current-attempt selection, stale/expired PDF exclusion, malformed IDs, legacy behavior,
links on parser failure and preservation of existing comment cleanup. Verify the full suite,
Ruff, workflow lint and real resume builds, then open a PR without merging it.
