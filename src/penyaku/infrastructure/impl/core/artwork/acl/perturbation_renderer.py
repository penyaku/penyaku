"""Perturbation renderer: a line of text drawn with seeded, style-specific handwriting noise.

The renderer is a pure function of its inputs (characters with their fonts, a
profile, a seed, a palette and a size), which is what makes a picture
reproducible byte for byte. It never reads files itself.

All drawing happens on a single-channel *ink mask* (0 = paper, 255 = solid
ink) at ``SUPERSAMPLE`` times the final resolution; the colour is applied
once at the end. That keeps the ink colour exact (no colour bleeding from
transparent pixels during resampling) and makes overlapping strokes darker
like real ink. Pipeline:

1. each character is drawn on its own mask layer;
2. per-character size, rotation, alpha and pen pressure (a slightly offset
   second stroke) are drawn from ``random.Random(seed)``;
3. characters are placed along a wavy, jittered baseline with an advance
   multiplier below 1 so strokes overlap; cursive styles also get a thin
   linking stroke between neighbours;
4. the whole line is sheared forward and rotated a little;
5. the mask is downsampled with LANCZOS, cropped to the ink, padded, fitted
   into the requested box, coloured and, if asked, laid over a background.
"""

from __future__ import annotations

import io
import math
import random
from collections.abc import Sequence
from dataclasses import dataclass

from PIL import Image, ImageDraw

from penyaku.domain.artwork.model.artwork_palette import ArtworkColor, ArtworkPalette
from penyaku.domain.artwork.model.artwork_size import (
    DEFAULT_PADDING_RATIO,
    ArtworkSize,
)
from penyaku.domain.artwork.model.artwork_text import is_cjk
from penyaku.infrastructure.impl.core.artwork.acl.font_library import LoadedFont

SUPERSAMPLE = 3
# Ink fainter than this (0-255) is treated as paper when cropping.
_CROP_THRESHOLD = 8
# Relative size of Latin-script fonts next to CJK glyphs at the same em.
_CJK_SCALE = 1.22
_LATIN_SCALE = 0.9
# Average advance of a Latin glyph and of a space, in em.
_LATIN_EM = 0.55
_SPACE_EM = 0.3
_MIN_FONT_PX = 24
_MAX_FONT_PX = 260


@dataclass(frozen=True)
class Glyph:
    """One character of the line with the font that draws it (``None`` for a space)."""

    character: str
    font: LoadedFont | None


@dataclass(frozen=True)
class PerturbationProfile:
    """Distortion ranges of one style; ratios are relative to the font size.

    Every range is ``(low, high)`` and is sampled uniformly from the seed.
    """

    slant: tuple[float, float]
    rotation: tuple[float, float]
    glyph_rotation: tuple[float, float]
    wave_amplitude: tuple[float, float]
    wave_frequency: tuple[float, float]
    jitter: tuple[float, float]
    advance: tuple[float, float]
    size_variation: tuple[float, float]
    ink_alpha: tuple[float, float]
    pressure: float
    connections: bool


PROFILES: dict[str, PerturbationProfile] = {
    "chinese-running": PerturbationProfile(
        slant=(0.12, 0.24), rotation=(-4, 4), glyph_rotation=(-7, 7),
        wave_amplitude=(0.03, 0.07), wave_frequency=(0.7, 1.4), jitter=(0.0, 0.02),
        advance=(0.78, 0.94), size_variation=(0.9, 1.1), ink_alpha=(225, 255),
        pressure=0.6, connections=True,
    ),
    "chinese-freehand": PerturbationProfile(
        slant=(0.0, 0.12), rotation=(-5, 5), glyph_rotation=(-9, 9),
        wave_amplitude=(0.05, 0.1), wave_frequency=(0.5, 1.1), jitter=(0.01, 0.04),
        advance=(0.8, 0.97), size_variation=(0.85, 1.15), ink_alpha=(205, 255),
        pressure=0.9, connections=False,
    ),
    "english-calligraphy": PerturbationProfile(
        slant=(0.08, 0.18), rotation=(-3, 3), glyph_rotation=(-4, 4),
        wave_amplitude=(0.03, 0.06), wave_frequency=(0.6, 1.2), jitter=(0.0, 0.01),
        advance=(0.55, 0.75), size_variation=(0.93, 1.07), ink_alpha=(235, 255),
        pressure=0.4, connections=True,
    ),
    "english-cursive": PerturbationProfile(
        slant=(0.15, 0.28), rotation=(-3, 3), glyph_rotation=(-5, 5),
        wave_amplitude=(0.03, 0.07), wave_frequency=(0.6, 1.3), jitter=(0.0, 0.015),
        advance=(0.62, 0.8), size_variation=(0.9, 1.1), ink_alpha=(220, 255),
        pressure=0.5, connections=True,
    ),
    "business-clean": PerturbationProfile(
        slant=(0.0, 0.06), rotation=(-1.5, 1.5), glyph_rotation=(-1.2, 1.2),
        wave_amplitude=(0.0, 0.012), wave_frequency=(0.5, 1.0), jitter=(0.0, 0.004),
        advance=(0.94, 1.04), size_variation=(0.97, 1.03), ink_alpha=(245, 255),
        pressure=0.25, connections=False,
    ),
    "casual-scrawl": PerturbationProfile(
        slant=(0.05, 0.2), rotation=(-6, 6), glyph_rotation=(-12, 12),
        wave_amplitude=(0.06, 0.12), wave_frequency=(0.4, 1.0), jitter=(0.01, 0.05),
        advance=(0.7, 0.95), size_variation=(0.8, 1.2), ink_alpha=(195, 255),
        pressure=1.0, connections=False,
    ),
}


@dataclass(frozen=True)
class _Placed:
    layer: Image.Image
    left: float
    top: float
    pen_x: float
    baseline: float
    advance: float


def render_signature(
    glyphs: Sequence[Glyph],
    profile: PerturbationProfile,
    seed: int,
    palette: ArtworkPalette,
    size: ArtworkSize,
    padding: int | None,
) -> Image.Image:
    """Draw ``glyphs`` as one RGBA picture fitted to ``size``."""
    rng = random.Random(seed)
    font_px = _font_size_for(glyphs, size)
    placed, slant, rotation = _layout(glyphs, profile, rng, font_px)
    line = _apply_global_distortions(_compose(placed, profile, font_px), slant, rotation)
    mask = _finish(line, size, padding)
    return _colourise(mask, palette)


def encode_png(image: Image.Image) -> bytes:
    """PNG bytes without time or software metadata, so equal images give equal files."""
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _font_size_for(glyphs: Sequence[Glyph], size: ArtworkSize) -> float:
    em_total = sum(_em(glyph) for glyph in glyphs)
    target = size.target_width(estimated_aspect=(em_total + 0.6) / 1.6)
    font_px = target * SUPERSAMPLE / (em_total + 0.6)
    return max(_MIN_FONT_PX, min(_MAX_FONT_PX, font_px))


def _em(glyph: Glyph) -> float:
    if glyph.font is None:
        return _SPACE_EM
    return 1.0 if is_cjk(glyph.character) else _LATIN_EM


def _layout(glyphs, profile, rng, font_px) -> tuple[list[_Placed], float, float]:
    slant = rng.uniform(*profile.slant)
    rotation = rng.uniform(*profile.rotation)
    wave_amplitude = rng.uniform(*profile.wave_amplitude)
    wave_frequency = rng.uniform(*profile.wave_frequency)
    phase = rng.uniform(0, 2 * math.pi)
    jitter_low, jitter_high = profile.jitter
    baseline = font_px * 1.35
    placed: list[_Placed] = []
    pen_x = font_px * 0.3
    index = 0
    for glyph in glyphs:
        if glyph.font is None:
            pen_x += font_px * _SPACE_EM * rng.uniform(*profile.advance)
            continue
        scale = _script_scale(glyph.character) * rng.uniform(*profile.size_variation)
        alpha = rng.uniform(*profile.ink_alpha)
        layer, origin = _glyph_layer(glyph, font_px, alpha, profile.pressure)
        layer, origin = _scale(layer, origin, scale)
        layer, origin = _rotate(layer, origin, rng.uniform(*profile.glyph_rotation))
        advance = glyph.font.at_size(font_px).getlength(glyph.character) * scale
        y = (
            baseline
            + wave_amplitude * font_px * math.sin(index * wave_frequency + phase)
            + rng.uniform(jitter_low, jitter_high) * font_px * rng.choice((-1, 1))
        )
        placed.append(_Placed(layer, pen_x - origin[0], y - origin[1], pen_x, y, advance))
        pen_x += advance * rng.uniform(*profile.advance)
        index += 1
    return placed, slant, rotation


def _script_scale(character: str) -> float:
    return _CJK_SCALE if is_cjk(character) else _LATIN_SCALE


def _glyph_layer(glyph: Glyph, font_px: float, alpha: float, pressure: float):
    """The character as an ink mask (mode L) plus the position of its baseline anchor in it."""
    font = glyph.font.at_size(font_px)
    x0, y0, x1, y1 = font.getbbox(glyph.character, anchor="ls")
    margin = int(font_px * 0.18)
    layer = Image.new("L", (x1 - x0 + 2 * margin, y1 - y0 + 2 * margin), 0)
    draw = ImageDraw.Draw(layer)
    origin = (margin - x0, margin - y0)
    if pressure > 0:
        # Two strokes a hair apart, each lighter than the ink so that their
        # overlap reaches the full ink density: one side of every stroke ends
        # up denser, like a nib pressed harder on the paper.
        offset = pressure * font_px * 0.0045
        stroke_alpha = 255 * (1 - math.sqrt(1 - alpha / 255))
        for shift in (-offset, offset):
            draw.text((origin[0] + shift, origin[1]), glyph.character, font=font, fill=int(stroke_alpha), anchor="ls")
    else:
        draw.text(origin, glyph.character, font=font, fill=int(alpha), anchor="ls")
    return layer, origin


def _scale(layer: Image.Image, origin: tuple[float, float], scale: float):
    if abs(scale - 1) <= 0.004:
        return layer, origin
    new_size = (max(1, round(layer.width * scale)), max(1, round(layer.height * scale)))
    return layer.resize(new_size, Image.Resampling.BICUBIC), (origin[0] * scale, origin[1] * scale)


def _rotate(layer: Image.Image, origin: tuple[float, float], angle: float):
    if abs(angle) < 0.05:
        return layer, origin
    rotated = layer.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    # PIL rotates around the centre; track where the anchor point ends up.
    px, py = origin[0] - layer.width / 2, origin[1] - layer.height / 2
    t = math.radians(angle)
    qx = px * math.cos(t) + py * math.sin(t)
    qy = -px * math.sin(t) + py * math.cos(t)
    return rotated, (qx + rotated.width / 2, qy + rotated.height / 2)


def _compose(placed: list[_Placed], profile, font_px: float) -> Image.Image:
    right = max(item.left + item.layer.width for item in placed)
    bottom = max(item.top + item.layer.height for item in placed)
    margin = font_px * 0.3
    canvas = Image.new("L", (int(right + margin), int(bottom + margin)), 0)
    if profile.connections:
        _draw_connections(canvas, placed, font_px)
    for item in placed:
        # paste with the layer as its own mask: overlapping strokes accumulate density.
        canvas.paste(item.layer, (round(item.left), round(item.top)), item.layer)
    return canvas


def _draw_connections(canvas: Image.Image, placed: list[_Placed], font_px: float) -> None:
    draw = ImageDraw.Draw(canvas)
    stroke = max(1, round(font_px * 0.035))
    for previous, following in zip(placed, placed[1:], strict=False):
        start = (previous.pen_x + previous.advance * 0.8, previous.baseline + font_px * 0.02)
        end = (following.pen_x + following.advance * 0.15, following.baseline - font_px * 0.03)
        control = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2 + font_px * 0.06)
        points = [_quadratic_point(start, control, end, step / 12) for step in range(13)]
        draw.line(points, fill=217, width=stroke, joint="curve")


def _quadratic_point(start, control, end, t: float) -> tuple[float, float]:
    return (
        (1 - t) ** 2 * start[0] + 2 * (1 - t) * t * control[0] + t ** 2 * end[0],
        (1 - t) ** 2 * start[1] + 2 * (1 - t) * t * control[1] + t ** 2 * end[1],
    )


def _apply_global_distortions(canvas: Image.Image, slant: float, rotation: float) -> Image.Image:
    if slant > 0.001:
        # Lean the top of the line to the right: x' = x + slant * (height - y).
        width, height = canvas.size
        canvas = canvas.transform(
            (width + int(slant * height), height),
            Image.Transform.AFFINE,
            (1, slant, -slant * height, 0, 1, 0),
            resample=Image.Resampling.BILINEAR,
        )
    if abs(rotation) > 0.05:
        canvas = canvas.rotate(rotation, resample=Image.Resampling.BILINEAR, expand=True)
    return canvas


def _finish(line: Image.Image, size: ArtworkSize, padding: int | None) -> Image.Image:
    """Downsample, crop to the ink and fit the ink into the requested box with its margin."""
    downsampled = line.resize(
        (max(1, line.width // SUPERSAMPLE), max(1, line.height // SUPERSAMPLE)),
        Image.Resampling.LANCZOS,
    )
    ink = downsampled.point(lambda value: 255 if value > _CROP_THRESHOLD else 0)
    content = downsampled.crop(ink.getbbox())
    if padding is not None:
        margin = padding
    else:
        provisional = size.fit(content.width, content.height)
        margin = round(provisional[1] * DEFAULT_PADDING_RATIO)
    scaled = content.resize(size.fit(content.width, content.height, margin), Image.Resampling.LANCZOS)
    mask = Image.new("L", (scaled.width + 2 * margin, scaled.height + 2 * margin), 0)
    mask.paste(scaled, (margin, margin))
    return mask


def _colourise(mask: Image.Image, palette: ArtworkPalette) -> Image.Image:
    ink: ArtworkColor = palette.ink
    if ink.alpha != 255:
        mask = mask.point(lambda value: value * ink.alpha // 255)
    picture = Image.new("RGBA", mask.size, (ink.red, ink.green, ink.blue, 255))
    picture.putalpha(mask)
    if palette.background is not None:
        background = Image.new("RGBA", mask.size, palette.background.as_tuple())
        picture = Image.alpha_composite(background, picture)
    return picture
