"""The CLI entry point in-process: exit statuses, stream separation, and the interactive passphrase path."""

from __future__ import annotations

import getpass
import json

import pytest

from penyaku.gateway.cli.main import main

pytest.importorskip("pyhanko")


def test_unexpected_failure_is_reported_as_internal_error_without_traceback(monkeypatch, capsys):
    def explode(args):
        raise RuntimeError("boom /tmp/secret-path")

    monkeypatch.setattr("penyaku.gateway.cli.main.run_sign", explode)
    assert main(["sign", "a.pdf", "--image", "i.png", "--page", "1", "--x", "0", "--y", "0", "--width", "1", "--height", "1"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "internal error (RuntimeError): boom" in captured.err
    assert "Traceback" not in captured.err


def test_keyboard_interrupt_exit_status(monkeypatch):
    def interrupt(args):
        raise KeyboardInterrupt

    monkeypatch.setattr("penyaku.gateway.cli.main.run_convert", interrupt)
    assert main(["convert", "a.docx"]) == 130


def test_success_returns_zero(capsys, tmp_path):
    assert main(["generate", "--list-styles", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True


def test_locked_key_prompts_on_the_terminal_and_keeps_the_passphrase_out_of_every_stream(
    pdf_fixtures, certificate_fixtures, tmp_path, monkeypatch, capsys
):
    """Drive the real adapters in-process with a fake TTY so the getpass path is covered."""
    source = tmp_path / "contract.pdf"
    source.write_bytes(pdf_fixtures.joinpath("three-pages-a4.pdf").read_bytes())
    prompt: list[str] = []

    class FakeTty:
        def isatty(self) -> bool:
            return True

    def fake_getpass(message, stream=None):
        prompt.append(message)
        return "test-only-passphrase"

    monkeypatch.setattr("sys.stdin", FakeTty())
    monkeypatch.setattr(getpass, "getpass", fake_getpass)
    status = main([
        "sign", str(source), "--cert", str(certificate_fixtures / "test-signer-a.crt.pem"),
        "--key", str(certificate_fixtures / "test-signer-a.enc.key.pem"), "-o", str(tmp_path / "out.pdf"),
    ])
    captured = capsys.readouterr()
    assert status == 0, captured.err
    assert prompt and "Passphrase" in prompt[0]
    assert "test-only-passphrase" not in captured.out + captured.err
    assert (tmp_path / "out.pdf").is_file()
