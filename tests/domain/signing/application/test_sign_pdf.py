"""SignPdf use case: orchestration only, through fake ports."""

from __future__ import annotations

from pathlib import Path

import pytest

from penyaku.domain.signing.application.param.sign_pdf_param import SignPdfParam
from penyaku.domain.signing.application.sign_pdf import SignPdf
from penyaku.domain.signing.errors import (
    PageOutOfRangeError,
    PassphraseRequiredError,
    PdfEncryptedError,
    PlacementOutOfBoundsError,
)
from penyaku.domain.signing.model.credentials import (
    CertificateCredentials,
    SecretPassphrase,
)
from penyaku.domain.signing.model.page_geometry import PageBox, PageGeometry
from penyaku.domain.signing.model.pdf_document import PdfDocument
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.domain.signing.model.signature_request import (
    SignatureKind,
    SignatureRequest,
)
from tests.fakes.signing import (
    FakePdfInspectorClient,
    FakeSignatureImagePreparerClient,
    SpyPdfSigningClient,
    StubPassphrasePromptClient,
)

SOURCE = Path("/docs/contract.pdf")
OUTPUT = Path("/docs/out.pdf")
DOCUMENT = PdfDocument(path=SOURCE, page_geometries=(PageGeometry(PageBox(0, 0, 595, 842)),) * 3)
PLACEMENT = SignaturePlacement(page=2, x=10, y=10, width=100, height=50)


def use_case(inspector=None, signer=None, prompt=None) -> SignPdf:
    return SignPdf(
        pdf_inspector=inspector or FakePdfInspectorClient(document=DOCUMENT),
        pdf_signer=signer or SpyPdfSigningClient(),
        passphrase_prompt=prompt or StubPassphrasePromptClient(passphrase="prompted"),
        image_preparer=FakeSignatureImagePreparerClient(),
    )


def image_request() -> SignatureRequest:
    return SignatureRequest(source=SOURCE, output=OUTPUT, image=Path("/i.png"), placement=PLACEMENT)


def certificate_request(**overrides) -> SignatureRequest:
    return SignatureRequest(
        source=SOURCE,
        output=OUTPUT,
        credentials=CertificateCredentials(pkcs12_path=Path("/k.p12")),
        **overrides,
    )


def test_image_signature_is_stamped_with_the_inspected_document():
    signer = SpyPdfSigningClient()
    result = use_case(signer=signer).sign(SignPdfParam(request=image_request()))
    assert [(r, d) for r, d in signer.image_stamps] == [(image_request(), DOCUMENT)]
    assert signer.certificate_signings == []
    assert (result.source, result.output) == (SOURCE, OUTPUT)
    assert result.kind is SignatureKind.IMAGE
    assert (result.visible, result.page, result.page_count) == (True, 2, 3)


def test_visible_certificate_signature_passes_placement_and_no_passphrase():
    signer = SpyPdfSigningClient()
    request = certificate_request(image=Path("/i.png"), placement=PLACEMENT)
    result = use_case(signer=signer).sign(SignPdfParam(request=request))
    assert signer.certificate_signings == [(request, DOCUMENT, None)]
    assert (result.kind, result.visible, result.page) == (SignatureKind.CERTIFICATE, True, 2)


def test_invisible_certificate_signature_reports_no_page():
    signer = SpyPdfSigningClient()
    result = use_case(signer=signer).sign(SignPdfParam(request=certificate_request()))
    assert (result.visible, result.page) == (False, None)


def test_encrypted_pdf_never_reaches_the_signer():
    signer = SpyPdfSigningClient()
    inspector = FakePdfInspectorClient(error=PdfEncryptedError(SOURCE))
    with pytest.raises(PdfEncryptedError):
        use_case(inspector=inspector, signer=signer).sign(SignPdfParam(request=certificate_request()))
    assert signer.certificate_signings == []


def test_missing_page_and_overflow_are_rejected_before_signing():
    signer = SpyPdfSigningClient()
    out_of_range = certificate_request(image=Path("/i.png"), placement=SignaturePlacement(page=4, x=0, y=0, width=10, height=10))
    with pytest.raises(PageOutOfRangeError):
        use_case(signer=signer).sign(SignPdfParam(request=out_of_range))
    overflow = certificate_request(image=Path("/i.png"), placement=SignaturePlacement(page=1, x=500, y=800, width=200, height=100))
    with pytest.raises(PlacementOutOfBoundsError):
        use_case(signer=signer).sign(SignPdfParam(request=overflow))
    assert signer.certificate_signings == []


def test_locked_key_without_passphrase_prompts_once_and_retries():
    signer = SpyPdfSigningClient(certificate_error=PassphraseRequiredError("locked"))
    prompt = StubPassphrasePromptClient(passphrase="typed-in")
    passphrase = SecretPassphrase("typed-in")
    use_case(signer=signer, prompt=prompt).sign(SignPdfParam(request=certificate_request()))
    assert prompt.prompts == 1
    assert [attempt[2] for attempt in signer.certificate_signings] == [None, passphrase]


def test_locked_key_with_passphrase_does_not_prompt():
    signer = SpyPdfSigningClient(certificate_error=PassphraseRequiredError("locked"), failures=0)
    prompt = StubPassphrasePromptClient(error=AssertionError("must not prompt"))
    provided = SecretPassphrase("from-file")
    use_case(signer=signer, prompt=prompt).sign(SignPdfParam(request=certificate_request(), passphrase=provided))
    assert [attempt[2] for attempt in signer.certificate_signings] == [provided]


def test_non_interactive_prompt_surfaces_as_passphrase_required():
    signer = SpyPdfSigningClient(certificate_error=PassphraseRequiredError("locked"))
    prompt = StubPassphrasePromptClient(error=PassphraseRequiredError("no tty"))
    with pytest.raises(PassphraseRequiredError, match="no tty"):
        use_case(signer=signer, prompt=prompt).sign(SignPdfParam(request=certificate_request()))


def test_supplied_passphrase_is_handed_to_the_signer():
    signer = SpyPdfSigningClient()
    passphrase = SecretPassphrase("from-file")
    use_case(signer=signer).sign(SignPdfParam(request=certificate_request(), passphrase=passphrase))
    assert signer.certificate_signings[0][2] == passphrase
