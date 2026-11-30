"""Command-line entry point."""

import argparse
import sys
from pathlib import Path

from . import __version__
from .build import build
from .content import ContentError


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="resume", description="Build Word and PDF resumes from Markdown."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("build", help="Render a profile to DOCX and PDF")
    command.add_argument("--profile", type=Path, default=Path("profiles/default.yaml"))
    command.add_argument("--output-dir", type=Path, default=Path("dist"))
    command.add_argument("--docx-only", action="store_true", help="Skip PDF conversion")
    command.add_argument("--soffice", help="Path to the LibreOffice executable")
    args = parser.parse_args()
    try:
        result = build(
            args.profile, args.output_dir, docx_only=args.docx_only, soffice=args.soffice
        )
    except (ContentError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"DOCX: {result.docx}")
    if result.pdf:
        print(f"PDF:  {result.pdf} ({result.pages} pages)")
    print(f"Build metadata: {result.metadata}")
    return 0
