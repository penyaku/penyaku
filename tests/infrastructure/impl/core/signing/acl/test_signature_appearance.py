"""SignatureImageStamp: the form matrix that keeps the image upright on rotated/cropped pages."""

from __future__ import annotations

import pytest
from PIL import Image

from penyaku.domain.signing.model.page_geometry import PageBox, PageGeometry
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.infrastructure.impl.core.signing.acl.signature_appearance import (
    SignatureImageStamp,
    load_signature_image,
)

pytest.importorskip("pyhanko")

PLACEMENT = SignaturePlacement(page=1, x=100, y=50, width=200, height=100)
A4 = PageBox(0, 0, 595, 842)


def _stamp(geometry: PageGeometry) -> SignatureImageStamp:
    image = Image.new("RGBA", (20, 10), (0, 0, 0, 255))
    return SignatureImageStamp(writer=None, image=image, geometry=geometry, placement=PLACEMENT)  # type: ignore[arg-type]


def _apply(matrix, x, y):
    a, b, c, d, e, f = matrix
    return (a * x + c * y + e, b * x + d * y + f)


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_form_corners_land_on_the_visual_corners(rotation):
    stamp = _stamp(PageGeometry(A4, rotation=rotation))
    matrix = stamp._placement_matrix()
    geometry = stamp._geometry
    # Form space: image upright with its bottom-left at (0, 0).
    assert _apply(matrix, 0, 100) == geometry.visual_to_user_space(100, 50)        # top-left of the picture
    assert _apply(matrix, 200, 100) == geometry.visual_to_user_space(300, 50)      # top-right
    assert _apply(matrix, 0, 0) == geometry.visual_to_user_space(100, 150)         # bottom-left
    assert _apply(matrix, 200, 0) == geometry.visual_to_user_space(300, 150)       # bottom-right
    rect = stamp.user_rect
    assert rect == geometry.visual_bounds(100, 50, 200, 100)


def test_unrotated_matrix_is_a_plain_translation():
    matrix = _stamp(PageGeometry(A4))._placement_matrix()
    assert matrix == (1.0, 0.0, 0.0, 1.0, 100, 692)


def test_crop_box_offset_is_honoured():
    stamp = _stamp(PageGeometry(A4, PageBox(100, 200, 500, 700)))
    assert stamp.user_rect == PageBox(200, 550, 400, 650)


def test_load_signature_image_rejects_non_images(image_fixtures):
    from penyaku.domain.signing.errors import InvalidSignatureImageError

    with pytest.raises(InvalidSignatureImageError):
        load_signature_image(image_fixtures / "broken.png")


@pytest.mark.parametrize(
    ("file_name", "mode", "colour", "file_format"),
    [("cmyk.jpg", "CMYK", (1, 2, 3, 4), "JPEG"), ("one-bit.png", "1", 1, "PNG"), ("sixteen-bit.png", "I;16", 30000, "PNG")],
)
def test_load_signature_image_converts_unusual_modes_and_keeps_the_file_format(tmp_path, file_name, mode, colour, file_format):
    image = tmp_path / file_name
    Image.new(mode, (10, 10), colour).save(image)
    loaded = load_signature_image(image)
    # Served to the preview page as the file it is: the converted copy still says which format that is.
    assert (loaded.mode, loaded.format) == ("RGB", file_format)
    gif = tmp_path / "x.gif"
    Image.new("RGB", (10, 10)).save(gif)
    from penyaku.domain.signing.errors import InvalidSignatureImageError

    with pytest.raises(InvalidSignatureImageError):
        load_signature_image(gif)


def test_a_decompression_bomb_is_an_invalid_signature_image(tmp_path, monkeypatch):
    """Pillow refuses images over twice its pixel safety limit; the CLI must say INVALID_IMAGE, not crash."""
    from PIL import Image

    from penyaku.domain.signing.errors import InvalidSignatureImageError
    from penyaku.infrastructure.impl.core.signing.acl.signature_appearance import load_signature_image

    huge = tmp_path / "bomb.png"
    Image.new("RGB", (20000, 20000)).save(huge, compress_level=0)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1)  # anything over 2 pixels is a "bomb" now
    with pytest.raises(InvalidSignatureImageError, match="too large"):
        load_signature_image(huge)
