"""Render pages with PDFium (pypdfium2) as the viewer displays them.

The composite of ``preview`` is produced by the real stamping of an image
signature (``PdfSigningClient.stamp_image``, on a temporary copy) and then
rasterised, so CropBox, ``/Rotate`` and the stretched image are exactly what
``penyaku sign --image`` produces; there is no second coordinate mapping here.
"""

from __future__ import annotations

import tempfile
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

from penyaku.domain.common.io_errors import (
    translated_read_errors,
)
from penyaku.domain.signing.acl.pdf_clients import PdfInspectorClient, PdfSigningClient
from penyaku.domain.signing.errors import PreviewFailedError
from penyaku.domain.signing.model.page_image import PageImage, PageImageSize
from penyaku.domain.signing.model.image_resolution import PreparedImageResolution
from penyaku.domain.signing.model.pdf_document import PdfDocument
from penyaku.domain.signing.model.render_scale import RenderScale
from penyaku.domain.signing.model.signature_request import SignatureRequest
from penyaku.infrastructure.impl.core.common.atomic_output import write_atomically
from penyaku.infrastructure.impl.core.signing.acl.coordinate_grid import (
    draw_coordinate_grid,
)
from penyaku.infrastructure.impl.core.signing.acl.signature_appearance import (
    load_signature_image,
    prepare_signature_image,
)


class PdfiumPdfPageRendererClient:
    """``PdfPageRendererClient`` backed by PDFium; stamps through ``stamper`` (the signer of ``sign``)."""

    def __init__(self, stamper: PdfSigningClient, inspector: PdfInspectorClient) -> None:
        self._stamper = stamper
        self._inspector = inspector

    def signature_image_size(self, image_path: Path) -> tuple[int, int]:
        with load_signature_image(image_path) as image:
            return image.size

    def embedded_image_resolution(self, request: SignatureRequest) -> PreparedImageResolution:
        """What the stamp embeds: the image prepared exactly as ``stamp_image`` prepares it."""
        document = self._inspector.inspect(request.source)
        placement = request.placement
        assert placement is not None
        geometry = document.geometry_for(placement.page)
        return prepare_signature_image(
            load_signature_image(request.image), (placement.width, placement.height), request.max_ppi
        ).report

    def render_page(self, pdf_path: Path, page: int, scale: RenderScale) -> PageImage:
        image = _rasterise(pdf_path, page, scale)
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        return PageImage(size=PageImageSize(*image.size), png=buffer.getvalue())

    def render_stamped_page(
        self,
        request: SignatureRequest,
        document: PdfDocument,
        scale: RenderScale,
        grid: bool,
    ) -> PageImageSize:
        with tempfile.TemporaryDirectory(prefix="penyaku-preview-") as workspace:
            stamped = Path(workspace) / "stamped.pdf"
            self._stamper.stamp_image(replace(request, output=stamped), document)
            image = _rasterise(stamped, request.placement.page, scale)
        if grid:
            draw_coordinate_grid(
                image, scale, document.geometry_for(request.placement.page), request.placement
            )
        write_atomically(request.output, lambda stream: image.save(stream, format="PNG"))
        return PageImageSize(*image.size)


def _rasterise(pdf_path: Path, page: int, scale: RenderScale) -> Image.Image:
    """One page as displayed, as an RGB image with white paper; PDFium's failures become ``PreviewFailedError``."""
    try:
        with translated_read_errors(pdf_path, "input PDF"):
            document = pdfium.PdfDocument(str(pdf_path))
        try:
            rendered = document[page - 1].render(scale=scale.value)
            try:
                bitmap = rendered.to_pil()
                return bitmap if bitmap.mode == "RGB" else bitmap.convert("RGB")
            finally:
                rendered.close()
        finally:
            document.close()
    except pdfium.PdfiumError as error:
        raise PreviewFailedError(f"page {page} of {pdf_path} could not be rendered ({error})") from None
