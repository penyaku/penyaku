"""Conversion model: formats, requests and timeouts."""

from __future__ import annotations

from pathlib import Path

import pytest

from penyaku.domain.common.errors import (
    InputUnreadableError,
    OutputConflictsWithInputError,
)
from penyaku.domain.conversion.errors import (
    InvalidConversionTimeoutError,
    UnsupportedDocumentFormatError,
)
from penyaku.domain.conversion.model.conversion_request import (
    ConversionRequest,
    ConversionTimeout,
)
from penyaku.domain.conversion.model.office_document import (
    DocumentFormat,
    OfficeDocument,
)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("report.docx", DocumentFormat.DOCX),
        ("report.DOCX", DocumentFormat.DOCX),
        ("Report.Xlsx", DocumentFormat.XLSX),
        ("slides.pptx", DocumentFormat.PPTX),
        ("old.doc", DocumentFormat.DOC),
        ("old.xls", DocumentFormat.XLS),
        ("old.ppt", DocumentFormat.PPT),
        ("a.b.ppt", DocumentFormat.PPT),
    ],
)
def test_supported_extensions_are_matched_case_insensitively(name, expected):
    assert DocumentFormat.from_path(Path(name)) is expected


@pytest.mark.parametrize("name", ["notes.txt", "file.pdf", "noext", "file.", "file.docxx"])
def test_unsupported_extensions_are_refused_with_the_list_of_supported_ones(name):
    with pytest.raises(UnsupportedDocumentFormatError) as excinfo:
        OfficeDocument.from_path(Path("/tmp") / name)
    assert excinfo.value.code == "UNSUPPORTED_FORMAT"
    assert "(supported: .docx, .xlsx, .pptx, .doc, .xls, .ppt)" in str(excinfo.value)


def test_directories_are_not_documents(tmp_path):
    with pytest.raises(InputUnreadableError):
        OfficeDocument.from_path(tmp_path)


def test_default_pdf_output_keeps_the_stem(tmp_path):
    document = OfficeDocument.from_path(tmp_path / "report.v2.docx")
    assert document.default_pdf_output == tmp_path / "report.v2.pdf"


def test_output_must_differ_from_input(tmp_path):
    source = tmp_path / "report.docx"
    source.write_bytes(b"PK")
    with pytest.raises(OutputConflictsWithInputError):
        ConversionRequest(source=OfficeDocument.from_path(source), output=source)


def test_output_may_sit_next_to_the_input(tmp_path):
    source = tmp_path / "report.docx"
    source.write_bytes(b"PK")
    request = ConversionRequest(source=OfficeDocument.from_path(source), output=tmp_path / "out.pdf")
    assert request.output == tmp_path / "out.pdf"


@pytest.mark.parametrize("seconds", [0, -1, float("nan"), float("inf"), True, "10"])
def test_timeout_must_be_a_positive_finite_number(seconds):
    with pytest.raises(InvalidConversionTimeoutError) as excinfo:
        ConversionTimeout(seconds)
    assert excinfo.value.code == "INVALID_TIMEOUT"


@pytest.mark.parametrize("seconds", [0.5, 1, 120, 1e9])
def test_valid_timeouts(seconds):
    assert ConversionTimeout(seconds).seconds == seconds
