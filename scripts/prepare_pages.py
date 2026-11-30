"""Stage only the default resume PDF and a relative redirect for GitHub Pages."""

import argparse
import hashlib
import json
from html import escape
from pathlib import Path
from urllib.parse import quote
from zipfile import BadZipFile, ZipFile


def prepare_pages(archive: Path, output_dir: Path) -> None:
    try:
        with ZipFile(archive) as package:
            info = json.loads(package.read("BUILD_INFO.json"))
            if not isinstance(info, dict) or info.get("kind") != "resume":
                raise ValueError("Expected a resume archive")
            filename = info.get("default_pdf")
            if (
                not isinstance(filename, str)
                or Path(filename).name != filename
                or "\\" in filename
                or not filename.endswith(".pdf")
            ):
                raise ValueError("Invalid default PDF filename in archive")
            pdf = package.read(filename)
            files = info.get("files")
            if (
                not isinstance(files, dict)
                or files.get(filename) != hashlib.sha256(pdf).hexdigest()
            ):
                raise ValueError("Default PDF hash does not match archive metadata")
            if not pdf.startswith(b"%PDF-"):
                raise ValueError("Default file is not a PDF")
    except (BadZipFile, KeyError) as exc:
        raise ValueError(f"Invalid resume archive: {exc}") from exc
    try:
        output_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise ValueError(f"Pages output directory already exists: {output_dir}") from exc
    (output_dir / filename).write_bytes(pdf)
    if filename != "resume.pdf":
        (output_dir / "resume.pdf").write_bytes(pdf)
    (output_dir / ".nojekyll").touch()
    target = quote(filename, safe="")
    (output_dir / "index.html").write_text(
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>Resume</title><link rel="canonical" href="{target}">'
        f'<meta http-equiv="refresh" content="0;url={target}">'
        f'</head><body><a href="{target}" download="{escape(filename, quote=True)}">'
        "Download the resume PDF</a></body></html>\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("dist/pages"))
    args = parser.parse_args()
    try:
        prepare_pages(args.archive, args.output_dir)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")
    print(f"Pages content: {args.output_dir}")


if __name__ == "__main__":
    main()
