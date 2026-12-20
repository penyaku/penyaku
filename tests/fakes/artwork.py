"""Test doubles for the artwork ports."""

from __future__ import annotations

from pathlib import Path

from penyaku.domain.artwork.model.generated_artwork import (
    ArtworkImage,
    GeneratedArtwork,
)
from penyaku.domain.artwork.model.signature_artwork_request import (
    SignatureArtworkRequest,
)


class SpySignatureArtworkGenerator:
    """Test Spy: records the request and returns one tiny PNG-less image per candidate seed, or raises."""

    def __init__(self, error: Exception | None = None, missing: tuple[str, ...] = ()) -> None:
        self.error = error
        self.missing = missing
        self.calls: list[SignatureArtworkRequest] = []

    def generate(self, request: SignatureArtworkRequest) -> GeneratedArtwork:
        self.calls.append(request)
        if self.error is not None:
            raise self.error
        return GeneratedArtwork(
            images=tuple(
                ArtworkImage(
                    png=b"PNG" + seed.to_bytes(4, "big"),
                    width=60,
                    height=20,
                    seed=seed,
                    missing_glyphs=self.missing,
                    fallback_fonts=("Fallback Font",) if self.missing else (),
                    used_fonts=("Primary Font",),
                )
                for seed in request.candidate_seeds
            )
        )


class SpyArtworkStore:
    """Test Spy: records saved images instead of writing files."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.saved: list[tuple[ArtworkImage, Path]] = []

    def save(self, image: ArtworkImage, target: Path) -> None:
        self.saved.append((image, target))
        if self.error is not None:
            raise self.error
