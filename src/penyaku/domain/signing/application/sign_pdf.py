"""Use case: produce a signed copy of a PDF."""

from __future__ import annotations

from penyaku.domain.signing.acl.pdf_clients import (
    SignatureImagePreparerClient,
    PassphrasePromptClient,
    PdfInspectorClient,
    PdfSigningClient,
)
from penyaku.domain.signing.application.param.sign_pdf_param import (
    SignedPdf,
    SignPdfParam,
)
from penyaku.domain.signing.errors import PassphraseRequiredError
from penyaku.domain.signing.model.signature_request import SignatureKind


class SignPdf:
    """Signs a PDF as a new file, never touching the original."""

    def __init__(
        self,
        pdf_inspector: PdfInspectorClient,
        pdf_signer: PdfSigningClient,
        passphrase_prompt: PassphrasePromptClient,
        image_preparer: SignatureImagePreparerClient,
    ) -> None:
        self._pdf_inspector = pdf_inspector
        self._pdf_signer = pdf_signer
        self._passphrase_prompt = passphrase_prompt
        self._image_preparer = image_preparer

    def sign(self, param: SignPdfParam) -> SignedPdf:
        request = param.request
        document = self._pdf_inspector.inspect(request.source)
        request.ensure_placeable_on(document)
        image_fields = self._image_fields(request, document) if request.image else {}

        if request.kind is SignatureKind.IMAGE:
            self._pdf_signer.stamp_image(request, document)
        else:
            self._sign_with_certificate(request, document, param.passphrase)

        return SignedPdf(
            source=request.source,
            output=request.output,
            kind=request.kind,
            visible=request.is_visible,
            page=None if request.placement is None else request.placement.page,
            page_count=document.page_count,
            **image_fields,
        )

    def _image_fields(self, request, document) -> dict:
        """The resolution fields of the embedded image, if one is being placed."""
        placement = request.placement
        if placement is None or request.image is None:
            return {}
        geometry = document.geometry_for(placement.page)
        rectangle_pt = (placement.width, placement.height)
        prepared = self._image_preparer.prepare(request.image, rectangle_pt, request.max_ppi)
        return {
            "image_resolution": prepared.resolution,
            "image_rectangle_pt": rectangle_pt,
            "image_warnings": prepared.warnings,
        }

    def _sign_with_certificate(self, request, document, passphrase) -> None:
        # A locked key without a passphrase is the one failure the signer can
        # still fix: ask for the passphrase and try once more.
        try:
            self._pdf_signer.sign_with_certificate(request, document, passphrase)
        except PassphraseRequiredError:
            passphrase = self._passphrase_prompt.ask_passphrase()
            self._pdf_signer.sign_with_certificate(request, document, passphrase)
