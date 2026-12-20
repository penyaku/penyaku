"""Seeds: where the randomness of a signature picture comes from and how it is reproduced."""

from __future__ import annotations

import hashlib
import secrets

MAX_SEED = 2**31 - 1

_DERIVATION_DOMAIN = b"penyaku-artwork-seed-v1"


def valid_seed(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_SEED


def derive_candidate_seed(base_seed: int, index: int) -> int:
    """The seed of candidate ``index`` (0-based) of a ``--count`` run.

    Derived with SHA-256 from the base seed so it never depends on Python's
    ``hash()`` or on process state, and so candidates of one run never collide
    with a different index in a noticeable way.
    """
    digest = hashlib.sha256(
        _DERIVATION_DOMAIN + b":" + str(base_seed).encode("ascii") + b":" + str(index).encode("ascii")
    ).digest()
    return int.from_bytes(digest[:4], "big") & MAX_SEED


def random_seed() -> int:
    """A fresh unpredictable base seed for runs that did not ask for a fixed one."""
    return secrets.randbelow(MAX_SEED + 1)
