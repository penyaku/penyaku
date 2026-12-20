"""Input and output of the ``GenerateSignatureArtwork`` use case."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from penyaku.domain.artwork.model.artwork_style import ArtworkStyle
from penyaku.domain.artwork.model.generated_artwork import ArtworkImage
from penyaku.domain.artwork.model.signature_artwork_request import (
    SignatureArtworkRequest,
)


@dataclass(frozen=True)
class GenerateSignatureArtworkParam:
    """What the caller asks for: the request and where the pictures go."""

    request: SignatureArtworkRequest
    output_directory: Path


@dataclass(frozen=True)
class SavedArtwork:
    """One candidate picture together with the file it was written to."""

    path: Path
    image: ArtworkImage


@dataclass(frozen=True)
class GeneratedSignatureArtwork:
    """The outcome of a generation run."""

    text: str
    style: ArtworkStyle
    seed: int
    images: tuple[SavedArtwork, ...]
