"""PypdfPdfInspectorClient against the committed PDF fixtures."""

from __future__ import annotations

import pytest

from penyaku.domain.common.errors import InputNotFoundError, InputUnreadableError
from penyaku.domain.signing.errors import InvalidPdfError, PdfEncryptedError
from penyaku.domain.signing.model.page_geometry import PageBox
from penyaku.infrastructure.impl.core.signing.acl.pdf_inspector import (
    PypdfPdfInspectorClient,
)

pytest.importorskip("pypdf")


def test_plain_document_reports_every_page(pdf_fixtures):
    document = PypdfPdfInspectorClient().inspect(pdf_fixtures / "three-pages-a4.pdf")
    assert document.page_count == 3
    assert all(page.visible_box == PageBox(0, 0, 595, 842) and page.rotation == 0 for page in document.page_geometries)


def test_rotate_and_mediabox_inherited_from_the_pages_node(pdf_fixtures):
    document = PypdfPdfInspectorClient().inspect(pdf_fixtures / "rotated-270-inherited.pdf")
    assert [page.rotation for page in document.page_geometries] == [270, 270]
    assert all(page.visible_box == PageBox(0, 0, 595, 842) for page in document.page_geometries)


def test_crop_box_with_non_zero_origin(pdf_fixtures):
    (page,) = PypdfPdfInspectorClient().inspect(pdf_fixtures / "cropbox-offset.pdf").page_geometries
    assert page.visible_box == PageBox(100, 200, 500, 700)
    assert (page.visible_width, page.visible_height) == (400, 500)


def test_rotation_and_crop_box_combined(pdf_fixtures):
    (page,) = PypdfPdfInspectorClient().inspect(pdf_fixtures / "rotated-90-cropbox.pdf").page_geometries
    assert page.rotation == 90
    assert page.visible_box == PageBox(100, 200, 500, 700)
    assert (page.visible_width, page.visible_height) == (500, 400)


def test_encrypted_pdfs_are_refused_before_any_parsing(pdf_fixtures):
    with pytest.raises(PdfEncryptedError) as excinfo:
        PypdfPdfInspectorClient().inspect(pdf_fixtures / "encrypted.pdf")
    assert excinfo.value.code == "ENCRYPTED_PDF_UNSUPPORTED"


@pytest.mark.parametrize("name", ["not-a-pdf.pdf"])
def test_non_pdf_input_is_invalid(pdf_fixtures, name):
    with pytest.raises(InvalidPdfError):
        PypdfPdfInspectorClient().inspect(pdf_fixtures / name)


def test_truncated_pdf_is_invalid(tmp_path, pdf_fixtures):
    truncated = tmp_path / "truncated.pdf"
    truncated.write_bytes((pdf_fixtures / "three-pages-a4.pdf").read_bytes()[:400])
    with pytest.raises(InvalidPdfError):
        PypdfPdfInspectorClient().inspect(truncated)


def test_missing_and_unreadable_inputs(tmp_path):
    with pytest.raises(InputNotFoundError):
        PypdfPdfInspectorClient().inspect(tmp_path / "missing.pdf")
    with pytest.raises(InputUnreadableError):
        PypdfPdfInspectorClient().inspect(tmp_path)
