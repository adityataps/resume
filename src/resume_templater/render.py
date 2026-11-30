"""Render parsed content into an editable Word template."""

from pathlib import Path
from zipfile import BadZipFile

from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.part import XmlPart
from docx.oxml.ns import qn
from docxtpl import DocxTemplate, RichText
from jinja2 import Environment, StrictUndefined, TemplateError
from lxml.etree import XMLSyntaxError

from .content import ContentError, Entry, Profile, parse_inline, selected_sections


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
