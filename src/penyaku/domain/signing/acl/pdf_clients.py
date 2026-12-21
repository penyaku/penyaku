"""Ports (ACL interfaces) the signing use cases depend on.

The use cases only see these Protocols; concrete PyHanko/pypdf/PDFium/terminal/local
page adapters live in ``infrastructure/impl/core/signing/acl``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from penyaku.domain.signing.model.credentials import SecretPassphrase
from penyaku.domain.signing.model.image_resolution import MaxPpi, PreparedImageResolution
from penyaku.domain.signing.model.page_image import PageImage, PageImageSize
from penyaku.domain.signing.model.pdf_document import PdfDocument
from penyaku.domain.signing.model.placement_session import PlacementSession
from penyaku.domain.signing.model.preview_timeout import PreviewTimeout
from penyaku.domain.signing.model.render_scale import RenderScale
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.domain.signing.model.signature_request import SignatureRequest


class PdfInspectorClient(Protocol):
    """Opens a PDF for signing and reports its pages."""

    def inspect(self, pdf_path: Path) -> PdfDocument:
        """Return the document with the geometry of every page.

        Raises ``InputNotFoundError``/``InputUnreadableError`` when the file
        cannot be read, ``PdfEncryptedError`` for an encrypted PDF and
        ``InvalidPdfError`` for anything that is not a readable PDF.
        """
        ...


class PdfSigningClient(Protocol):
    """Stamps images on pages and produces certificate signatures, always as a new file."""

    def stamp_image(self, request: SignatureRequest, document: PdfDocument) -> None:
        """Write ``request.output`` as ``request.source`` plus the signature image (image signature)."""
        ...

    def sign_with_certificate(
        self,
        request: SignatureRequest,
        document: PdfDocument,
        passphrase: SecretPassphrase | None,
    ) -> None:
        """Write ``request.output`` as ``request.source`` plus a certificate signature.

        Raises ``PassphraseRequiredError`` when the private key is locked and no
        passphrase was supplied, ``CertificateCredentialsError`` when the key
        material is unusable or does not match, ``InvalidSignatureImageError``
        when a visible signature's image cannot be decoded.
        """
        ...


class PassphrasePromptClient(Protocol):
    """Asks the signer for a passphrase when the key turns out to be locked."""

    def ask_passphrase(self) -> SecretPassphrase:
        """Return the passphrase; raise ``PassphraseRequiredError`` when nobody can be asked."""
        ...


class SignatureImagePreparerClient(Protocol):
    """Loads a signature image and prepares it for the rectangle (resampling included)."""

    def prepare(
        self, image_path: Path, rectangle_pt: tuple[float, float], max_ppi: MaxPpi
    ) -> PreparedImageResolution:
        """Decode ``image_path`` and prepare it; errors map to the signing failures."""
        ...


class PdfPageRendererClient(Protocol):
    """Renders pages as the viewer displays them (CropBox applied, then ``/Rotate``)."""

    def signature_image_size(self, image_path: Path) -> tuple[int, int]:
        """Pixel width and height of a PNG/JPEG signature image.

        Raises ``InputNotFoundError``/``InputUnreadableError`` when the file cannot be
        read and ``InvalidSignatureImageError`` when it is not a PNG or JPEG.
        """
        ...

    def render_page(self, pdf_path: Path, page: int, scale: RenderScale) -> PageImage:
        """Render a 1-based page at ``scale`` pixels per point and return it as PNG.

        Raises ``PreviewFailedError`` when the page cannot be rendered.
        """
        ...

    def embedded_image_resolution(self, request: SignatureRequest) -> PreparedImageResolution:
        """The pixels the stamp embedded for ``request``, with their resolution report.

        Raises ``InvalidSignatureImageError``/``InputNotFoundError``/``InputUnreadableError``.
        """
        ...

    def render_stamped_page(
        self,
        request: SignatureRequest,
        document: PdfDocument,
        scale: RenderScale,
        grid: bool,
    ) -> PageImageSize:
        """Write ``request.output`` as a PNG of ``request.placement.page`` with the image stamped.

        The image goes through the same stamping as an image signature (and nothing
        else: no cryptographic signature), so the picture shows exactly what
        ``PdfSigningClient.stamp_image`` produces. With ``grid`` a coordinate grid
        labelled in points and the rectangle's outline are drawn over the page.
        The output is written atomically; ``INPUT`` is never modified.
        """
        ...


class PlacementEditorClient(Protocol):
    """Shows the page and lets a human move the signature image to its final place."""

    def choose_placement(
        self, session: PlacementSession, timeout: PreviewTimeout | None
    ) -> SignaturePlacement:
        """Block until the placement is confirmed and return it.

        Raises ``PreviewCancelledError`` when the human cancels,
        ``PreviewTimedOutError`` when ``timeout`` expires first and
        ``PreviewFailedError`` when the editor cannot be presented.
        """
        ...
