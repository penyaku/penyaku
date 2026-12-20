"""Use case: turn an Office document into a PDF."""

from __future__ import annotations

from penyaku.domain.conversion.acl.document_conversion import DocumentConversionClient
from penyaku.domain.conversion.application.param.convert_to_pdf_param import (
    ConvertedPdf,
    ConvertToPdfParam,
)


class ConvertToPdf:
    """Converts a single Office document into a new PDF file, leaving the original untouched."""

    def __init__(self, document_converter: DocumentConversionClient) -> None:
        self._document_converter = document_converter

    def convert(self, param: ConvertToPdfParam) -> ConvertedPdf:
        page_count = self._document_converter.convert_to_pdf(param.request, param.timeout)
        return ConvertedPdf(
            source=param.request.source.path, output=param.request.output, page_count=page_count
        )
