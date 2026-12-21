"""Tool results and failures: the JSON envelope mirrors the CLI ``--json`` payloads, errors carry a hint."""

from __future__ import annotations

from pathlib import Path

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


def test_sign_and_preview_payloads_carry_the_resolution_fields() -> None:
    """ADR 0011: the embedded pixels, their effective ppi and the warning codes mirror the CLI."""
    from penyaku.domain.signing.application.param.preview_signature_placement_param import SignaturePreview
    from penyaku.domain.signing.application.param.sign_pdf_param import SignedPdf
    from penyaku.domain.signing.model.image_resolution import ImageResolution
    from penyaku.domain.signing.model.render_scale import RenderScale
    from penyaku.domain.signing.model.signature_placement import SignaturePlacement
    from penyaku.domain.signing.model.signature_request import SignatureKind
    from penyaku.gateway.mcp.payloads import signature_preview, signed_pdf

    resolution = ImageResolution(size_px=(1667, 556), ppi=(600.1, 400.3))
    placement = SignaturePlacement(1, 72.0, 720.0, 150.0, 50.0)
    signed = SignedPdf(
        source=Path("in.pdf"), output=Path("out.pdf"), kind=SignatureKind.IMAGE, visible=True,
        page=1, page_count=3, image_resolution=resolution, image_rectangle_pt=(150.0, 50.0),
        image_warnings=("resampled", "stretched"),
    )
    payload = signed_pdf(signed)
    assert payload["imageSizePx"] == [1667, 556]
    assert payload["imagePpi"] == [600.1, 400.3]
    assert payload["imageWarnings"] == ["resampled", "stretched"]

    preview = SignaturePreview(
        source=Path("in.pdf"), output=Path("p.png"), page=1, page_count=3, placement=placement,
        page_width=595.0, page_height=842.0, image_width=1190, image_height=1684,
        image_resolution=resolution, scale=RenderScale(2), grid=False,
        image_rectangle_pt=(150.0, 50.0), image_warnings=("resampled",),
    )
    preview_payload = signature_preview(preview, {"confirmToken": "t"})
    assert preview_payload["imageSizePx"] == [1667, 556]
    assert preview_payload["imageWarnings"] == ["resampled"]


def test_payloads_without_an_image_omit_the_resolution_fields() -> None:
    from penyaku.domain.signing.application.param.sign_pdf_param import SignedPdf
    from penyaku.domain.signing.model.signature_request import SignatureKind
    from penyaku.gateway.mcp.payloads import signed_pdf

    invisible = SignedPdf(source=Path("in.pdf"), output=Path("out.pdf"), kind=SignatureKind.CERTIFICATE, visible=False, page=None, page_count=2)
    assert set(signed_pdf(invisible)) == {"input", "output", "signatureKind", "visible", "page", "pageCount"}
