import hashlib
import io
import json
import zlib
from urllib.error import HTTPError
from urllib.response import addinfourl
from zipfile import ZipFile

import pytest

from scripts import ats_report


@pytest.fixture
def archive(tmp_path):
    path = tmp_path / "resumes.zip"
    write_archive(path)
    return path


def write_archive(path, *, changed=None, files=None):
    documents = files or {
        "Default.pdf": b"%PDF-default",
        "Default.docx": b"PK-default",
        "Full.pdf": b"%PDF-full",
        "Full.docx": b"PK-full",
    }
    manifest = {
        "kind": "resume",
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in documents.items()},
    }
    with ZipFile(path, "w") as package:
        package.writestr("BUILD_INFO.json", json.dumps(manifest))
        for name, data in documents.items():
            package.writestr(name, b"corrupt" if name == changed else data)


def parsed(text="Example Engineer", **extra):
    return {
        "application_id": "file_example",
        "request_id": "request_example",
        "stored": True,
        "already_stored": False,
        "resume": {
            "info_resume": {"text": text, "url": "https://provider.example/private-file"},
            "info_candidate": {"full_name": "Example Person"},
            "work_experiences": [{"company_name": "Example Company"}],
        },
        "warnings": [],
        "credits_used": 1,
        **extra,
    }


def test_reads_only_four_hash_verified_paired_resume_files(archive):
    with ZipFile(archive, "a") as package:
        package.writestr("Default.build.json", "{}")
        package.writestr("unrelated.txt", "Never upload this")
    documents = ats_report.read_resumes(archive)
    assert set(documents) == {"Default.pdf", "Default.docx", "Full.pdf", "Full.docx"}
    assert documents["Default.pdf"] == b"%PDF-default"


def test_a_corrupt_last_file_blocks_every_upload(archive, monkeypatch):
    write_archive(archive, changed="Full.docx")
    monkeypatch.setattr(ats_report.OPENER, "open", lambda *a, **k: pytest.fail("uploaded"))
    report = ats_report.create_report(archive, "test-key")
    assert not report["success"]
    assert "hash" in report["error"].lower()


@pytest.mark.parametrize("name", ["../Secret.pdf", "/Secret.pdf", "dir\\Secret.pdf"])
def test_archive_paths_cannot_escape_the_resume_selection(archive, name):
    write_archive(archive, files={name: b"%PDF-secret", "Secret.docx": b"PK-docx"})
    with pytest.raises(ValueError, match="filename"):
        ats_report.read_resumes(archive)


def test_missing_format_is_rejected_before_spending_credits(archive):
    write_archive(archive, files={"Default.pdf": b"%PDF-default", "Full.pdf": b"%PDF-full"})
    with pytest.raises(ValueError, match="pair"):
        ats_report.read_resumes(archive)


def test_oversized_files_are_rejected_before_reading_them(archive, monkeypatch):
    monkeypatch.setattr(ats_report, "MAX_FILE_BYTES", 4)
    with pytest.raises(ValueError, match="size"):
        ats_report.read_resumes(archive)


def test_non_zip_input_produces_an_actionable_report(tmp_path):
    path = tmp_path / "broken.zip"
    path.write_bytes(b"not a ZIP")
    report = ats_report.create_report(path, "test-key")
    assert not report["success"]
    assert report["error"]


def test_outer_archive_size_is_checked_before_opening_the_zip(archive, monkeypatch):
    monkeypatch.setattr(ats_report, "MAX_ARCHIVE_BYTES", 10, raising=False)
    monkeypatch.setattr(ats_report, "ZipFile", lambda *a, **k: pytest.fail("opened ZIP"))
    with pytest.raises(ValueError, match="size"):
        ats_report.read_resumes(archive)


def test_corrupt_compression_becomes_a_failure_report(archive, monkeypatch):
    def open_member(*args, **kwargs):
        raise zlib.error("invalid compressed data")

    monkeypatch.setattr(ZipFile, "open", open_member)
    report = ats_report.create_report(archive, "test-key")
    assert not report["success"]
    assert "Cannot validate" in report["error"]


def test_upload_uses_the_v4_multipart_contract_and_content_based_id(monkeypatch):
    def open_request(request, *, timeout):
        assert request.full_url == "https://hirelayer.co/api/v4/resumes/parse"
        assert request.get_method() == "POST"
        assert request.get_header("X-api-key") == "test-key"
        # Cloudflare blocks urllib's default agent before the request reaches HireLayer.
        assert not request.get_header("User-agent", "Python-urllib").startswith("Python-urllib")
        assert timeout >= 150
        assert request.get_header("Content-type").startswith("multipart/form-data; boundary=")
        assert b'name="file"; filename="Default.pdf"' in request.data
        assert b"Content-Type: application/pdf" in request.data
        assert b"%PDF-default" in request.data
        assert hashlib.sha256(b"%PDF-default").hexdigest().encode() in request.data
        return addinfourl(io.BytesIO(json.dumps(parsed()).encode()), {}, request.full_url, 200)

    monkeypatch.setattr(ats_report.OPENER, "open", open_request)
    response = ats_report.parse_resume("Default.pdf", b"%PDF-default", "test-key")
    assert response["resume"]["info_candidate"]["full_name"] == "Example Person"


def test_provider_failure_preserves_other_results_without_exposing_the_key(archive, monkeypatch):
    def open_request(request, **kwargs):
        if b'filename="Full.pdf"' in request.data:
            raise HTTPError(request.full_url, 403, "test-key", {}, io.BytesIO(b"test-key"))
        return addinfourl(io.BytesIO(json.dumps(parsed()).encode()), {}, request.full_url, 200)

    monkeypatch.setattr(ats_report.OPENER, "open", open_request)
    report = ats_report.create_report(archive, "test-key")
    assert not report["success"]
    assert sum("response" in item for item in report["files"]) == 3
    assert "403" in next(item["error"] for item in report["files"] if "error" in item)
    assert "test-key" not in json.dumps(report)


def test_missing_secret_reports_setup_without_attempting_uploads(archive, monkeypatch):
    monkeypatch.setattr(ats_report.OPENER, "open", lambda *a, **k: pytest.fail("uploaded"))
    report = ats_report.create_report(archive, "")
    assert not report["success"]
    assert "HIRELAYER_API_KEY" in report["error"]


def test_empty_parser_output_is_a_failure(monkeypatch):
    monkeypatch.setattr(
        ats_report.OPENER,
        "open",
        lambda request, **kwargs: addinfourl(
            io.BytesIO(json.dumps(parsed(text="")).encode()), {}, request.full_url, 200
        ),
    )
    with pytest.raises(ValueError, match="text"):
        ats_report.parse_resume("Default.pdf", b"%PDF-default", "test-key")


def test_transient_http_failures_retry_without_changing_the_application_id(monkeypatch):
    requests = []

    def open_request(request, **kwargs):
        requests.append(request.data)
        if len(requests) < 3:
            raise HTTPError(request.full_url, 502, "unavailable", {}, io.BytesIO())
        return addinfourl(io.BytesIO(json.dumps(parsed()).encode()), {}, request.full_url, 200)

    monkeypatch.setattr(ats_report.OPENER, "open", open_request)
    monkeypatch.setattr(ats_report.time, "sleep", lambda seconds: None)
    assert ats_report.parse_resume("Default.pdf", b"%PDF-default", "test-key")["credits_used"] == 1
    assert len(requests) == 3
    assert requests[0] == requests[1] == requests[2]


def test_comment_includes_parsed_fields_and_raw_text_in_safe_code_blocks():
    report = {"success": True, "files": [{"filename": "Default.pdf", "response": parsed()}]}
    comment = ats_report.render_comment(
        report, "https://github.com/build", "https://github.com/ats"
    )
    assert comment.startswith("<!-- resume-ats-preview -->")
    assert "Default.pdf" in comment
    assert "Example Person" in comment
    assert "Example Engineer" in comment
    assert "Example Company" in comment
    assert "private-file" not in comment
    assert "https://github.com/ats" in comment


@pytest.mark.parametrize("success", [True, False])
def test_comment_links_both_built_pdfs_even_when_parsing_fails(success):
    report = {
        "success": success,
        "files": [],
        "pdfs": {
            "default": "https://github.com/owner/resume/actions/runs/123/artifacts/901",
            "full": "https://github.com/owner/resume/actions/runs/123/artifacts/902",
        },
    }
    comment = ats_report.render_comment(
        report,
        "https://github.com/owner/resume/actions/runs/123",
        "https://github.com/ats",
    )
    assert (
        "[Default resume PDF](https://github.com/owner/resume/actions/runs/123/artifacts/901)"
        in comment
    )
    assert (
        "[Full resume PDF](https://github.com/owner/resume/actions/runs/123/artifacts/902)"
        in comment
    )
    assert "14 days" in comment


def test_pdf_links_from_another_build_cannot_be_published_in_this_preview():
    report = {
        "success": True,
        "files": [],
        "pdfs": {"default": "https://github.com/owner/resume/actions/runs/124/artifacts/901"},
    }
    with pytest.raises(ValueError, match="this resume build"):
        ats_report.render_comment(
            report,
            "https://github.com/owner/resume/actions/runs/123",
            "https://github.com/ats",
        )


def test_long_unicode_output_and_backticks_cannot_overflow_or_escape_the_comment():
    response = parsed(text="```\n</details>\n@someone\n" + "履歴" * 40_000)
    report = {
        "success": True,
        "files": [
            {"filename": f"{stem}.{suffix}", "response": response}
            for stem in ["Default", "Full"]
            for suffix in ["pdf", "docx"]
        ],
    }
    comment = ats_report.render_comment(
        report, "https://github.com/build", "https://github.com/ats"
    )
    assert len(comment.encode()) < 60_000
    assert comment.count("<details>") == 4
    assert "truncated" in comment.lower()
    assert "&lt;/details&gt;" in comment
    assert "Full.docx" in comment


def test_comment_budget_includes_pathological_backtick_runs_and_error_text():
    report = {
        "success": False,
        "error": "error " * 20_000,
        "files": [
            {"filename": f"{stem}.{suffix}", "response": parsed(text="`" * 20_000)}
            for stem in ["Default", "Full"]
            for suffix in ["pdf", "docx"]
        ],
    }
    comment = ats_report.render_comment(
        report, "https://github.com/build", "https://github.com/ats"
    )
    assert len(comment.encode()) < 60_000
    assert comment.count("<details>") == 4
    assert "Full.docx" in comment
    assert "https://github.com/ats" in comment
