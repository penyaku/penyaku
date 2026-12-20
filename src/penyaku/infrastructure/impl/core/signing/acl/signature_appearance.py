"""Signature appearances: an image stretched over the signature rectangle, upright on any page rotation.

A PDF annotation appearance is a form XObject painted in the page's unrotated
user space. When the page carries a ``/Rotate``, a naive appearance would turn
with the page, so the form gets a ``/Matrix`` that pre-rotates it the other
way: the image ends up exactly at the visual rectangle the user asked for,
the right way up.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, UnidentifiedImageError
from pyhanko.pdf_utils import generic
from pyhanko.pdf_utils.generic import pdf_name
from pyhanko.pdf_utils.images import PdfImage
from pyhanko.pdf_utils.layout import BoxConstraints
from pyhanko.pdf_utils.writer import BasePdfFileWriter
from pyhanko.stamp.static import StaticContentStamp, StaticStampStyle

from penyaku.domain.common.io_errors import (
    translated_read_errors,
)
from penyaku.domain.signing.errors import InvalidSignatureImageError
from penyaku.domain.signing.model.page_geometry import PageBox, PageGeometry
from penyaku.domain.signing.model.signature_placement import SignaturePlacement

SUPPORTED_IMAGE_FORMATS = ("PNG", "JPEG")
# Colour modes pyhanko embeds natively; other modes are converted to RGB/RGBA.
_EMBEDDABLE_MODES = {"RGB", "RGBA", "P", "PA", "L", "LA"}


def load_signature_image(path: Path) -> Image.Image:
    """Decode a PNG or JPEG signature image; anything else is an ``InvalidSignatureImageError``."""
    with translated_read_errors(path, "signature image"):
        try:
            opened = Image.open(path)
        except UnidentifiedImageError as error:
            raise InvalidSignatureImageError(
                f"signature image cannot be decoded as PNG or JPEG: {path} ({error})"
            ) from None
        with opened:
            try:
                opened.load()
            except (OSError, ValueError, SyntaxError) as error:
                raise InvalidSignatureImageError(
                    f"signature image cannot be decoded as PNG or JPEG: {path} ({error})"
                ) from None
            if opened.format not in SUPPORTED_IMAGE_FORMATS:
                raise InvalidSignatureImageError(
                    f"signature image must be PNG or JPEG, got {opened.format}: {path}"
                )
            if opened.mode in _EMBEDDABLE_MODES:
                return opened
            has_alpha = "A" in opened.getbands()
            converted = opened.convert("RGBA" if has_alpha else "RGB")
            # Pillow leaves ``format`` unset on an image it created; this one still is the decoded file.
            converted.format = opened.format
            return converted


class SignatureImageStamp(StaticContentStamp):
    """Appearance of a signature image placed at ``placement`` on a page with ``geometry``."""

    def __init__(
        self,
        writer: BasePdfFileWriter,
        image: Image.Image,
        geometry: PageGeometry,
        placement: SignaturePlacement,
    ) -> None:
        self._geometry = geometry
        self._placement = placement
        visual_box = BoxConstraints(width=placement.width, height=placement.height)
        super().__init__(writer=writer, style=StaticStampStyle(border_width=0), box=visual_box)
        self._image = PdfImage(image, writer=writer, box=visual_box)

    @property
    def user_rect(self) -> PageBox:
        """The annotation ``/Rect``: the visual rectangle expressed in user space."""
        placement = self._placement
        return self._geometry.visual_bounds(
            placement.x, placement.y, placement.width, placement.height
        )

    def render(self) -> bytes:
        # The image is stretched over the form's box (aspect ratio is the caller's business).
        rendered = self._image.render()
        self.import_resources(self._image.resources)
        return rendered

    def as_form_xobject(self) -> generic.StreamObject:
        form = super().as_form_xobject()
        form[pdf_name("/Matrix")] = generic.ArrayObject(
            generic.FloatObject(value) for value in self._placement_matrix()
        )
        return form

    def _placement_matrix(self) -> tuple[float, float, float, float, float, float]:
        """Affine map from the form (image upright, origin bottom-left) to user space."""
        geometry, placement = self._geometry, self._placement
        width, height = placement.width, placement.height
        top_left = geometry.visual_to_user_space(placement.x, placement.y)
        top_right = geometry.visual_to_user_space(placement.x + width, placement.y)
        bottom_left = geometry.visual_to_user_space(placement.x, placement.y + height)
        e, f = bottom_left
        c = (top_left[0] - e) / height
        d = (top_left[1] - f) / height
        a = (top_right[0] - top_left[0]) / width
        b = (top_right[1] - top_left[1]) / width
        return a, b, c, d, e, f


class SignatureImageStampStyle:
    """Stamp style pyhanko applies to a visible certificate signature: the signature image and nothing else.

    Satisfies the small part of pyhanko's ``BaseStampStyle`` protocol that
    ``PdfSigner`` uses (``create_stamp``).
    """

    def __init__(self, image: Image.Image, geometry: PageGeometry, placement: SignaturePlacement) -> None:
        self._image = image
        self._geometry = geometry
        self._placement = placement

    def create_stamp(
        self, writer: BasePdfFileWriter, box: BoxConstraints, text_params: dict
    ) -> SignatureImageStamp:
        # ``box`` is derived from the annotation's /Rect, which we computed
        # ourselves; the geometry and placement are the source of truth.
        return SignatureImageStamp(writer, self._image, self._geometry, self._placement)
