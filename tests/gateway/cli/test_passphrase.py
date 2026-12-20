"""Passphrase sources: password files, environment variables and their failure modes."""

from __future__ import annotations

import io

import pytest

from penyaku.domain.common.errors import InputNotFoundError, InputUnreadableError
from penyaku.domain.signing.errors import PassphraseRequiredError
from penyaku.domain.signing.model.credentials import SecretPassphrase
from penyaku.gateway.cli.parser import CliUsageError
from penyaku.gateway.cli.passphrase import resolve_passphrase

SECRET = "test-only-passphrase"


def test_password_file_content_loses_one_trailing_newline(tmp_path):
    path = tmp_path / "pw.txt"
    path.write_text(SECRET + "\n", encoding="utf-8")
    assert resolve_passphrase(str(path), None) == SecretPassphrase(SECRET)
    path.write_text(SECRET + "\r\n", encoding="utf-8")
    assert resolve_passphrase(str(path), None) == SecretPassphrase(SECRET)
    path.write_text(SECRET, encoding="utf-8")
    assert resolve_passphrase(str(path), None) == SecretPassphrase(SECRET)
    path.write_text(SECRET + "\n\n", encoding="utf-8")
    assert resolve_passphrase(str(path), None) == SecretPassphrase(SECRET + "\n")


def test_password_file_dash_reads_stdin(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(SECRET + "\n"))
    assert resolve_passphrase("-", None) == SecretPassphrase(SECRET)


def test_password_env_reads_the_variable():
    assert resolve_passphrase(None, "PENYAKU_PW", environ={"PENYAKU_PW": SECRET}) == SecretPassphrase(SECRET)


@pytest.mark.parametrize("environment", [{}, {"PENYAKU_PW": ""}])
def test_password_env_unset_or_empty_is_a_missing_passphrase(environment):
    with pytest.raises(PassphraseRequiredError) as excinfo:
        resolve_passphrase(None, "PENYAKU_PW", environ=environment)
    assert excinfo.value.code == "PASSPHRASE_MISSING"
    assert "PENYAKU_PW is not set or empty" in str(excinfo.value)


def test_no_source_means_no_passphrase():
    assert resolve_passphrase(None, None) is None


def test_both_sources_are_a_usage_error(tmp_path):
    with pytest.raises(CliUsageError):
        resolve_passphrase(str(tmp_path / "pw.txt"), "PENYAKU_PW", environ={"PENYAKU_PW": SECRET})


@pytest.mark.parametrize("content", ["", "\n", "  \n"])
def test_empty_password_file_is_a_usage_error(tmp_path, content):
    path = tmp_path / "pw.txt"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(CliUsageError) as excinfo:
        resolve_passphrase(str(path), None)
    assert "empty" in str(excinfo.value)


def test_missing_and_unreadable_password_files(tmp_path):
    with pytest.raises(InputNotFoundError):
        resolve_passphrase(str(tmp_path / "missing.txt"), None)
    with pytest.raises(InputUnreadableError):
        resolve_passphrase(str(tmp_path), None)
