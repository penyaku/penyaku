"""Write rendered pictures to disk as PNG files."""

from __future__ import annotations

from pathlib import Path

from penyaku.domain.artwork.model.generated_artwork import ArtworkImage
from penyaku.infrastructure.impl.core.common.atomic_output import write_atomically


class PngArtworkStoreClient:
    """``ArtworkStoreClient`` saving the already-encoded PNG bytes atomically."""

    def save(self, image: ArtworkImage, target: Path) -> None:
        write_atomically(target, lambda stream: stream.write(image.png))
