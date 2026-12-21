"""PdfiumPdfPageRendererClient: pages as displayed, the stamp where sign puts it, the coordinate grid."""

from __future__ import annotations

import hashlib
from io import BytesIO

import pytest
from PIL import Image

from penyaku.domain.signing.errors import InvalidSignatureImageError
from penyaku.domain.signing.model.page_geometry import PageBox, PageGeometry
from penyaku.domain.signing.model.render_scale import RenderScale
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.domain.signing.model.signature_request import SignatureRequest
from penyaku.infrastructure.impl.core.signing.acl.pdf_inspector import PypdfPdfInspectorClient
from penyaku.infrastructure.impl.core.signing.acl.coordinate_grid import (
    draw_coordinate_grid,
    grid_step,
)
from penyaku.infrastructure.impl.core.signing.acl.pdf_page_renderer import (
    PdfiumPdfPageRendererClient,
)
from penyaku.infrastructure.impl.core.signing.acl.pdf_signer import (
    PyHankoPdfSigningClient,
)
from tests.support.pixels import bbox_of

pytest.importorskip("pypdfium2")

BLUE = (0, 0, 220)
GREEN = (0, 200, 0)
WHITE = (255, 255, 255)

RENDERER = PdfiumPdfPageRendererClient(stamper=PyHankoPdfSigningClient(), inspector=PypdfPdfInspectorClient())
# (fixture, page, displayed size in pt at 72 dpi): the sizes tests/e2e/test_sign_e2e.py verifies with poppler
PAGES = [
    ("three-pages-a4.pdf", 2, (595, 842)),
    ("rotated-270-inherited.pdf", 1, (842, 595)),
    ("rotated-90-cropbox.pdf", 1, (500, 400)),
    ("cropbox-offset.pdf", 1, (400, 500)),
]


def sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize(("fixture", "page", "size"), PAGES)
@pytest.mark.parametrize("scale", [1, 2])
def test_rendered_page_has_the_displayed_size_times_the_scale(pdf_fixtures, fixture, page, size, scale):
    image = RENDERER.render_page(pdf_fixtures / fixture, page, RenderScale(scale))
    with Image.open(BytesIO(image.png)) as decoded:
        assert decoded.mode == "RGB"
        assert decoded.size == (size[0] * scale, size[1] * scale)
        assert (image.size.width, image.size.height) == decoded.size


def test_fractional_scale_sizes_round_up(pdf_fixtures):
    image = RENDERER.render_page(pdf_fixtures / "three-pages-a4.pdf", 1, RenderScale(1.5))
    assert (image.size.width, image.size.height) == (893, 1263)


def test_render_page_returns_png_bytes_of_an_unstamped_page(pdf_fixtures):
    image = RENDERER.render_page(pdf_fixtures / "three-pages-a4.pdf", 2, RenderScale(1))
    assert image.png.startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(BytesIO(image.png)) as decoded:
        assert decoded.size == (595, 842)
        assert decoded.getpixel((100, 100)) == WHITE
        assert bbox_of(decoded, BLUE) is None and bbox_of(decoded, GREEN) is None


@pytest.mark.parametrize(
    ("fixture", "page", "x", "y"),
    [("three-pages-a4.pdf", 2, 100, 100), ("rotated-270-inherited.pdf", 1, 100, 50), ("rotated-90-cropbox.pdf", 1, 150, 60), ("cropbox-offset.pdf", 1, 50, 60)],
)
def test_stamped_page_shows_the_signature_upright_in_the_rectangle(pdf_fixtures, image_fixtures, tmp_path, fixture, page, x, y):
    source = pdf_fixtures / fixture
    before = sha256(source)
    output = tmp_path / "preview.png"
    placement = SignaturePlacement(page=page, x=x, y=y, width=200, height=100)
    size = RENDERER.render_stamped_page(
        SignatureRequest(source=source, output=output, image=image_fixtures / "signature-top-bottom.png", placement=placement),
        _document(source),
        RenderScale(2),
        grid=False,
    )
    assert (size.width, size.height) == (2 * displayed(source, page)[0], 2 * displayed(source, page)[1])
    assert sha256(source) == before
    assert sorted(path.name for path in tmp_path.iterdir()) == ["preview.png"]
    with Image.open(output) as composite:
        # The same pixels tests/e2e/test_sign_e2e.py finds on the signed page rendered by poppler.
        assert bbox_of(composite, BLUE) == (2 * x, 2 * y, 2 * x + 399, 2 * y + 98)
        assert bbox_of(composite, GREEN) == (2 * x, 2 * y + 101, 2 * x + 399, 2 * y + 199)
        assert composite.getpixel((2 * x + 200, 2 * y + 50)) == BLUE
        assert composite.getpixel((2 * x + 200, 2 * y + 150)) == GREEN


def _document(source):
    from penyaku.infrastructure.impl.core.signing.acl.pdf_inspector import (
        PypdfPdfInspectorClient,
    )

    return PypdfPdfInspectorClient().inspect(source)


def displayed(source, page) -> tuple[int, int]:
    geometry = _document(source).geometry_for(page)
    return (round(geometry.visible_width), round(geometry.visible_height))


def test_grid_lines_and_labels_are_drawn_in_points_from_the_top_left(pdf_fixtures, image_fixtures, tmp_path):
    output = tmp_path / "grid.png"
    placement = SignaturePlacement(page=1, x=100.5, y=100, width=200, height=100)
    RENDERER.render_stamped_page(
        SignatureRequest(source=pdf_fixtures / "three-pages-a4.pdf", output=output, image=image_fixtures / "signature-transparent.png", placement=placement),
        _document(pdf_fixtures / "three-pages-a4.pdf"),
        RenderScale(2),
        grid=True,
    )
    with Image.open(output) as grid:
        # A light vertical line every 50 pt (100 px), probed between the horizontal lines.
        for line in (100, 200, 500):
            assert grid.getpixel((2 * line, 1430)) != WHITE and grid.getpixel((2 * line + 1, 1430)) == WHITE
            assert grid.getpixel((1130, 2 * line)) != WHITE and grid.getpixel((1130, 2 * line + 1)) == WHITE
        assert grid.getpixel((99, 1430)) == WHITE and grid.getpixel((1130, 99)) == WHITE  # the step is exactly 50 pt
        # Tick labels sit right of the vertical lines and below the horizontal ones, in dark ink on a pale box.
        assert _has_ink(grid, (206, 6, 240, 22)) and _has_ink(grid, (6, 206, 40, 222))
        # The rectangle's outline is drawn over the page, at its left and right edges.
        for x in (201, 600):
            red, green, _ = grid.getpixel((x, 250))
            assert red > 150 and green < 120


def _has_ink(image: Image.Image, box) -> bool:
    return any(sum(image.getpixel((x, y))) < 400 for y in range(box[1], box[3]) for x in range(box[0], box[2]))


@pytest.mark.parametrize(
    ("scale", "step"),
    [(RenderScale(0.5), 200), (RenderScale(1), 100), (RenderScale(2), 50), (RenderScale(4), 20), (RenderScale(8), 10)],
)
def test_grid_step_keeps_lines_at_least_80_px_apart(scale, step):
    assert grid_step(scale) == step


def test_grid_is_drawn_in_place_without_changing_the_page_size():
    image = Image.new("RGB", (1190, 1684), WHITE)
    draw_coordinate_grid(
        image,
        RenderScale(2),
        PageGeometry(PageBox(0, 0, 595, 842)),
        SignaturePlacement(1, 0, 0, 595, 842),
    )
    assert image.size == (1190, 1684)
    assert image.getpixel((100, 800)) != WHITE


def test_signature_image_size_and_invalid_images(image_fixtures, pdf_fixtures, tmp_path):
    assert RENDERER.signature_image_size(image_fixtures / "signature-transparent.png") == (200, 100)
    assert RENDERER.signature_image_size(image_fixtures / "signature-red.jpg") == (200, 100)
    with pytest.raises(InvalidSignatureImageError):
        RENDERER.signature_image_size(image_fixtures / "broken.png")
    with pytest.raises(InvalidSignatureImageError):
        RENDERER.render_stamped_page(
            SignatureRequest(
                source=pdf_fixtures / "three-pages-a4.pdf",
                output=tmp_path / "preview.png",
                image=image_fixtures / "broken.png",
                placement=SignaturePlacement(1, 10, 10, 10, 10),
            ),
            _document(pdf_fixtures / "three-pages-a4.pdf"),
            RenderScale(2),
            grid=False,
        )
    assert list(tmp_path.iterdir()) == []
