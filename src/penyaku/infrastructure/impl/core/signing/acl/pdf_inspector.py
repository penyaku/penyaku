"""Inspect a PDF with pypdf: page count, page geometry, encryption."""

from __future__ import annotations

import logging
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from penyaku.domain.common.io_errors import (
    translated_read_errors,
)
from penyaku.domain.signing.errors import InvalidPdfError, PdfEncryptedError
from penyaku.domain.signing.model.page_geometry import PageBox, PageGeometry
from penyaku.domain.signing.model.pdf_document import PdfDocument

# pypdf logs parse problems instead of (or besides) raising; a CLI must keep
# stderr for its own messages, so library logging goes nowhere.
logging.getLogger("pypdf").addHandler(logging.NullHandler())


class PypdfPdfInspectorClient:
    """``PdfInspectorClient`` backed by pypdf."""

    def inspect(self, pdf_path: Path) -> PdfDocument:
        with translated_read_errors(pdf_path, "input PDF"):
            reader = self._open(pdf_path)
        if reader.is_encrypted:
            raise PdfEncryptedError(pdf_path)
        try:
            geometries = tuple(self._geometry(page) for page in reader.pages)
        except PdfReadError as error:
            raise InvalidPdfError(f"input is not a readable PDF: {pdf_path} ({error})") from None
        except (TypeError, ValueError, KeyError, IndexError) as error:
            raise InvalidPdfError(
                f"input is not a readable PDF: {pdf_path} (malformed page tree: {error!r})"
            ) from None
        return PdfDocument(path=pdf_path, page_geometries=geometries)

    @staticmethod
    def _open(pdf_path: Path) -> PdfReader:
        try:
            return PdfReader(pdf_path)
        except PdfReadError as error:
            raise InvalidPdfError(f"input is not a readable PDF: {pdf_path} ({error})") from None
        except (TypeError, ValueError, KeyError, IndexError) as error:
            raise InvalidPdfError(
                f"input is not a readable PDF: {pdf_path} (malformed file structure: {error!r})"
            ) from None

    @staticmethod
    def _geometry(page) -> PageGeometry:
        # MediaBox, CropBox and Rotate may all be inherited from the /Pages node.
        try:
            media_box = _box(page.get_inherited("/MediaBox", default=None))
        except (TypeError, ValueError) as error:
            raise InvalidPdfError(f"page without a usable MediaBox: {error!r}") from None
        raw_crop_box = page.get_inherited("/CropBox", default=None)
        crop_box = None if raw_crop_box is None else _box(raw_crop_box)
        try:
            rotation = int(page.get_inherited("/Rotate", default=0))
        except (TypeError, ValueError):
            raise InvalidPdfError(f"page has a non-numeric /Rotate: {page.get('/Rotate')!r}") from None
        try:
            return PageGeometry(media_box=media_box, crop_box=crop_box, rotation=rotation)
        except (TypeError, ValueError) as error:
            raise InvalidPdfError(f"malformed page geometry: {error}") from None


def _box(raw) -> PageBox:
    values = [float(value) for value in raw]
    if len(values) != 4:
        raise ValueError(f"page box must have 4 coordinates, got {raw!r}")
    return PageBox(*values)
