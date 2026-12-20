"""Ports (ACL interfaces) the signing use case depends on.

The use case only sees these Protocols; concrete PyHanko/pypdf/terminal
adapters live in ``infrastructure/impl/core/signing/acl``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from penyaku.domain.signing.model.credentials import SecretPassphrase
from penyaku.domain.signing.model.pdf_document import PdfDocument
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
