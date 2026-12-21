"""Tool results and failures as structured JSON, mirroring the CLI ``--json`` payloads.

Every tool returns one JSON object: ``ok`` plus ``tool`` on the envelope, the same
field names the CLI presenter documents for the matching command, and - on failure -
an ``error`` object with ``code``, ``category``, ``message`` and a ``hint``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from penyaku.gateway.cli.error_mapper import failure_message, map_failure

# Hints keyed by the CLI's stable error codes; anything else falls back to its category.
_HINTS: dict[str, str] = {
    "USAGE_ERROR": "every tool argument mirrors a penyaku CLI option; placement fields (page, x, y, width, height) belong together",
    "INPUT_NOT_FOUND": "check that the input file exists and is readable by the penyaku mcp process",
    "INPUT_UNREADABLE": "check the file permissions of the input",
    "OUTPUT_UNWRITABLE": "check that the output location is writable by the penyaku mcp process",
    "INVALID_PDF": "the input is not a readable PDF",
    "UNSUPPORTED_FORMAT": "convert only supports .docx .xlsx .pptx .doc .xls .ppt",
    "CONVERSION_ENGINE_NOT_FOUND": "check that LibreOffice (soffice) is installed, or pass the 'soffice' argument",
    "PASSPHRASE_MISSING": "give the private key's passphrase through 'password_file' or 'password_env' (never inline)",
    "UNKNOWN_STYLE": "pick a style id from the generate tool's styles list, or leave it unset for 'auto'",
}
_CATEGORY_HINTS: dict[str, str] = {
    "usage": "check the tool's input schema; the fields mirror the penyaku CLI options exactly",
    "input": "check that the input file exists and is readable by the penyaku mcp process",
    "conversion": "check that LibreOffice (soffice) is installed, or pass the 'soffice' argument",
    "signing": "check the certificate/key files and the passphrase source ('password_file' or 'password_env')",
    "internal": "this is a bug in penyaku: report it with the tool name and this error code",
}


@dataclass(frozen=True)
class ToolOutcome:
    """What a tool handler produced: its JSON document and, for previews, the composite picture."""

    json: dict
    image_path: Path | None = None
    is_error: bool = False


def success(tool: str, payload: dict) -> ToolOutcome:
    return ToolOutcome(json={"ok": True, "tool": tool, **payload})


def failure(tool: str | None, error: BaseException) -> ToolOutcome:
    mapped = map_failure(error)
    return ToolOutcome(
        json={
            "ok": False,
            "tool": tool,
            "error": {
                "code": mapped.code,
                "category": mapped.category,
                "message": failure_message(error),
                "hint": _hint_for(mapped.code, mapped.category),
            },
        },
        is_error=True,
    )


def gate_failure(tool: str, code: str, message: str, hint: str) -> ToolOutcome:
    """A refusal from the human-approval gate: its own category, so agents can tell it apart."""
    return ToolOutcome(
        json={
            "ok": False,
            "tool": tool,
            "error": {"code": code, "category": "confirmation", "message": message, "hint": hint},
        },
        is_error=True,
    )


def internal_failure(tool: str | None, error: BaseException) -> ToolOutcome:
    """Every unexpected exception, reported in the same JSON shape - never a bare traceback."""
    message = f"internal error ({type(error).__name__}): {error}"
    return ToolOutcome(
        json={
            "ok": False,
            "tool": tool,
            "error": {
                "code": "INTERNAL_ERROR",
                "category": "internal",
                "message": message,
                "hint": _CATEGORY_HINTS["internal"],
            },
        },
        is_error=True,
    )


def _hint_for(code: str, category: str) -> str:
    if code in _HINTS:
        return _HINTS[code]
    return _CATEGORY_HINTS.get(category, _CATEGORY_HINTS["internal"])


def converted_pdf(result: Any) -> dict:
    """The fields of ``penyaku convert --json``."""
    return {"input": str(result.source), "output": str(result.output), "pages": result.page_count}


def generated_artwork(result: Any) -> dict:
    """The fields of ``penyaku generate --json``."""
    return {
        "text": result.text,
        "style": result.style.id,
        "seed": result.seed,
        "count": len(result.images),
        "images": [
            {
                "path": str(artwork.path),
                "style": result.style.id,
                "seed": artwork.image.seed,
                "width": artwork.image.width,
                "height": artwork.image.height,
                "missingGlyphs": list(artwork.image.missing_glyphs),
                "fallbackFonts": list(artwork.image.fallback_fonts),
                "usedFonts": list(artwork.image.used_fonts),
            }
            for artwork in result.images
        ],
    }


def artwork_styles(styles: Any) -> dict:
    """The fields of ``penyaku generate --list-styles --json``."""
    return {
        "styles": [
            {
                "id": style.id,
                "name": style.name,
                "description": style.description,
                "category": style.category,
                "scripts": list(style.scripts),
                "fonts": list(style.fonts),
            }
            for style in styles
        ],
    }


def signature_preview(result: Any, confirmation: dict) -> dict:
    """The fields of ``penyaku preview --json`` plus the gate's confirmation fragment."""
    placement = result.placement
    return {
        "input": str(result.source),
        "page": result.page,
        "pageCount": result.page_count,
        "output": str(result.output),
        "imageWidth": result.image_width,
        "imageHeight": result.image_height,
        "pageWidth": result.page_width,
        "pageHeight": result.page_height,
        "x": placement.x,
        "y": placement.y,
        "width": placement.width,
        "height": placement.height,
        "scale": result.scale.value,
        "grid": result.grid,
        "confirmation": confirmation,
    }


def signed_pdf(result: Any) -> dict:
    """The fields of ``penyaku sign --json``."""
    return {
        "input": str(result.source),
        "output": str(result.output),
        "signatureKind": result.kind.value,
        "visible": result.visible,
        "page": result.page,
        "pageCount": result.page_count,
    }


def artwork_payload(result: Any) -> dict:
    """A generate result is either the styles table or the generated pictures."""
    if isinstance(result, tuple):
        return artwork_styles(result)
    return generated_artwork(result)
