# ATS artifact previews

The user requested an isolated worktree adding ATS parsing of built resumes on PR creation,
parsed output in a PR comment, deletion of previous ATS comments, a Dependabot exclusion, and
Dependabot configuration/enabling. They approved choosing a commercial parser with a recurring
free allowance and delegated provider selection based on parsing quality.

## Approach

Use HireLayer's v4 Resume Parser API for both profiles' PDF and DOCX files (four requests per
build). Its published benchmark favors it, but is vendor-run, not independent evidence of being
universally best. Its free plan includes 50 credits/month. APILayer offers more free calls but
less evidence of recruiting adoption/accuracy; a local heuristic parser would not test a
commercial recruiting parser. Provider selection is the implementer's call.

A `workflow_run` workflow follows successful `pull_request` runs of `Resume build`. This covers
creation, reopening and new commits without parsing duplicate push builds. Trusted default-branch
scripts select the open PR matching the triggering run's repository, branch and head SHA. Skip
Dependabot by PR author, regardless of who reran the build. Download that run's resume ZIP and
validate file names, sizes, pairs and manifest hashes without extracting executable content.

The parsing job has read permissions and the HireLayer secret. A separate job has comment write
permission and no HireLayer secret. Neither checks out or executes PR code. Serialize runs per
head repository/branch and check freshness again before publishing. Publish one marked bot
comment with per-file structured data and extracted text, deleting older marked bot comments
only after successful publication. Preserve human comments. Limit comment size, linking full
JSON results in the workflow artifact. Failures and missing configuration produce an actionable
comment and failed ATS workflow, without changing the resume build/release/Pages behavior.

Add weekly Dependabot updates for `uv` and `github-actions`. Repository alerts and automated
security fixes were verified already enabled. Version updates activate when the config reaches
the default branch. The user must supply `HIRELAYER_API_KEY` as a repository Actions secret.
The user subsequently saved the secret; its presence was verified without reading its value.

## Constraints and verification

Python 3.11+, standard library scripts, existing action SHA pins, no new runtime dependencies,
no resume content/layout changes, no templater release. HireLayer stores submitted files/results
on its free plan; document that and the 4.5 MB/file limit. Use deterministic content-based IDs
for safe retries and provider deduplication. Mock external services for unit tests; verify ZIP
selection, API wire contract, failures, stale/fork/Dependabot runs, comment replacement and size.
Run the full pytest suite, Ruff, actionlint, real builds and archive validation. Live parsing
requires the user's API key; do not claim it was verified without one.
