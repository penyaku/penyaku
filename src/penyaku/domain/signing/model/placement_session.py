"""What an interactive placement editor works with: the page, the image and where it starts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from penyaku.domain.signing.model.page_geometry import PageGeometry
from penyaku.domain.signing.model.render_scale import RenderScale
from penyaku.domain.signing.model.signature_placement import SignaturePlacement


@dataclass(frozen=True)
class PlacementSession:
    """The page to show, the signature image and the rectangle it starts from."""

    source: Path
    page: int
    geometry: PageGeometry
    image: Path
    placement: SignaturePlacement
    scale: RenderScale
