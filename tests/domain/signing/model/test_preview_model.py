"""Value objects of the preview: rendering scale, wait timeout, the centred starting rectangle."""

from __future__ import annotations

import pytest

from penyaku.domain.signing.errors import (
    InvalidPreviewTimeoutError,
    InvalidRenderScaleError,
)
from penyaku.domain.signing.model.page_geometry import PageBox, PageGeometry
from penyaku.domain.signing.model.preview_timeout import PreviewTimeout
from penyaku.domain.signing.model.render_scale import (
    DEFAULT_RENDER_SCALE,
    MAX_RENDER_SCALE,
    RenderScale,
)
from penyaku.domain.signing.model.signature_placement import SignaturePlacement

A4 = PageGeometry(PageBox(0, 0, 595, 842))


@pytest.mark.parametrize("value", [0, -1, 0.0, 8.5, 100, float("nan"), float("inf"), True, "2", None])
def test_render_scale_must_be_positive_and_at_most_the_maximum(value):
    with pytest.raises(InvalidRenderScaleError) as excinfo:
        RenderScale(value)
    assert excinfo.value.code == "INVALID_SCALE"


def test_render_scale_is_pixels_per_point_and_its_dpi():
    assert DEFAULT_RENDER_SCALE == 2.0
    assert RenderScale(2).value == 2 and RenderScale(2).dpi == 144
    assert RenderScale(0.5).dpi == 36
    assert RenderScale(MAX_RENDER_SCALE).value == 8
    assert RenderScale(4).value == 4.0


@pytest.mark.parametrize("value", [0, -5, 0.0, float("nan"), float("inf"), True, "30", None])
def test_preview_timeout_must_be_positive_seconds(value):
    with pytest.raises(InvalidPreviewTimeoutError) as excinfo:
        PreviewTimeout(value)
    assert excinfo.value.code == "INVALID_TIMEOUT"


def test_preview_timeout_accepts_positive_seconds():
    assert PreviewTimeout(30).seconds == 30
    assert PreviewTimeout(0.5).seconds == 0.5


def test_centred_rectangle_is_150_pt_wide_with_the_images_proportions():
    placement = SignaturePlacement.centered_on(2, A4, (200, 100))
    assert (placement.page, placement.width, placement.height) == (2, 150.0, 75.0)
    assert placement.x == (595 - 150) / 2
    assert placement.y == (842 - 75) / 2
    placement.ensure_within(A4)


def test_centred_rectangle_uses_the_displayed_size_of_a_rotated_page():
    sideways = PageGeometry(PageBox(0, 0, 595, 842), rotation=90)  # displayed as 842 x 595
    placement = SignaturePlacement.centered_on(1, sideways, (200, 100))
    assert placement.x == (842 - 150) / 2
    assert placement.y == (595 - 75) / 2
    placement.ensure_within(sideways)


def test_centred_rectangle_shrinks_proportionally_to_fit_a_small_page():
    small = PageGeometry(PageBox(100, 200, 500, 700))  # visible 400 x 500
    tall = SignaturePlacement.centered_on(1, small, (100, 1000))  # 150 x 1500 without the limit
    assert tall.width < 150
    assert tall.height / tall.width == pytest.approx(10)
    tall.ensure_within(small)
    assert tall.x == pytest.approx((400 - tall.width) / 2) and tall.y == pytest.approx(0)
    assert SignaturePlacement.centered_on(1, small, (10000, 100)).width == 150
