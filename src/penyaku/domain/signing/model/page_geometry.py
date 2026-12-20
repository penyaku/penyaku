"""Page geometry: how a PDF page is displayed and how visual coordinates map to user space."""

from __future__ import annotations

import math
from dataclasses import dataclass

# Edges may touch the page border; this absorbs floating point noise.
BOUNDARY_TOLERANCE = 1e-6

QUARTER_TURNS = (0, 90, 180, 270)


@dataclass(frozen=True)
class PageBox:
    """Axis-aligned rectangle in PDF user space (origin bottom-left, y up), in points.

    The coordinates are normalised so that ``left <= right`` and ``bottom <= top``,
    as viewers do when they encounter an unnormalised box.
    """

    left: float
    bottom: float
    right: float
    top: float

    def __post_init__(self) -> None:
        for name in ("left", "bottom", "right", "top"):
            if not math.isfinite(getattr(self, name)):
                raise ValueError(f"page box coordinate {name} must be finite")
        left, right = sorted((self.left, self.right))
        bottom, top = sorted((self.bottom, self.top))
        object.__setattr__(self, "left", left)
        object.__setattr__(self, "right", right)
        object.__setattr__(self, "bottom", bottom)
        object.__setattr__(self, "top", top)

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.top - self.bottom

    def intersect(self, other: PageBox) -> PageBox:
        """Return the overlap of two boxes (possibly empty: zero width or height)."""
        return PageBox(
            left=max(self.left, other.left),
            bottom=max(self.bottom, other.bottom),
            right=min(self.right, other.right),
            top=min(self.top, other.top),
        )

    def contains(self, other: PageBox) -> bool:
        """Whether ``other`` lies inside this box, allowing edges to touch."""
        return (
            other.left >= self.left - BOUNDARY_TOLERANCE
            and other.bottom >= self.bottom - BOUNDARY_TOLERANCE
            and other.right <= self.right + BOUNDARY_TOLERANCE
            and other.top <= self.top + BOUNDARY_TOLERANCE
        )


@dataclass(frozen=True)
class PageGeometry:
    """The boxes and rotation that decide where a page's content appears on screen.

    ``rotation`` is the page's ``/Rotate`` in degrees, normalised to a quarter turn.
    The *visible* page is the part of the media box inside the crop box; the viewer
    displays exactly that part, turned clockwise by ``rotation``.
    """

    media_box: PageBox
    crop_box: PageBox | None = None
    rotation: int = 0

    def __post_init__(self) -> None:
        rotation = int(self.rotation) % 360
        if rotation not in QUARTER_TURNS:
            raise ValueError(
                f"page rotation must be a multiple of 90 degrees, got {self.rotation}"
            )
        object.__setattr__(self, "rotation", rotation)

    @property
    def visible_box(self) -> PageBox:
        """The part of the page a viewer shows, in user space."""
        if self.crop_box is None:
            return self.media_box
        return self.media_box.intersect(self.crop_box)

    @property
    def is_sideways(self) -> bool:
        return self.rotation in (90, 270)

    @property
    def visible_width(self) -> float:
        """Width of the page as displayed, in points."""
        box = self.visible_box
        return box.height if self.is_sideways else box.width

    @property
    def visible_height(self) -> float:
        """Height of the page as displayed, in points."""
        box = self.visible_box
        return box.width if self.is_sideways else box.height

    def visual_to_user_space(self, x: float, y: float) -> tuple[float, float]:
        """Map a point of the displayed page to PDF user space.

        Visual coordinates have their origin at the top-left corner of the
        displayed page with y pointing down; user space has its origin at the
        bottom-left of the media box with y pointing up.
        """
        box = self.visible_box
        width, height = box.width, box.height
        if self.rotation == 0:
            horizontal, vertical = x, height - y
        elif self.rotation == 90:
            horizontal, vertical = y, x
        elif self.rotation == 180:
            horizontal, vertical = width - x, y
        else:
            horizontal, vertical = width - y, height - x
        return box.left + horizontal, box.bottom + vertical

    def visual_bounds(self, x: float, y: float, width: float, height: float) -> PageBox:
        """User-space rectangle covered by a visual rectangle (top-left ``x``/``y``)."""
        corners = [
            self.visual_to_user_space(x + dx, y + dy)
            for dx, dy in ((0, 0), (width, 0), (0, height), (width, height))
        ]
        horizontal = [corner[0] for corner in corners]
        vertical = [corner[1] for corner in corners]
        return PageBox(
            left=min(horizontal),
            bottom=min(vertical),
            right=max(horizontal),
            top=max(vertical),
        )
