"""Input and output of the ``PreviewSignaturePlacement`` use case."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from penyaku.domain.signing.model.image_resolution import ImageResolution
from penyaku.domain.signing.model.preview_timeout import PreviewTimeout
from penyaku.domain.signing.model.render_scale import RenderScale
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.domain.signing.model.signature_request import SignatureRequest


@dataclass(frozen=True)
class PreviewParam:
    """A signature request whose placement is to be shown: ``request.output`` is the PNG to write."""

    request: SignatureRequest
    scale: RenderScale
    grid: bool = False

    @classmethod
    def default_output(cls, source: Path) -> Path:
        """Where the composite goes when no output is requested."""
        return source.with_name(f"{source.stem}.preview.png")


@dataclass(frozen=True)
class SignaturePreview:
    """The composite that was written, and everything needed to read coordinates off it."""

    source: Path
    output: Path
    page: int
    page_count: int
    placement: SignaturePlacement
    page_width: float
    """Visible width of the page in points."""
    page_height: float
    """Visible height of the page in points."""
    image_width: int
    """Width of the output image in pixels."""
    image_height: int
    """Height of the output image in pixels."""
    image_resolution: ImageResolution | None
    """Effective resolution of the embedded signature image."""
    scale: RenderScale
    grid: bool
    image_rectangle_pt: tuple[float, float] | None = None
    """The rectangle the image was stretched over, in points."""
    image_warnings: tuple[str, ...] = ()
    """Warning codes for the signature image (low-resolution, resampled, stretched)."""


@dataclass(frozen=True)
class ChoosePlacementParam:
    """A page, an image and optionally the rectangle it starts from; ``None`` centres it."""

    source: Path
    page: int
    image: Path
    placement: SignaturePlacement | None
    scale: RenderScale
    timeout: PreviewTimeout | None = None


@dataclass(frozen=True)
class ChosenPlacement:
    """The placement a human confirmed."""

    source: Path
    page: int
    page_count: int
    placement: SignaturePlacement
