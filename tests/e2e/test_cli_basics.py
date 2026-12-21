"""End-to-end: the real CLI binary, help/version, JSON contract, streams and exit codes."""

from __future__ import annotations

import json

from tests.conftest import FIXTURES

FAILURE_KEYS = {"ok", "command", "error"}


def test_help_and_version(run_cli):
    top = run_cli("--help")
    assert top.exit_code == 0 and top.stderr == ""
    for command in ("sign", "convert", "generate", "preview", "mcp"):
        assert command in top.stdout
        help_result = run_cli(command, "--help")
        assert help_result.exit_code == 0, help_result
        assert help_result.stderr == ""
        assert f"usage: penyaku {command}" in help_result.stdout
        assert "exit codes" in help_result.stdout
    version = run_cli("--version")
    assert version.exit_code == 0
    assert version.stdout == "penyaku 0.4.1\n"


def test_sign_help_documents_the_coordinate_contract(run_cli):
    out = run_cli("sign", "--help").stdout
    assert "1-based" in out and "top-left" in out and "points" in out and "/Rotate" in out and "CropBox" in out
    assert "stretched" in out


def test_human_failure_leaves_stdout_empty_and_explains_on_stderr(run_cli, tmp_path):
    result = run_cli("sign", tmp_path / "missing.pdf", "--pkcs12", "k.p12")
    assert result.exit_code == 3
    assert result.stdout == ""
    assert result.stderr.startswith("penyaku sign: error: ") and "missing.pdf" in result.stderr
    assert "Traceback" not in result.stderr


def test_json_failure_schema(run_cli, tmp_path):
    result = run_cli("--json", "sign", tmp_path / "missing.pdf", "--pkcs12", "k.p12")
    assert result.exit_code == 3
    document = json.loads(result.stdout)
    assert set(document) == FAILURE_KEYS
    assert document["ok"] is False and document["command"] == "sign"
    assert document["error"] == {
        "code": "INPUT_NOT_FOUND",
        "category": "input",
        "message": document["error"]["message"],
    }
    assert "input PDF not found" in document["error"]["message"]
    assert "penyaku sign: error:" in result.stderr


def test_json_usage_failure_for_parse_errors(run_cli):
    result = run_cli("--json", "sign")
    assert result.exit_code == 2
    document = json.loads(result.stdout)
    assert document["command"] == "sign"
    assert document["error"]["code"] == "USAGE_ERROR" and document["error"]["category"] == "usage"
    no_command = run_cli("--json")
    assert no_command.exit_code == 2
    assert json.loads(no_command.stdout)["command"] is None


def test_exit_code_table_is_explained_by_help(run_cli):
    out = run_cli("--help").stdout
    for status, meaning in (
        ("0", "success"), ("2", "usage error"), ("3", "input missing"), ("4", "conversion failed"),
        ("5", "signing or preview failed"), ("1", "unexpected internal error"), ("130", "interrupted"),
    ):
        assert f"{status}  {meaning}" in out


def test_fixtures_readme_lists_every_fixture():
    listed = (FIXTURES / "README.md").read_text(encoding="utf-8")
    for path in sorted(FIXTURES.rglob("*")):
        if path.is_file() and path.name != "README.md":
            assert path.name in listed, path
