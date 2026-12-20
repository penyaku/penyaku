"""Shared fixtures: fixture paths, the real CLI through a subprocess, poppler tools."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

# TEST ONLY secrets, mirrored by tests/fixtures/README.md.
TEST_PASSPHRASE = "test-only-passphrase"
TEST_PDF_PASSWORD = "test-only-pdf-password"

FIXTURES = Path(__file__).parent / "fixtures"


class CliResult:
    def __init__(self, completed: subprocess.CompletedProcess[str]) -> None:
        self.exit_code = completed.returncode
        self.stdout = completed.stdout
        self.stderr = completed.stderr

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"CliResult(exit_code={self.exit_code}, stdout={self.stdout!r}, stderr={self.stderr!r})"


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture(scope="session")
def pdf_fixtures() -> Path:
    return FIXTURES / "pdf"


@pytest.fixture(scope="session")
def image_fixtures() -> Path:
    return FIXTURES / "images"


@pytest.fixture(scope="session")
def certificate_fixtures() -> Path:
    return FIXTURES / "certificates"


@pytest.fixture(scope="session")
def office_fixtures() -> Path:
    return FIXTURES / "office"


@pytest.fixture
def passphrase_file(tmp_path: Path) -> Path:
    """A password file holding the TEST ONLY passphrase plus a trailing newline."""
    path = tmp_path / "passphrase.txt"
    path.write_text(TEST_PASSPHRASE + "\n", encoding="utf-8")
    return path


@pytest.fixture
def run_cli() -> Callable[..., CliResult]:
    """Run ``python -m penyaku`` in a subprocess exactly as a user would."""

    def run(*args: object, env: dict[str, str] | None = None, stdin: str | None = None, timeout: float = 300) -> CliResult:
        merged = os.environ.copy()
        merged["PYTHONDONTWRITEBYTECODE"] = "1"
        merged.update(env or {})
        completed = subprocess.run(
            [sys.executable, "-m", "penyaku", *(str(argument) for argument in args)],
            capture_output=True,
            text=True,
            env=merged,
            input=stdin,
            timeout=timeout,
        )
        return CliResult(completed)

    return run


def _require(*names: str) -> None:
    missing = [name for name in names if shutil.which(name) is None]
    if missing:
        pytest.skip(f"poppler tool(s) not installed: {', '.join(missing)}")


def pdf_info(pdf: Path, *options: str) -> str:
    _require("pdfinfo")
    return subprocess.run(["pdfinfo", *options, str(pdf)], capture_output=True, text=True, check=True).stdout


def pdf_pages(pdf: Path) -> int:
    for line in pdf_info(pdf).splitlines():
        if line.startswith("Pages:"):
            return int(line.split(":", 1)[1])
    raise AssertionError(f"pdfinfo printed no page count for {pdf}")  # pragma: no cover


def pdf_text(pdf: Path, first: int | None = None, last: int | None = None) -> str:
    _require("pdftotext")
    options = []
    if first is not None:
        options += ["-f", str(first)]
    if last is not None:
        options += ["-l", str(last)]
    return subprocess.run(["pdftotext", *options, str(pdf), "-"], capture_output=True, text=True, check=True).stdout


def pdf_signatures(pdf: Path) -> str:
    """Raw ``pdfsig`` output; kept verbatim so reports can show what poppler saw."""
    _require("pdfsig")
    completed = subprocess.run(["pdfsig", str(pdf)], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    return completed.stdout


def render_page(pdf: Path, page: int, *, cropbox: bool = False, dpi: int = 72):
    """Render one page as displayed by poppler (72 dpi: one pixel per point)."""
    _require("pdftoppm")
    from PIL import Image

    output_root = pdf.parent / f".render-{pdf.stem}-{page}"
    options = ["-r", str(dpi), "-f", str(page), "-l", str(page), "-png"]
    if cropbox:
        options.append("-cropbox")
    subprocess.run(["pdftoppm", *options, str(pdf), str(output_root)], check=True, capture_output=True)
    produced = output_root.parent / f"{output_root.name}-{page}.png"
    with Image.open(produced) as image:
        return image.convert("RGB")


def image_list(pdf: Path) -> str:
    _require("pdfimages")
    return subprocess.run(["pdfimages", "-list", str(pdf)], capture_output=True, text=True, check=True).stdout
