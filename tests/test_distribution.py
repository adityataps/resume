import hashlib
import json
from datetime import UTC, datetime, timedelta, timezone
from zipfile import ZipFile

import pytest

from scripts.package_artifacts import create_archives
from scripts.prepare_pages import prepare_pages

REVISION = "abcdef1234567890abcdef1234567890abcdef12"
BUILT_AT = datetime(2026, 11, 30, 18, 45, 30, tzinfo=UTC)


@pytest.fixture
def outputs(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    for stem in ["Resume_Default", "Resume_Full"]:
        files = {f"{stem}.docx": b"Word document", f"{stem}.pdf": b"%PDF-1.7\nPDF contents"}
        for name, data in files.items():
            (dist / name).write_bytes(data)
        (dist / f"{stem}.build.json").write_text(
            json.dumps(
                {
                    "outputs": {
                        name: hashlib.sha256(data).hexdigest() for name, data in files.items()
                    }
                }
            )
        )
    (dist / "resume_templater-1.2.3-py3-none-any.whl").write_bytes(b"current wheel")
    (dist / "resume_templater-1.2.3.tar.gz").write_bytes(b"current source")
    (dist / "resume_templater-0.1.0-py3-none-any.whl").write_bytes(b"old wheel")
    (dist / "private-notes.txt").write_text("Do not distribute")
    return dist


def package(outputs, **kwargs):
    return create_archives(
        outputs,
        version="1.2.3",
        revision=REVISION,
        default_pdf="Resume_Default.pdf",
        built_at=BUILT_AT,
        **kwargs,
    )


def test_download_names_include_utc_timestamp_revision_and_tool_version(outputs):
    archives = package(outputs)
    assert archives["resume"].name == "resumes-2026-11-30T184530Z-abcdef12.zip"
    assert archives["templater"].name == "resume-templater-v1.2.3-2026-11-30T184530Z-abcdef12.zip"


def test_resume_zip_has_flat_paired_files_and_verified_build_information(outputs):
    archive = package(outputs)["resume"]
    with ZipFile(archive) as zipped:
        names = set(zipped.namelist())
        assert names == {
            "Resume_Default.docx",
            "Resume_Default.pdf",
            "Resume_Default.build.json",
            "Resume_Full.docx",
            "Resume_Full.pdf",
            "Resume_Full.build.json",
            "BUILD_INFO.json",
        }
        info = json.loads(zipped.read("BUILD_INFO.json"))
        assert info["revision"] == REVISION
        assert info["default_pdf"] == "Resume_Default.pdf"
        for name, digest in info["files"].items():
            assert hashlib.sha256(zipped.read(name)).hexdigest() == digest


def test_tool_zip_selects_only_the_current_version(outputs):
    with ZipFile(package(outputs)["templater"]) as zipped:
        assert set(zipped.namelist()) == {
            "resume_templater-1.2.3-py3-none-any.whl",
            "resume_templater-1.2.3.tar.gz",
            "BUILD_INFO.json",
        }


def test_timestamp_is_converted_to_utc(outputs):
    local_time = datetime(2026, 11, 30, 13, 45, 30, tzinfo=timezone(timedelta(hours=-5)))
    result = create_archives(
        outputs,
        version="1.2.3",
        revision=REVISION,
        default_pdf="Resume_Default.pdf",
        built_at=local_time,
    )
    assert "2026-11-30T184530Z" in result["resume"].name


@pytest.mark.parametrize(
    "missing",
    [
        "Resume_Default.docx",
        "Resume_Default.pdf",
        "Resume_Default.build.json",
        "resume_templater-1.2.3.tar.gz",
    ],
)
def test_missing_build_outputs_fail_before_publishing_archives(outputs, missing):
    (outputs / missing).unlink()
    with pytest.raises(ValueError):
        package(outputs)
    assert not list((outputs / "archives").glob("*.zip"))


def test_changed_pdf_cannot_be_packaged_with_stale_metadata(outputs):
    (outputs / "Resume_Default.pdf").write_bytes(b"%PDF-changed")
    with pytest.raises(ValueError, match="hash"):
        package(outputs)


def test_pages_staging_contains_only_default_pdf_index_and_marker(outputs, tmp_path):
    archive = package(outputs)["resume"]
    site = tmp_path / "site"
    prepare_pages(archive, site)
    assert {path.name for path in site.iterdir()} == {"resume.pdf", "index.html", ".nojekyll"}
    assert (site / "resume.pdf").read_bytes() == (outputs / "Resume_Default.pdf").read_bytes()
    assert "resume.pdf" in (site / "index.html").read_text()


@pytest.mark.parametrize("default_pdf", ["../private.pdf", "/private.pdf", "not-a-pdf.txt"])
def test_pages_rejects_invalid_default_pdf_paths(tmp_path, default_pdf):
    archive = tmp_path / "bad.zip"
    with ZipFile(archive, "w") as zipped:
        zipped.writestr(
            "BUILD_INFO.json",
            json.dumps({"kind": "resume", "default_pdf": default_pdf, "files": {}}),
        )
    with pytest.raises(ValueError):
        prepare_pages(archive, tmp_path / "site")


def test_pages_refuses_to_reuse_a_directory_with_other_files(outputs, tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    (site / "private.txt").write_text("Existing private data")
    with pytest.raises(ValueError, match="exists"):
        prepare_pages(package(outputs)["resume"], site)
    assert (site / "private.txt").is_file()
