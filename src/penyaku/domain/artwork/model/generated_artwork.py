"""What the generator produces: PNG images plus everything worth reporting about them."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ArtworkImage:
    """One rendered signature picture."""

    png: bytes
    width: int
    height: int
    seed: int
    missing_glyphs: tuple[str, ...] = ()
    """Characters the primary font lacked, so a fallback font drew them."""

    fallback_fonts: tuple[str, ...] = ()
    """Fonts that drew characters the primary font lacked."""

    used_fonts: tuple[str, ...] = ()
    """Every font that drew at least one character, in order of use."""


@dataclass(frozen=True)
class GeneratedArtwork:
    """The candidates of one generation run, in candidate order."""

    images: tuple[ArtworkImage, ...]
