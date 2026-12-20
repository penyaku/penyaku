"""Use case: generate signature pictures (candidates) and save them."""

from __future__ import annotations

from penyaku.domain.artwork.acl.artwork_clients import (
    ArtworkStoreClient,
    SignatureArtworkGeneratorClient,
)
from penyaku.domain.artwork.application.param.generate_signature_artwork_param import (
    GeneratedSignatureArtwork,
    GenerateSignatureArtworkParam,
    SavedArtwork,
)
from penyaku.domain.artwork.model.artwork_style import ARTWORK_STYLES, ArtworkStyle


class GenerateSignatureArtwork:
    """Draws the requested candidates and files them under predictable names."""

    def __init__(
        self, generator: SignatureArtworkGeneratorClient, store: ArtworkStoreClient
    ) -> None:
        self._generator = generator
        self._store = store

    def generate(self, param: GenerateSignatureArtworkParam) -> GeneratedSignatureArtwork:
        request = param.request
        generated = self._generator.generate(request)
        saved = tuple(
            SavedArtwork(path=param.output_directory / request.file_name(image.seed), image=image)
            for image in generated.images
        )
        for artwork in saved:
            self._store.save(artwork.image, artwork.path)
        return GeneratedSignatureArtwork(
            text=str(request.text), style=request.style, seed=request.seed, images=saved
        )

    @staticmethod
    def list_styles() -> tuple[ArtworkStyle, ...]:
        return ARTWORK_STYLES
