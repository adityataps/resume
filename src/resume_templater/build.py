"""Build paired artifacts in a fresh staging directory and verify the PDF."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from docx import Document
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from . import __version__
from .content import ContentError, load_entries, load_profile, parse_inline, selected_sections
from .render import render_docx


class BuildError(ContentError):
    """A conversion or output validation failure."""


@dataclass(frozen=True)
class BuildResult:
    docx: Path
    pdf: Path | None
    metadata: Path
    pages: int | None


def _find_soffice(explicit: str | None, profile_path: Path) -> str:
    requested = explicit or os.environ.get("SOFFICE_BINARY")
    if requested:
        result = shutil.which(os.path.expanduser(requested))
        if result:
            return result
        raise BuildError(
            f"LibreOffice executable not found: {requested}. Check --soffice or SOFFICE_BINARY."
        )
    candidates = [
        shutil.which("soffice"),
        shutil.which("libreoffice"),
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        str(profile_path.parent / ".tools/LibreOffice.app/Contents/MacOS/soffice"),
        str(profile_path.parent.parent / ".tools/LibreOffice.app/Contents/MacOS/soffice"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return candidate
    raise BuildError(
        "LibreOffice is required for PDF output. Install it "
        "(macOS: brew install --cask libreoffice; "
        "Ubuntu: sudo apt-get install libreoffice-writer), set SOFFICE_BINARY, or use --docx-only."
    )


def _run(command: list[str], *, timeout: int = 90) -> str:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=True
        )
    except subprocess.TimeoutExpired as exc:
        raise BuildError(f"LibreOffice timed out after {timeout} seconds") from exc
    except subprocess.CalledProcessError as exc:
        details = (exc.stderr or exc.stdout or "No diagnostics").strip()
        raise BuildError(f"LibreOffice failed (exit {exc.returncode}): {details}") from exc
    except OSError as exc:
        raise BuildError(f"Cannot run LibreOffice: {exc}") from exc
    return (result.stdout or result.stderr).strip()


def _plain(tokens) -> str:
    return "".join(
        " " if token.type in {"softbreak", "hardbreak"} else token.content
        for token in tokens
        if token.type in {"text", "code_inline", "softbreak", "hardbreak"}
    )


def _normalized(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).casefold()


def _inspect_pdf(path: Path, profile, entries) -> int:
    if not path.is_file() or not path.stat().st_size:
        raise BuildError("LibreOffice did not produce a PDF; no outputs were published")
    try:
        reader = PdfReader(path)
        pages = len(reader.pages)
        sections = Document(profile.template).sections
        top = min(section.top_margin.pt if section.top_margin else 72 for section in sections)
        bottom = min(
            section.bottom_margin.pt if section.bottom_margin else 72 for section in sections
        )
        body = []
        all_text = []
        for page in reader.pages:
            ceiling = float(page.mediabox.top) - top

            def collect(text, user_matrix, text_matrix, font, font_size, ceiling=ceiling):
                y = (
                    text_matrix[4] * user_matrix[1]
                    + text_matrix[5] * user_matrix[3]
                    + user_matrix[5]
                )
                if bottom - 2 <= y <= ceiling + 2:
                    body.append(text)

            all_text.append(page.extract_text(visitor_text=collect) or "")
        text = "\n".join(all_text)
    except (OSError, ValueError, PdfReadError) as exc:
        raise BuildError(f"Cannot read generated PDF: {exc}") from exc
    if not pages or not text.strip():
        raise BuildError("Generated PDF has no extractable text")
    if profile.max_pages and pages > profile.max_pages:
        raise BuildError(
            f"Resume is {pages} pages; profile limit is {profile.max_pages}. "
            "Shorten content or raise max_pages."
        )
    expected = []
    for section in selected_sections(profile, entries):
        for entry in section.entries:
            expected.extend(_plain(block.tokens) for block in entry.blocks)
            expected.extend([entry.title, entry.subtitle, entry.dates])
        expected.append(section.title)
    expected.extend([profile.person.name, _plain(parse_inline(profile.person.contact))])
    # Running headers/footers can interrupt a paragraph that continues on the next page.
    normalized_body = _normalized("\n".join(body))
    normalized = _normalized(text)
    for value in expected:
        if (
            value
            and _normalized(value) not in normalized_body
            and _normalized(value) not in normalized
        ):
            raise BuildError(f"Generated PDF is missing expected content: {value[:100]}")
    return pages


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_state(directory: Path) -> dict:
    try:
        commit = subprocess.run(
            ["git", "-C", str(directory), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "-C", str(directory), "status", "--porcelain"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        ).stdout.strip()
        return {"commit": commit, "dirty": bool(dirty)}
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "dirty": None}


@contextmanager
def _output_lock(directory: Path, name: str):
    lock = directory / f".{name}.lock"
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise BuildError(
            f"A build is already in progress for {name}. If a process crashed, remove {lock} "
            "only after confirming no build is running."
        ) from exc
    try:
        yield
    finally:
        lock.rmdir()


def _publish(artifacts: list[Path], destinations: list[Path], staging: Path) -> None:
    for destination in destinations:
        if (destination.exists() or destination.is_symlink()) and not destination.is_file():
            raise BuildError(f"Output destination is not a regular file: {destination}")
    backups = staging / "previous"
    backups.mkdir()
    previous = {}
    for destination in destinations:
        if destination.exists():
            backup = backups / destination.name
            shutil.copy2(destination, backup, follow_symlinks=False)
            previous[destination] = backup
    new_files = {destinations[0].parent / path.name: path for path in artifacts}
    changed = []
    try:
        for destination in destinations:
            if destination in new_files:
                new_files[destination].replace(destination)
                changed.append(destination)
            elif destination.exists():
                # Explicit DOCX-only builds remove an earlier PDF with the same name.
                destination.unlink()
                changed.append(destination)
    except OSError as exc:
        errors = []
        for destination in reversed(changed):
            try:
                if destination in previous:
                    previous[destination].replace(destination)
                else:
                    destination.unlink(missing_ok=True)
            except OSError as restore_error:
                errors.append(str(restore_error))
        if errors:
            recovery = Path(tempfile.mkdtemp(prefix="resume-recovery-"))
            shutil.copytree(backups, recovery, dirs_exist_ok=True, symlinks=True)
            raise BuildError(
                f"Publication and rollback failed; recovery files saved in {recovery}"
            ) from exc
        raise BuildError(f"Cannot publish outputs; previous files restored: {exc}") from exc


def build(
    profile_path: Path, output_dir: Path, *, docx_only: bool = False, soffice: str | None = None
) -> BuildResult:
    profile = load_profile(profile_path)
    entries = load_entries(profile.content_dir)
    sections = selected_sections(profile, entries)
    converter = None if docx_only else _find_soffice(soffice, profile.path)
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    docx = output_dir / f"{profile.output_name}.docx"
    pdf = output_dir / f"{profile.output_name}.pdf"
    metadata = output_dir / f"{profile.output_name}.build.json"
    inputs = {profile.path, profile.template}
    if profile.qr_code is not None:
        inputs.add(profile.qr_code)
    inputs.update(entry.source for section in sections for entry in section.entries)
    font_dir = profile.template.parent.parent / "assets/fonts"
    if font_dir.is_dir():
        inputs.update(font_dir.glob("*.ttf"))
    if {docx, pdf, metadata} & {path.resolve() for path in inputs}:
        raise BuildError(
            "Output paths would overwrite an input file; choose a different output directory"
        )
    with (
        _output_lock(output_dir, profile.output_name),
        tempfile.TemporaryDirectory(prefix=".resume-build-", dir=output_dir) as temporary,
    ):
        staging = Path(temporary)
        staged_docx = staging / docx.name
        render_docx(profile, entries, staged_docx)
        artifacts = [staged_docx]
        pages = None
        converter_version = None
        if converter:
            converter_version = _run([converter, "--version"], timeout=15)
            converted = staging / "converted"
            converted.mkdir()
            _run(
                [
                    converter,
                    f"-env:UserInstallation={(staging / 'lo-profile').as_uri()}",
                    "--headless",
                    "--convert-to",
                    "pdf:writer_pdf_Export",
                    "--outdir",
                    str(converted),
                    str(staged_docx),
                ]
            )
            staged_pdf = converted / pdf.name
            pages = _inspect_pdf(staged_pdf, profile, entries)
            artifacts.append(staged_pdf)
        manifest = {
            "schema_version": 1,
            "built_at": datetime.now(UTC).isoformat(),
            "templater_version": __version__,
            "libreoffice_version": converter_version,
            "dependencies": {
                name: version(name) for name in ["docxtpl", "markdown-it-py", "PyYAML", "pypdf"]
            },
            "git": _git_state(profile.path.parent),
            "profile": profile.path.name,
            "pages": pages,
            "inputs": {
                os.path.relpath(path, profile.path.parent): _hash(path) for path in sorted(inputs)
            },
            "outputs": {path.name: _hash(path) for path in artifacts},
        }
        staged_metadata = staging / metadata.name
        staged_metadata.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        _publish([*artifacts, staged_metadata], [docx, pdf, metadata], staging)
    return BuildResult(docx, None if docx_only else pdf, metadata, pages)
