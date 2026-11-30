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
def test_real_resume_has_aligned_bullets_repeating_header_and_two_pages(tmp_path):
    result = build(ROOT / "profiles/default.yaml", tmp_path, soffice=OFFICE)
    with pymupdf.open(result.pdf) as document:
        assert len(document) == 2
        for page in document:
            assert page.search_for("Aditya Tapshalkar")
            assert page.search_for(f"Page {page.number + 1} of 2")
        page = document[0]
        starts = [
            page.search_for(word)[0].x0
            for word in ["Engineer features", "Drive data", "Productionized 3+"]
        ]
        assert max(starts) - min(starts) < 2, "List text must share one left indent"
        assert 50 < starts[0] < 60, "List text should start a quarter inch inside the body margin"
        assert len(page.get_links()) >= 2
