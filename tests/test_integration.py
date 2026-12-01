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
        assert (
            abs(
                document[0].search_for("Experience")[0].y0
                - document[1].search_for("Education")[0].y0
            )
            < 1
        ), "First-page and new-page section headings should start at the same height"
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
def test_qr_code_appears_at_top_right_of_every_pdf_page(tmp_path, sample_profile, sample_image):
    before = build(sample_profile, tmp_path / "before", soffice=OFFICE)
    sample_profile.write_text(sample_profile.read_text() + "qr_code: sample-qr.png\n")
    after = build(sample_profile, tmp_path / "after", soffice=OFFICE)
    with pymupdf.open(before.pdf) as original, pymupdf.open(after.pdf) as document:
        assert len(document) == 2
        for index, page in enumerate(document):
            assert page.get_text() == original[index].get_text()
            assert page.get_text("words") == original[index].get_text("words")
            assert [(link["uri"], link["from"]) for link in page.get_links()] == [
                (link["uri"], link["from"]) for link in original[index].get_links()
            ]
            assert page.search_for(f"Page {index + 1} of 2")
            assert abs(page.search_for("Test Person")[0].x0 - 36) < 1
            assert abs(page.search_for("site")[0].x0 - 36) < 1
            images = page.get_image_info()
            assert len(images) == 1
            box = pymupdf.Rect(images[0]["bbox"])
            assert 500 < box.x0 < 520 and 570 < box.x1 < 580
            assert 24 < box.y0 < 27 and 88 < box.y1 < 92
            # LibreOffice insets the bitmap by the 0.75-point picture outline.
            assert abs(box.width - 63.3) < 1
            borders = [
                drawing
                for drawing in page.get_drawings()
                if drawing["color"] == (0, 0, 0)
                and drawing["rect"].x0 > 500
                and drawing["rect"].y1 < 100
            ]
            assert len(borders) == 4
            assert all(abs(border["width"] - 0.75) < 0.02 for border in borders)
            border_box = pymupdf.Rect(
                min(border["rect"].x0 for border in borders),
                min(border["rect"].y0 for border in borders),
                max(border["rect"].x1 for border in borders),
                max(border["rect"].y1 for border in borders),
            )
            assert border_box.contains(box)
            assert abs(border_box.width - 64.8) < 1
            assert abs(border_box.height - 64.8) < 1
            for block in page.get_text("blocks"):
                assert not box.intersects(pymupdf.Rect(block[:4]))


@pytest.mark.integration
@pytest.mark.skipif(OFFICE is None, reason="LibreOffice is not installed")
@pytest.mark.parametrize("profile_name", ["default", "full"])
def test_real_editable_profiles_build(tmp_path, profile_name):
    result = build(ROOT / f"profiles/{profile_name}.yaml", tmp_path, soffice=OFFICE)
    assert result.pages >= 1


@pytest.mark.integration
@pytest.mark.skipif(OFFICE is None, reason="LibreOffice is not installed")
def test_a_paragraph_can_continue_across_a_page_below_repeating_qr_headers(tmp_path):
    content = tmp_path / "content"
    content.mkdir()
    paragraph = " ".join(f"word{index}" for index in range(1600))
    (content / "long.md").write_text(f"---\nid: long\n---\n\n{paragraph}\n")
    profile = tmp_path / "profile.yaml"
    profile.write_text(
        f"schema_version: 1\ntemplate: {ROOT / 'templates/classic.docx'}\n"
        f"qr_code: {ROOT / 'assets/website-qr.png'}\n"
        "content_dir: content\noutput_name: Long\nperson:\n  name: Test Person\n"
        "  contact: test@example.com\nsections:\n  - title: Experience\n    entries: [long]\n"
    )
    result = build(profile, tmp_path / "output", soffice=OFFICE)
    assert result.pages >= 2
    with pymupdf.open(result.pdf) as document:
        for page in document:
            images = page.get_image_info()
            assert len(images) == 1
            image_box = pymupdf.Rect(images[0]["bbox"])
            for block in page.get_text("blocks"):
                assert not image_box.intersects(pymupdf.Rect(block[:4]))
