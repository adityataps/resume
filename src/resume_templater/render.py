"""Render parsed content into an editable Word template."""

from copy import deepcopy
from pathlib import Path
from zipfile import BadZipFile

from docx.image.exceptions import (
    InvalidImageStreamError,
    UnexpectedEndOfFileError,
    UnrecognizedImageError,
)
from docx.image.image import Image
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.part import XmlPart
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from docxtpl import DocxTemplate, InlineImage, RichText
from jinja2 import Environment, StrictUndefined, TemplateError
from lxml.etree import XMLSyntaxError

from .content import ContentError, Entry, Profile, parse_inline, selected_sections


def _qr_image(template: DocxTemplate, path: Path) -> InlineImage:
    try:
        image = Image.from_file(str(path))
    except (
        OSError,
        UnrecognizedImageError,
        InvalidImageStreamError,
        UnexpectedEndOfFileError,
    ) as exc:
        raise ContentError(f"Cannot read qr_code image: {path}") from exc
    if image.px_width != image.px_height:
        raise ContentError(f"qr_code image must be square, including its white border: {path}")
    return InlineImage(template, str(path), width=Inches(0.9), height=Inches(0.9))


def _position_qr_code(document, image_bytes: bytes) -> None:
    """Outline and float the QR in both headers without altering paragraph geometry."""
    section = document.sections[0]
    references = section._sectPr.xpath('./w:headerReference[@w:type="first"]')
    if not section.different_first_page_header_footer or not references:
        raise ContentError("qr_code requires a separate first-page header")
    # docxtpl replaces header parts; python-docx's related_parts cache can be stale.
    header = document.part.rels[references[0].get(qn("r:id"))].target_part
    matches = []
    for inline in header.element.xpath(".//wp:inline"):
        blips = inline.xpath(".//a:blip")
        if blips and header.rels[blips[0].get(qn("r:embed"))].target_part.blob == image_bytes:
            matches.append(inline)
    image_count = 0
    for part in document.part.package.parts:
        if isinstance(part, XmlPart):
            for blip in part.element.iter(qn("a:blip")):
                relation = part.rels.get(blip.get(qn("r:embed")))
                if (
                    relation is not None
                    and not relation.is_external
                    and relation.target_part.blob == image_bytes
                ):
                    image_count += 1
    if len(matches) != 1 or image_count != 1:
        raise ContentError(
            "qr_code requires exactly one {{ qr_code }} placeholder in a separate first-page header"
        )
    inline = matches[0]
    outline = OxmlElement("a:ln")
    outline.set("w", str(Pt(0.75)))
    fill = OxmlElement("a:solidFill")
    color = OxmlElement("a:srgbClr")
    color.set("val", "000000")
    fill.append(color)
    outline.append(fill)
    inline.xpath(".//pic:spPr")[0].append(outline)
    anchor = OxmlElement("wp:anchor")
    for name, value in {
        "distT": "0",
        "distB": "0",
        "distL": "0",
        "distR": "0",
        "simplePos": "0",
        "relativeHeight": "251658240",
        "behindDoc": "0",
        "locked": "0",
        "layoutInCell": "1",
        "allowOverlap": "1",
    }.items():
        anchor.set(name, value)
    position = OxmlElement("wp:simplePos")
    position.set("x", "0")
    position.set("y", "0")
    anchor.append(position)
    horizontal = OxmlElement("wp:positionH")
    horizontal.set("relativeFrom", "margin")
    alignment = OxmlElement("wp:align")
    alignment.text = "right"
    horizontal.append(alignment)
    anchor.append(horizontal)
    vertical = OxmlElement("wp:positionV")
    vertical.set("relativeFrom", "page")
    offset = OxmlElement("wp:posOffset")
    offset.text = str(Inches(0.35))
    vertical.append(offset)
    anchor.append(vertical)
    for child in list(inline):
        if child.tag == qn("wp:docPr"):
            anchor.append(OxmlElement("wp:wrapNone"))
            child.set("descr", "Portfolio QR code")
        anchor.append(child)
    inline.getparent().replace(inline, anchor)

    references = section._sectPr.xpath('./w:headerReference[@w:type="default"]')
    repeating_header = (
        document.part.rels[references[0].get(qn("r:id"))].target_part
        if references
        else section.header.part
    )
    repeated = deepcopy(anchor)
    blip = repeated.xpath(".//a:blip")[0]
    image_part = header.rels[blip.get(qn("r:embed"))].target_part
    blip.set(qn("r:embed"), repeating_header.relate_to(image_part, RT.IMAGE))
    drawing_id = (
        max(
            int(element.get("id"))
            for part in document.part.package.parts
            if isinstance(part, XmlPart)
            for element in part.element.iter(qn("wp:docPr"))
        )
        + 1
    )
    repeated.xpath("./wp:docPr")[0].set("id", str(drawing_id))
    drawing = OxmlElement("w:drawing")
    drawing.append(repeated)
    run = OxmlElement("w:r")
    run.append(drawing)
    repeating_header.element.xpath("./w:p")[0].append(run)


def _rich_text(tokens, url_id) -> RichText:
    result = RichText()
    bold = italic = 0
    link = None
    for token in tokens:
        if token.type == "strong_open":
            bold += 1
        elif token.type == "strong_close":
            bold -= 1
        elif token.type == "em_open":
            italic += 1
        elif token.type == "em_close":
            italic -= 1
        elif token.type == "link_open":
            link = url_id(token.attrGet("href"))
        elif token.type == "link_close":
            link = None
        else:
            text = {"softbreak": " ", "hardbreak": "\n"}.get(token.type, token.content)
            result.add(
                text,
                style="ResumeCode" if token.type == "code_inline" else "ResumeBodyText",
                bold=bool(bold),
                italic=bool(italic),
                url_id=link,
            )
    return result


def render_docx(profile: Profile, entries: dict[str, Entry], destination: Path) -> None:
    sections = selected_sections(profile, entries)
    if not profile.template.is_file():
        raise ContentError(f"Word template does not exist: {profile.template}")
    try:
        template = DocxTemplate(profile.template)
        template.init_docx()
        links = {}

        def url_id(url):
            # Resolve after rendering, when each hyperlink's actual Word part is known.
            identifier = f"resumeTemplaterLink{len(links) + 1}"
            links[identifier] = url
            return identifier

        context = {
            "qr_code": _qr_image(template, profile.qr_code) if profile.qr_code else "",
            "person": {
                "name": profile.person.name,
                "contact": _rich_text(parse_inline(profile.person.contact), url_id),
            },
            "sections": [
                {
                    "title": section.title,
                    "page_break_before": section.page_break_before,
                    "entries": [
                        {
                            "title": entry.title,
                            "subtitle": entry.subtitle,
                            "dates": entry.dates,
                            "blocks": [
                                {
                                    "bullet": block.bullet,
                                    "text": _rich_text(block.tokens, url_id),
                                }
                                for block in entry.blocks
                            ],
                        }
                        for entry in section.entries
                    ],
                }
                for section in sections
            ],
        }
        template.render(context, jinja_env=Environment(undefined=StrictUndefined), autoescape=True)
        if profile.qr_code is not None:
            _position_qr_code(template.docx, profile.qr_code.read_bytes())
        for part in template.docx.part.package.parts:
            if isinstance(part, XmlPart):
                for link in part.element.iter(qn("w:hyperlink")):
                    target = links.get(link.get(qn("r:id")))
                    if target is not None:
                        link.set(qn("r:id"), part.relate_to(target, RT.HYPERLINK, is_external=True))
        template.docx.core_properties.title = f"Resume – {profile.person.name}"
        template.docx.core_properties.author = profile.person.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        template.save(destination)
    except (OSError, BadZipFile, TemplateError, XMLSyntaxError) as exc:
        raise ContentError(f"Cannot render Word template {profile.template}: {exc}") from exc
