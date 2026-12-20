"""The document being signed."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from penyaku.domain.signing.errors import InvalidPdfError, PageOutOfRangeError
from penyaku.domain.signing.model.page_geometry import PageGeometry


@dataclass(frozen=True)
class PdfDocument:
    """A PDF opened for signing: where it lives and the geometry of every page.

    An encrypted PDF never becomes a ``PdfDocument``; the inspection that builds
    one rejects it first.
    """

    path: Path
    page_geometries: tuple[PageGeometry, ...]

    def __post_init__(self) -> None:
        if not self.page_geometries:
            raise InvalidPdfError(f"PDF has no pages: {self.path}")

    @property
    def page_count(self) -> int:
        return len(self.page_geometries)

    def geometry_for(self, page: int) -> PageGeometry:
        """Geometry of a 1-based page number; fails when the page does not exist."""
        if not 1 <= page <= self.page_count:
            raise PageOutOfRangeError(page, self.page_count)
        return self.page_geometries[page - 1]
