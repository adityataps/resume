from pathlib import Path
from zipfile import ZipFile

from docx import Document
from lxml import etree

from resume_templater.content import load_entries, load_profile
from resume_templater.render import render_docx

ROOT = Path(__file__).resolve().parents[1]
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def render_example(tmp_path):
    content = tmp_path / "content"
    content.mkdir()
    (content / "entry.md").write_text(
        "---\nid: selected\ntitle: Engineer & Researcher\nsubtitle: Example <Lab>\n"
        "dates: 2026 – Present\n---\n"
        "A plain paragraph.\n\n- Built **bold and *italic*** systems & [links](https://example.com/body).\n"
        "- Used `code` and Unicode → café.\n"
    )
    (content / "unused.md").write_text("---\nid: unused\n---\nUnselected content.\n")
    profile_path = tmp_path / "profile.yaml"
    profile_path.write_text(
        f"schema_version: 1\ntemplate: {ROOT / 'templates/classic.docx'}\n"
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


def test_default_profile_renders_imported_content_without_scratch_duplicates(tmp_path):
    profile = load_profile(ROOT / "profiles/default.yaml")
    output = tmp_path / "resume.docx"
    render_docx(profile, load_entries(profile.content_dir), output)
    document = Document(output)
    text = "\n".join(p.text for p in document.paragraphs)
    assert "Senior AI Platform Engineer" in text
    assert text.count("Apptega | Atlanta, GA") == 1
    assert "HomeLab:" in text
    assert "Clanker Gauntlet:" not in text
    assert "Research Experience" in text
    assert "*" not in text, "Imported formatting must not leak Markdown delimiters"
