from pathlib import Path

import pytest

from resume_templater.content import (
    ContentError,
    load_entries,
    load_profile,
    selected_sections,
)


def write_entry(directory: Path, entry_id="engineer", body="- Built **reliable** systems."):
    directory.mkdir(exist_ok=True)
    path = directory / f"{entry_id}.md"
    path.write_text(
        f"---\nid: {entry_id}\ntitle: Engineer\ndates: April 2026 – Present\n---\n\n{body}\n"
    )
    return path


def write_profile(directory: Path, entries="[engineer]", extra=""):
    path = directory / "profiles" / "default.yaml"
    path.parent.mkdir(exist_ok=True)
    path.write_text(
        "schema_version: 1\ntemplate: ../templates/classic.docx\n"
        "content_dir: ../content\noutput_name: My_Resume\n"
        "person:\n  name: Test Person\n  contact: '[example](https://example.com)'\n"
        f"sections:\n  - title: Experience\n    entries: {entries}\n{extra}"
    )
    return path


def test_profile_paths_are_relative_to_profile(tmp_path):
    profile = load_profile(write_profile(tmp_path))
    assert profile.content_dir == tmp_path / "content"
    assert profile.template == tmp_path / "templates" / "classic.docx"
    assert profile.output_name == "My_Resume"


def test_qr_code_is_optional_and_resolves_relative_to_profile(tmp_path, sample_image):
    assert load_profile(write_profile(tmp_path)).qr_code is None
    profile = load_profile(write_profile(tmp_path, extra="qr_code: ../sample-qr.png\n"))
    assert profile.qr_code == sample_image


@pytest.mark.parametrize("value", ["missing.png", "true", "[]", "''"])
def test_invalid_qr_code_path_is_actionable(tmp_path, value):
    with pytest.raises(ContentError, match="qr_code"):
        load_profile(write_profile(tmp_path, extra=f"qr_code: {value}\n"))


def test_selection_preserves_order_and_omits_unselected_entries(tmp_path):
    content = tmp_path / "content"
    for name in ["first", "second", "unused"]:
        write_entry(content, name)
    profile = load_profile(write_profile(tmp_path, "[second, first]"))
    sections = selected_sections(profile, load_entries(content))
    assert [entry.id for entry in sections[0].entries] == ["second", "first"]


def test_missing_entry_is_actionable(tmp_path):
    profile = load_profile(write_profile(tmp_path, "[missing]"))
    with pytest.raises(ContentError, match="missing"):
        selected_sections(profile, {})


def test_duplicate_ids_are_rejected(tmp_path):
    write_entry(tmp_path, "engineer")
    (tmp_path / "duplicate.md").write_text((tmp_path / "engineer.md").read_text())
    with pytest.raises(ContentError, match="Duplicate entry ID"):
        load_entries(tmp_path)


def test_dates_need_a_title_so_they_cannot_be_silently_dropped(tmp_path):
    (tmp_path / "bad.md").write_text("---\nid: bad\ndates: April 2026\n---\nBody.\n")
    with pytest.raises(ContentError, match="dates requires a title"):
        load_entries(tmp_path)


def test_entries_cannot_be_accidentally_selected_in_two_sections(tmp_path):
    path = write_profile(tmp_path)
    path.write_text(path.read_text() + "  - title: Also Experience\n    entries: [engineer]\n")
    with pytest.raises(ContentError, match="engineer.*Experience.*Also Experience"):
        load_profile(path)


def test_markdown_preserves_inline_tokens_and_block_kinds(tmp_path):
    write_entry(
        tmp_path, body="Plain & readable.\n\n- **Bold and *italic*** [link](https://example.com)"
    )
    blocks = load_entries(tmp_path)["engineer"].blocks
    assert [block.bullet for block in blocks] == [False, True]
    assert any(token.type == "strong_open" for token in blocks[1].tokens)
    assert any(token.type == "link_open" for token in blocks[1].tokens)


@pytest.mark.parametrize(
    "body",
    [
        "# Unexpected heading",
        "- Parent\n  - Nested",
        "![alt](photo.png)",
        "<div>HTML</div>",
        "1. Ordered",
        "| Name | Skill |\n| --- | --- |\n| Example | Python |",
    ],
)
def test_unsupported_markdown_fails_without_silently_dropping_content(tmp_path, body):
    write_entry(tmp_path, body=body)
    with pytest.raises(ContentError, match="Unsupported Markdown"):
        load_entries(tmp_path)


@pytest.mark.parametrize(
    "text",
    [
        "No front matter",
        "---\nid: engineer",
        "---\n- list\n---\nText",
        "---\nid: first\nid: second\n---\nText",
    ],
)
def test_bad_front_matter_is_rejected(tmp_path, text):
    (tmp_path / "bad.md").write_text(text)
    with pytest.raises(ContentError):
        load_entries(tmp_path)


@pytest.mark.parametrize(
    "extra", ["max_pages: 0\n", "max_pages: true\n", "unknown: typo\n", "output_name: ../escape\n"]
)
def test_invalid_profile_values_are_rejected(tmp_path, extra):
    with pytest.raises(ContentError):
        load_profile(write_profile(tmp_path, extra=extra))
