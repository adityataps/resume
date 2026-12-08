"""Select the newest successful main build, independent of completion order."""

import argparse
import json
import os
import re
import subprocess
from pathlib import Path


def select_latest_successful(runs: list[dict], repository: str) -> dict:
    eligible = [
        run
        for run in runs
        if (
            run.get("status") == "completed"
            and run.get("conclusion") == "success"
            and run.get("head_branch") == "main"
            and (run.get("head_repository") or {}).get("full_name") == repository
            and run.get("event") in {"push", "workflow_dispatch"}
        )
    ]
    if not eligible:
        raise ValueError("No successful main build is available for Pages")
    return max(eligible, key=lambda run: run["run_number"])


def _api(path: str):
    result = subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", default=os.environ.get("GH_REPO"))
    args = parser.parse_args()
    try:
        if not args.repository:
            raise ValueError("--repository or GH_REPO is required")
        runs = []
        for event in ["push", "workflow_dispatch"]:
            # No server-side status filter: the runs API's status=success filter has been
            # observed to omit valid successful runs (rerun attempts, and at least one
            # ordinary completed run), which silently selected a stale build for Pages.
            # Fetch the recent runs per event and filter client-side instead.
            response = _api(
                f"repos/{args.repository}/actions/workflows/build.yml/runs"
                f"?branch=main&event={event}&per_page=10"
            )
            runs.extend(response["workflow_runs"])
        selected = select_latest_successful(runs, args.repository)
        response = _api(f"repos/{args.repository}/actions/runs/{selected['id']}/artifacts")
        artifacts = [
            item
            for item in response["artifacts"]
            if not item["expired"]
            and re.fullmatch(r"resumes-\d{4}-\d{2}-\d{2}T\d{6}Z-[0-9a-f]{8}\.zip", item["name"])
        ]
        if len(artifacts) != 1:
            raise ValueError("The latest successful build must contain one current resume ZIP")
        outputs = {
            "run_id": str(selected["id"]),
            "revision": selected["head_sha"],
            "artifact_name": artifacts[0]["name"],
        }
        if output_file := os.environ.get("GITHUB_OUTPUT"):
            with Path(output_file).open("a", encoding="utf-8") as output:
                for name, value in outputs.items():
                    output.write(f"{name}={value}\n")
        print(f"Selected successful main build {selected['id']} at {selected['head_sha']}")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
