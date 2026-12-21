"""Input and output of the ``SignPdf`` use case."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from penyaku.domain.signing.model.credentials import SecretPassphrase
from penyaku.domain.signing.model.image_resolution import ImageResolution
from penyaku.domain.signing.model.signature_request import (
    SignatureKind,
    SignatureRequest,
)


@dataclass(frozen=True)
class SignPdfParam:
    """What the caller asks for: the signature request and, optionally, a passphrase."""

    request: SignatureRequest
    passphrase: SecretPassphrase | None = None


@dataclass(frozen=True)
class SignedPdf:
    """The outcome of a successful signing."""

    source: Path
    output: Path
    kind: SignatureKind
    visible: bool
    page: int | None
    page_count: int
    image_resolution: ImageResolution | None = None
    """Effective resolution of the embedded signature image; ``None`` without an image."""
    image_rectangle_pt: tuple[float, float] | None = None
    """The rectangle the image was stretched over, in points."""
    image_warnings: tuple[str, ...] = ()
    """Warning codes for the signature image (low-resolution, resampled, stretched)."""
