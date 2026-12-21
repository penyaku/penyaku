"""The tool handlers: CLI parity, the gate in front of every visible placement, structured failures."""

from __future__ import annotations

import json

import pytest

from penyaku.domain.signing.application.param.sign_pdf_param import SignedPdf
from penyaku.domain.signing.model.signature_request import SignatureKind
from penyaku.gateway.mcp.gate import ConfirmationGate
from penyaku.gateway.mcp.handlers import build_handlers

PDF = "tests/fixtures/pdf/three-pages-a4.pdf"
IMAGE = "tests/fixtures/images/signature-transparent.png"
PLACEMENT = {"page": 1, "x": 100.0, "y": 200.0, "width": 150.0, "height": 50.0}


class RecordingSigner:
    """A stand-in for the real signing use case: records the request, answers a canned result."""

    def __init__(self) -> None:
        self.requests = []

    def sign(self, param):
        self.requests.append(param.request)
        return SignedPdf(
            source=param.request.source,
            output=param.request.output,
            kind=SignatureKind.IMAGE if param.request.image else SignatureKind.CERTIFICATE,
            visible=bool(param.request.placement),
            page=param.request.placement.page if param.request.placement else None,
            page_count=3,
        )


@pytest.fixture
def recorded_signs(monkeypatch) -> RecordingSigner:
    signer = RecordingSigner()
    monkeypatch.setattr("penyaku.gateway.mcp.handlers.build_sign_pdf", lambda: signer)
    return signer


def visible_sign_arguments(token: str | None = None) -> dict:
    arguments = {
        "input": PDF,
        "image": IMAGE,
        "output": "out/signed.pdf",
        **PLACEMENT,
    }
    if token is not None:
        arguments["confirm_token"] = token
    return arguments


def test_signing_a_visible_placement_without_a_token_is_refused(recorded_signs) -> None:
    handlers = build_handlers()
    outcome = handlers.sign(**visible_sign_arguments())
    assert outcome.is_error
    assert outcome.json["error"]["code"] == "CONFIRMATION_REQUIRED"
    assert "preview" in outcome.json["error"]["hint"]
    assert recorded_signs.requests == []


def test_a_previewed_placement_mints_a_one_time_token_that_signs(recorded_signs, tmp_path) -> None:
    handlers = build_handlers()
    preview = handlers.preview(input=PDF, image=IMAGE, output=str(tmp_path / "composite.png"), **PLACEMENT)
    assert not preview.is_error and preview.image_path is not None
    confirmation = preview.json["confirmation"]
    assert confirmation["binding"]["signer"] == ""
    assert confirmation["binding"]["page"] == 1
    assert len(confirmation["binding"]["sourceSha256"]) == 64

    sign = handlers.sign(**visible_sign_arguments(confirmation["confirmToken"]))
    assert not sign.is_error
    assert sign.json["ok"] is True and sign.json["tool"] == "sign"
    assert sign.json["visible"] is True and sign.json["pageCount"] == 3
    assert len(recorded_signs.requests) == 1

    again = handlers.sign(**visible_sign_arguments(confirmation["confirmToken"]))
    assert again.is_error and again.json["error"]["code"] == "CONFIRMATION_TOKEN_INVALID"
    assert len(recorded_signs.requests) == 1


def test_the_token_is_bound_to_the_signer_named_at_preview(recorded_signs, tmp_path) -> None:
    handlers = build_handlers()
    preview = handlers.preview(
        input=PDF, image=IMAGE, output=str(tmp_path / "c.png"), name="Alice", **PLACEMENT
    )
    assert preview.json["confirmation"]["binding"]["signer"] == "Alice"

    sign_without_the_name = handlers.sign(**visible_sign_arguments(preview.json["confirmation"]["confirmToken"]))
    assert sign_without_the_name.is_error
    assert sign_without_the_name.json["error"]["code"] == "CONFIRMATION_MISMATCH"

    sign = handlers.sign(
        **{**visible_sign_arguments(preview.json["confirmation"]["confirmToken"]), "name": "Alice"}
    )
    assert not sign.is_error and sign.json["ok"] is True


def test_a_different_placement_needs_its_own_preview(recorded_signs, tmp_path) -> None:
    handlers = build_handlers()
    preview = handlers.preview(input=PDF, image=IMAGE, output=str(tmp_path / "c.png"), **PLACEMENT)
    token = preview.json["confirmation"]["confirmToken"]
    outcome = handlers.sign(
        input=PDF, image=IMAGE, output="out/signed.pdf", **{**PLACEMENT, "y": 300.0}, confirm_token=token
    )
    assert outcome.is_error and outcome.json["error"]["code"] == "CONFIRMATION_MISMATCH"
    assert recorded_signs.requests == []


def test_changed_document_content_invalidates_the_approval(recorded_signs, tmp_path) -> None:
    handlers = build_handlers()
    preview = handlers.preview(input=PDF, image=IMAGE, output=str(tmp_path / "c.png"), **PLACEMENT)
    token = preview.json["confirmation"]["confirmToken"]
    arguments = visible_sign_arguments(token)
    (tmp_path / "swapped.pdf").write_bytes(b"not the previewed document")
    outcome = handlers.sign(
        input=str(tmp_path / "swapped.pdf"),
        image=IMAGE,
        output="out/signed.pdf",
        **PLACEMENT,
        confirm_token=token,
    )
    assert outcome.is_error and outcome.json["error"]["code"] == "CONFIRMATION_MISMATCH"


def test_an_invisible_certificate_signature_is_not_gated(recorded_signs) -> None:
    handlers = build_handlers()
    outcome = handlers.sign(input=PDF, invisible=True, pkcs12="certs/key.p12", output="out/signed.pdf")
    assert not outcome.is_error
    assert outcome.json["signatureKind"] == "certificate"
    assert len(recorded_signs.requests) == 1


def test_usage_errors_keep_the_cli_error_contract(recorded_signs) -> None:
    handlers = build_handlers()
    outcome = handlers.sign(input=PDF, image=IMAGE)  # image without the placement
    assert outcome.is_error
    error = outcome.json["error"]
    assert error["code"] == "INVALID_SIGNATURE_REQUEST" and error["category"] == "usage"
    assert "placement" in error["message"].lower()
    assert recorded_signs.requests == []

    outcome = handlers.sign(input=PDF, image=IMAGE, invisible=True, **PLACEMENT)  # forbidden combination
    assert outcome.is_error
    assert outcome.json["error"]["code"] == "USAGE_ERROR"
    assert recorded_signs.requests == []


def test_an_unexpected_crash_is_a_structured_internal_error(recorded_signs, monkeypatch) -> None:
    monkeypatch.setattr(
        "penyaku.gateway.mcp.handlers.prepare_sign",
        lambda args: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    handlers = build_handlers()
    outcome = handlers.sign(input=PDF)
    assert outcome.is_error
    assert outcome.json["error"]["code"] == "INTERNAL_ERROR"
    assert "boom" in outcome.json["error"]["message"]
    assert "Traceback" not in json.dumps(outcome.json)


def test_generate_returns_the_documented_json_and_styles(tmp_path) -> None:
    handlers = build_handlers()
    outcome = handlers.generate(text="P", out_dir=str(tmp_path))
    assert not outcome.is_error
    assert outcome.json["ok"] is True and outcome.json["count"] == 1
    image = outcome.json["images"][0]
    assert {"path", "style", "seed", "width", "height", "missingGlyphs", "fallbackFonts", "usedFonts"} <= set(image)

    styles = handlers.generate(list_styles=True)
    assert [s["id"] for s in styles.json["styles"]][:1]
    assert {"id", "name", "description", "category", "scripts", "fonts"} <= set(styles.json["styles"][0])


def test_preview_payload_mirrors_the_cli_fields(tmp_path) -> None:
    handlers = build_handlers()
    outcome = handlers.preview(input=PDF, image=IMAGE, output=str(tmp_path / "c.png"), **PLACEMENT)
    expected = {
        "ok", "tool", "input", "page", "pageCount", "output", "imageWidth", "imageHeight",
        "pageWidth", "pageHeight", "x", "y", "width", "height", "scale", "grid", "confirmation",
        "imageSizePx", "imagePpi", "imageWarnings",
    }
    assert set(outcome.json) == expected
