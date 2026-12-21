"""Tool results and failures: the JSON envelope mirrors the CLI ``--json`` payloads, errors carry a hint."""

from __future__ import annotations

import pytest

from penyaku.domain.common.errors import InputNotFoundError
from penyaku.domain.signing.errors import PageOutOfRangeError, PassphraseRequiredError
from penyaku.gateway.cli.parser import CliUsageError
from penyaku.gateway.mcp.payloads import (
    _CATEGORY_HINTS,
    failure,
    gate_failure,
    success,
)

def test_success_envelope_carries_tool_and_payload() -> None:
    outcome = success("convert", {"input": "a", "output": "b", "pages": 1})
    assert outcome.json == {"ok": True, "tool": "convert", "input": "a", "output": "b", "pages": 1}
    assert not outcome.is_error


def test_cli_errors_map_to_code_category_message_hint() -> None:
    outcome = failure("sign", InputNotFoundError("input PDF not found: a.pdf"))
    assert outcome.is_error
    assert outcome.json["ok"] is False and outcome.json["tool"] == "sign"
    error = outcome.json["error"]
    assert error["code"] == "INPUT_NOT_FOUND"
    assert error["category"] == "input"
    assert "a.pdf" in error["message"]
    assert error["hint"]


def test_usage_errors_and_passphrase_errors_get_their_hints() -> None:
    usage = failure("sign", CliUsageError("--page, --x, --y, --width and --height must be given together"))
    assert usage.json["error"]["code"] == "USAGE_ERROR"
    assert "placement fields" in usage.json["error"]["hint"]
    passphrase = failure("sign", PassphraseRequiredError("needs a passphrase"))
    assert passphrase.json["error"]["code"] == "PASSPHRASE_MISSING"
    assert "password_file" in passphrase.json["error"]["hint"] or "password_env" in passphrase.json["error"]["hint"]


def test_a_code_without_a_dedicated_hint_falls_back_to_its_category() -> None:
    outcome = failure("preview", PageOutOfRangeError(9, 3))
    assert outcome.json["error"]["code"] == "PAGE_OUT_OF_RANGE"
    assert outcome.json["error"]["hint"] == _CATEGORY_HINTS["usage"]


def test_unexpected_exceptions_report_as_internal_error_without_a_traceback() -> None:
    outcome = failure("sign", RuntimeError("boom /tmp/secret-path"))
    document = outcome.json
    assert document["error"]["code"] == "INTERNAL_ERROR"
    assert document["error"]["category"] == "internal"
    assert "internal error (RuntimeError): boom" in document["error"]["message"]
    assert document["error"]["hint"] == _CATEGORY_HINTS["internal"]
    assert "Traceback" not in document["error"]["message"]
    assert failure(None, RuntimeError("x")).json["tool"] is None


def test_gate_failures_form_their_own_category() -> None:
    outcome = gate_failure("sign", "CONFIRMATION_REQUIRED", "no token", "run preview")
    assert outcome.is_error
    assert outcome.json["error"] == {
        "code": "CONFIRMATION_REQUIRED",
        "category": "confirmation",
        "message": "no token",
        "hint": "run preview",
    }
