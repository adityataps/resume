"""Regenerate the editable Word template; normal builds use the saved DOCX."""

from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


def field(paragraph, instruction):
    element = OxmlElement("w:fldSimple")
    element.set(qn("w:instr"), instruction)
    paragraph._p.append(element)


def create_template(destination: Path):
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.top_margin, section.bottom_margin = Inches(1.3), Inches(0.5)
    section.left_margin = section.right_margin = Inches(0.5)
    section.header_distance, section.footer_distance = Inches(0.4), Inches(0.25)

    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Carlito", Pt(10)
    normal.font.color.rgb = RGBColor(0, 0, 0)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.0
    normal.paragraph_format.widow_control = True

    def style(name, *, size=10, bold=False, italic=False, before=0, keep=False):
        value = document.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        value.base_style = normal
        value.font.name, value.font.size = "Carlito", Pt(size)
        value.font.bold, value.font.italic = bold, italic
        value.font.color.rgb = RGBColor(0, 0, 0)
        value.paragraph_format.space_before = Pt(before)
        value.paragraph_format.keep_with_next = keep
        value.paragraph_format.tab_stops.add_tab_stop(Inches(7.5), WD_TAB_ALIGNMENT.RIGHT)
        return value

    heading = style("Resume Section", size=12, bold=True, before=8, keep=True)
    heading.font.small_caps = True
    borders = OxmlElement("w:pBdr")
    border = OxmlElement("w:bottom")
    for name, value in {"val": "single", "sz": "10", "space": "1", "color": "000000"}.items():
        border.set(qn(f"w:{name}"), value)
    borders.append(border)
    heading.element.get_or_add_pPr().append(borders)
    first_heading = style("Resume Section First", size=12, bold=True, keep=True)
    first_heading.base_style = heading
    page_heading = style("Resume Section New Page", size=12, bold=True, keep=True)
    page_heading.base_style = heading
    page_heading.paragraph_format.page_break_before = True
    role_style = style("Resume Role", bold=True, before=9, keep=True)
    role_first_style = document.styles.add_style("Resume Role First", WD_STYLE_TYPE.PARAGRAPH)
    role_first_style.base_style = role_style
    role_first_style.paragraph_format.space_before = Pt(4)
    style("Resume Subtitle", bold=True, italic=True, keep=True)
    style("Resume Paragraph", before=3)
    bullet = style("Resume Bullet", before=4)
    bullet.paragraph_format.left_indent = Inches(0.25)
    bullet.paragraph_format.first_line_indent = Inches(-0.25)
    bullet.paragraph_format.tab_stops.add_tab_stop(Inches(0.25))
    bullet.paragraph_format.keep_together = True

    # Define real Word numbering, rather than a printed bullet glyph in the text.
    numbering = document.part.numbering_part.element
    existing = [int(x.get(qn("w:abstractNumId"))) for x in numbering.findall(qn("w:abstractNum"))]
    abstract_id = max(existing, default=-1) + 1
    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), str(abstract_id))
    level = OxmlElement("w:lvl")
    level.set(qn("w:ilvl"), "0")
    for tag, value in [("start", "1"), ("numFmt", "bullet"), ("lvlText", "•"), ("lvlJc", "left")]:
        child = OxmlElement(f"w:{tag}")
        child.set(qn("w:val"), value)
        level.append(child)
    list_properties = OxmlElement("w:pPr")
    tabs = OxmlElement("w:tabs")
    tab = OxmlElement("w:tab")
    tab.set(qn("w:val"), "num")
    tab.set(qn("w:pos"), "360")
    tabs.append(tab)
    list_properties.append(tabs)
    indent = OxmlElement("w:ind")
    indent.set(qn("w:left"), "360")
    indent.set(qn("w:hanging"), "360")
    list_properties.append(indent)
    level.append(list_properties)
    abstract.append(level)
    numbering.append(abstract)
    num_id = numbering.add_num(abstract_id).numId

    # RichText uses named character styles, so typography remains editable in Word.
    for name, font in [("Resume Body Text", "Carlito"), ("Resume Code", "Courier New")]:
        value = document.styles.add_style(name, WD_STYLE_TYPE.CHARACTER)
        value.font.name, value.font.size = font, Pt(10)
        value.font.color.rgb = RGBColor(0, 0, 0)

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.LEFT
    header.paragraph_format.space_after = Pt(4)
    name = header.add_run("{{ person.name }}")
    name.font.name, name.font.size, name.font.bold = "Carlito", Pt(32), True
    name.font.small_caps = True
    contact = section.header.add_paragraph("{{r person.contact }}")
    contact.alignment = WD_ALIGN_PARAGRAPH.LEFT
    contact.paragraph_format.space_after = Pt(0)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.add_run("Page ")
    field(footer, "PAGE")
    footer.add_run(" of ")
    field(footer, "NUMPAGES")
    for run in footer.runs:
        run.font.size = Pt(8)

    # Word's separate-first-page switch applies to both header and footer.
    section.different_first_page_header_footer = True
    for source, target in [
        (section.header, section.first_page_header),
        (section.footer, section.first_page_footer),
    ]:
        target._element[:] = [deepcopy(child) for child in source._element]
    section.first_page_header.paragraphs[0].add_run("{{ qr_code }}")

    def control(text):
        document.add_paragraph(text)

    control("{%p for section in sections %}")
    control("{%p if section.page_break_before %}")
    document.add_paragraph("{{ section.title }}", "Resume Section New Page")
    control("{%p elif loop.first %}")
    document.add_paragraph("{{ section.title }}", "Resume Section First")
    control("{%p else %}")
    document.add_paragraph("{{ section.title }}", "Resume Section")
    control("{%p endif %}")
    control("{%p for entry in section.entries %}")
    control("{%p if entry.title and loop.first %}")
    role_first = document.add_paragraph("{{ entry.title }}", "Resume Role First")
    date = role_first.add_run("\t{{ entry.dates }}")
    date.italic = True
    control("{%p elif entry.title %}")
    role = document.add_paragraph("{{ entry.title }}", "Resume Role")
    date = role.add_run("\t{{ entry.dates }}")
    date.italic = True
    control("{%p endif %}")
    control("{%p if entry.subtitle %}")
    document.add_paragraph("{{ entry.subtitle }}", "Resume Subtitle")
    control("{%p endif %}")
    control("{%p for block in entry.blocks %}")
    control("{%p if block.bullet %}")
    paragraph = document.add_paragraph("{{r block.text }}", "Resume Bullet")
    number = paragraph._p.get_or_add_pPr().get_or_add_numPr()
    number.get_or_add_ilvl().val = 0
    number.get_or_add_numId().val = num_id
    control("{%p else %}")
    document.add_paragraph("{{r block.text }}", "Resume Paragraph")
    control("{%p endif %}")
    control("{%p endfor %}")
    control("{%p endfor %}")
    control("{%p endfor %}")
    document.core_properties.author = ""
    document.core_properties.last_modified_by = ""
    document.core_properties.title = "Resume template"
    destination.parent.mkdir(parents=True, exist_ok=True)
    document.save(destination)


if __name__ == "__main__":
    create_template(Path(__file__).resolve().parents[1] / "templates/classic.docx")
