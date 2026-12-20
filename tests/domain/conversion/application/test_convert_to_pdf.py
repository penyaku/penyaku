"""ConvertToPdf use case: thin orchestration through a spy port."""

from __future__ import annotations

from pathlib import Path

import pytest

from penyaku.domain.conversion.application.convert_to_pdf import ConvertToPdf
from penyaku.domain.conversion.application.param.convert_to_pdf_param import (
    ConvertToPdfParam,
)
from penyaku.domain.conversion.errors import ConversionTimedOutError
from penyaku.domain.conversion.model.conversion_request import (
    ConversionRequest,
    ConversionTimeout,
)
from penyaku.domain.conversion.model.office_document import OfficeDocument
from tests.fakes.conversion import SpyDocumentConversionClient


def test_conversion_returns_the_output_and_page_count_from_the_engine():
    request = ConversionRequest(source=OfficeDocument(Path("/d/report.docx"), office_format()), output=Path("/d/report.pdf"))
    timeout = ConversionTimeout(30)
    converter = SpyDocumentConversionClient(page_count=7)
    result = ConvertToPdf(converter).convert(ConvertToPdfParam(request=request, timeout=timeout))
    assert converter.calls == [(request, timeout)]
    assert (result.source, result.output, result.page_count) == (Path("/d/report.docx"), Path("/d/report.pdf"), 7)


def test_engine_failures_propagate_unchanged():
    converter = SpyDocumentConversionClient(error=ConversionTimedOutError("too slow"))
    with pytest.raises(ConversionTimedOutError):
        ConvertToPdf(converter).convert(ConvertToPdfParam(request=request(), timeout=ConversionTimeout(1)))


def office_format():
    from penyaku.domain.conversion.model.office_document import DocumentFormat

    return DocumentFormat.DOCX


def request() -> ConversionRequest:
    return ConversionRequest(source=OfficeDocument(Path("/d/report.docx"), office_format()), output=Path("/d/report.pdf"))
