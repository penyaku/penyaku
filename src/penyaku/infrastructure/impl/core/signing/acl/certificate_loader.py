"""Load signing credentials from PKCS#12 or PEM files into a pyhanko signer.

The loaders that ship with pyhanko swallow errors and return ``None``, which
would make "wrong passphrase" indistinguishable from "no passphrase given".
This loader validates the material with ``cryptography`` first so each case
gets its own domain error, then hands the verified material to pyhanko.
"""

from __future__ import annotations

from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12
from pyhanko.keys import load_certs_from_pemder_data, load_private_key_from_pemder_data
from pyhanko.sign.signers.pdf_cms import Signer, SimpleSigner
from pyhanko_certvalidator.registry import SimpleCertificateStore

from penyaku.domain.common.io_errors import (
    translated_read_errors,
)
from penyaku.domain.signing.errors import (
    CertificateCredentialsError,
    PassphraseRequiredError,
)
from penyaku.domain.signing.model.credentials import (
    CertificateCredentials,
    SecretPassphrase,
)

# cryptography reports an undecodable archive with this text; a wrong or
# missing password is reported differently (see ``_load_pkcs12``).
_PKCS12_UNREADABLE = "could not deserialize"


class CertificateLoader:
    """Turns credential files into a pyhanko ``Signer``, explaining every failure."""

    def load(
        self, credentials: CertificateCredentials, passphrase: SecretPassphrase | None
    ) -> Signer:
        if credentials.pkcs12_path is not None:
            return self._load_pkcs12(credentials.pkcs12_path, passphrase)
        assert credentials.certificate_path is not None and credentials.private_key_path is not None
        return self._load_pem(
            credentials.certificate_path, credentials.private_key_path, passphrase
        )

    def _load_pkcs12(self, path: Path, passphrase: SecretPassphrase | None) -> Signer:
        data = _read(path, "PKCS#12 file")
        password = _password_bytes(passphrase)
        try:
            pkcs12.load_key_and_certificates(data, password)
        except ValueError as error:
            if _PKCS12_UNREADABLE in str(error).lower():
                raise CertificateCredentialsError(
                    f"PKCS#12 file could not be decoded: {path}"
                ) from None
            if password is None:
                raise PassphraseRequiredError(
                    f"PKCS#12 file is protected by a passphrase: {path}"
                ) from None
            if _is_password_rejection(error):
                raise CertificateCredentialsError(
                    f"wrong passphrase for PKCS#12 file: {path}"
                ) from None
            raise CertificateCredentialsError(
                f"PKCS#12 file could not be decoded: {path}"
            ) from None
        try:
            return SimpleSigner.load_pkcs12_data(
                data, other_certs=set(), passphrase=password
            )
        except Exception as error:
            raise CertificateCredentialsError(
                f"PKCS#12 file holds no usable signing key: {path} ({error})"
            ) from None

    def _load_pem(
        self,
        certificate_path: Path,
        private_key_path: Path,
        passphrase: SecretPassphrase | None,
    ) -> Signer:
        certificate_data = _read(certificate_path, "certificate")
        private_key_data = _read(private_key_path, "private key")
        try:
            certificates = x509.load_pem_x509_certificates(certificate_data)
        except ValueError:
            raise CertificateCredentialsError(
                f"certificate file contains no PEM certificates: {certificate_path}"
            ) from None

        key, password = _load_private_key(private_key_data, private_key_path, passphrase)
        if not _belongs_to(certificates[0], key):
            raise CertificateCredentialsError(
                f"private key {private_key_path} does not belong to the certificate "
                f"{certificate_path}"
            )
        chain = list(load_certs_from_pemder_data(certificate_data))
        registry = SimpleCertificateStore()
        registry.register_multiple(chain[1:])
        return SimpleSigner(
            signing_cert=chain[0],
            signing_key=load_private_key_from_pemder_data(private_key_data, password),
            cert_registry=registry,
        )


def _read(path: Path, role: str) -> bytes:
    with translated_read_errors(path, role):
        return path.read_bytes()


def _password_bytes(passphrase: SecretPassphrase | None) -> bytes | None:
    return None if passphrase is None else passphrase.reveal().encode("utf-8")


def _load_private_key(
    data: bytes, path: Path, passphrase: SecretPassphrase | None
) -> tuple[object, bytes | None]:
    """Return the key and the password that actually unlocked it.

    A passphrase for an unencrypted key is not an error: the key is simply
    loaded without it.
    """
    password = _password_bytes(passphrase)
    try:
        key = serialization.load_pem_private_key(data, password=password)
    except TypeError:
        # cryptography raises TypeError only when the passphrase's presence does
        # not match the key's encryption.
        if password is None:
            raise PassphraseRequiredError(
                f"private key is encrypted and needs a passphrase: {path}"
            ) from None
        return _read_unencrypted_key(data, path), None
    except ValueError:
        if password is None:
            raise CertificateCredentialsError(
                f"private key file contains no readable PEM key: {path}"
            ) from None
        if _loads_without_password(data):
            raise CertificateCredentialsError(
                f"wrong passphrase for private key: {path}"
            ) from None
        raise CertificateCredentialsError(
            f"private key file contains no readable PEM key: {path}"
        ) from None
    return key, password


def _read_unencrypted_key(data: bytes, path: Path):
    try:
        return serialization.load_pem_private_key(data, password=None)
    except ValueError:
        raise CertificateCredentialsError(
            f"private key file contains no readable PEM key: {path}"
        ) from None


def _is_password_rejection(error: ValueError) -> bool:
    """cryptography names the password in its error when the archive is fine."""
    return "password" in str(error).lower()


def _loads_without_password(data: bytes) -> bool:
    """Whether the bytes hold a readable key that is encrypted.

    Distinguishes "wrong passphrase for an encrypted key" from "the file does
    not contain a readable key at all" for the error message: loading without
    a password raises ``TypeError`` exactly for a readable encrypted key, and
    ``ValueError`` for anything that is no PEM key.
    """
    try:
        serialization.load_pem_private_key(data, password=None)
    except TypeError:
        return True
    except ValueError:
        return False
    # readable and unencrypted: the first load had failed for another reason.
    return False


def _belongs_to(certificate: x509.Certificate, key) -> bool:
    public_key = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    certificate_key = certificate.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return public_key == certificate_key
