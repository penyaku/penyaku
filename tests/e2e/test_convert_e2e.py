"""End-to-end conversion (B1-B4): six formats, soffice configuration, timeouts, failures, concurrency."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.conftest import pdf_pages, pdf_text

pytestmark = pytest.mark.e2e

FORMATS = ("docx", "xlsx", "pptx", "doc", "xls", "ppt")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def soffice() -> str:
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found is None:
        pytest.skip("LibreOffice (soffice) is not installed")
    return found


@pytest.fixture
def clean_environment() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("PENYAKU_SOFFICE", None)
    return env


@pytest.mark.parametrize("source_format", FORMATS)
def test_every_supported_format_converts_to_a_valid_pdf_with_its_content(run_cli, office_fixtures, tmp_path, clean_environment, source_format):
    source = office_fixtures / f"hello.{source_format}"
    before = sha256(source)
    output = tmp_path / f"hello-{source_format}.pdf"
    result = run_cli("convert", source, "-o", output, env={"PENYAKU_SOFFICE": ""})
    assert result.exit_code == 0, result.stderr
    assert result.stdout == f"{output}\n"
    assert output.read_bytes().startswith(b"%PDF-")
    assert pdf_pages(output) == 1
    assert f"Hello from {source_format}" in pdf_text(output)
    assert sha256(source) == before


def test_default_output_name_is_stem_pdf_and_json_reports_pages(run_cli, office_fixtures, tmp_path, clean_environment):
    source = tmp_path / "Report.docx"
    shutil.copyfile(office_fixtures / "hello.docx", source)
    result = run_cli("convert", source, "--json", env={"PENYAKU_SOFFICE": ""})
    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout) == {"ok": True, "command": "convert", "input": str(source), "output": str(tmp_path / "Report.pdf"), "pages": 1}
    assert (tmp_path / "Report.pdf").is_file()


def test_uppercase_extension_is_accepted(run_cli, office_fixtures, tmp_path, clean_environment):
    source = tmp_path / "UPPER.DOCX"
    shutil.copyfile(office_fixtures / "hello.docx", source)
    result = run_cli("convert", source, "-o", tmp_path / "upper.pdf")
    assert result.exit_code == 0, result.stderr
    assert "Hello from docx" in pdf_text(tmp_path / "upper.pdf")


def test_soffice_option_and_environment_variable_take_effect(run_cli, office_fixtures, tmp_path, soffice, clean_environment):
    source = office_fixtures / "hello.docx"
    explicit = run_cli("convert", source, "-o", tmp_path / "explicit.pdf", "--soffice", soffice)
    assert explicit.exit_code == 0, explicit.stderr
    from_env = run_cli("convert", source, "-o", tmp_path / "env.pdf", env={"PENYAKU_SOFFICE": soffice})
    assert from_env.exit_code == 0, from_env.stderr
    assert "Hello from docx" in pdf_text(tmp_path / "env.pdf")


def test_option_overrides_the_environment_variable(run_cli, office_fixtures, tmp_path, soffice, clean_environment):
    result = run_cli(
        "convert", office_fixtures / "hello.docx", "-o", tmp_path / "o.pdf", "--soffice", soffice,
        env={"PENYAKU_SOFFICE": str(tmp_path / "missing-soffice")},
    )
    assert result.exit_code == 0, result.stderr


@pytest.mark.parametrize("variant", ["option", "environment", "autodetect"])
def test_missing_or_unexecutable_soffice_is_a_conversion_engine_error(run_cli, office_fixtures, tmp_path, variant):
    if variant == "autodetect" and sys.platform != "linux":
        pytest.skip("autodetection fallback locations only exist on macOS/Windows")
    broken = tmp_path / "not-executable"
    broken.write_text("#!/bin/sh\nexit 0\n")
    broken.chmod(0o644)
    source = office_fixtures / "hello.docx"
    arguments = ["convert", source, "-o", tmp_path / "o.pdf"]
    env = {}
    if variant == "option":
        arguments += ["--soffice", tmp_path / "missing-soffice"]
    elif variant == "environment":
        env["PENYAKU_SOFFICE"] = str(broken)
    else:
        env["PATH"] = str(tmp_path)  # nothing called soffice/libreoffice on PATH
    result = run_cli(*arguments, "--json", env=env)
    assert result.exit_code == 4, result
    document = json.loads(result.stdout)
    assert document["error"]["code"] == "CONVERSION_ENGINE_NOT_FOUND"
    assert document["error"]["category"] == "conversion"
    assert "soffice" in document["error"]["message"].lower() or "LibreOffice" in document["error"]["message"]


def _fake_soffice(tmp_path: Path, body: str) -> Path:
    fake = tmp_path / "fake-soffice.sh"
    fake.write_text(f"#!/bin/sh\n{body}\n")
    fake.chmod(0o755)
    return fake


def test_timeout_kills_the_engine(run_cli, office_fixtures, tmp_path):
    fake = _fake_soffice(tmp_path, "sleep 60")
    started = time.monotonic()
    result = run_cli("convert", office_fixtures / "hello.docx", "-o", tmp_path / "o.pdf", "--soffice", fake, "--timeout", "1.5", "--json", timeout=60)
    elapsed = time.monotonic() - started
    assert result.exit_code == 4
    assert json.loads(result.stdout)["error"]["code"] == "CONVERSION_TIMEOUT"
    assert elapsed < 30
    assert not (tmp_path / "o.pdf").exists()


def test_engine_failure_and_missing_or_invalid_output(run_cli, office_fixtures, tmp_path):
    source = office_fixtures / "hello.docx"
    cases = {
        "exit 3": "exit 3",
        "no output": "exit 0",
        "not a pdf": "echo 'not a pdf' > \"$7/hello.pdf\"; exit 0",
    }
    for name, body in cases.items():
        directory = tmp_path / name.replace(" ", "-")
        directory.mkdir()
        fake = _fake_soffice(directory, body)
        result = run_cli("convert", source, "-o", directory / "o.pdf", "--soffice", fake, "--json")
        assert result.exit_code == 4, (name, result.stderr)
        document = json.loads(result.stdout)
        assert document["error"]["code"] == "CONVERSION_FAILED", (name, document)
        assert not (directory / "o.pdf").exists()


def test_bad_timeout_value_is_a_usage_error(run_cli, office_fixtures, tmp_path):
    for value in ("0", "-5", "abc"):
        result = run_cli("convert", office_fixtures / "hello.docx", "-o", tmp_path / "o.pdf", "--timeout", value, "--json")
        assert result.exit_code == 2, value
        code = json.loads(result.stdout)["error"]["code"]
        assert code in ("INVALID_TIMEOUT", "USAGE_ERROR")


def test_unsupported_missing_and_directory_inputs(run_cli, office_fixtures, tmp_path, pdf_fixtures):
    result = run_cli("convert", pdf_fixtures / "three-pages-a4.pdf", "-o", tmp_path / "o.pdf", "--json")
    assert result.exit_code == 2 and json.loads(result.stdout)["error"]["code"] == "UNSUPPORTED_FORMAT"
    result = run_cli("convert", tmp_path / "missing.docx", "-o", tmp_path / "o.pdf", "--json")
    assert result.exit_code == 3 and json.loads(result.stdout)["error"]["code"] == "INPUT_NOT_FOUND"
    result = run_cli("convert", tmp_path, "-o", tmp_path / "o.pdf", "--json")
    assert result.exit_code == 3 and json.loads(result.stdout)["error"]["code"] == "INPUT_UNREADABLE"


def test_output_equal_to_input_is_refused(run_cli, office_fixtures, tmp_path):
    source = tmp_path / "hello.docx"
    shutil.copyfile(office_fixtures / "hello.docx", source)
    result = run_cli("convert", source, "-o", source, "--json")
    assert result.exit_code == 2 and json.loads(result.stdout)["error"]["code"] == "OUTPUT_EQUALS_INPUT"


def test_concurrent_conversions_in_separate_processes_both_succeed(run_cli, office_fixtures, tmp_path, clean_environment):
    sources = [("hello.docx", "a.pdf"), ("hello.xlsx", "b.pdf")]
    processes = []
    for source_name, output_name in sources:
        processes.append(
            subprocess.Popen(
                [sys.executable, "-m", "penyaku", "convert", str(office_fixtures / source_name), "-o", str(tmp_path / output_name)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=clean_environment | {"PYTHONDONTWRITEBYTECODE": "1"},
            )
        )
    for process, (source_name, output_name) in zip(processes, sources, strict=False):
        stdout, stderr = process.communicate(timeout=180)
        assert process.returncode == 0, stderr
        output = tmp_path / output_name
        assert stdout.strip() == str(output)
        assert f"Hello from {source_name.split('.')[1]}" in pdf_text(output)
