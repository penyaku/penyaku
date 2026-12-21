"""Composition root: the only module that instantiates concrete adapters.

Everything else depends on the domain's ports; the wiring below decides which
technology fulfils them (pypdf/PyHanko for signing, PDFium for page rendering,
LibreOffice for conversion, the terminal for passphrase prompts and a local web
page for the interactive preview).
"""

from __future__ import annotations

from typing import Any

from penyaku.config.settings import CoreCliSettings, settings_from_environment
from penyaku.domain.artwork.application.generate_signature_artwork import (
    GenerateSignatureArtwork,
)
from penyaku.domain.conversion.application.convert_to_pdf import ConvertToPdf
from penyaku.domain.signing.application.preview_signature_placement import (
    PreviewSignaturePlacement,
)
from penyaku.domain.signing.application.sign_pdf import SignPdf
from penyaku.infrastructure.impl.core.artwork.acl.font_perturbation_generator import (
    FontPerturbationArtworkGenerator,
)
from penyaku.infrastructure.impl.core.artwork.acl.png_artwork_store import (
    PngArtworkStoreClient,
)
from penyaku.infrastructure.impl.core.conversion.acl.libreoffice_converter import (
    LibreOfficeDocumentConversionClient,
)
from penyaku.infrastructure.impl.core.signing.acl.local_placement_editor import (
    LocalHttpPlacementEditor,
)
from penyaku.infrastructure.impl.core.signing.acl.passphrase_prompt import (
    TerminalPassphrasePromptClient,
)
from penyaku.infrastructure.impl.core.signing.acl.signature_appearance import (
    PillowSignatureImagePreparerClient,
)
from penyaku.infrastructure.impl.core.signing.acl.pdf_inspector import (
    PypdfPdfInspectorClient,
)
from penyaku.infrastructure.impl.core.signing.acl.pdf_page_renderer import (
    PdfiumPdfPageRendererClient,
)
from penyaku.infrastructure.impl.core.signing.acl.pdf_signer import (
    PyHankoPdfSigningClient,
)


def build_sign_pdf() -> SignPdf:
    return SignPdf(
        pdf_inspector=PypdfPdfInspectorClient(),
        pdf_signer=PyHankoPdfSigningClient(),
        passphrase_prompt=TerminalPassphrasePromptClient(),
        image_preparer=PillowSignatureImagePreparerClient(),
    )


def build_convert_to_pdf(settings: CoreCliSettings | None = None) -> ConvertToPdf:
    settings = settings or settings_from_environment()
    return ConvertToPdf(
        document_converter=LibreOfficeDocumentConversionClient(settings.soffice_override)
    )


def build_preview_signature_placement(settings: CoreCliSettings | None = None) -> PreviewSignaturePlacement:
    """Previews through the real thing: the renderer stamps with the signer that ``sign`` uses."""
    settings = settings or settings_from_environment()
    renderer = PdfiumPdfPageRendererClient(stamper=PyHankoPdfSigningClient(), inspector=PypdfPdfInspectorClient())
    return PreviewSignaturePlacement(
        pdf_inspector=PypdfPdfInspectorClient(),
        page_renderer=renderer,
        placement_editor=LocalHttpPlacementEditor(
            renderer, settings.preview_host, settings.preview_port, settings.preview_open_browser
        ),
    )


def build_generate_signature_artwork() -> GenerateSignatureArtwork:
    return GenerateSignatureArtwork(
        generator=FontPerturbationArtworkGenerator(),
        store=PngArtworkStoreClient(),
    )


def build_mcp_server(handlers: Any) -> Any:
    """The MCP protocol server for the gateway handlers.

    The ``mcp`` SDK import stays lazy: only ``penyaku mcp`` pays for it, the other
    commands start just as fast as before.
    """
    from penyaku.infrastructure.impl.mcp.adapter import build_mcp_server as build_protocol_server

    return build_protocol_server(handlers)
