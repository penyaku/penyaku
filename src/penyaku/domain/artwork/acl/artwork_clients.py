"""Ports (ACL interfaces) the artwork use case depends on.

Implementations live in ``infrastructure/impl/core/artwork/acl``: today a
font-and-perturbation renderer; an AI renderer would be a second adapter
implementing the same generator port.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from penyaku.domain.artwork.model.generated_artwork import (
    ArtworkImage,
    GeneratedArtwork,
)
from penyaku.domain.artwork.model.signature_artwork_request import (
    SignatureArtworkRequest,
)


class SignatureArtworkGeneratorClient(Protocol):
    """Draws signature pictures from a request, deterministically for a given seed."""

    def generate(self, request: SignatureArtworkRequest) -> GeneratedArtwork:
        """Render ``request.count`` candidates, one per candidate seed.

        Raises ``MissingGlyphError`` when no available font can draw some
        character, ``InputNotFoundError``/``InputUnreadableError`` for user
        fonts that cannot be read and ``InvalidFontError`` for unusable font files.
        """
        ...


class ArtworkStoreClient(Protocol):
    """Saves rendered pictures to disk."""

    def save(self, image: ArtworkImage, target: Path) -> None:
        """Write ``image`` to ``target`` atomically; raise ``OutputUnwritableError`` on failure."""
        ...
