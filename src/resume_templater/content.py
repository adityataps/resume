"""Validated, renderer-independent resume content."""

import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from markdown_it import MarkdownIt
from markdown_it.token import Token
from markdown_it.tree import SyntaxTreeNode


class ContentError(ValueError):
    """An actionable error in content, a profile, or a template."""


class _UniqueLoader(yaml.SafeLoader):
    pass


def _unique_mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str):
            raise ContentError("YAML keys must be strings")
        if key in result:
            raise ContentError(f"Duplicate YAML key: {key}")
        result[key] = loader.construct_object(value_node)
    return result


_UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)
_MARKDOWN = MarkdownIt("commonmark").enable("table")
_INLINE_TYPES = {
    "text",
    "strong_open",
    "strong_close",
    "em_open",
    "em_close",
    "link_open",
    "link_close",
    "softbreak",
    "hardbreak",
    "code_inline",
}


@dataclass(frozen=True)
class Block:
    tokens: tuple[Token, ...]
    bullet: bool


@dataclass(frozen=True)
class Entry:
    id: str
    title: str
    subtitle: str
    dates: str
    blocks: tuple[Block, ...]
    source: Path


@dataclass(frozen=True)
class SectionSpec:
    title: str
    entries: tuple[str, ...]
    page_break_before: bool = False


@dataclass(frozen=True)
class Section:
    title: str
    entries: tuple[Entry, ...]
    page_break_before: bool = False


@dataclass(frozen=True)
class Person:
    name: str
    contact: str


@dataclass(frozen=True)
class Profile:
    path: Path
    template: Path
    content_dir: Path
    output_name: str
    person: Person
    sections: tuple[SectionSpec, ...]
    max_pages: int | None = None
    qr_code: Path | None = None


def _mapping(value, label: str, allowed: set[str]) -> dict:
    if not isinstance(value, dict):
        raise ContentError(f"{label} must be a YAML mapping")
    unknown = set(value) - allowed
    if unknown:
        raise ContentError(f"Unknown {label} field(s): {', '.join(sorted(unknown))}")
    return value


def _string(data: dict, key: str, *, optional: bool = False) -> str:
    value = data.get(key, "" if optional else None)
    if not isinstance(value, str) or (not optional and not value.strip()):
        raise ContentError(f"{key} must be a nonempty string")
    if any(ord(char) < 32 for char in value):
        raise ContentError(f"{key} must be a single line without control characters")
    return value.strip()


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise ContentError(f"Cannot read {path}: {exc}") from exc


def _yaml(text: str, path: Path):
    try:
        return yaml.load(text, Loader=_UniqueLoader)
    except (yaml.YAMLError, ContentError) as exc:
        raise ContentError(f"Invalid YAML in {path}: {exc}") from exc


def _validate_inline(tokens: list[Token] | tuple[Token, ...], label: str) -> tuple[Token, ...]:
    for token in tokens:
        if token.type not in _INLINE_TYPES:
            raise ContentError(f"Unsupported Markdown {token.type} in {label}")
        if token.type == "text" and any(
            ord(char) < 32 and char not in "\t\n" for char in token.content
        ):
            raise ContentError(f"Invalid control character in {label}")
    return tuple(tokens)


def parse_inline(text: str, label: str = "text") -> tuple[Token, ...]:
    return _validate_inline(_MARKDOWN.parseInline(text)[0].children or [], label)


def _blocks(text: str, path: Path) -> tuple[Block, ...]:
    result = []

    def paragraph(node, bullet):
        if node.type != "paragraph" or len(node.children) != 1:
            raise ContentError(f"Unsupported Markdown {node.type} in {path}")
        tokens = node.children[0].token.children or []
        result.append(Block(_validate_inline(tokens, str(path)), bullet))

    for node in SyntaxTreeNode(_MARKDOWN.parse(text)).children:
        if node.type == "paragraph":
            paragraph(node, False)
        elif node.type == "bullet_list":
            for item in node.children:
                if len(item.children) != 1:
                    raise ContentError(
                        f"Unsupported Markdown nested/multi-paragraph list in {path}"
                    )
                paragraph(item.children[0], True)
        else:
            raise ContentError(f"Unsupported Markdown {node.type} in {path}")
    return tuple(result)


def load_entries(directory: Path) -> dict[str, Entry]:
    if not directory.is_dir():
        raise ContentError(f"Content directory does not exist: {directory}")
    entries = {}
    for path in sorted(directory.rglob("*.md")):
        lines = _read(path).splitlines()
        if not lines or lines[0] != "---":
            raise ContentError(f"Missing YAML front matter in {path}")
        try:
            end = lines.index("---", 1)
        except ValueError as exc:
            raise ContentError(f"Unclosed YAML front matter in {path}") from exc
        data = _mapping(
            _yaml("\n".join(lines[1:end]), path), str(path), {"id", "title", "subtitle", "dates"}
        )
        entry_id = _string(data, "id")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", entry_id):
            raise ContentError(
                f"Invalid entry ID {entry_id!r} in {path}; use lowercase-hyphenated IDs"
            )
        if entry_id in entries:
            raise ContentError(
                f"Duplicate entry ID {entry_id!r}: {path} and {entries[entry_id].source}"
            )
        blocks = _blocks("\n".join(lines[end + 1 :]), path)
        title = _string(data, "title", optional=True)
        dates = _string(data, "dates", optional=True)
        if dates and not title:
            raise ContentError(f"dates requires a title in {path}")
        if not title and not blocks:
            raise ContentError(f"Empty entry in {path}")
        entries[entry_id] = Entry(
            entry_id,
            title,
            _string(data, "subtitle", optional=True),
            dates,
            blocks,
            path,
        )
    if not entries:
        raise ContentError(f"No Markdown entries found in {directory}")
    return entries


def load_profile(path: Path) -> Profile:
    path = path.resolve()
    data = _mapping(
        _yaml(_read(path), path),
        "profile",
        {
            "schema_version",
            "template",
            "content_dir",
            "output_name",
            "person",
            "sections",
            "max_pages",
            "qr_code",
        },
    )
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ContentError("schema_version must be 1")
    output_name = _string(data, "output_name")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", output_name):
        raise ContentError("output_name must be a filename stem using letters, numbers, _, -, or .")
    person = _mapping(data.get("person"), "person", {"name", "contact"})
    contact = _string(person, "contact")
    parse_inline(contact, "person.contact")
    raw_sections = data.get("sections")
    if not isinstance(raw_sections, list) or not raw_sections:
        raise ContentError("sections must be a nonempty list")
    sections = []
    selected_ids = {}
    for raw in raw_sections:
        section = _mapping(raw, "section", {"title", "entries", "page_break_before"})
        ids = section.get("entries")
        if not isinstance(ids, list) or not ids or any(not isinstance(i, str) for i in ids):
            raise ContentError("Section entries must be a nonempty list of entry IDs")
        if len(ids) != len(set(ids)):
            raise ContentError("Section entries contain duplicate IDs")
        title = _string(section, "title")
        for entry_id in ids:
            if entry_id in selected_ids:
                raise ContentError(
                    f"Entry {entry_id!r} is selected in both "
                    f"{selected_ids[entry_id]!r} and {title!r}"
                )
            selected_ids[entry_id] = title
        page_break = section.get("page_break_before", False)
        if type(page_break) is not bool:
            raise ContentError("page_break_before must be true or false")
        sections.append(SectionSpec(title, tuple(ids), page_break))
    max_pages = data.get("max_pages")
    if max_pages is not None and (type(max_pages) is not int or max_pages < 1):
        raise ContentError("max_pages must be a positive integer")
    qr_code = None
    if "qr_code" in data:
        qr_code = (path.parent / _string(data, "qr_code")).resolve()
        if not qr_code.is_file():
            raise ContentError(f"qr_code image does not exist: {qr_code}")
    return Profile(
        path,
        (path.parent / _string(data, "template")).resolve(),
        (path.parent / _string(data, "content_dir")).resolve(),
        output_name,
        Person(_string(person, "name"), contact),
        tuple(sections),
        max_pages,
        qr_code,
    )


def selected_sections(profile: Profile, entries: dict[str, Entry]) -> list[Section]:
    result = []
    for spec in profile.sections:
        missing = [entry_id for entry_id in spec.entries if entry_id not in entries]
        if missing:
            raise ContentError(f"Unknown entry ID(s) in {spec.title}: {', '.join(missing)}")
        result.append(
            Section(spec.title, tuple(entries[i] for i in spec.entries), spec.page_break_before)
        )
    return result
