"""Controlled input for behavior tests; the user's resume remains freely editable."""

from pathlib import Path

import pytest
import yaml

from scripts.create_template import create_template


@pytest.fixture
def sample_profile(tmp_path: Path) -> Path:
    content = tmp_path / "content"
    content.mkdir()
    (content / "engineer.md").write_text(
        "---\nid: engineer\ntitle: Engineer\nsubtitle: Example Company\ndates: 2026 – Present\n"
        "---\n\n- Build **reliable systems** for the team.\n"
        "- Ship repeatable releases with clear documentation.\n"
        "- Document team workflows and operational decisions.\n"
    )
    (content / "education.md").write_text("---\nid: education\n---\nStudied computer science.\n")
    template = tmp_path / "template.docx"
    create_template(template)
    profile = tmp_path / "profile.yaml"
    profile.write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "template": "template.docx",
                "content_dir": "content",
                "output_name": "Sample",
                "max_pages": 2,
                "person": {
                    "name": "Test Person",
                    "contact": "[site](https://example.com) | [email](mailto:test@example.com)",
                },
                "sections": [
                    {"title": "Experience", "entries": ["engineer"]},
                    {"title": "Education", "entries": ["education"], "page_break_before": True},
                ],
            },
            sort_keys=False,
        )
    )
    return profile
