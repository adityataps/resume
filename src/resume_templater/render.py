"""Render parsed content into an editable Word template."""

from pathlib import Path
from zipfile import BadZipFile

from docx.opc.constants import RELATIONSHIP_TYPE as RT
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
        header_part = template.docx.sections[0].header.part

        def header_url(url):
            return header_part.relate_to(url, RT.HYPERLINK, is_external=True)

        context = {
            "person": {
                "name": profile.person.name,
                "contact": _rich_text(parse_inline(profile.person.contact), header_url),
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
                                    "text": _rich_text(block.tokens, template.build_url_id),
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
        template.docx.core_properties.title = f"Resume – {profile.person.name}"
        template.docx.core_properties.author = profile.person.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        template.save(destination)
    except (OSError, BadZipFile, TemplateError, XMLSyntaxError) as exc:
        raise ContentError(f"Cannot render Word template {profile.template}: {exc}") from exc
