"""Use case: show where a signature image lands, as a composite picture or in an interactive editor.

Both modes share the placement rules of ``SignPdf``: the same page geometry,
the same ``SignaturePlacement`` validation, and (for the composite) the very
stamping an image signature goes through.
"""

from __future__ import annotations

from penyaku.domain.signing.acl.pdf_clients import (
    PdfInspectorClient,
    PdfPageRendererClient,
    PlacementEditorClient,
)
from penyaku.domain.signing.application.param.preview_signature_placement_param import (
    ChoosePlacementParam,
    ChosenPlacement,
    PreviewParam,
    SignaturePreview,
)
from penyaku.domain.signing.model.placement_session import PlacementSession
from penyaku.domain.signing.model.image_resolution import ImageResolution, effective_ppi, warnings_for
from penyaku.domain.signing.model.signature_placement import SignaturePlacement


class PreviewSignaturePlacement:
    """Previews a placement without ever modifying the document."""

    def __init__(
        self,
        pdf_inspector: PdfInspectorClient,
        page_renderer: PdfPageRendererClient,
        placement_editor: PlacementEditorClient,
    ) -> None:
        self._pdf_inspector = pdf_inspector
        self._page_renderer = page_renderer
        self._placement_editor = placement_editor

    def preview(self, param: PreviewParam) -> SignaturePreview:
        """Write the composite: the page as displayed, with the image stamped where ``sign`` puts it."""
        request = param.request
        document = self._pdf_inspector.inspect(request.source)
        request.ensure_placeable_on(document)
        size = self._page_renderer.render_stamped_page(request, document, param.scale, param.grid)
        geometry = document.geometry_for(request.placement.page)
        rectangle_pt = (request.placement.width, request.placement.height)
        # What the stamp embedded: the renderer reports it, so the numbers describe the real pixels.
        prepared_size = self._page_renderer.embedded_image_size(request)
        return SignaturePreview(
            source=request.source,
            output=request.output,
            page=request.placement.page,
            page_count=document.page_count,
            placement=request.placement,
            page_width=geometry.visible_width,
            page_height=geometry.visible_height,
            image_width=size.width,
            image_height=size.height,
            image_resolution=ImageResolution(
                size_px=prepared_size, ppi=effective_ppi(prepared_size, rectangle_pt)
            ),
            scale=param.scale,
            grid=param.grid,
            image_rectangle_pt=rectangle_pt,
            image_warnings=warnings_for(
                ImageResolution(size_px=prepared_size, ppi=effective_ppi(prepared_size, rectangle_pt)),
                rectangle_pt,
            ),
        )

    def choose_placement(self, param: ChoosePlacementParam) -> ChosenPlacement:
        """Let a human move the image on the rendered page and return the placement they confirmed."""
        document = self._pdf_inspector.inspect(param.source)
        geometry = document.geometry_for(param.page)
        placement = param.placement
        if placement is None:
            placement = SignaturePlacement.centered_on(
                param.page, geometry, self._page_renderer.signature_image_size(param.image)
            )
        placement.ensure_within(geometry)
        session = PlacementSession(
            source=param.source,
            page=param.page,
            geometry=geometry,
            image=param.image,
            placement=placement,
            scale=param.scale,
        )
        chosen = self._placement_editor.choose_placement(session, param.timeout)
        # The editor is an outside boundary (HTTP input); the rule that sign applies is applied here again.
        chosen.ensure_within(geometry)
        return ChosenPlacement(
            source=param.source,
            page=param.page,
            page_count=document.page_count,
            placement=chosen,
        )
