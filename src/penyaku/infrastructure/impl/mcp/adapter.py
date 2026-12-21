"""The MCP protocol adapter: the technology edge of the ``penyaku mcp`` gateway.

The gateway (``penyaku.gateway.mcp``) defines what the tools do, in pure Python.
This module owns the ``mcp`` SDK: the tool declarations (their type hints are the
input schemas, mirroring the CLI options), the JSON/image content blocks of a
result, and the stdio transport. Handlers arrive injected, so nothing here needs
to import the gateway.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any, Protocol

from mcp.server import MCPServer
from mcp.types import CallToolResult, ImageContent, TextContent

from penyaku import __version__

PROGRAM = "penyaku"
COORDINATES = (
    "Coordinates: points from the visible page's top-left (CropBox applied, rotation honoured), "
    "the same for every tool."
)
GATE_SUMMARY = (
    "Human-approval gate: a visible signature (image or placement given) only signs with "
    "'confirm_token', the one-time token a 'preview' call of the same document, image and "
    "placement returns. Show the returned composite picture to a human between the two calls."
)

DEFAULT_CONVERSION_TIMEOUT_SECONDS = 120.0
DEFAULT_GENERATED_STYLE = "auto"
DEFAULT_PREVIEW_SCALE = 2.0
DEFAULT_MAX_PPI = 600.0
DEFAULT_OUTPUT_DIRECTORY = "."

MAX_EMBEDDED_IMAGE_BYTES = 8 * 1024 * 1024
"""Composites up to this size travel inline as an image content block; larger ones only as a path."""


class ToolHandlers(Protocol):
    """The gateway handlers, structurally typed (importing them here would invert the dependency)."""

    def sign(self, **arguments: Any) -> Any: ...
    def convert(self, **arguments: Any) -> Any: ...
    def generate(self, **arguments: Any) -> Any: ...
    def preview(self, **arguments: Any) -> Any: ...


def build_mcp_server(handlers: ToolHandlers) -> MCPServer:
    """The penyaku MCP server: four tools mirroring the CLI verbs, served over stdio by ``run()``."""
    server = MCPServer(
        name=PROGRAM,
        version=__version__,
        instructions=(
            f"{PROGRAM} signs PDFs locally and offline: convert Office documents to PDF, generate "
            "signature artwork, preview where a signature lands, sign. The tools mirror the penyaku "
            f"CLI verbs one to one and return structured JSON. {COORDINATES} {GATE_SUMMARY}"
        ),
    )

    @server.tool()
    def convert(
        input: str,
        output: str | None = None,
        soffice: str | None = None,
        timeout: float = DEFAULT_CONVERSION_TIMEOUT_SECONDS,
    ):
        """Convert an Office document (.docx .xlsx .pptx .doc .xls .ppt) to PDF with the local LibreOffice.

        INPUT itself is never modified; the PDF lands next to it by default. 'timeout' is how many
        seconds LibreOffice may take before it is killed.
        """
        return _result(handlers.convert(input=input, output=output, soffice=soffice, timeout=timeout))

    @server.tool()
    def generate(
        text: str | None = None,
        list_styles: bool = False,
        style: str = DEFAULT_GENERATED_STYLE,
        count: int = 1,
        seed: int | None = None,
        out_dir: str = DEFAULT_OUTPUT_DIRECTORY,
        width: int | None = None,
        height: int | None = None,
        ink: str | None = None,
        background: str | None = None,
        font: list[str] | None = None,
        padding: int | None = None,
    ):
        """Generate handwritten-looking signature artwork (transparent PNGs) from TEXT, ready for 'sign'.

        The same 'seed' reproduces the same picture. 'style' is a style id or 'auto' (picked by the
        text's script); pass 'list_styles' to list the built-in styles instead of drawing. PNG files
        land in 'out_dir' and in the result's 'images'.
        """
        return _result(
            handlers.generate(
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
        )

    @server.tool()
    def preview(
        input: str,
        image: str,
        page: int,
        x: float,
        y: float,
        width: float,
        height: float,
        scale: float = DEFAULT_PREVIEW_SCALE,
        grid: bool = False,
        output: str | None = None,
        name: str | None = None,
        max_ppi: float = DEFAULT_MAX_PPI,
    ):
        """Render one PDF page with the signature image at the given rectangle into a composite PNG.

        The composite (inline image block + 'output' path) shows exactly where the signature would
        land; show it to a human. The result carries a one-time 'confirmToken' (inside the
        'confirmation' object) bound to this document, image, placement and 'name' (the signer the
        token is for; the later 'sign' call must repeat it). x, y, width and height are required,
        in points from the visible page's top-left, exactly as 'penyaku preview' demands. 'scale'
        is pixels per point (> 0, at most 8). 'max_ppi' is the oversampling cap in ppi: an axis
        above it is resampled down (LANCZOS); 0 = never resample.
        """
        return _result(
            handlers.preview(
                input=input,
                image=image,
                page=page,
                x=x,
                y=y,
                width=width,
                height=height,
                scale=scale,
                grid=grid,
                output=output,
                name=name,
                max_ppi=max_ppi,
            )
        )

    @server.tool()
    def sign(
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
    ):
        """Sign a PDF with a picture, a certificate, or both (mirrors 'penyaku sign'; INPUT is never modified).

        Place a picture with 'image' plus the placement fields; sign a certificate alone with
        'pkcs12' or 'cert'+'key', optionally 'invisible' (nothing drawn; not gated). The passphrase
        comes from 'password_file' or 'password_env' - never inline; the variable must be set in the
        penyaku mcp process. A visible signature needs 'confirm_token' from 'preview'.
        """
        return _result(
            handlers.sign(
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
                confirm_token=confirm_token,
                max_ppi=max_ppi,
            )
        )

    return server


def _result(outcome: Any) -> CallToolResult:
    """The gateway outcome as content: the JSON document as text, plus the composite as an image on previews."""
    content: list[Any] = [
        TextContent(type="text", text=json.dumps(outcome.json, ensure_ascii=False))
    ]
    image_path = outcome.image_path
    if image_path is not None and not outcome.is_error:
        path = Path(image_path)
        if path.is_file() and path.stat().st_size <= MAX_EMBEDDED_IMAGE_BYTES:
            content.append(
                ImageContent(
                    type="image",
                    data=base64.b64encode(path.read_bytes()).decode("ascii"),
                    mime_type="image/png",
                )
            )
    return CallToolResult(
        content=content,
        structured_content=None if outcome.is_error else outcome.json,
        is_error=outcome.is_error,
    )
