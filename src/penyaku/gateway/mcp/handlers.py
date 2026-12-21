"""The four tool operations of the MCP server, in pure Python (no ``mcp`` SDK here).

Each handler mirrors one CLI verb: the same arguments, the same domain rules, the same
use cases through the composition root - only the surface differs. Results come back as
JSON payloads (``payloads.py``); failures as structured errors, never tracebacks.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

from penyaku.composition import build_sign_pdf
from penyaku.config.settings import DEFAULT_PREVIEW_HOST, DEFAULT_PREVIEW_PORT, DEFAULT_CONVERSION_TIMEOUT_SECONDS
from penyaku.domain.signing.application.param.sign_pdf_param import SignPdfParam
from penyaku.domain.signing.model.render_scale import DEFAULT_RENDER_SCALE
from penyaku.gateway.cli.commands.convert import run_convert
from penyaku.gateway.cli.commands.generate import run_generate
from penyaku.domain.signing.model.image_resolution import DEFAULT_MAX_PPI
from penyaku.gateway.cli.commands.preview import run_preview
from penyaku.gateway.cli.commands.sign import prepare_sign
from penyaku.gateway.mcp.gate import (
    ConfirmationGate,
    GateError,
    PlacementBinding,
    sha256_of_file,
)
from penyaku.gateway.mcp.payloads import (
    ToolOutcome,
    artwork_payload,
    converted_pdf,
    failure,
    gate_failure,
    signature_preview,
    signed_pdf,
)


@dataclass(frozen=True)
class McpHandlers:
    """The four tool operations, as injected callables so the protocol adapter needs no gateway import."""

    sign: Callable[..., ToolOutcome]
    convert: Callable[..., ToolOutcome]
    generate: Callable[..., ToolOutcome]
    preview: Callable[..., ToolOutcome]


def build_handlers(gate: ConfirmationGate | None = None) -> McpHandlers:
    gate = gate or ConfirmationGate()
    return McpHandlers(
        sign=lambda **arguments: _guarded("sign", _sign, gate, arguments),
        convert=lambda **arguments: _guarded("convert", _convert, gate, arguments),
        generate=lambda **arguments: _guarded("generate", _generate, gate, arguments),
        preview=lambda **arguments: _guarded("preview", _preview, gate, arguments),
    )


def _guarded(
    tool: str,
    operation: Callable[..., ToolOutcome],
    gate: ConfirmationGate,
    arguments: dict[str, Any],
) -> ToolOutcome:
    """One boundary: gate refusals, CLI-mapped errors and crashes all come back as JSON."""
    try:
        return operation(gate=gate, **arguments)
    except GateError as error:
        return gate_failure(tool, error.code, error.message, error.hint)
    except Exception as error:  # noqa: BLE001 - the MCP boundary reports every failure, it never crashes
        return failure(tool, error)


def _sign(
    gate: ConfirmationGate,
    *,
    input: str,
    output: str | None = None,
    page: int | None = None,
    x: float | None = None,
    y: float | None = None,
    width: float | None = None,
    height: float | None = None,
    image: str | None = None,
    invisible: bool = False,
    pkcs12: str | None = None,
    cert: str | None = None,
    key: str | None = None,
    password_file: str | None = None,
    password_env: str | None = None,
    name: str | None = None,
    location: str | None = None,
    reason: str | None = None,
    contact_info: str | None = None,
    pades: bool = False,
    confirm_token: str | None = None,
    max_ppi: float = DEFAULT_MAX_PPI,
) -> ToolOutcome:
    """Mirror ``penyaku sign``; a visible placement only signs with a confirmed gate token."""
    args = SimpleNamespace(
        input=input,
        output=output,
        page=page,
        x=x,
        y=y,
        width=width,
        height=height,
        image=image,
        invisible=invisible,
        pkcs12=pkcs12,
        cert=cert,
        key=key,
        password_file=password_file,
        password_env=password_env,
        name=name,
        location=location,
        reason=reason,
        contact_info=contact_info,
        pades=pades,
        max_ppi=max_ppi,
    )
    request, passphrase = prepare_sign(args)
    if request.placement is not None:
        # Invisible certificate signatures place nothing to look at; the gate covers what a human
        # can see (see ADR 0010).
        gate.validate_and_consume(confirm_token, _approved_binding(request))
    result = build_sign_pdf().sign(SignPdfParam(request=request, passphrase=passphrase))
    return ToolOutcome(json={"ok": True, "tool": "sign", **signed_pdf(result)})


def _convert(
    gate: ConfirmationGate,
    *,
    input: str,
    output: str | None = None,
    soffice: str | None = None,
    timeout: float | None = None,
) -> ToolOutcome:
    """Mirror ``penyaku convert``."""
    args = SimpleNamespace(
        input=input,
        output=output,
        soffice=soffice,
        timeout=DEFAULT_CONVERSION_TIMEOUT_SECONDS if timeout is None else timeout,
    )
    result = run_convert(args)
    return ToolOutcome(json={"ok": True, "tool": "convert", **converted_pdf(result)})


def _generate(
    gate: ConfirmationGate,
    *,
    text: str | None = None,
    list_styles: bool = False,
    style: str = "auto",
    count: int = 1,
    seed: int | None = None,
    out_dir: str = ".",
    width: int | None = None,
    height: int | None = None,
    ink: str | None = None,
    background: str | None = None,
    font: list[str] | None = None,
    padding: int | None = None,
) -> ToolOutcome:
    """Mirror ``penyaku generate`` (including ``list_styles``)."""
    args = SimpleNamespace(
        text=text,
        list_styles=list_styles,
        style=style,
        count=count,
        seed=seed,
        out_dir=out_dir,
        width=width,
        height=height,
        ink=ink,
        background=background,
        font=font,
        padding=padding,
    )
    result = run_generate(args)
    return ToolOutcome(json={"ok": True, "tool": "generate", **artwork_payload(result)})


def _preview(
    gate: ConfirmationGate,
    *,
    input: str,
    image: str,
    page: int,
    x: float | None = None,
    y: float | None = None,
    width: float | None = None,
    height: float | None = None,
    scale: float = DEFAULT_RENDER_SCALE,
    grid: bool = False,
    output: str | None = None,
    name: str | None = None,
    max_ppi: float = DEFAULT_MAX_PPI,
) -> ToolOutcome:
    """Mirror ``penyaku preview`` in composite mode and mint the gate's confirmation token.

    ``name`` binds the token to one signer: the later sign call must repeat it.
    """
    args = SimpleNamespace(
        input=input,
        image=image,
        scale=scale,
        grid=grid,
        ui=False,
        page=page,
        x=x,
        y=y,
        width=width,
        height=height,
        max_ppi=max_ppi,
        output=output,
        host=DEFAULT_PREVIEW_HOST,
        port=DEFAULT_PREVIEW_PORT,
        timeout=None,
        no_open=None,
    )
    result = run_preview(args)
    binding = PlacementBinding(
        signer=name or "",
        source_sha256=sha256_of_file(result.source),
        image_sha256=sha256_of_file(_absolute(image)),
        page=result.page,
        x=result.placement.x,
        y=result.placement.y,
        width=result.placement.width,
        height=result.placement.height,
    )
    confirmation = gate.issue(binding)
    return ToolOutcome(
        json={"ok": True, "tool": "preview", **signature_preview(result, confirmation)},
        image_path=result.output,
    )


def _approved_binding(request: Any) -> PlacementBinding:
    """What the preview approved, recomputed from the sign request itself (hashes of the real files)."""
    return PlacementBinding(
        signer=request.metadata.name or "",
        source_sha256=sha256_of_file(request.source),
        image_sha256="" if request.image is None else sha256_of_file(request.image),
        page=request.placement.page,
        x=request.placement.x,
        y=request.placement.y,
        width=request.placement.width,
        height=request.placement.height,
    )


def _absolute(path: str) -> Path:
    return Path(path).expanduser().resolve()
