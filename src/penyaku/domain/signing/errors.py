"""Errors of the signing bounded context.

Every error carries a stable ``code`` that the CLI exposes unchanged in its
JSON output; exit codes are assigned by the CLI (gateway) layer.
"""

from __future__ import annotations

from penyaku.domain.common.errors import CoreCliError


class SigningError(CoreCliError):
    """Base class of signing failures."""


class InvalidSignatureRequestError(SigningError):
    """The requested combination of image, placement and credentials is not a known signature kind."""

    code = "INVALID_SIGNATURE_REQUEST"


class InvalidSignaturePlacementError(SigningError):
    """A placement value is not a finite, positive rectangle on a 1-based page."""

    code = "INVALID_PLACEMENT"


class PageOutOfRangeError(SigningError):
    """The placement refers to a page the document does not have."""

    code = "PAGE_OUT_OF_RANGE"

    def __init__(self, page: int, page_count: int) -> None:
        super().__init__(
            f"page {page} does not exist: the document has {page_count} page(s)"
        )
        self.page = page
        self.page_count = page_count


class PlacementOutOfBoundsError(SigningError):
    """The signature rectangle does not fit inside the visible page."""

    code = "PLACEMENT_OUT_OF_BOUNDS"

    def __init__(self, placement, geometry, violation: str) -> None:
        super().__init__(
            f"signature rectangle {placement.describe()} is outside the visible "
            f"page {placement.page} ({geometry.visible_width:g} x "
            f"{geometry.visible_height:g} pt, rotation {geometry.rotation}): {violation}"
        )
        self.placement = placement
        self.geometry = geometry


class PdfEncryptedError(SigningError):
    """The PDF is encrypted; signing encrypted documents is not supported."""

    code = "ENCRYPTED_PDF_UNSUPPORTED"

    def __init__(self, path) -> None:
        super().__init__(f"encrypted PDF is not supported: {path}")


class InvalidPdfError(SigningError):
    """The file is not a readable, well-formed (unencrypted) PDF."""

    code = "INVALID_PDF"


class InvalidSignatureImageError(SigningError):
    """The signature image cannot be decoded as PNG or JPEG."""

    code = "INVALID_IMAGE"


class PassphraseRequiredError(SigningError):
    """The private key is locked and no passphrase is available."""

    code = "PASSPHRASE_MISSING"


class CertificateCredentialsError(SigningError):
    """The certificate/private key material could not be loaded or does not match."""

    code = "CREDENTIALS_ERROR"


class PdfSigningFailedError(SigningError):
    """The signing engine failed for a reason the user cannot correct."""

    code = "SIGNING_FAILED"


class InvalidRenderScaleError(SigningError):
    """The rendering scale of a preview is not a positive number of pixels per point."""

    code = "INVALID_SCALE"


class InvalidPreviewTimeoutError(SigningError):
    """The preview's wait for a decision is not a positive number of seconds."""

    code = "INVALID_TIMEOUT"


class PreviewError(SigningError):
    """Base class of preview failures: rendering, the local page, the wait for a decision."""


class PreviewFailedError(PreviewError):
    """A page could not be rendered, or the local page of the interactive preview could not be served."""

    code = "PREVIEW_FAILED"


class PreviewTimedOutError(PreviewError):
    """Nobody confirmed or cancelled the position within the configured time."""

    code = "PREVIEW_TIMEOUT"


class PreviewCancelledError(PreviewError):
    """The user cancelled the interactive placement: no position was chosen."""

    code = "PREVIEW_CANCELLED"
