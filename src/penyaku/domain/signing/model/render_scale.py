"""How finely a page is rasterised: pixels per point."""

from __future__ import annotations

import math
from dataclasses import dataclass

from penyaku.domain.signing.errors import InvalidRenderScaleError

DEFAULT_RENDER_SCALE = 2.0
"""144 dpi: an A4 page becomes 1190 x 1684 px."""

MAX_RENDER_SCALE = 8.0
"""576 dpi; beyond that a large page no longer fits comfortably in memory."""


@dataclass(frozen=True)
class RenderScale:
    """Pixels per point of a rendered page (1 pt = 1/72 inch, so 2 means 144 dpi)."""

    value: float

    def __post_init__(self) -> None:
        invalid = (
            isinstance(self.value, bool)
            or not isinstance(self.value, (int, float))
            or not math.isfinite(self.value)
            or self.value <= 0
            or self.value > MAX_RENDER_SCALE
        )
        if invalid:
            raise InvalidRenderScaleError(
                f"scale must be a number of pixels per point > 0 and at most "
                f"{MAX_RENDER_SCALE:g}, got {self.value!r}"
            )

    @property
    def dpi(self) -> float:
        return self.value * 72
