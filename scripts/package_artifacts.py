"""Create the same timestamped ZIPs used for Actions downloads and tool releases."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class ResumeBuild:
    output_name: str
    profile_name: str
    profile_digest: str


def _require_file(path: Path) -> None:
    if not path.is_file() or path.is_symlink() or not path.stat().st_size:
        raise ValueError(f"Missing or invalid build output: {path}")


def create_archives(
    dist: Path,
    *,
    version: str,
    revision: str,
    default_pdf: str,
    resume_builds: list[ResumeBuild],
    built_at: datetime | None = None,
) -> dict[str, Path]:
    if not re.fullmatch(r"[0-9a-fA-F]{8,40}", revision):
        raise ValueError("revision must be a Git commit hash")
    if not re.fullmatch(r"[0-9][A-Za-z0-9.+!_-]*", version):
        raise ValueError("Invalid templater version")
    created = built_at or datetime.now(UTC)
    if created.utcoffset() is None:
        raise ValueError("built_at must include a timezone")
    created = created.astimezone(UTC).replace(microsecond=0)
    stamp = f"{created:%Y-%m-%dT%H%M%SZ}-{revision[:8].lower()}"
    names = {
        "resume": f"resumes-{stamp}.zip",
        "templater": f"resume-templater-v{version}-{stamp}.zip",
    }

    stems = [item.output_name for item in resume_builds]
    if not stems or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", stem) for stem in stems):
        raise ValueError("Invalid resume output names")
    if len(stems) != len(set(stems)):
        raise ValueError("Resume profiles must have distinct output_name values")
    resume_files = []
    for spec in resume_builds:
        stem = spec.output_name
        word, pdf, metadata = [
            dist / f"{stem}{suffix}" for suffix in [".docx", ".pdf", ".build.json"]
        ]
        for path in [word, pdf, metadata]:
            _require_file(path)
        manifest = json.loads(metadata.read_text(encoding="utf-8"))
        if (
            not isinstance(manifest, dict)
            or manifest.get("profile") != spec.profile_name
            or not isinstance(manifest.get("inputs"), dict)
            or manifest["inputs"].get(spec.profile_name) != spec.profile_digest
        ):
            raise ValueError(
                f"Build metadata does not match the intended profile: {spec.profile_name}"
            )
        expected = manifest.get("outputs") if isinstance(manifest, dict) else None
        if not isinstance(expected, dict):
            raise ValueError(f"Invalid output hashes in {metadata}")
        for path in [word, pdf]:
            if expected.get(path.name) != digest(path.read_bytes()):
                raise ValueError(f"Output hash does not match build metadata: {path}")
        resume_files.extend([word, pdf, metadata])
    if default_pdf not in {path.name for path in resume_files if path.suffix == ".pdf"}:
        raise ValueError(f"Default PDF is not among the built resumes: {default_pdf}")

    tool_files = [
        *sorted(dist.glob(f"resume_templater-{version}-*.whl")),
        dist / f"resume_templater-{version}.tar.gz",
    ]
    if len(tool_files) < 2:
        raise ValueError(f"No wheel found for templater {version}")
    for path in tool_files:
        _require_file(path)

    output = dist / "archives"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".package-", dir=output) as temporary:
        staging = Path(temporary)
        for kind, files in [("resume", resume_files), ("templater", tool_files)]:
            info = {
                "schema_version": 1,
                "kind": kind,
                "built_at": created.isoformat(),
                "revision": revision,
                "templater_version": version,
                "files": {path.name: digest(path.read_bytes()) for path in files},
            }
            if kind == "resume":
                info["default_pdf"] = default_pdf
            with ZipFile(staging / names[kind], "w", compression=ZIP_DEFLATED) as archive:
                for path in sorted(files):
                    archive.write(path, arcname=path.name)
                archive.writestr("BUILD_INFO.json", json.dumps(info, indent=2) + "\n")
        for name in names.values():
            (staging / name).replace(output / name)
    return {kind: output / name for kind, name in names.items()}


def main() -> None:
    from resume_templater import __version__
    from resume_templater.content import load_profile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=Path("dist"))
    parser.add_argument("--profile", type=Path, default=Path("profiles/default.yaml"))
    parser.add_argument("--full-profile", type=Path, default=Path("profiles/full.yaml"))
    args = parser.parse_args()
    try:
        revision = subprocess.run(
            ["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True
        ).stdout.strip()
        profiles = [load_profile(args.profile), load_profile(args.full_profile)]
        default_pdf = profiles[0].output_name + ".pdf"
        archives = create_archives(
            args.dist,
            version=__version__,
            revision=revision,
            default_pdf=default_pdf,
            resume_builds=[
                ResumeBuild(
                    profile.output_name, profile.path.name, digest(profile.path.read_bytes())
                )
                for profile in profiles
            ],
        )
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"error: {exc}\n")
    for kind, path in archives.items():
        print(f"{kind}: {path}")
    if output_file := os.environ.get("GITHUB_OUTPUT"):
        with Path(output_file).open("a", encoding="utf-8") as output:
            output.write(f"resume_archive={archives['resume'].name}\n")
            output.write(f"templater_archive={archives['templater'].name}\n")
            output.write(f"default_pdf={profiles[0].output_name}.pdf\n")
            output.write(f"full_pdf={profiles[1].output_name}.pdf\n")


if __name__ == "__main__":
    main()
