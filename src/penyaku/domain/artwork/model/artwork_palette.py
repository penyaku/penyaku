"""Colours of a signature picture: the ink and the (by default absent) background."""

from __future__ import annotations

from dataclasses import dataclass

from penyaku.domain.artwork.errors import InvalidArtworkOptionError

TRANSPARENT = "transparent"

_HEX_LENGTHS = {4: 1, 7: 2, 9: 2}  # len("#RGB") -> digits per channel


@dataclass(frozen=True)
class ArtworkColor:
    """An 8-bit RGBA colour."""

    red: int
    green: int
    blue: int
    alpha: int = 255

    @property
    def is_opaque(self) -> bool:
        return self.alpha == 255

    def as_tuple(self) -> tuple[int, int, int, int]:
        return self.red, self.green, self.blue, self.alpha


def parse_color(value: str) -> ArtworkColor:
    """Parse ``#RGB``, ``#RRGGBB`` or ``#RRGGBBAA`` (case-insensitive)."""
    text = value.strip()
    if text.lower() == TRANSPARENT:
        raise InvalidArtworkOptionError(
            "INVALID_COLOR", "the ink colour cannot be transparent"
        )
    return _parse_hex(text, "colour")


def parse_background(value: str) -> ArtworkColor | None:
    """Parse a background: a colour, or ``transparent`` (returned as ``None``)."""
    text = value.strip()
    if text.lower() == TRANSPARENT:
        return None
    return _parse_hex(text, "background colour")


def _parse_hex(text: str, what: str) -> ArtworkColor:
    digits_per_channel = _HEX_LENGTHS.get(len(text)) if text.startswith("#") else None
    if digits_per_channel is None:
        raise InvalidArtworkOptionError(
            "INVALID_COLOR",
            f"{what} must be #RGB, #RRGGBB or #RRGGBBAA, got {text!r}",
        )
    hex_digits = text[1:]
    try:
        int(hex_digits, 16)
    except ValueError:
        raise InvalidArtworkOptionError(
            "INVALID_COLOR",
            f"{what} must be #RGB, #RRGGBB or #RRGGBBAA, got {text!r}",
        ) from None
    channels = [
        int(hex_digits[i : i + digits_per_channel], 16)
        for i in range(0, len(hex_digits), digits_per_channel)
    ]
    if digits_per_channel == 1:
        channels = [channel * 17 for channel in channels]
    red, green, blue = channels[:3]
    alpha = channels[3] if len(channels) == 4 else 255
    return ArtworkColor(red=red, green=green, blue=blue, alpha=alpha)


@dataclass(frozen=True)
class ArtworkPalette:
    """Ink colour plus background (``None`` means a transparent background)."""

    ink: ArtworkColor
    background: ArtworkColor | None = None

    @classmethod
    def from_options(cls, ink: str | None, background: str | None) -> ArtworkPalette:
        return cls(
            ink=parse_color(ink) if ink is not None else ArtworkColor(0x11, 0x11, 0x11),
            background=parse_background(background) if background is not None else None,
        )
