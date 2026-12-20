"""Where a visible signature goes on a page."""

from __future__ import annotations

import math
from dataclasses import dataclass

from penyaku.domain.signing.errors import (
    InvalidSignaturePlacementError,
    PlacementOutOfBoundsError,
)
from penyaku.domain.signing.model.page_geometry import (
    BOUNDARY_TOLERANCE,
    PageGeometry,
)

DEFAULT_SIGNATURE_WIDTH = 150.0
"""Width in points of the rectangle an interactive preview starts with."""


@dataclass(frozen=True)
class SignaturePlacement:
    """Rectangle a signature image occupies on the displayed page.

    Coordinates use the CLI contract: 1-based ``page``, origin at the top-left
    corner of the page as displayed (crop box applied, then rotation), points
    as units, ``x``/``y`` the rectangle's top-left corner and ``width``/
    ``height`` extending right and down.
    """

    page: int
    x: float
    y: float
    width: float
    height: float

    def __post_init__(self) -> None:
        if isinstance(self.page, bool) or not isinstance(self.page, int) or self.page < 1:
            raise InvalidSignaturePlacementError(
                f"page must be a whole number >= 1, got {self.page!r}"
            )
        for name in ("x", "y", "width", "height"):
            if not math.isfinite(getattr(self, name)):
                raise InvalidSignaturePlacementError(
                    f"{name} must be a finite number of points, got {getattr(self, name)!r}"
                )
        if self.x < 0 or self.y < 0:
            raise InvalidSignaturePlacementError(
                f"x and y are distances from the top-left corner and must be >= 0, "
                f"got x={self.x:g}, y={self.y:g}"
            )
        if self.width <= 0 or self.height <= 0:
            raise InvalidSignaturePlacementError(
                f"width and height must be > 0, got width={self.width:g}, height={self.height:g}"
            )

    @classmethod
    def centered_on(
        cls,
        page: int,
        geometry: PageGeometry,
        image_size: tuple[int, int],
        width: float = DEFAULT_SIGNATURE_WIDTH,
    ) -> SignaturePlacement:
        """A rectangle ``width`` points wide, as tall as the image's proportions, centred on the page.

        Both sides shrink together when the rectangle would not fit the visible page.
        """
        pixels_wide, pixels_high = image_size
        height = width * pixels_high / pixels_wide
        fit = min(1.0, geometry.visible_width / width, geometry.visible_height / height)
        width, height = width * fit, height * fit
        return cls(
            page=page,
            x=(geometry.visible_width - width) / 2,
            y=(geometry.visible_height - height) / 2,
            width=width,
            height=height,
        )

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height

    def describe(self) -> str:
        return (
            f"(x={self.x:g}, y={self.y:g}, width={self.width:g}, height={self.height:g} pt)"
        )

    def ensure_within(self, geometry: PageGeometry) -> None:
        """Fail unless the rectangle lies entirely on the visible page (edges may touch)."""
        violation = self._violation_of(geometry)
        if violation is not None:
            raise PlacementOutOfBoundsError(self, geometry, violation)

    def _violation_of(self, geometry: PageGeometry) -> str | None:
        if self.width > geometry.visible_width + BOUNDARY_TOLERANCE:
            return f"width {self.width:g} pt exceeds the visible width {geometry.visible_width:g} pt"
        if self.height > geometry.visible_height + BOUNDARY_TOLERANCE:
            return (
                f"height {self.height:g} pt exceeds the visible height "
                f"{geometry.visible_height:g} pt"
            )
        if self.right > geometry.visible_width + BOUNDARY_TOLERANCE:
            return (
                f"right edge {self.right:g} pt exceeds the visible width "
                f"{geometry.visible_width:g} pt"
            )
        if self.bottom > geometry.visible_height + BOUNDARY_TOLERANCE:
            return (
                f"bottom edge {self.bottom:g} pt exceeds the visible height "
                f"{geometry.visible_height:g} pt"
            )
        return None
