"""Effective resolution of a signature image: the pixels that are embedded against the rectangle's size.

Effective ppi = embedded pixels / (rectangle points / 72), per axis. The image
is always embedded at its own pixel count, stretched over the rectangle; the
metadata (pHYs/JFIF density) is never read, so the placement alone decides the
resolution. `MAX_PPI` is the oversampling cap: above it the image is
resampled down (LANCZOS, alpha kept), below `LOW_PPI` a warning suggests
more pixels. Metadata stays ignored (ADR 0011).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from penyaku.domain.signing.errors import InvalidRenderScaleError

LOW_PPI = 72
"""Below this, one axis is warned about: the print will look blocky."""

MAX_PPI = 600
"""The oversampling cap: an axis above this is resampled down to it (LANCZOS)."""

DEFAULT_MAX_PPI = MAX_PPI

STRETCH_TOLERANCE = 0.02
"""Relative aspect-ratio difference from which an image counts as stretched."""


@dataclass(frozen=True)
class MaxPpi:
    """The oversampling cap of one run: 0 disables resampling entirely."""

    value: float

    def __post_init__(self) -> None:
        invalid = (
            isinstance(self.value, bool)
            or not isinstance(self.value, (int, float))
            or not math.isfinite(self.value)
            or self.value < 0
        )
        if invalid:
            raise InvalidRenderScaleError(f"max-ppi must be a number >= 0 (0 = no resampling), got {self.value!r}")

    @property
    def enabled(self) -> bool:
        return self.value > 0


@dataclass(frozen=True)
class ImageResolution:
    """How many pixels land in the rectangle, and how fine that is."""

    size_px: tuple[int, int]
    """The pixels that are (or will be) embedded, after any resampling."""
    ppi: tuple[float, float]
    """Effective resolution per axis: pixels / (points / 72)."""


def effective_ppi(size_px: tuple[int, int], rectangle_pt: tuple[float, float]) -> tuple[float, float]:
    """Effective ppi of ``size_px`` stretched over ``rectangle_pt`` (points), one value per axis."""
    width_px, height_px = size_px
    width_pt, height_pt = rectangle_pt
    if width_px <= 0 or height_px <= 0 or width_pt <= 0 or height_pt <= 0:
        raise ValueError("pixel and point sizes must be positive")
    return (width_px / (width_pt / 72), height_px / (height_pt / 72))


def pixels_needed(ppi: float, points: float) -> int:
    """How many pixels one axis needs for ``ppi`` over ``points``."""
    return math.ceil(ppi * points / 72)


def is_stretched(size_px: tuple[int, int], rectangle_pt: tuple[float, float]) -> bool:
    """Whether the rectangle stretches the image by ``STRETCH_TOLERANCE`` or more."""
    image_ratio = size_px[0] / size_px[1]
    rectangle_ratio = rectangle_pt[0] / rectangle_pt[1]
    return abs(image_ratio - rectangle_ratio) / image_ratio >= STRETCH_TOLERANCE


def suggested_placement(size_px: tuple[int, int], rectangle_pt: tuple[float, float]) -> tuple[float, float]:
    """The rectangle that keeps the image's aspect, at the rectangle's width."""
    return rectangle_pt[0], rectangle_pt[0] * size_px[1] / size_px[0]


def warnings_for(resolution: ImageResolution, rectangle_pt: tuple[float, float]) -> tuple[str, ...]:
    """The warning codes an image at ``resolution`` earns: low-resolution, stretched."""
    warnings: list[str] = []
    if any(axis < LOW_PPI for axis in resolution.ppi):
        warnings.append("low-resolution")
    if is_stretched(resolution.size_px, rectangle_pt):
        warnings.append("stretched")
    return tuple(warnings)


@dataclass(frozen=True)
class PreparedImageResolution:
    """What an image preparer reports back: the embedded pixels and their warnings.

    The prepared pixels themselves are infrastructure business (a Pillow image);
    the use cases only need this report.
    """

    resolution: ImageResolution
    """The pixels that will be embedded and their effective ppi."""
    warnings: tuple[str, ...]
    """Warning codes in report order (resampled, low-resolution, stretched)."""

