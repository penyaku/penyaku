"""A rendered page: its pixel size, and optionally its PNG bytes."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PageImageSize:
    """Pixel width and height of a rendered page."""

    width: int
    height: int


@dataclass(frozen=True)
class PageImage:
    """A rendered page as PNG bytes."""

    size: PageImageSize
    png: bytes
