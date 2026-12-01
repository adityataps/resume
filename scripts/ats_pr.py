"""Select a current PR build and replace only this workflow's ATS bot comments."""

import argparse
import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

from scripts.ats_report import MARKER, MAX_ARCHIVE_BYTES, render_comment


def _api(path: str, *, method: str = "GET", body: dict | None = None):
    command = ["gh", "api", "--method", method, path]
    if body is not None:
        command.extend(["--input", "-"])
    result = subprocess.run(
        command,
        input=json.dumps(body) if body is not None else None,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        # gh writes the GitHub API error (e.g. "Resource not accessible by integration (HTTP 403)")
        # to stderr; surface it so CI logs explain the failure.
        raise subprocess.CalledProcessError(
            result.returncode, command, result.stdout, result.stderr
        )
    return json.loads(result.stdout) if result.stdout.strip() else None


def _pages(path: str, *, key: str | None = None) -> list[dict]:
    items = []
    for page in range(1, 101):
        separator = "&" if "?" in path else "?"
        response = _api(f"{path}{separator}per_page=100&page={page}")
        batch = response[key] if key else response
        items.extend(batch)
        if len(batch) < 100:
            return items
    raise ValueError("GitHub pagination exceeded 100 pages")


def _eligible(pr: dict, repository: str, head_sha: str) -> bool:
    return (
        pr.get("state") == "open"
        and pr.get("user", {}).get("login") != "dependabot[bot]"
        and pr.get("base", {}).get("repo", {}).get("full_name") == repository
        and pr.get("head", {}).get("sha") == head_sha
    )


def select_pull_request(run: dict, repository: str) -> dict | None:
    if run.get("event") != "pull_request" or run.get("conclusion") != "success":
        return None
    head_repository = (run.get("head_repository") or {}).get("full_name")
    if not head_repository or not re.fullmatch(r"[0-9a-f]{40}", run.get("head_sha", "")):
        return None
    associations = run.get("pull_requests") or []
    if associations:
        candidates = [_api(f"repos/{repository}/pulls/{item['number']}") for item in associations]
    else:
        # Fork associations can be empty. Never reuse an older run for a replacement PR.
        candidates = [
            pr
            for pr in _pages(f"repos/{repository}/pulls?state=open")
            if datetime.fromisoformat(pr["created_at"]) <= datetime.fromisoformat(run["created_at"])
        ]
    matches = [
        pr
        for pr in candidates
        if _eligible(pr, repository, run["head_sha"])
        and (pr["head"].get("repo") or {}).get("full_name") == head_repository
        and pr["head"].get("ref") == run.get("head_branch")
    ]
    if len(matches) > 1:
        raise ValueError("Build matches multiple open pull requests")
    return matches[0] if matches else None


def publish_comment(
    pr_number: int,
    head_sha: str,
    report: dict,
    repository: str,
    build_url: str,
    results_url: str,
) -> bool:
    comments = _pages(f"repos/{repository}/issues/{pr_number}/comments")
    body = render_comment(report, build_url, results_url)
    # Recheck after parsing/listing: a new push or closure invalidates the old preview.
    pr = _api(f"repos/{repository}/pulls/{pr_number}")
    if not _eligible(pr, repository, head_sha):
        return False
    _api(f"repos/{repository}/issues/{pr_number}/comments", method="POST", body={"body": body})
    for comment in comments:
        if (
            comment.get("user", {}).get("login") == "github-actions[bot]"
            and comment["user"].get("type") == "Bot"
            and (comment.get("body") or "").startswith(MARKER)
        ):
            _api(f"repos/{repository}/issues/comments/{comment['id']}", method="DELETE")
    return True


def _select(repository: str) -> None:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    run = event["workflow_run"]
    pr = select_pull_request(run, repository)
    if pr is None:
        print("No current eligible PR; skipping ATS parsing.")
        return
    started = datetime.fromisoformat(run["run_started_at"])
    completed = datetime.fromisoformat(run["updated_at"])
    all_artifacts = _pages(
        f"repos/{repository}/actions/runs/{run['id']}/artifacts", key="artifacts"
    )
    artifacts = [
        item
        for item in all_artifacts
        if not item["expired"]
        and re.fullmatch(r"resumes-\d{4}-\d{2}-\d{2}T\d{6}Z-[0-9a-f]{8}\.zip", item["name"])
        and started <= datetime.fromisoformat(item["created_at"]) <= completed
    ]
    if len(artifacts) != 1:
        raise ValueError("The PR build must contain one current resume ZIP")
    if not 0 < artifacts[0]["size_in_bytes"] <= MAX_ARCHIVE_BYTES:
        raise ValueError("Resume archive exceeds the download size limit")
    outputs = {
        "pr_number": str(pr["number"]),
        "head_sha": run["head_sha"],
        "artifact_name": artifacts[0]["name"],
    }
    for role in ["default", "full"]:
        filename = f"{role}-{run['id']}-{run.get('run_attempt', 1)}.pdf"
        pdfs = [
            item
            for item in all_artifacts
            if item["name"] == filename
            and not item["expired"]
            and started <= datetime.fromisoformat(item["created_at"]) <= completed
        ]
        if not pdfs:
            continue  # Builds from before standalone uploads still have valid ATS results.
        if len(pdfs) != 1 or type(pdfs[0].get("id")) is not int or pdfs[0]["id"] <= 0:
            raise ValueError("Invalid or ambiguous PDF artifact ID")
        outputs[f"{role}_pdf_url"] = (
            f"https://github.com/{repository}/actions/runs/{run['id']}/artifacts/{pdfs[0]['id']}"
        )
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        for name, value in outputs.items():
            output.write(f"{name}={value}\n")
    print(f"Selected PR #{pr['number']} at {run['head_sha']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["select", "comment"])
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        repository = os.environ["GH_REPO"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError("Invalid GH_REPO")
        if args.command == "select":
            _select(repository)
            return
        pr_number = int(os.environ["ATS_PR_NUMBER"])
        head_sha = os.environ["ATS_HEAD_SHA"]
        build_id, results_id = os.environ["ATS_BUILD_RUN_ID"], os.environ["GITHUB_RUN_ID"]
        if (
            pr_number <= 0
            or not re.fullmatch(r"[0-9a-f]{40}", head_sha)
            or not build_id.isdecimal()
            or not results_id.isdecimal()
            or not args.report
        ):
            raise ValueError("Invalid ATS comment context")
        report = json.loads(args.report.read_text(encoding="utf-8"))
        report["pdfs"] = {
            role: url
            for role in ["default", "full"]
            if (url := os.environ.get(f"ATS_{role.upper()}_PDF_URL"))
        }
        prefix = f"https://github.com/{repository}/actions/runs/"
        posted = publish_comment(
            pr_number,
            head_sha,
            report,
            repository,
            prefix + build_id,
            prefix + results_id,
        )
        print(
            "ATS comment replaced."
            if posted
            else "PR changed or closed; skipped stale ATS comment."
        )
        if posted and not report["success"]:
            parser.exit(1, "ATS parsing needs attention; see the PR comment and JSON artifact.\n")
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip()[:1_000]
        parser.exit(1, f"error: {exc}\n{detail}\n" if detail else f"error: {exc}\n")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
