import hashlib
import json
import sys
from pathlib import Path

import pytest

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
    assert metadata["templater_version"] == "0.1.0"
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
