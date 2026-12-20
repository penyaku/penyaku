"""Test doubles for the signing ports.

* ``FakePdfInspectorClient`` – Fake: returns a prepared document (or raises a prepared error).
* ``SpyPdfSigningClient`` – Spy: records what the use case asked for, can be programmed to fail.
* ``StubPassphrasePromptClient`` – Test Stub: hands out a fixed passphrase or raises.
"""

from __future__ import annotations

from pathlib import Path

from penyaku.domain.signing.model.credentials import SecretPassphrase
from penyaku.domain.signing.model.pdf_document import PdfDocument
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
