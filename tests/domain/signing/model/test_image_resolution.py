"""Effective resolution of a signature image: the ppi maths and the warning thresholds."""

from __future__ import annotations

import pytest
from PIL import Image

from penyaku.domain.signing.errors import InvalidRenderScaleError
from penyaku.domain.signing.model.image_resolution import (
    ImageResolution,
    MaxPpi,
    effective_ppi,
    is_stretched,
    pixels_needed,
    warnings_for,
)

RECT_200x100 = (200.0, 100.0)


def test_effective_ppi_per_axis():
    # 200 px over 200 pt = 200 / (200/72) = 72 ppi; 100 px over 100 pt likewise.
    assert effective_ppi((200, 100), (200.0, 100.0)) == (72.0, 72.0)
    # Different axes when the rectangle's aspect differs from the image's.
    assert effective_ppi((2000, 200), (200.0, 100.0)) == (720.0, 144.0)


def test_pixels_needed_rounds_up():
    assert pixels_needed(72, 200.0) == 200
    assert pixels_needed(72, 100.0) == 100
    # 72 ppi over 100.5 pt = 100.5 exactly; half a pixel more needs a round-up.
    assert pixels_needed(72, 100.5) == 101
    assert pixels_needed(144, 150.0) == 300


@pytest.mark.parametrize(
    ("size", "rectangle", "stretched"),
    [
        ((200, 100), RECT_200x100, False),                       # exact aspect
        ((200, 100), (200.0, 101.0), False),  # 1% taller: inside the 2% tolerance
        ((200, 100), (200.0, 103.0), True),  # 3% taller: outside the 2% tolerance
        ((300, 100), RECT_200x100, True),                        # visibly wider
    ],
)
def test_is_stretched_threshold(size, rectangle, stretched):
    assert is_stretched(size, rectangle) is stretched


def test_warnings_around_the_72_ppi_boundary():
    low = ImageResolution(size_px=(199, 99), ppi=effective_ppi((199, 99), RECT_200x100))
    assert warnings_for(low, RECT_200x100) == ("low-resolution",)
    exact = ImageResolution(size_px=(200, 100), ppi=effective_ppi((200, 100), RECT_200x100))
    assert warnings_for(exact, RECT_200x100) == ()
    # stretched, not low: 20x7 over 200x100 is far below 72 on both axes
    tiny = ImageResolution(size_px=(20, 7), ppi=effective_ppi((20, 7), RECT_200x100))
    assert set(warnings_for(tiny, RECT_200x100)) == {"low-resolution", "stretched"}


def test_max_ppi_validates():
    assert MaxPpi(600).enabled and not MaxPpi(0).enabled
    with pytest.raises(InvalidRenderScaleError):
        MaxPpi(-1)
    with pytest.raises(InvalidRenderScaleError):
        MaxPpi(True)
    with pytest.raises(InvalidRenderScaleError):
        MaxPpi(float("nan"))


def test_prepare_resamples_above_the_cap_and_reports_it():
    image = Image.new("RGBA", (6000, 2000), (0, 200, 0, 255))
    prepared = _prepare(image, RECT_200x100, MaxPpi(600))
    # axes at 2160/1440 ppi; one factor 3.6 scales the larger to 600: (1667, 556); alpha kept.
    assert prepared.image.size == (1667, 556)
    assert prepared.image.mode == "RGBA"
    # the 3:1 image in a 2:1 rectangle is stretched, resampled or not
    assert prepared.report.warnings == ("resampled", "stretched")
    assert prepared.report.resolution.size_px == prepared.image.size


def test_prepare_keeps_every_pixel_with_max_ppi_0():
    image = Image.new("RGB", (6000, 2000), (0, 200, 0))
    prepared = _prepare(image, RECT_200x100, MaxPpi(0))
    assert prepared.image.size == (6000, 2000)
    # no resampled warning; the 30:1 image in a 2:1 rectangle still counts as stretched
    assert prepared.report.warnings == ("stretched",)


def test_prepare_at_or_below_the_cap_is_untouched():
    for size in ((1666, 555), (200, 100), (20, 7)):
        image = Image.new("RGB", size, (0, 200, 0))
        prepared = _prepare(image, RECT_200x100, MaxPpi(600))
        assert prepared.image.size == size
        assert "resampled" not in prepared.report.warnings


def test_prepare_of_a_paletted_image_keeps_decoding_metadata_irrelevant():
    image = Image.new("P", (6000, 2000))
    prepared = _prepare(image, RECT_200x100, MaxPpi(600))
    assert prepared.image.mode in ("RGBA", "P")
    assert "resampled" in prepared.report.warnings


@pytest.mark.parametrize("transparency", [255, bytes(range(256))])
def test_prepare_of_a_paletted_image_resamples_like_rgba(transparency):
    """Pillow would resize a palette image with NEAREST; RGBA first keeps LANCZOS quality."""
    image = Image.new("P", (6000, 2000))
    image.putdata(list(range(6000 * 2000)))
    image.info["transparency"] = transparency
    prepared = _prepare(image, RECT_200x100, MaxPpi(600))
    assert prepared.image.mode == "RGBA"
    # smooth alpha: the resampled image has many alpha values, NEAREST would keep one per block
    assert len(prepared.image.getchannel("A").getcolors()) > 2
    assert prepared.image.size == (1667, 556)


def test_prepare_honours_an_explicit_max_ppi_above_the_default_cap():
    image = Image.new("RGB", (6000, 2000), (0, 200, 0))
    prepared = _prepare(image, RECT_200x100, MaxPpi(1200))
    # one factor scales the larger axis (2160 ppi) to 1200: (3333, 1111)
    assert prepared.image.size == (3333, 1111)
    assert "resampled" in prepared.report.warnings


def _prepare(image, rectangle, max_ppi):
    from penyaku.infrastructure.impl.core.signing.acl.signature_appearance import prepare_signature_image

    return prepare_signature_image(image, rectangle, max_ppi)
