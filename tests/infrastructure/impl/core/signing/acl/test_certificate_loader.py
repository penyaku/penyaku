"""CertificateLoader: every credential problem gets its own domain error."""

from __future__ import annotations

from pathlib import Path

import pytest

from penyaku.domain.common.errors import InputNotFoundError, InputUnreadableError
from penyaku.domain.signing.errors import (
    CertificateCredentialsError,
    PassphraseRequiredError,
)
from penyaku.domain.signing.model.credentials import (
    CertificateCredentials,
    SecretPassphrase,
)
from penyaku.infrastructure.impl.core.signing.acl.certificate_loader import (
    CertificateLoader,
)

pytest.importorskip("pyhanko")

PASSPHRASE = SecretPassphrase("test-only-passphrase")
WRONG = SecretPassphrase("wrong-passphrase")


def pkcs12(path: Path) -> CertificateCredentials:
    return CertificateCredentials(pkcs12_path=path)


def pem(certificate: Path, key: Path) -> CertificateCredentials:
    return CertificateCredentials(certificate_path=certificate, private_key_path=key)


def test_pkcs12_with_passphrase_loads(certificate_fixtures):
    signer = CertificateLoader().load(pkcs12(certificate_fixtures / "test-signer-a.p12"), PASSPHRASE)
    assert "Core CLI TEST ONLY Signer A" in signer.signing_cert.subject.human_friendly


def test_pkcs12_without_passphrase_needs_one(certificate_fixtures):
    with pytest.raises(PassphraseRequiredError) as excinfo:
        CertificateLoader().load(pkcs12(certificate_fixtures / "test-signer-a.p12"), None)
    assert excinfo.value.code == "PASSPHRASE_MISSING"


def test_pkcs12_with_wrong_passphrase_is_a_credentials_error(certificate_fixtures):
    with pytest.raises(CertificateCredentialsError) as excinfo:
        CertificateLoader().load(pkcs12(certificate_fixtures / "test-signer-a.p12"), WRONG)
    assert excinfo.value.code == "CREDENTIALS_ERROR"
    assert "wrong passphrase for PKCS#12 file" in str(excinfo.value)
    assert "unreadable" not in str(excinfo.value)


def test_pkcs12_that_is_not_pkcs12(tmp_path):
    bogus = tmp_path / "bogus.p12"
    bogus.write_bytes(b"TEST ONLY: not a pkcs12")
    with pytest.raises(CertificateCredentialsError):
        CertificateLoader().load(pkcs12(bogus), None)


def test_unencrypted_pem_key_loads_with_or_without_passphrase(certificate_fixtures):
    credentials = pem(certificate_fixtures / "test-signer-a.crt.pem", certificate_fixtures / "test-signer-a.key.pem")
    for passphrase in (None, WRONG):
        signer = CertificateLoader().load(credentials, passphrase)
        assert "Core CLI TEST ONLY Signer A" in signer.signing_cert.subject.human_friendly


def test_encrypted_pem_key_without_passphrase_needs_one(certificate_fixtures):
    credentials = pem(certificate_fixtures / "test-signer-a.crt.pem", certificate_fixtures / "test-signer-a.enc.key.pem")
    with pytest.raises(PassphraseRequiredError):
        CertificateLoader().load(credentials, None)


def test_encrypted_pem_key_with_wrong_passphrase(certificate_fixtures):
    credentials = pem(certificate_fixtures / "test-signer-a.crt.pem", certificate_fixtures / "test-signer-a.enc.key.pem")
    with pytest.raises(CertificateCredentialsError) as excinfo:
        CertificateLoader().load(credentials, WRONG)
    assert excinfo.value.code == "CREDENTIALS_ERROR"
    assert "wrong passphrase for private key" in str(excinfo.value)
    assert "unreadable" not in str(excinfo.value)


def test_unreadable_pem_key_is_not_reported_as_a_wrong_passphrase(certificate_fixtures, tmp_path):
    garbage = tmp_path / "garbage.key.pem"
    garbage.write_bytes(b"TEST ONLY: not a key")
    credentials = pem(certificate_fixtures / "test-signer-a.crt.pem", garbage)
    with pytest.raises(CertificateCredentialsError) as excinfo:
        CertificateLoader().load(credentials, WRONG)
    assert excinfo.value.code == "CREDENTIALS_ERROR"
    assert "no readable PEM key" in str(excinfo.value)
    assert "wrong passphrase" not in str(excinfo.value)


def test_private_key_must_belong_to_the_certificate(certificate_fixtures):
    credentials = pem(certificate_fixtures / "test-signer-a.crt.pem", certificate_fixtures / "test-signer-b.key.pem")
    with pytest.raises(CertificateCredentialsError) as excinfo:
        CertificateLoader().load(credentials, None)
    assert "does not belong" in str(excinfo.value)


def test_certificate_file_without_certificates(certificate_fixtures, tmp_path):
    key = certificate_fixtures / "test-signer-a.key.pem"
    with pytest.raises(CertificateCredentialsError):
        CertificateLoader().load(pem(certificate_fixtures / "not-a-certificate.pem", key), None)


def test_missing_and_unreadable_credential_files(certificate_fixtures, tmp_path):
    with pytest.raises(InputNotFoundError):
        CertificateLoader().load(pem(certificate_fixtures / "missing.crt.pem", certificate_fixtures / "test-signer-a.key.pem"), None)
    with pytest.raises(InputUnreadableError):
        CertificateLoader().load(pkcs12(tmp_path), None)
