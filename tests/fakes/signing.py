"""Test doubles for the signing ports.

* ``FakePdfInspectorClient`` – Fake: returns a prepared document (or raises a prepared error).
* ``SpyPdfSigningClient`` – Spy: records what the use case asked for, can be programmed to fail.
* ``StubPassphrasePromptClient`` – Test Stub: hands out a fixed passphrase or raises.
* ``FakePdfPageRendererClient`` – Fake: reports a prepared image size, records what it was asked to render.
* ``StubPlacementEditorClient`` – Test Stub: hands out a prepared placement (or raises), records the session.
"""

from __future__ import annotations

from pathlib import Path

from penyaku.domain.signing.model.credentials import SecretPassphrase
from penyaku.domain.signing.model.page_image import PageImage, PageImageSize
from penyaku.domain.signing.model.pdf_document import PdfDocument
from penyaku.domain.signing.model.placement_session import PlacementSession
from penyaku.domain.signing.model.preview_timeout import PreviewTimeout
from penyaku.domain.signing.model.image_resolution import PreparedImageResolution
from penyaku.domain.signing.model.render_scale import RenderScale
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.domain.signing.model.signature_request import SignatureRequest

A4 = (595.0, 842.0)


class FakePdfInspectorClient:
    def __init__(self, document: PdfDocument | None = None, error: Exception | None = None) -> None:
        self.document = document
        self.error = error
        self.inspected: list[Path] = []

    def inspect(self, pdf_path: Path) -> PdfDocument:
        self.inspected.append(pdf_path)
        if self.error is not None:
            raise self.error
        assert self.document is not None
        return self.document


class SpyPdfSigningClient:
    def __init__(self, certificate_error: Exception | None = None, failures: int = 1) -> None:
        self.certificate_error = certificate_error
        self.failures_remaining = failures
        self.image_stamps: list[tuple[SignatureRequest, PdfDocument]] = []
        self.certificate_signings: list[tuple[SignatureRequest, PdfDocument, SecretPassphrase | None]] = []

    def stamp_image(self, request: SignatureRequest, document: PdfDocument) -> None:
        self.image_stamps.append((request, document))

    def sign_with_certificate(
        self, request: SignatureRequest, document: PdfDocument, passphrase: SecretPassphrase | None
    ) -> None:
        self.certificate_signings.append((request, document, passphrase))
        if self.certificate_error is not None and self.failures_remaining > 0:
            self.failures_remaining -= 1
            raise self.certificate_error


class StubPassphrasePromptClient:
    def __init__(self, passphrase: str | None = None, error: Exception | None = None) -> None:
        self.passphrase = passphrase
        self.error = error
        self.prompts = 0

    def ask_passphrase(self) -> SecretPassphrase:
        self.prompts += 1
        if self.error is not None:
            raise self.error
        assert self.passphrase is not None
        return SecretPassphrase(self.passphrase)


class FakeSignatureImagePreparerClient:
    """Prepares nothing: the given size is the embedded one, warnings stay empty."""

    def __init__(self, image_size: tuple[int, int] = (600, 300)) -> None:
        self.image_size = image_size

    def prepare(self, image_path, rectangle_pt, max_ppi) -> PreparedImageResolution:
        from penyaku.domain.signing.model.image_resolution import ImageResolution, effective_ppi

        resolution = ImageResolution(size_px=self.image_size, ppi=effective_ppi(self.image_size, rectangle_pt))
        return PreparedImageResolution(resolution=resolution, warnings=())


class FakePdfPageRendererClient:
    def __init__(self, image_size: tuple[int, int] = (600, 300), error: Exception | None = None) -> None:
        self.image_size = image_size
        self.error = error
        self.sized_images: list[Path] = []
        self.stamped: list[tuple[SignatureRequest, PdfDocument, RenderScale, bool]] = []
        self.rendered: list[tuple[Path, int, RenderScale]] = []

    def signature_image_size(self, image_path: Path) -> tuple[int, int]:
        self.sized_images.append(image_path)
        if self.error is not None:
            raise self.error
        return self.image_size

    def embedded_image_size(self, request: SignatureRequest) -> tuple[int, int]:
        """The fake stamps nothing; the prepared size equals the given one."""
        prepared = FakeSignatureImagePreparerClient(self.image_size).prepare(
            request.image, (request.placement.width, request.placement.height), request.max_ppi
        )
        return prepared.resolution.size_px

    def render_page(self, pdf_path: Path, page: int, scale: RenderScale) -> PageImage:
        self.rendered.append((pdf_path, page, scale))
        return PageImage(size=PageImageSize(1190, 1684), png=b"\x89PNG")

    def render_stamped_page(
        self, request: SignatureRequest, document: PdfDocument, scale: RenderScale, grid: bool
    ) -> PageImageSize:
        self.stamped.append((request, document, scale, grid))
        return PageImageSize(1190, 1684)


class StubPlacementEditorClient:
    def __init__(self, placement: SignaturePlacement | None = None, error: Exception | None = None) -> None:
        self.placement = placement
        self.error = error
        self.sessions: list[tuple[PlacementSession, PreviewTimeout | None]] = []

    def choose_placement(self, session: PlacementSession, timeout: PreviewTimeout | None) -> SignaturePlacement:
        self.sessions.append((session, timeout))
        if self.error is not None:
            raise self.error
        assert self.placement is not None
        return self.placement
