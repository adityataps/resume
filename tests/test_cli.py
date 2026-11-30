import subprocess
import sys


def test_cli_docx_only(tmp_path, sample_profile):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "resume_templater",
            "build",
            "--profile",
            str(sample_profile),
            "--output-dir",
            str(tmp_path),
            "--docx-only",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "DOCX:" in result.stdout
    assert (tmp_path / "Sample.docx").exists()


def test_cli_error_is_readable_without_traceback(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "resume_templater",
            "build",
            "--profile",
            str(tmp_path / "missing.yaml"),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "Cannot read" in result.stderr
    assert "Traceback" not in result.stderr
