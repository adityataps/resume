import hashlib
import json
import sys
from pathlib import Path

import pytest

from resume_templater import __version__
from resume_templater.build import BuildError, build

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project with spaces"
    root.mkdir()
    content = root / "content"
    content.mkdir()
    (content / "engineer.md").write_text(
        "---\nid: engineer\ntitle: Engineer\n---\n- Built reliable systems.\n"
    )
    profile = root / "profile.yaml"
    profile.write_text(
        f"schema_version: 1\ntemplate: {ROOT / 'templates/classic.docx'}\n"
        "content_dir: content\noutput_name: Resume\nperson:\n  name: Test Person\n"
        "  contact: contact\nsections:\n  - title: Experience\n    entries: [engineer]\n"
    )
    return root, profile


def fake_converter(
    tmp_path,
    *,
    pages=1,
    text="Test Person\ncontact\nExperience\nEngineer\nBuilt reliable systems.",
    fail=False,
    no_output=False,
):
    script = tmp_path / "fake soffice"
    script.write_text(
        f"#!{sys.executable}\n"
        "import pathlib, sys\n"
        "if '--version' in sys.argv:\n print('LibreOffice test'); sys.exit(0)\n"
        + ("sys.exit(4)\n" if fail else "")
        + ("sys.exit(0)\n" if no_output else "")
        + "import pymupdf\n"
        "output = pathlib.Path(sys.argv[sys.argv.index('--outdir') + 1])\n"
        "docx = pathlib.Path(sys.argv[-1])\n"
        "document = pymupdf.open()\n"
        f"for index in range({pages}):\n"
        f" page = document.new_page(); page.insert_text((72, 72), {text!r})\n"
        "document.save(output / (docx.stem + '.pdf'))\n"
    )
    script.chmod(0o755)
    return str(script)


def test_full_build_outputs_paired_files_and_hashes(project, tmp_path):
    root, profile = project
    result = build(profile, root / "dist", soffice=fake_converter(tmp_path))
    assert result.docx.is_file() and result.pdf.is_file()
    metadata = json.loads(result.metadata.read_text())
    assert metadata["pages"] == 1
    assert metadata["templater_version"] == __version__
    assert metadata["libreoffice_version"] == "LibreOffice test"
    assert (
        metadata["outputs"][result.pdf.name] == hashlib.sha256(result.pdf.read_bytes()).hexdigest()
    )
    assert "content/engineer.md" in metadata["inputs"]


def test_docx_only_does_not_require_libreoffice(project):
    root, profile = project
    result = build(profile, root / "dist", docx_only=True, soffice="/does/not/exist")
    assert result.docx.is_file()
    assert result.pdf is None


def test_qr_code_is_recorded_as_a_hashed_input(sample_profile, sample_image, tmp_path):
    sample_profile.write_text(sample_profile.read_text() + "qr_code: sample-qr.png\n")
    result = build(sample_profile, tmp_path / "output", docx_only=True)
    metadata = json.loads(result.metadata.read_text())
    assert (
        metadata["inputs"]["sample-qr.png"] == hashlib.sha256(sample_image.read_bytes()).hexdigest()
    )


def test_docx_only_removes_the_previous_same_name_pdf(project, tmp_path):
    root, profile = project
    previous = build(profile, root / "dist", soffice=fake_converter(tmp_path))
    result = build(profile, root / "dist", docx_only=True)
    assert result.docx.is_file()
    assert not previous.pdf.exists()


def test_publication_destination_directory_cannot_replace_successful_outputs(project, tmp_path):
    root, profile = project
    output = root / "dist"
    output.mkdir()
    (output / "Resume.docx").write_bytes(b"previous DOCX")
    (output / "Resume.pdf").write_bytes(b"previous PDF")
    (output / "Resume.build.json").mkdir()
    with pytest.raises((BuildError, OSError)):
        build(profile, output, soffice=fake_converter(tmp_path))
    assert (output / "Resume.docx").read_bytes() == b"previous DOCX"
    assert (output / "Resume.pdf").read_bytes() == b"previous PDF"


def test_publication_rolls_back_if_a_later_file_cannot_be_replaced(project, tmp_path, monkeypatch):
    root, profile = project
    output = root / "dist"
    output.mkdir()
    original_files = {
        "Resume.docx": b"old DOCX",
        "Resume.pdf": b"old PDF",
        "Resume.build.json": b"old metadata",
    }
    for name, content in original_files.items():
        (output / name).write_bytes(content)
    original = Path.replace

    def fail_manifest(self, destination):
        if Path(destination) == output / "Resume.build.json":
            raise PermissionError("Simulated late publication failure")
        return original(self, destination)

    monkeypatch.setattr(Path, "replace", fail_manifest)
    with pytest.raises((BuildError, OSError)):
        build(profile, output, soffice=fake_converter(tmp_path))
    for name, content in original_files.items():
        assert (output / name).read_bytes() == content


def test_same_name_build_lock_prevents_competing_writers(project, tmp_path):
    root, profile = project
    output = root / "dist"
    output.mkdir()
    lock = output / ".Resume.lock"
    lock.mkdir()
    with pytest.raises(BuildError, match="already.*progress"):
        build(profile, output, soffice=fake_converter(tmp_path))
    assert lock.exists()
    assert not (output / "Resume.pdf").exists()


def test_missing_libreoffice_has_install_guidance(project):
    root, profile = project
    with pytest.raises(BuildError, match="LibreOffice"):
        build(profile, root / "dist", soffice="/does/not/exist")


@pytest.mark.parametrize("converter_options", [{"fail": True}, {"no_output": True}])
def test_conversion_failure_never_accepts_or_replaces_stale_outputs(
    project, tmp_path, converter_options
):
    root, profile = project
    output = root / "dist"
    output.mkdir()
    stale = output / "Resume.pdf"
    stale.write_bytes(b"old PDF")
    with pytest.raises(BuildError):
        build(profile, output, soffice=fake_converter(tmp_path, **converter_options))
    assert stale.read_bytes() == b"old PDF"
    assert not (output / "Resume.docx").exists()


def test_page_overflow_is_reported_and_not_published(project, tmp_path):
    root, profile = project
    profile.write_text(profile.read_text() + "max_pages: 1\n")
    with pytest.raises(BuildError, match="2 pages.*limit.*1"):
        build(profile, root / "dist", soffice=fake_converter(tmp_path, pages=2))
    assert not (root / "dist" / "Resume.pdf").exists()


def test_pdf_missing_content_is_rejected(project, tmp_path):
    root, profile = project
    with pytest.raises(BuildError, match="missing.*Built reliable systems"):
        build(profile, root / "dist", soffice=fake_converter(tmp_path, text="Test Person"))


def test_converter_timeout_becomes_actionable_error(project, tmp_path, monkeypatch):
    import subprocess

    from resume_templater import build as build_module

    converter = fake_converter(tmp_path)
    original = build_module.subprocess.run

    def timed_out(command, **kwargs):
        if "--convert-to" in command:
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        return original(command, **kwargs)

    monkeypatch.setattr(build_module.subprocess, "run", timed_out)
    root, profile = project
    with pytest.raises(BuildError, match="timed out"):
        build(profile, root / "dist", soffice=converter)
