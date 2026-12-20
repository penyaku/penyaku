"""GenerateSignatureArtwork use case: orchestration through fake ports."""

from __future__ import annotations

from pathlib import Path

import pytest

from penyaku.domain.artwork.application.generate_signature_artwork import (
    GenerateSignatureArtwork,
)
from penyaku.domain.artwork.application.param.generate_signature_artwork_param import (
    GenerateSignatureArtworkParam,
)
from penyaku.domain.artwork.errors import MissingGlyphError
from penyaku.domain.artwork.model.artwork_style import (
    ARTWORK_STYLES,
    resolve_artwork_style,
)
from penyaku.domain.artwork.model.artwork_text import ArtworkText
from penyaku.domain.artwork.model.signature_artwork_request import (
    SignatureArtworkRequest,
)
from tests.fakes.artwork import SpyArtworkStore, SpySignatureArtworkGenerator


def param(count: int = 2) -> GenerateSignatureArtworkParam:
    text = ArtworkText.from_user_input("Zhang San")
    request = SignatureArtworkRequest(text=text, style=resolve_artwork_style("auto", text), seed=9, count=count)
    return GenerateSignatureArtworkParam(request=request, output_directory=Path("/out"))


def test_each_candidate_is_saved_under_its_predictable_name():
    generator = SpySignatureArtworkGenerator()
    store = SpyArtworkStore()
    result = GenerateSignatureArtwork(generator, store).generate(param(count=3))
    assert generator.calls == [param(count=3).request]
    assert [image.seed for image, _ in store.saved] == list(param(count=3).request.candidate_seeds)
    assert [str(target) for _, target in store.saved] == [
        f"/out/Zhang-San-english-calligraphy-{seed}.png" for seed in param(count=3).request.candidate_seeds
    ]
    assert result.text == "Zhang San"
    assert result.style.id == "english-calligraphy"
    assert result.seed == 9
    assert [saved.path for saved in result.images] == [target for _, target in store.saved]


def test_generator_failure_writes_nothing():
    store = SpyArtworkStore()
    generator = SpySignatureArtworkGenerator(error=MissingGlyphError(("龘",), ("Font",)))
    with pytest.raises(MissingGlyphError):
        GenerateSignatureArtwork(generator, store).generate(param())
    assert store.saved == []


def test_list_styles_is_the_domain_catalog():
    assert GenerateSignatureArtwork.list_styles() == ARTWORK_STYLES
