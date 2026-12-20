"""PdfDocument: page lookup with 1-based numbers."""

from __future__ import annotations

from pathlib import Path

import pytest

from penyaku.domain.signing.errors import InvalidPdfError, PageOutOfRangeError
from penyaku.domain.signing.model.page_geometry import PageBox, PageGeometry
from penyaku.domain.signing.model.pdf_document import PdfDocument


def test_document_knows_its_pages():
    first = PageGeometry(PageBox(0, 0, 595, 842))
    second = PageGeometry(PageBox(0, 0, 842, 595), rotation=90)
    document = PdfDocument(path=Path("/d.pdf"), page_geometries=(first, second))
    assert document.page_count == 2
    assert document.geometry_for(1) is first
    assert document.geometry_for(2) is second


@pytest.mark.parametrize("page", [0, -1, 3, 99])
def test_missing_pages_are_reported_with_the_page_count(page):
    document = PdfDocument(path=Path("/d.pdf"), page_geometries=(PageGeometry(PageBox(0, 0, 1, 1)),))
    with pytest.raises(PageOutOfRangeError) as excinfo:
        document.geometry_for(page)
    assert (excinfo.value.page, excinfo.value.page_count) == (page, 1)
    assert str(excinfo.value) == f"page {page} does not exist: the document has 1 page(s)"


def test_a_document_without_pages_is_not_a_document():
    with pytest.raises(InvalidPdfError):
        PdfDocument(path=Path("/empty.pdf"), page_geometries=())
