"""Parse verified resume artifacts with HireLayer and format a bounded PR preview."""

import argparse
import hashlib
import json
import os
import re
import time
import uuid
import zlib
from html import escape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

MARKER = "<!-- resume-ats-preview -->"
MAX_FILE_BYTES = 4_500_000
MAX_ARCHIVE_BYTES = 20_000_000
ENDPOINT = "https://hirelayer.co/api/v4/resumes/parse"
# HireLayer sits behind Cloudflare, which rejects urllib's default "Python-urllib/x.y" agent
# with a 403 (error 1010) before the request reaches the API.
USER_AGENT = "resume-ats-preview/1.0 (+https://github.com/adityataps/resume)"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward the provider credential to a redirected host.
        return None


OPENER = build_opener(NoRedirect())


def _read_member(package: ZipFile, name: str, limit: int) -> bytes:
    if not 0 < package.getinfo(name).file_size <= limit:
        raise ValueError(f"Archive member exceeds the file size limit: {name}")
    with package.open(name) as member:
        data = member.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Decompressed archive member exceeds the size limit")
    return data


def read_resumes(archive: Path) -> dict[str, bytes]:
    """Read two PDF/DOCX pairs without extracting any archive member to disk."""
    if not 0 < archive.stat().st_size <= MAX_ARCHIVE_BYTES:
        raise ValueError("Resume archive exceeds the size limit")
    with ZipFile(archive) as package:
        members = package.infolist()
        if len(members) > 20 or len({item.filename for item in members}) != len(members):
            raise ValueError("Resume archive has too many or duplicate members")
        if any(
            item.compress_type not in {ZIP_STORED, ZIP_DEFLATED} or item.flag_bits & 1
            for item in members
        ):
            raise ValueError("Unsupported or encrypted ZIP compression")
        manifest = json.loads(_read_member(package, "BUILD_INFO.json", 64_000))
        if not isinstance(manifest, dict) or manifest.get("kind") != "resume":
            raise ValueError("Expected a resume archive")
        files = manifest.get("files")
        if not isinstance(files, dict):
            raise ValueError("Missing archive file hashes")
        names = [name for name in files if name.endswith((".pdf", ".docx"))]
        for name in names:
            if len(name) > 200 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.(pdf|docx)", name):
                raise ValueError("Invalid resume filename in archive")
        stems = {Path(name).stem for name in names}
        if len(stems) != 2 or set(names) != {
            f"{stem}.{suffix}" for stem in stems for suffix in ["pdf", "docx"]
        }:
            raise ValueError("Expected exactly two PDF/DOCX pairs")
        documents = {}
        for name in sorted(names):
            data = _read_member(package, name, MAX_FILE_BYTES)
            if hashlib.sha256(data).hexdigest() != files[name]:
                raise ValueError(f"Resume hash does not match archive metadata: {name}")
            signature = b"%PDF-" if name.endswith(".pdf") else b"PK"
            if not data.startswith(signature):
                raise ValueError(f"Unexpected resume file format: {name}")
            documents[name] = data
        return documents


def parse_resume(filename: str, data: bytes, api_key: str) -> dict:
    """Use a content-derived application ID so repeated requests can be deduplicated."""
    boundary = uuid.uuid4().hex
    mime = (
        "application/pdf"
        if filename.endswith(".pdf")
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    application_id = "resume-ci-" + hashlib.sha256(data).hexdigest()
    body = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="application_id"\r\n\r\n'
            f"{application_id}\r\n"
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            f'filename="{filename}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode()
        + data
        + f"\r\n--{boundary}--\r\n".encode()
    )
    request = Request(
        ENDPOINT,
        data=body,
        headers={
            "X-API-Key": api_key,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    for attempt in range(3):
        try:
            with OPENER.open(request, timeout=150) as response:
                if response.status != 200:
                    raise ValueError(f"HireLayer returned unexpected HTTP {response.status}")
                result = json.load(response)
            break
        except HTTPError as exc:
            # Provider error bodies can contain input data; never print/store them or the key.
            if attempt < 2 and (exc.code == 429 or exc.code >= 500):
                time.sleep(2 ** (attempt + 1))
                continue
            raise ValueError(
                f"HireLayer HTTP {exc.code}; check credentials, quota or service status"
            ) from None
        except (URLError, TimeoutError) as exc:
            raise ValueError(
                "HireLayer request failed or timed out; rerun the ATS workflow"
            ) from exc
    resume = result.get("resume") if isinstance(result, dict) else None
    info = resume.get("info_resume") if isinstance(resume, dict) else None
    text = info.get("text") if isinstance(info, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise ValueError("HireLayer returned no extracted resume text")
    return result


def create_report(archive: Path, api_key: str) -> dict:
    report = {"parser": "HireLayer v4", "success": False, "files": []}
    if not api_key:
        report["error"] = (
            "Add the HIRELAYER_API_KEY repository Actions secret, then rerun this workflow."
        )
        return report
    try:
        documents = read_resumes(archive)
    except (OSError, ValueError, BadZipFile, KeyError, RuntimeError, zlib.error) as exc:
        report["error"] = "Cannot validate the resume archive: " + _clip(str(exc), 800)
        return report
    for name, data in documents.items():
        item = {"filename": name, "sha256": hashlib.sha256(data).hexdigest()}
        try:
            item["response"] = parse_resume(name, data, api_key)
        except (OSError, ValueError) as exc:
            item["error"] = str(exc)
        report["files"].append(item)
    report["success"] = all("response" in item for item in report["files"])
    return report


def _clip(text: str, limit: int) -> str:
    if len(text.encode()) <= limit:
        return text
    return text.encode()[:limit].decode(errors="ignore") + "\n[Truncated; see full JSON artifact.]"


def render_comment(report: dict, build_url: str, results_url: str) -> str:
    status = "Parsed successfully" if report["success"] else "Parsing needs attention"
    parts = [
        MARKER,
        "## ATS parsed resume preview — HireLayer",
        f"**{status}.** [Resume build]({build_url}) · [Full JSON artifact]({results_url})",
    ]
    pdf_links = []
    for role, label in [("default", "Default resume PDF"), ("full", "Full resume PDF")]:
        if url := report.get("pdfs", {}).get(role):
            if not re.fullmatch(re.escape(build_url) + r"/artifacts/[1-9][0-9]*", url):
                raise ValueError("PDF artifact URL must belong to this resume build")
            pdf_links.append(f"[{label}]({url})")
    if pdf_links:
        parts.extend(
            [
                "**Built PDFs:** " + " · ".join(pdf_links),
                "GitHub sign-in is required. PDF downloads are retained for 14 days.",
            ]
        )
    parts.append(
        "Parsed from the generated PDF/DOCX files. This checks extraction, not a hiring score."
    )
    if error := report.get("error"):
        parts.append("<pre>" + _clip(escape(error), 1_000) + "</pre>")
    if len(report["files"]) > 4:
        raise ValueError("Expected at most four resume results")
    for item in report["files"]:
        if "response" in item:
            response = item["response"]
            resume = dict(response["resume"])
            # Hide provider storage links and timestamps; retain all actual parsed content.
            resume["info_resume"] = {
                key: value
                for key, value in resume["info_resume"].items()
                if key in {"text", "language"}
            }
            payload = {"resume": resume, "warnings": response.get("warnings", [])}
        else:
            payload = {"error": item["error"]}
        content = _clip(escape(json.dumps(payload, indent=2, ensure_ascii=False)), 12_000)
        filename = _clip(escape(item["filename"]), 200)
        parts.append(
            f"<details>\n<summary>{filename}</summary>\n\n<pre>{content}</pre>\n\n</details>"
        )
    comment = "\n\n".join(parts) + "\n"
    if len(comment.encode()) >= 60_000:
        raise ValueError("ATS comment exceeds the total size limit")
    return comment


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = create_report(args.archive, os.environ.get("HIRELAYER_API_KEY", ""))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"ATS report written; success={report['success']}")


if __name__ == "__main__":
    main()
