"""Exercise the real converter when installed, including rendered list layout."""

import shutil
from pathlib import Path

import pymupdf
import pytest

from resume_templater.build import build

ROOT = Path(__file__).resolve().parents[1]
LOCAL_OFFICE = ROOT / ".tools/LibreOffice.app/Contents/MacOS/soffice"
OFFICE = shutil.which("soffice") or (str(LOCAL_OFFICE) if LOCAL_OFFICE.exists() else None)


@pytest.mark.integration
@pytest.mark.skipif(OFFICE is None, reason="LibreOffice is not installed")
def test_real_document_has_aligned_bullets_repeating_header_and_two_pages(tmp_path, sample_profile):
    result = build(sample_profile, tmp_path / "output", soffice=OFFICE)
    with pymupdf.open(result.pdf) as document:
        assert len(document) == 2
        for page in document:
            assert page.search_for("Test Person")
            assert page.search_for(f"Page {page.number + 1} of 2")
        page = document[0]
        starts = [
            page.search_for(word)[0].x0
            for word in ["Build reliable", "Ship repeatable", "Document team"]
        ]
        assert max(starts) - min(starts) < 2, "List text must share one left indent"
        assert 50 < starts[0] < 60, "List text should start a quarter inch inside the body margin"
        assert len(page.get_links()) >= 2


@pytest.mark.integration
@pytest.mark.skipif(OFFICE is None, reason="LibreOffice is not installed")
@pytest.mark.parametrize("profile_name", ["default", "full"])
def test_real_editable_profiles_build(tmp_path, profile_name):
    result = build(ROOT / f"profiles/{profile_name}.yaml", tmp_path, soffice=OFFICE)
    assert result.pages >= 1


@pytest.mark.integration
@pytest.mark.skipif(OFFICE is None, reason="LibreOffice is not installed")
def test_a_paragraph_can_continue_across_a_page_with_repeating_headers(tmp_path):
    content = tmp_path / "content"
    content.mkdir()
    paragraph = " ".join(f"word{index}" for index in range(1600))
    (content / "long.md").write_text(f"---\nid: long\n---\n\n{paragraph}\n")
    profile = tmp_path / "profile.yaml"
    profile.write_text(
        f"schema_version: 1\ntemplate: {ROOT / 'templates/classic.docx'}\n"
        "content_dir: content\noutput_name: Long\nperson:\n  name: Test Person\n"
        "  contact: test@example.com\nsections:\n  - title: Experience\n    entries: [long]\n"
    )
    result = build(profile, tmp_path / "output", soffice=OFFICE)
    assert result.pages >= 2
