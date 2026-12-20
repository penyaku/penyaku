"""SignatureRequest invariants and credentials."""

from __future__ import annotations

from pathlib import Path

import pytest

from penyaku.domain.common.errors import OutputConflictsWithInputError
from penyaku.domain.signing.errors import (
    InvalidSignatureRequestError,
    PageOutOfRangeError,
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
    SignatureMetadata,
    SignatureProfile,
    SignatureRequest,
)

PLACEMENT = SignaturePlacement(page=1, x=10, y=10, width=100, height=50)
CREDENTIALS = CertificateCredentials(pkcs12_path=Path("/keys/signer.p12"))


def request(**overrides) -> SignatureRequest:
    values = {
        "source": Path("/docs/contract.pdf"),
        "output": Path("/docs/contract.signed.pdf"),
        "credentials": CREDENTIALS,
    }
    values.update(overrides)
    return SignatureRequest(**values)


def test_certificate_only_is_an_invisible_certificate_signature():
    signed = request()
    assert signed.kind is SignatureKind.CERTIFICATE
    assert not signed.is_visible


def test_certificate_with_image_and_placement_is_a_visible_certificate_signature():
    visible = request(image=Path("/img/signature.png"), placement=PLACEMENT)
    assert visible.kind is SignatureKind.CERTIFICATE
    assert visible.is_visible


def test_image_with_placement_and_no_credentials_is_an_image_signature():
    picture = request(credentials=None, image=Path("/img/signature.png"), placement=PLACEMENT)
    assert picture.kind is SignatureKind.IMAGE
    assert picture.is_visible


def test_default_output_sits_next_to_the_input():
    assert SignatureRequest.default_output(Path("/docs/contract.pdf")) == Path("/docs/contract.signed.pdf")


def test_output_must_differ_from_input(tmp_path):
    source = tmp_path / "contract.pdf"
    source.write_bytes(b"%PDF-1.4")
    with pytest.raises(OutputConflictsWithInputError) as excinfo:
        request(source=source, output=source)
    assert excinfo.value.code == "OUTPUT_EQUALS_INPUT"


def test_output_reaching_the_input_through_a_symlink_is_refused(tmp_path):
    source = tmp_path / "contract.pdf"
    source.write_bytes(b"%PDF-1.4")
    link = tmp_path / "link.pdf"
    link.symlink_to(source)
    with pytest.raises(OutputConflictsWithInputError):
        request(source=source, output=link)


def test_output_must_differ_from_the_signature_image(tmp_path):
    image = tmp_path / "signature.png"
    image.write_bytes(b"\x89PNG")
    with pytest.raises(OutputConflictsWithInputError) as excinfo:
        request(source=tmp_path / "contract.pdf", output=image, image=image, placement=PLACEMENT)
    assert excinfo.value.code == "OUTPUT_EQUALS_INPUT"
    assert "signature image" in str(excinfo.value)


@pytest.mark.parametrize(
    "overrides",
    [
        {"credentials": None},
        {"credentials": None, "image": None},
        {"image": Path("/img/signature.png")},  # image without placement
        {"placement": PLACEMENT},  # placement without image
    ],
)
def test_incomplete_requests_are_refused(overrides):
    with pytest.raises(InvalidSignatureRequestError):
        request(**overrides)


def test_metadata_and_profile_default_to_nothing_special():
    assert request().metadata == SignatureMetadata()
    assert request().profile is SignatureProfile.PKCS7_DETACHED
    pades = request(profile=SignatureProfile.PADES, metadata=SignatureMetadata(name="Signer"))
    assert pades.profile is SignatureProfile.PADES
    assert pades.metadata.name == "Signer"


def test_ensure_placeable_on_rejects_missing_pages_and_overflow():
    document = PdfDocument(path=Path("/docs/contract.pdf"), page_geometries=(Geometry.A4,))
    with pytest.raises(PageOutOfRangeError) as excinfo:
        request(image=Path("/i.png"), placement=SignaturePlacement(page=2, x=0, y=0, width=10, height=10)).ensure_placeable_on(document)
    assert excinfo.value.code == "PAGE_OUT_OF_RANGE"
    assert "page 2" in str(excinfo.value)
    with pytest.raises(PlacementOutOfBoundsError):
        request(image=Path("/i.png"), placement=SignaturePlacement(page=1, x=500, y=800, width=200, height=100)).ensure_placeable_on(document)
    request(image=Path("/i.png"), placement=PLACEMENT).ensure_placeable_on(document)


def test_invisible_requests_need_no_page():
    document = PdfDocument(path=Path("/d.pdf"), page_geometries=(Geometry.A4,))
    request().ensure_placeable_on(document)


class Geometry:
    A4 = PageGeometry(PageBox(0, 0, 595, 842))


def test_passphrase_never_shows_its_value():
    secret = SecretPassphrase("hunter2")
    assert "hunter2" not in repr(secret)
    assert "hunter2" not in str(secret)
    assert str(secret) == "********"
    assert secret.reveal() == "hunter2"
    assert secret == SecretPassphrase("hunter2")
    assert secret != SecretPassphrase("hunter3")
    assert "hunter2" not in repr(request(credentials=CREDENTIALS))


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"certificate_path": Path("/c.pem")},
        {"private_key_path": Path("/k.pem")},
        {"pkcs12_path": Path("/a.p12"), "certificate_path": Path("/c.pem"), "private_key_path": Path("/k.pem")},
    ],
)
def test_credentials_need_exactly_one_complete_form(values):
    with pytest.raises(InvalidSignatureRequestError):
        CertificateCredentials(**values)


def test_credentials_describe_their_form():
    assert "PKCS#12" in CertificateCredentials(pkcs12_path=Path("/a.p12")).describes
    pair = CertificateCredentials(certificate_path=Path("/c.pem"), private_key_path=Path("/k.pem"))
    assert "/c.pem" in pair.describes and "/k.pem" in pair.describes
