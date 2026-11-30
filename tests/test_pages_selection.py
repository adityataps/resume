import pytest

from scripts.select_pages_build import select_latest_successful


def run(number, *, conclusion="success", event="push", repository="owner/resume"):
    return {
        "id": number * 10,
        "run_number": number,
        "head_branch": "main",
        "head_repository": {"full_name": repository},
        "head_sha": f"{number:040x}",
        "event": event,
        "status": "completed",
        "conclusion": conclusion,
    }


def test_a_newer_failing_tip_does_not_hide_the_last_successful_build():
    selected = select_latest_successful(
        [run(3, conclusion="failure"), run(2), run(1)], "owner/resume"
    )
    assert selected["run_number"] == 2


def test_later_completion_of_an_older_run_does_not_roll_back_a_newer_success():
    selected = select_latest_successful([run(1), run(3), run(2)], "owner/resume")
    assert selected["run_number"] == 3


def test_manual_main_builds_are_eligible_but_pull_requests_and_forks_are_not():
    selected = select_latest_successful(
        [
            run(8, event="pull_request"),
            run(7, repository="fork/resume"),
            run(6, event="workflow_dispatch"),
            run(5),
        ],
        "owner/resume",
    )
    assert selected["run_number"] == 6


def test_no_successful_main_build_is_an_actionable_error():
    with pytest.raises(ValueError, match="successful main"):
        select_latest_successful([run(1, conclusion="failure")], "owner/resume")
