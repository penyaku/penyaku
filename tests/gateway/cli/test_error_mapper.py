"""Exit codes live here and only here: every domain error class maps to one stable status."""

from __future__ import annotations

import pytest

from penyaku.domain.artwork.errors import (
    EmptyTextError,
    InvalidArtworkOptionError,
    MissingGlyphError,
    UnknownArtworkStyleError,
)
from penyaku.domain.common.errors import (
    InputNotFoundError,
    InputUnreadableError,
    OutputConflictsWithInputError,
    OutputUnwritableError,
)
from penyaku.domain.conversion.errors import (
    ConversionEngineNotFoundError,
    ConversionFailedError,
    ConversionTimedOutError,
    InvalidConversionTimeoutError,
    UnsupportedDocumentFormatError,
)
from penyaku.domain.signing.errors import (
    CertificateCredentialsError,
    InvalidPdfError,
    InvalidPreviewTimeoutError,
    InvalidRenderScaleError,
    InvalidSignatureImageError,
    InvalidSignaturePlacementError,
    InvalidSignatureRequestError,
    PageOutOfRangeError,
    PassphraseRequiredError,
    PdfEncryptedError,
    PdfSigningFailedError,
    PlacementOutOfBoundsError,
    PreviewCancelledError,
    PreviewFailedError,
    PreviewTimedOutError,
)
from penyaku.domain.signing.model.page_geometry import PageBox, PageGeometry
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.gateway.cli.error_mapper import failure_message, map_failure
from penyaku.gateway.cli.parser import CliUsageError


@pytest.mark.parametrize(
    ("error", "category", "status"),
    [
        (CliUsageError("x"), "usage", 2),
        (InvalidSignatureRequestError("x"), "usage", 2),
        (InvalidSignaturePlacementError("x"), "usage", 2),
        (PageOutOfRangeError(4, 3), "usage", 2),
        (PlacementOutOfBoundsError(SignaturePlacement(1, 0, 0, 10, 10), PageGeometry(PageBox(0, 0, 595, 842)), "x"), "usage", 2),
        (OutputConflictsWithInputError("x"), "usage", 2),
        (UnsupportedDocumentFormatError("x"), "usage", 2),
        (InvalidConversionTimeoutError("x"), "usage", 2),
        (EmptyTextError("x"), "usage", 2),
        (UnknownArtworkStyleError("x", ("a",)), "usage", 2),
        (MissingGlyphError(("龘",), ("F",)), "usage", 2),
        (InvalidArtworkOptionError("INVALID_COUNT", "x"), "usage", 2),
        (InputNotFoundError("x"), "input", 3),
        (InputUnreadableError("x"), "input", 3),
        (OutputUnwritableError("x"), "input", 3),
        (ConversionEngineNotFoundError("x"), "conversion", 4),
        (ConversionTimedOutError("x"), "conversion", 4),
        (ConversionFailedError("x"), "conversion", 4),
        (PdfEncryptedError("x"), "signing", 5),
        (InvalidPdfError("x"), "signing", 5),
        (InvalidSignatureImageError("x"), "signing", 5),
        (PassphraseRequiredError("x"), "signing", 5),
        (CertificateCredentialsError("x"), "signing", 5),
        (PdfSigningFailedError("x"), "signing", 5),
    ],
)
def test_domain_errors_map_to_categories_and_exit_codes(error, category, status):
    failure = map_failure(error)
    assert (failure.category, int(failure.exit_status)) == (category, status)
    assert failure.code == error.code


def test_codes_are_stable_strings():
    assert map_failure(PdfEncryptedError("x")).code == "ENCRYPTED_PDF_UNSUPPORTED"
    assert map_failure(CliUsageError("x")).code == "USAGE_ERROR"
    assert map_failure(InvalidArtworkOptionError("INVALID_SEED", "x")).code == "INVALID_SEED"


def test_unexpected_exceptions_are_internal_errors():
    failure = map_failure(RuntimeError("boom"))
    assert (failure.code, failure.category, int(failure.exit_status)) == ("INTERNAL_ERROR", "internal", 1)
    assert failure_message(RuntimeError("boom")) == "internal error (RuntimeError): boom"


def test_failure_message_is_the_domain_message():
    assert failure_message(InputNotFoundError("input PDF not found: /x")) == "input PDF not found: /x"
    assert failure_message(CliUsageError("bad option")) == "bad option"


@pytest.mark.parametrize(
    ("error", "category", "status", "code"),
    [
        (InvalidRenderScaleError("x"), "usage", 2, "INVALID_SCALE"),
        (InvalidPreviewTimeoutError("x"), "usage", 2, "INVALID_TIMEOUT"),
        (PreviewFailedError("x"), "signing", 5, "PREVIEW_FAILED"),
        (PreviewTimedOutError("x"), "signing", 5, "PREVIEW_TIMEOUT"),
        (PreviewCancelledError("x"), "signing", 130, "PREVIEW_CANCELLED"),
    ],
)
def test_preview_errors_map_to_categories_and_exit_codes(error, category, status, code):
    failure = map_failure(error)
    assert (failure.code, failure.category, int(failure.exit_status)) == (code, category, status)
