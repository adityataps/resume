import copy
import json
import subprocess
from pathlib import Path

import pytest

from scripts import ats_pr

SHA = "a" * 40
REPO = "owner/resume"
RUN = {
    "id": 123,
    "run_attempt": 2,
    "event": "pull_request",
    "conclusion": "success",
    "head_sha": SHA,
    "head_branch": "feature",
    "head_repository": {"full_name": "contributor/resume"},
    "pull_requests": [],
    "actor": {"login": "maintainer"},
    "created_at": "2026-11-30T18:40:00Z",
    "run_started_at": "2026-11-30T18:40:00Z",
    "updated_at": "2026-11-30T18:50:00Z",
}


def pull_request(**changes):
    return {
        "number": 42,
        "state": "open",
        "user": {"login": "contributor", "type": "User"},
        "head": {"sha": SHA, "ref": "feature", "repo": {"full_name": "contributor/resume"}},
        "base": {"repo": {"full_name": REPO}},
        "created_at": "2026-11-30T18:30:00Z",
        **changes,
    }


def test_fork_pr_with_missing_run_association_is_resolved_from_github(monkeypatch):
    def api(path, **kwargs):
        assert path == f"repos/{REPO}/pulls?state=open&per_page=100&page=1"
        return [pull_request()]

    monkeypatch.setattr(ats_pr, "_api", api)
    assert ats_pr.select_pull_request(RUN, REPO)["number"] == 42


@pytest.mark.parametrize(
    "changes",
    [
        {"state": "closed"},
        {"user": {"login": "dependabot[bot]", "type": "Bot"}},
        {"head": {"sha": "b" * 40, "ref": "feature", "repo": RUN["head_repository"]}},
        {"head": {"sha": SHA, "ref": "other", "repo": RUN["head_repository"]}},
        {"head": {"sha": SHA, "ref": "feature", "repo": {"full_name": "impostor/resume"}}},
        {"base": {"repo": {"full_name": "other/resume"}}},
    ],
)
def test_ineligible_prs_never_reach_the_parser(monkeypatch, changes):
    monkeypatch.setattr(ats_pr, "_api", lambda *a, **k: [pull_request(**changes)])
    assert ats_pr.select_pull_request(RUN, REPO) is None


@pytest.mark.parametrize("changes", [{"event": "push"}, {"conclusion": "failure"}])
def test_non_pr_or_failed_builds_do_not_query_pull_requests(monkeypatch, changes):
    monkeypatch.setattr(ats_pr, "_api", lambda *a, **k: pytest.fail("queried GitHub"))
    assert ats_pr.select_pull_request({**RUN, **changes}, REPO) is None


def test_pr_selection_paginates_past_the_first_hundred(monkeypatch):
    def api(path, **kwargs):
        if path.endswith("&page=1"):
            return [pull_request(state="closed")] * 100
        assert path.endswith("&page=2")
        return [pull_request()]

    monkeypatch.setattr(ats_pr, "_api", api)
    assert ats_pr.select_pull_request(RUN, REPO)["number"] == 42


def test_ambiguous_pr_matches_are_rejected(monkeypatch):
    monkeypatch.setattr(ats_pr, "_api", lambda *a, **k: [pull_request(), pull_request(number=43)])
    with pytest.raises(ValueError, match="multiple"):
        ats_pr.select_pull_request(RUN, REPO)


def test_trusted_pr_association_wins_when_the_same_branch_has_multiple_prs(monkeypatch):
    def api(path, **kwargs):
        assert path == f"repos/{REPO}/pulls/42"
        return pull_request()

    monkeypatch.setattr(ats_pr, "_api", api)
    assert (
        ats_pr.select_pull_request({**RUN, "pull_requests": [{"number": 42}]}, REPO)["number"] == 42
    )


def test_closed_associated_pr_is_not_reassigned_to_a_replacement_pr(monkeypatch):
    def api(path, **kwargs):
        return (
            pull_request(state="closed")
            if path.endswith("/pulls/42")
            else [pull_request(number=43)]
        )

    monkeypatch.setattr(ats_pr, "_api", api)
    assert ats_pr.select_pull_request({**RUN, "pull_requests": [{"number": 42}]}, REPO) is None


def test_fork_fallback_does_not_attach_an_old_run_to_a_newer_pr(monkeypatch):
    monkeypatch.setattr(
        ats_pr, "_api", lambda *a, **k: [pull_request(created_at="2026-11-30T19:00:00Z")]
    )
    assert ats_pr.select_pull_request(RUN, REPO) is None


def test_selection_outputs_reference_only_the_current_runs_unexpired_resume_archive(
    tmp_path,
    monkeypatch,
):
    event_path = tmp_path / "event.json"
    event_path.write_text(json.dumps({"workflow_run": RUN}))
    output_path = tmp_path / "outputs"
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_path))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output_path))

    def api(path, **kwargs):
        if "/pulls?" in path:
            return [pull_request()]
        assert path == f"repos/{REPO}/actions/runs/123/artifacts?per_page=100&page=1"
        return {
            "artifacts": [
                {
                    "name": "resumes-2026-11-30T184530Z-abcdef12.zip",
                    "expired": False,
                    "created_at": "2026-11-30T18:45:30Z",
                    "size_in_bytes": 1000,
                },
                {"name": "resumes-2026-11-29T184530Z-abcdef12.zip", "expired": True},
                {"name": "unrelated.zip", "expired": False},
            ]
        }

    monkeypatch.setattr(ats_pr, "_api", api)
    ats_pr._select(REPO)
    assert output_path.read_text() == (
        "pr_number=42\nhead_sha=" + SHA + "\n"
        "artifact_name=resumes-2026-11-30T184530Z-abcdef12.zip\n"
    )


def test_rerun_selects_only_artifacts_created_during_its_own_attempt(tmp_path, monkeypatch):
    event_path, output_path = tmp_path / "event.json", tmp_path / "outputs"
    event_path.write_text(json.dumps({"workflow_run": RUN}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_path))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output_path))

    def api(path, **kwargs):
        if "/pulls?" in path:
            return [pull_request()]
        return {
            "artifacts": [
                {
                    "name": f"resumes-2026-11-30T{stamp}Z-abcdef12.zip",
                    "expired": False,
                    "created_at": created,
                    "size_in_bytes": 1000,
                }
                for stamp, created in [
                    ("183000", "2026-11-30T18:30:00Z"),
                    ("184530", "2026-11-30T18:45:30Z"),
                    ("190000", "2026-11-30T19:00:00Z"),
                ]
            ]
        }

    monkeypatch.setattr(ats_pr, "_api", api)
    ats_pr._select(REPO)
    assert "artifact_name=resumes-2026-11-30T184530Z-abcdef12.zip" in output_path.read_text()


def test_oversized_artifact_is_rejected_before_download_outputs_are_written(tmp_path, monkeypatch):
    event_path, output_path = tmp_path / "event.json", tmp_path / "outputs"
    event_path.write_text(json.dumps({"workflow_run": RUN}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_path))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output_path))

    def api(path, **kwargs):
        if "/pulls?" in path:
            return [pull_request()]
        return {
            "artifacts": [
                {
                    "name": "resumes-2026-11-30T184530Z-abcdef12.zip",
                    "expired": False,
                    "created_at": "2026-11-30T18:45:30Z",
                    "size_in_bytes": 20_000_001,
                }
            ]
        }

    monkeypatch.setattr(ats_pr, "_api", api)
    with pytest.raises(ValueError, match="download size"):
        ats_pr._select(REPO)
    assert not output_path.exists()


def test_pdf_links_select_only_the_triggering_attempts_standalone_artifacts(tmp_path, monkeypatch):
    event_path, output_path = tmp_path / "event.json", tmp_path / "outputs"
    event_path.write_text(json.dumps({"workflow_run": RUN}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_path))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output_path))

    def api(path, **kwargs):
        if "/pulls?" in path:
            return [pull_request()]
        return {
            "artifacts": [
                {
                    "name": "default-123-2.pdf",
                    "id": 1000,
                    "expired": False,
                    "created_at": "2026-11-30T18:30:00Z",
                    "size_in_bytes": 1000,
                }
            ]
            + [
                {
                    "name": name,
                    "id": artifact_id,
                    "expired": expired,
                    "created_at": "2026-11-30T18:45:30Z",
                    "size_in_bytes": 1000,
                }
                for name, artifact_id, expired in [
                    ("resumes-2026-11-30T184530Z-abcdef12.zip", 900, False),
                    ("default-123-2.pdf", 901, False),
                    ("full-123-2.pdf", 902, False),
                    ("default-123-1.pdf", 801, False),
                    ("full-123-2.pdf", 802, True),
                    ("unrelated.pdf", 999, False),
                ]
            ]
        }

    monkeypatch.setattr(ats_pr, "_api", api)
    ats_pr._select(REPO)
    outputs = dict(line.split("=", 1) for line in output_path.read_text().splitlines())
    assert (
        outputs["default_pdf_url"]
        == "https://github.com/owner/resume/actions/runs/123/artifacts/901"
    )
    assert (
        outputs["full_pdf_url"] == "https://github.com/owner/resume/actions/runs/123/artifacts/902"
    )


@pytest.mark.parametrize("artifact_id", [0, "not-an-id", True])
def test_invalid_pdf_artifact_ids_cannot_become_comment_urls(tmp_path, monkeypatch, artifact_id):
    event_path, output_path = tmp_path / "event.json", tmp_path / "outputs"
    event_path.write_text(json.dumps({"workflow_run": RUN}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_path))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output_path))

    def api(path, **kwargs):
        if "/pulls?" in path:
            return [pull_request()]
        return {
            "artifacts": [
                {
                    "name": name,
                    "id": identity,
                    "expired": False,
                    "created_at": "2026-11-30T18:45:30Z",
                    "size_in_bytes": 1000,
                }
                for name, identity in [
                    ("resumes-2026-11-30T184530Z-abcdef12.zip", 900),
                    ("default-123-2.pdf", artifact_id),
                ]
            ]
        }

    monkeypatch.setattr(ats_pr, "_api", api)
    with pytest.raises(ValueError, match="artifact ID"):
        ats_pr._select(REPO)
    assert not output_path.exists()


def comment(number, body, *, login="github-actions[bot]", kind="Bot"):
    return {"id": number, "body": body, "user": {"login": login, "type": kind}}


@pytest.fixture
def github(monkeypatch):
    state = {
        "pr": pull_request(),
        "comments": [
            comment(1, "<!-- resume-ats-preview -->\nold ATS output"),
            comment(2, "<!-- resume-ats-preview -->\nolder ATS output"),
            comment(3, "human discussion", login="contributor", kind="User"),
            comment(4, "<!-- resume-ats-preview -->\nhuman copy", login="owner", kind="User"),
            comment(5, "unrelated bot comment"),
        ],
        "operations": [],
    }

    def api(path, *, method="GET", body=None):
        if method == "GET" and path.endswith("/pulls/42"):
            return copy.deepcopy(state["pr"])
        if method == "GET" and "/comments?" in path:
            return copy.deepcopy(state["comments"])
        state["operations"].append((method, path, body))
        if method == "POST":
            if state.get("fail_create"):
                raise subprocess.CalledProcessError(1, ["gh", "api"])
            state["comments"].append(comment(6, body["body"]))
            return {"id": 6}
        assert method == "DELETE"
        number = int(path.rsplit("/", 1)[1])
        state["comments"] = [item for item in state["comments"] if item["id"] != number]
        return None

    monkeypatch.setattr(ats_pr, "_api", api)
    return state


def publish(report=None):
    return ats_pr.publish_comment(
        42,
        SHA,
        report or {"success": True, "files": []},
        REPO,
        "https://github.com/build",
        "https://github.com/ats",
    )


def test_replaces_all_prior_ats_bot_comments_and_preserves_other_discussion(github):
    assert publish()
    assert {item["id"] for item in github["comments"]} == {3, 4, 5, 6}
    assert github["operations"][0][0] == "POST"
    assert "ATS parsed resume" in github["comments"][-1]["body"]


def test_failed_publication_does_not_delete_the_previous_report(github):
    github["fail_create"] = True
    with pytest.raises(subprocess.CalledProcessError):
        publish()
    assert {item["id"] for item in github["comments"]} == {1, 2, 3, 4, 5}


@pytest.mark.parametrize("change", ["updated", "closed", "dependabot"])
def test_final_freshness_check_prevents_stale_or_dependabot_comments(github, change):
    if change == "updated":
        github["pr"]["head"]["sha"] = "b" * 40
    elif change == "closed":
        github["pr"]["state"] = "closed"
    else:
        github["pr"]["user"]["login"] = "dependabot[bot]"
    assert not publish()
    assert not github["operations"]


def test_failures_are_published_as_actionable_comments(github):
    assert publish({"success": False, "files": [], "error": "Set HIRELAYER_API_KEY"})
    assert "HIRELAYER_API_KEY" in github["comments"][-1]["body"]
    assert "needs attention" in github["comments"][-1]["body"]


def test_comment_cli_fails_the_check_after_publishing_a_provider_error(
    github, tmp_path, monkeypatch
):
    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps({"success": False, "files": [], "error": "quota exhausted"}))
    for name, value in {
        "GH_REPO": REPO,
        "ATS_PR_NUMBER": "42",
        "ATS_HEAD_SHA": SHA,
        "ATS_BUILD_RUN_ID": "123",
        "GITHUB_RUN_ID": "456",
        "ATS_DEFAULT_PDF_URL": "https://github.com/owner/resume/actions/runs/123/artifacts/901",
        "ATS_FULL_PDF_URL": "https://github.com/owner/resume/actions/runs/123/artifacts/902",
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr("sys.argv", ["ats_pr", "comment", "--report", str(report_path)])
    with pytest.raises(SystemExit) as failure:
        ats_pr.main()
    assert failure.value.code == 1
    assert "quota exhausted" in github["comments"][-1]["body"]
    assert f"https://github.com/{REPO}/actions/runs/123" in github["comments"][-1]["body"]
    assert (
        "https://github.com/owner/resume/actions/runs/123/artifacts/901"
        in github["comments"][-1]["body"]
    )
    assert (
        "https://github.com/owner/resume/actions/runs/123/artifacts/902"
        in github["comments"][-1]["body"]
    )


def test_api_errors_carry_gh_stderr(monkeypatch):
    def run(command, **kwargs):
        return subprocess.CompletedProcess(command, 1, "", "Resource not accessible (HTTP 403)\n")

    monkeypatch.setattr(ats_pr.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError) as error:
        ats_pr._api("repos/owner/resume/issues/42/comments", method="POST", body={"body": "x"})
    assert "HTTP 403" in error.value.stderr


def test_comment_cli_prints_gh_error_details(github, tmp_path, monkeypatch, capsys):
    real_error = subprocess.CalledProcessError(1, ["gh", "api"], "", "Resource not accessible\n")

    def api(path, *, method="GET", body=None):
        if method == "POST":
            raise real_error
        return [] if "/comments?" in path else copy.deepcopy(github["pr"])

    monkeypatch.setattr(ats_pr, "_api", api)
    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps({"success": True, "files": []}))
    for name, value in {
        "GH_REPO": REPO,
        "ATS_PR_NUMBER": "42",
        "ATS_HEAD_SHA": SHA,
        "ATS_BUILD_RUN_ID": "123",
        "GITHUB_RUN_ID": "456",
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr("sys.argv", ["ats_pr", "comment", "--report", str(report_path)])
    with pytest.raises(SystemExit) as exit_info:
        ats_pr.main()
    assert exit_info.value.code == 1
    assert "Resource not accessible" in capsys.readouterr().err


def test_comment_job_can_write_pull_request_comments():
    workflow = (Path(__file__).parents[1] / ".github/workflows/ats.yml").read_text()
    comment_job = workflow.split("\n  comment:\n", 1)[1]
    assert "pull-requests: write" in comment_job
