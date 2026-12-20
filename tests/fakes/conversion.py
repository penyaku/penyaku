"""Test doubles for the conversion port."""

from __future__ import annotations

from penyaku.domain.conversion.model.conversion_request import (
    ConversionRequest,
    ConversionTimeout,
)


class SpyDocumentConversionClient:
    """Test Spy: records the request and timeout, returns a prepared page count or raises."""

    def __init__(self, page_count: int = 1, error: Exception | None = None) -> None:
        self.page_count = page_count
        self.error = error
        self.calls: list[tuple[ConversionRequest, ConversionTimeout]] = []

    def convert_to_pdf(self, request: ConversionRequest, timeout: ConversionTimeout) -> int:
        self.calls.append((request, timeout))
        if self.error is not None:
            raise self.error
        return self.page_count
