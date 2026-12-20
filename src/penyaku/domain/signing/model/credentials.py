"""Credentials that unlock a certificate signature."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from penyaku.domain.signing.errors import InvalidSignatureRequestError


class SecretPassphrase:
    """A passphrase whose text never shows up in repr, str, logs or errors.

    Call :meth:`reveal` only at the very point where the key is unlocked.
    """

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "SecretPassphrase('********')"

    def __str__(self) -> str:
        return "********"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, SecretPassphrase) and other._value == self._value

    def __hash__(self) -> int:
        return hash(self._value)


@dataclass(frozen=True)
class CertificateCredentials:
    """Where the signer's certificate and private key come from.

    Exactly one of the two forms is set: a PKCS#12 archive (``.p12``/``.pfx``)
    or a PEM certificate together with its PEM private key.
    """

    pkcs12_path: Path | None = None
    certificate_path: Path | None = None
    private_key_path: Path | None = None

    def __post_init__(self) -> None:
        has_pkcs12 = self.pkcs12_path is not None
        has_certificate = self.certificate_path is not None
        has_private_key = self.private_key_path is not None
        if has_certificate != has_private_key:
            raise InvalidSignatureRequestError(
                "a PEM certificate and its private key must be given together"
            )
        if has_pkcs12 == (has_certificate and has_private_key):
            raise InvalidSignatureRequestError(
                "credentials must be either a PKCS#12 file or a PEM certificate "
                "together with its private key, not both"
            )

    @property
    def describes(self) -> str:
        if self.pkcs12_path is not None:
            return f"PKCS#12 file {self.pkcs12_path}"
        return f"certificate {self.certificate_path} with private key {self.private_key_path}"
