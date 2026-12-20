"""Pixel dimensions of a signature picture."""

from __future__ import annotations

import math
from dataclasses import dataclass

from penyaku.domain.artwork.errors import InvalidArtworkOptionError

MIN_PIXELS = 64
MAX_PIXELS = 4096
DEFAULT_WIDTH = 600
MAX_PADDING = 1024
# Share of the ink's height kept free around it when no padding is requested.
DEFAULT_PADDING_RATIO = 0.075


@dataclass(frozen=True)
class ArtworkSize:
    """The box the picture is fitted into.

    Only ``width``: the picture is exactly that wide, height follows the ink.
    Only ``height``: exactly that tall. Both: scaled to fit inside (contain).
    """

    width: int | None
    height: int | None

    def __post_init__(self) -> None:
        for name in ("width", "height"):
            value = getattr(self, name)
            if value is None:
                continue
            if not _is_pixel_count(value):
                raise InvalidArtworkOptionError(
                    "INVALID_SIZE",
                    f"{name} must be a whole number of pixels between {MIN_PIXELS} and "
                    f"{MAX_PIXELS}, got {value!r}",
                )
        if self.width is None and self.height is None:
            raise InvalidArtworkOptionError("INVALID_SIZE", "give a width or a height")

    @classmethod
    def from_options(cls, width: int | None, height: int | None) -> ArtworkSize:
        return cls(width=width, height=height)

    def target_width(self, estimated_aspect: float) -> int:
        """The width the renderer should aim for before the final fit (the box width, or derived from the height)."""
        if self.width is not None:
            return self.width
        assert self.height is not None
        return max(MIN_PIXELS, min(MAX_PIXELS, round(self.height * estimated_aspect)))

    def fit(self, content_width: int, content_height: int, margin: int = 0) -> tuple[int, int]:
        """Scale ``(content_width, content_height)`` into the box minus a ``margin`` on every side.

        With only a width, the result plus ``2 * margin`` is exactly that wide
        (same for a height); with both it fits inside (contain). Raises
        ``INVALID_PADDING`` when the margin leaves no room.
        """
        room_width = None if self.width is None else self.width - 2 * margin
        room_height = None if self.height is None else self.height - 2 * margin
        if (room_width is not None and room_width < 1) or (room_height is not None and room_height < 1):
            raise InvalidArtworkOptionError(
                "INVALID_PADDING",
                f"padding {margin} px leaves no room for the ink in a picture of "
                f"{self.width or '*'} x {self.height or '*'} px",
            )
        scale = math.inf
        if room_width is not None:
            scale = room_width / content_width
        if room_height is not None:
            scale = min(scale, room_height / content_height)
        return max(1, round(content_width * scale)), max(1, round(content_height * scale))


def parse_padding(value: int | None) -> int | None:
    """``None`` keeps the default ratio; otherwise a pixel count in range."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_PADDING:
        raise InvalidArtworkOptionError(
            "INVALID_PADDING",
            f"padding must be a whole number of pixels between 0 and {MAX_PADDING}, got {value!r}",
        )
    return value


def _is_pixel_count(value: object) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and MIN_PIXELS <= value <= MAX_PIXELS
    )
