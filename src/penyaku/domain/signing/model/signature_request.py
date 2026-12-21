"""The signature request: what to sign, how, and where the result goes."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path

from penyaku.domain.common.errors import OutputConflictsWithInputError
from penyaku.domain.common.paths import reference_same_file
from penyaku.domain.signing.errors import InvalidSignatureRequestError
from penyaku.domain.signing.model.credentials import CertificateCredentials
from penyaku.domain.signing.model.image_resolution import DEFAULT_MAX_PPI, MaxPpi
from penyaku.domain.signing.model.pdf_document import PdfDocument
from penyaku.domain.signing.model.signature_placement import SignaturePlacement


class SignatureKind(enum.Enum):
    """The two ways a document can be signed."""

    IMAGE = "image"
    """A signature picture placed on the page; no cryptographic signature."""

    CERTIFICATE = "certificate"
    """A cryptographic signature made with the signer's private key."""


class SignatureProfile(enum.Enum):
    """Technical profile of a certificate signature (the PDF ``/SubFilter``)."""

    PKCS7_DETACHED = "adbe.pkcs7.detached"
    PADES = "ETSI.CAdES.detached"


@dataclass(frozen=True)
class SignatureMetadata:
    """Optional signer information written into the signature dictionary."""

    name: str | None = None
    location: str | None = None
    reason: str | None = None
    contact_info: str | None = None


@dataclass(frozen=True)
class SignatureRequest:
    """Everything a signing needs, guarding the rules that make it well formed.

    Invariants:

    * an image always comes with a placement (and vice versa);
    * a certificate signature carries credentials; an image signature carries none;
    * the output is never the input document (nor the signature image) itself.
    """

    source: Path
    output: Path
    credentials: CertificateCredentials | None = None
    image: Path | None = None
    placement: SignaturePlacement | None = None
    metadata: SignatureMetadata = SignatureMetadata()
    max_ppi: MaxPpi = MaxPpi(DEFAULT_MAX_PPI)
    profile: SignatureProfile = SignatureProfile.PKCS7_DETACHED

    def __post_init__(self) -> None:
        if self._output_is_source():
            raise OutputConflictsWithInputError(
                f"output must not be the input document: {self.source}"
            )
        if self.image is not None and reference_same_file(self.output, self.image):
            raise OutputConflictsWithInputError(
                f"output must not be the signature image: {self.image}"
            )
        if (self.image is None) != (self.placement is None):
            raise InvalidSignatureRequestError(
                "an image and a placement (page, x, y, width, height) must be given together"
            )
        if self.credentials is None and self.image is None:
            raise InvalidSignatureRequestError(
                "nothing to sign with: give a certificate or an image"
            )

    @classmethod
    def default_output(cls, source: Path) -> Path:
        """Where a signed copy goes when no output is requested."""
        return source.with_name(f"{source.stem}.signed.pdf")

    def _output_is_source(self) -> bool:
        return reference_same_file(self.output, self.source)

    @property
    def kind(self) -> SignatureKind:
        if self.credentials is None:
            return SignatureKind.IMAGE
        return SignatureKind.CERTIFICATE

    @property
    def is_visible(self) -> bool:
        """Whether something is drawn on the page (an image signature or a visible certificate signature)."""
        return self.placement is not None

    def ensure_placeable_on(self, document: PdfDocument) -> None:
        """Fail unless the requested page exists and the rectangle fits on it."""
        if self.placement is None:
            return
        self.placement.ensure_within(document.geometry_for(self.placement.page))
