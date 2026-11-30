from pathlib import Path
from zipfile import ZipFile

import pytest
from docx import Document
from lxml import etree

from resume_templater.content import load_entries, load_profile, selected_sections
from resume_templater.render import render_docx
from scripts.create_template import create_template

ROOT = Path(__file__).resolve().parents[1]
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def render_example(tmp_path, template_path=None):
    if template_path is None:
        template_path = tmp_path / "template.docx"
        create_template(template_path)
    content = tmp_path / "content"
    content.mkdir()
    (content / "entry.md").write_text(
        "---\nid: selected\ntitle: Engineer & Researcher\nsubtitle: Example <Lab>\n"
        "dates: 2026 – Present\n---\n"
        "A plain paragraph.\n\n- Built **bold and *italic*** systems & [links](https://example.com/body).\n"
        "- Used `code` and Unicode → café.\n"
        "\n***Coursework:*** Study.\n"
    )
    (content / "unused.md").write_text("---\nid: unused\n---\nUnselected content.\n")
    profile_path = tmp_path / "profile.yaml"
    profile_path.write_text(
        f"schema_version: 1\ntemplate: {template_path}\n"
        "content_dir: content\noutput_name: Test\nperson:\n  name: A & B\n"
        "  contact: '[site](https://example.com/header) | me@example.com'\n"
        "sections:\n  - title: Experience\n    entries: [selected]\n"
    )
    profile = load_profile(profile_path)
    output = tmp_path / "output.docx"
    render_docx(profile, load_entries(content), output)
    return output


def test_docx_text_formatting_and_real_bullets(tmp_path):
    output = render_example(tmp_path)
    document = Document(output)
    text = "\n".join(p.text for p in document.paragraphs)
    assert "Engineer & Researcher" in text
    assert "Example <Lab>" in text
    assert "Built bold and italic systems & links." in text
    assert "Unicode → café" in text
    assert "Coursework: Study." in text and "*" not in text
    assert "Unselected" not in text
    assert "{{" not in text and "{%" not in text
    runs = [run for para in document.paragraphs for run in para.runs]
    assert any(run.text == "bold and " and run.bold for run in runs)
    assert any(run.text == "italic" and run.bold and run.italic for run in runs)
    with ZipFile(output) as package:
        root = etree.fromstring(package.read("word/document.xml"))
        assert len(root.findall(".//w:numPr", NS)) == 2


def test_hyperlinks_have_relationships_in_their_own_document_parts(tmp_path):
    output = render_example(tmp_path)
    with ZipFile(output) as package:
        assert b"https://example.com/body" in package.read("word/_rels/document.xml.rels")
        headers = [name for name in package.namelist() if name.startswith("word/header")]
        assert headers
        assert b"A &amp; B" in package.read(headers[0])
        header_rels = package.read("word/_rels/header1.xml.rels")
        assert b"https://example.com/header" in header_rels
        assert b"{{" not in package.read(headers[0])


def test_contact_links_can_move_to_body_and_first_page_header(tmp_path):
    original_template = tmp_path / "original.docx"
    create_template(original_template)
    template = Document(original_template)
    template.sections[0].header.paragraphs[1].text = ""
    template.add_paragraph("{{r person.contact }}")
    template.sections[0].different_first_page_header_footer = True
    template.sections[0].first_page_header.paragraphs[0].text = "{{r person.contact }}"
    path = tmp_path / "custom.docx"
    template.save(path)
    output = render_example(tmp_path, path)
    document = Document(output)
    for part in [document.part, document.sections[0].first_page_header.part]:
        links = part.element.findall(".//w:hyperlink", NS)
        targets = [
            part.rels[
                link.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
            ].target_ref
            for link in links
        ]
        assert "https://example.com/header" in targets


@pytest.mark.parametrize("profile_name", ["default", "full"])
def test_editable_profiles_render_selected_content(tmp_path, profile_name):
    profile = load_profile(ROOT / f"profiles/{profile_name}.yaml")
    entries = load_entries(profile.content_dir)
    output = tmp_path / "resume.docx"
    render_docx(profile, entries, output)
    document = Document(output)
    text = "\n".join(p.text for p in document.paragraphs)
    for section in selected_sections(profile, entries):
        assert section.title in text
        for entry in section.entries:
            if entry.title:
                assert entry.title in text
