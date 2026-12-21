"""The human-approval gate: one-time confirmation tokens for the MCP ``sign`` tool.

Two steps by default: the ``preview`` tool renders the composite picture and mints a
token bound to (signer, document content, image content, placement); the ``sign`` tool
only signs a visible placement when it is handed a valid token for exactly that
binding. The token is per signer, expires after a short TTL, and is consumed by the
first sign attempt it validates. The store is in-process memory: a server restart
invalidates every outstanding token.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

DEFAULT_TOKEN_TTL_SECONDS = 900.0
"""A preview stays confirmable for 15 minutes: long enough for a human to look, short enough to matter."""

TOKEN_TTL_ENVIRONMENT_VARIABLE = "PENYAKU_MCP_TOKEN_TTL_SECONDS"
DEFAULT_MAX_PENDING_TOKENS = 128


class GateError(Exception):
    """A gate refusal with a stable code and a hint the agent can act on."""

    def __init__(self, code: str, message: str, hint: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint


CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
CONFIRMATION_TOKEN_INVALID = "CONFIRMATION_TOKEN_INVALID"
CONFIRMATION_MISMATCH = "CONFIRMATION_MISMATCH"

REQUIRED_HINT = (
    "call the 'preview' tool with exactly these arguments; show the returned composite picture "
    "to a human; then repeat this call with 'confirm_token' set to the preview result's "
    "confirmation.confirmToken"
)


@dataclass(frozen=True)
class PlacementBinding:
    """What the human approved: who, which document and picture, and where on the page."""

    signer: str
    """The 'name' the sign call must repeat; '' when no signer name was given."""
    source_sha256: str
    """The document as it was previewed (content, not path: a moved file still matches)."""
    image_sha256: str
    """The signature picture as it was previewed."""
    page: int
    x: float
    y: float
    width: float
    height: float

    def as_json(self) -> dict:
        return {
            "signer": self.signer,
            "sourceSha256": self.source_sha256,
            "imageSha256": self.image_sha256,
            "page": self.page,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
        }

    def matches(self, other: PlacementBinding) -> bool:
        return self == other


def sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def token_ttl_seconds_from_environment(environ: dict[str, str] | None = None) -> float:
    """The TTL in seconds; ``PENYAKU_MCP_TOKEN_TTL_SECONDS`` overrides the default (> 0)."""
    values = os.environ if environ is None else environ
    raw = values.get(TOKEN_TTL_ENVIRONMENT_VARIABLE)
    if raw is None or not raw.strip():
        return DEFAULT_TOKEN_TTL_SECONDS
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_TOKEN_TTL_SECONDS
    return value if value > 0 else DEFAULT_TOKEN_TTL_SECONDS


@dataclass(frozen=True)
class _Record:
    binding: PlacementBinding
    expires_at: float


class ConfirmationGate:
    """Issues, validates and spends the confirmation tokens; thread-safe (SDK tools run on worker threads)."""

    def __init__(
        self,
        ttl_seconds: float | None = None,
        max_pending: int = DEFAULT_MAX_PENDING_TOKENS,
        clock: Callable[[], float] = time.monotonic,
        mint_token: Callable[[int], str] = lambda nbytes: secrets.token_urlsafe(nbytes),
    ) -> None:
        self._ttl = token_ttl_seconds_from_environment() if ttl_seconds is None else ttl_seconds
        self._max_pending = max_pending
        self._clock = clock
        self._mint_token = mint_token
        self._pending: OrderedDict[str, _Record] = OrderedDict()
        self._lock = threading.Lock()

    def issue(self, binding: PlacementBinding) -> dict:
        """Mint a one-time token for the binding and return the JSON 'confirmation' fragment."""
        token = self._mint_token(24)
        with self._lock:
            while len(self._pending) >= self._max_pending:
                self._pending.popitem(last=False)
            self._pending[token] = _Record(binding=binding, expires_at=self._clock() + self._ttl)
            self._drop_expired()
        return {
            "confirmToken": token,
            "expiresInSeconds": int(self._ttl),
            "binding": binding.as_json(),
        }

    def validate_and_consume(self, token: str | None, binding: PlacementBinding) -> None:
        """Spend the token for exactly this binding; raise a ``GateError`` that says what to do instead."""
        if token is None or not token.strip():
            raise GateError(
                CONFIRMATION_REQUIRED,
                "a visible signature needs a human-approved confirmation token, and none was given",
                REQUIRED_HINT,
            )
        with self._lock:
            self._drop_expired()
            record = self._pending.get(token)
            if record is None:
                raise GateError(
                    CONFIRMATION_TOKEN_INVALID,
                    "the confirmation token is unknown, expired or already used",
                    "run 'preview' again and confirm the fresh composite picture",
                )
            if not record.binding.matches(binding):
                # The token stays valid for what was actually approved: a wrong retry is not a spent approval.
                raise GateError(
                    CONFIRMATION_MISMATCH,
                    "the sign request differs from the previewed and approved placement "
                    "(document, image, placement or signer)",
                    "run 'preview' again with the exact arguments this call should sign, and confirm the new picture",
                )
            del self._pending[token]

    def _drop_expired(self) -> None:
        now = self._clock()
        expired = [token for token, record in self._pending.items() if record.expires_at <= now]
        for token in expired:
            del self._pending[token]
