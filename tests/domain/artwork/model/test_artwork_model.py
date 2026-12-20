"""Artwork styles, seeds, colours, sizes and the request aggregate."""

from __future__ import annotations

import pytest

from penyaku.domain.artwork.errors import (
    InvalidArtworkOptionError,
    UnknownArtworkStyleError,
)
from penyaku.domain.artwork.model.artwork_palette import (
    ArtworkColor,
    ArtworkPalette,
    parse_background,
    parse_color,
)
from penyaku.domain.artwork.model.artwork_seed import MAX_SEED, derive_candidate_seed
from penyaku.domain.artwork.model.artwork_size import ArtworkSize, parse_padding
from penyaku.domain.artwork.model.artwork_style import (
    ARTWORK_STYLES,
    AUTO_STYLE,
    resolve_artwork_style,
)
from penyaku.domain.artwork.model.artwork_text import ArtworkText
from penyaku.domain.artwork.model.signature_artwork_request import (
    MAX_COUNT,
    SignatureArtworkRequest,
)


def text(value: str) -> ArtworkText:
    return ArtworkText.from_user_input(value)


# --- styles ---------------------------------------------------------------------


def test_six_distinct_styles_cover_the_four_requested_categories():
    ids = [style.id for style in ARTWORK_STYLES]
    assert len(ids) == len(set(ids)) == 6
    assert {style.category for style in ARTWORK_STYLES} >= {"handwriting", "calligraphy", "business", "casual"}
    for style in ARTWORK_STYLES:
        assert set(style.scripts) == {"cjk", "latin"}
        assert style.fonts


def test_auto_resolves_by_script():
    assert resolve_artwork_style(AUTO_STYLE, text("张伟")).id == "chinese-running"
    assert resolve_artwork_style(AUTO_STYLE, text("张伟 Zhang")).id == "chinese-running"
    assert resolve_artwork_style(AUTO_STYLE, text("Zhang San")).id == "english-calligraphy"


def test_explicit_style_and_unknown_style():
    assert resolve_artwork_style("business-clean", text("张伟")).id == "business-clean"
    with pytest.raises(UnknownArtworkStyleError) as excinfo:
        resolve_artwork_style("fancy", text("张伟"))
    assert excinfo.value.code == "UNKNOWN_STYLE"
    assert "business-clean" in str(excinfo.value)


# --- seeds ----------------------------------------------------------------------


def test_candidate_seeds_are_deterministic_and_distinct():
    assert derive_candidate_seed(42, 0) == derive_candidate_seed(42, 0)
    seeds = {derive_candidate_seed(42, index) for index in range(20)}
    assert len(seeds) == 20
    assert derive_candidate_seed(42, 0) != derive_candidate_seed(43, 0)
    assert all(0 <= seed <= MAX_SEED for seed in seeds)


def test_request_derives_candidate_seeds_and_file_names():
    request = SignatureArtworkRequest(text=text("Zhang San"), style=ARTWORK_STYLES[0], seed=5, count=3)
    assert request.candidate_seeds == tuple(derive_candidate_seed(5, index) for index in range(3))
    assert request.file_name(request.candidate_seed(1)) == f"Zhang-San-{ARTWORK_STYLES[0].id}-{derive_candidate_seed(5, 1)}.png"


@pytest.mark.parametrize("seed", [-1, MAX_SEED + 1, 1.5, True])
def test_seed_out_of_range(seed):
    with pytest.raises(InvalidArtworkOptionError) as excinfo:
        SignatureArtworkRequest(text=text("a"), style=ARTWORK_STYLES[0], seed=seed)
    assert excinfo.value.code == "INVALID_SEED"


@pytest.mark.parametrize("count", [0, MAX_COUNT + 1, 2.5, True])
def test_count_out_of_range(count):
    with pytest.raises(InvalidArtworkOptionError) as excinfo:
        SignatureArtworkRequest(text=text("a"), style=ARTWORK_STYLES[0], seed=1, count=count)
    assert excinfo.value.code == "INVALID_COUNT"


def test_count_bounds_are_inclusive():
    assert SignatureArtworkRequest(text=text("a"), style=ARTWORK_STYLES[0], seed=1, count=MAX_COUNT).count == MAX_COUNT


# --- colours --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("#123", ArtworkColor(0x11, 0x22, 0x33)),
        ("#abcdef", ArtworkColor(0xAB, 0xCD, 0xEF)),
        ("#AABBCC80", ArtworkColor(0xAA, 0xBB, 0xCC, 0x80)),
    ],
)
def test_colour_forms(value, expected):
    assert parse_color(value) == expected


@pytest.mark.parametrize("value", ["red", "123456", "#12345", "#gggggg", "", "#1122334455", "transparent"])
def test_invalid_ink_colours(value):
    with pytest.raises(InvalidArtworkOptionError) as excinfo:
        parse_color(value)
    assert excinfo.value.code == "INVALID_COLOR"


def test_background_may_be_transparent():
    assert parse_background("transparent") is None
    assert parse_background("TRANSPARENT") is None
    assert parse_background("#fff") == ArtworkColor(255, 255, 255)
    with pytest.raises(InvalidArtworkOptionError):
        parse_background("pink")


def test_palette_defaults():
    palette = ArtworkPalette.from_options(None, None)
    assert palette.ink == ArtworkColor(0x11, 0x11, 0x11)
    assert palette.background is None
    assert ArtworkPalette.from_options("#f00", "#00ff0080").background == ArtworkColor(0, 255, 0, 0x80)


# --- size and padding -----------------------------------------------------------


def test_fit_by_width_keeps_aspect_and_exact_width():
    size = ArtworkSize(width=600, height=None)
    assert size.fit(300, 100) == (600, 200)
    assert size.fit(300, 100, margin=10) == (580, 193)


def test_fit_by_height_and_inside_a_box():
    assert ArtworkSize(width=None, height=100).fit(300, 150) == (200, 100)
    assert ArtworkSize(width=300, height=100).fit(600, 200) == (300, 100)
    assert ArtworkSize(width=100, height=100).fit(400, 200) == (100, 50)
    assert ArtworkSize(width=None, height=100).target_width(2.0) == 200
    assert ArtworkSize(width=400, height=None).target_width(2.0) == 400


def test_margin_must_leave_room():
    with pytest.raises(InvalidArtworkOptionError) as excinfo:
        ArtworkSize(width=64, height=None).fit(300, 100, margin=40)
    assert excinfo.value.code == "INVALID_PADDING"


@pytest.mark.parametrize("values", [{"width": 10}, {"width": 5000}, {"height": 0}, {"width": 10.5}, {"width": True}])
def test_size_out_of_range(values):
    with pytest.raises(InvalidArtworkOptionError) as excinfo:
        ArtworkSize(width=values.get("width"), height=values.get("height"))
    assert excinfo.value.code == "INVALID_SIZE"


def test_size_needs_at_least_one_dimension():
    with pytest.raises(InvalidArtworkOptionError):
        ArtworkSize(width=None, height=None)


@pytest.mark.parametrize("value", [-1, 1025, 1.5, True])
def test_padding_out_of_range(value):
    with pytest.raises(InvalidArtworkOptionError) as excinfo:
        parse_padding(value)
    assert excinfo.value.code == "INVALID_PADDING"


def test_padding_none_keeps_the_default():
    assert parse_padding(None) is None
    assert parse_padding(0) == 0
