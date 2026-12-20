"""A light coordinate grid over a rendered page, labelled in the points of the CLI contract.

The labels count from the top-left corner of the page as displayed (CropBox applied,
then ``/Rotate``), the same coordinates ``--x``/``--y`` use, so a position can be
read off the picture and handed to ``penyaku sign``.
"""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

from penyaku.domain.signing.model.page_geometry import PageGeometry
from penyaku.domain.signing.model.render_scale import RenderScale
from penyaku.domain.signing.model.signature_placement import SignaturePlacement

# Candidate distances between grid lines, in points; the first that is wide enough on
# screen is used, so the grid stays readable at any scale.
GRID_STEPS_PT = (10, 20, 25, 50, 100, 200, 500)
MIN_GRID_SPACING_PX = 80
LINE_COLOUR = (70, 110, 170, 70)
LABEL_BACKGROUND = (255, 255, 255, 190)
LABEL_COLOUR = (40, 40, 40, 255)
RECTANGLE_COLOUR = (220, 0, 90, 230)


def grid_step(scale: RenderScale) -> int:
    """Distance between grid lines, in points: the smallest step at least ``MIN_GRID_SPACING_PX`` pixels wide."""
    for step in GRID_STEPS_PT:
        if step * scale.value >= MIN_GRID_SPACING_PX:
            return step
    return GRID_STEPS_PT[-1]


def draw_coordinate_grid(
    image: Image.Image,
    scale: RenderScale,
    geometry: PageGeometry,
    placement: SignaturePlacement,
) -> None:
    """Draw, in place over ``image``: grid lines every ``grid_step(scale)`` pt, tick labels in pt, the rectangle's outline."""
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    step = grid_step(scale)
    font = ImageFont.load_default(size=max(10, min(28, round(6 * scale.value))))

    for index in range(1, int(geometry.visible_width // step) + 1):
        pixels = round(index * step * scale.value)
        if pixels >= image.width:
            break
        draw.line([(pixels, 0), (pixels, image.height)], fill=LINE_COLOUR, width=1)
        _label(draw, font, str(index * step), pixels + 3, 3)
    for index in range(1, int(geometry.visible_height // step) + 1):
        pixels = round(index * step * scale.value)
        if pixels >= image.height:
            break
        draw.line([(0, pixels), (image.width, pixels)], fill=LINE_COLOUR, width=1)
        _label(draw, font, str(index * step), 3, pixels + 3)

    left, top = round(placement.x * scale.value), round(placement.y * scale.value)
    right = round(placement.right * scale.value) - 1
    bottom = round(placement.bottom * scale.value) - 1
    draw.rectangle((left, top, right, bottom), outline=RECTANGLE_COLOUR, width=max(1, round(scale.value)))
    image.paste(overlay, (0, 0), overlay)


def _label(draw: ImageDraw.ImageDraw, font: ImageFont.FreeTypeFont, text: str, x: int, y: int) -> None:
    left, top, right, bottom = draw.textbbox((x, y), text, font=font)
    draw.rectangle((left - 1, top - 1, right, bottom), fill=LABEL_BACKGROUND)
    draw.text((x, y), text, font=font, fill=LABEL_COLOUR)
