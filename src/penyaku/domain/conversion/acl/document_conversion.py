"""Port (ACL interface) the conversion use case depends on.

The LibreOffice adapter implementing it lives in
``infrastructure/impl/core/conversion/acl``.
"""

from __future__ import annotations

from typing import Protocol

from penyaku.domain.conversion.model.conversion_request import (
    ConversionRequest,
    ConversionTimeout,
)


class DocumentConversionClient(Protocol):
    """Turns an Office document into a PDF file."""

    def convert_to_pdf(self, request: ConversionRequest, timeout: ConversionTimeout) -> int:
        """Write ``request.output`` atomically and return the PDF's page count.

        Raises ``InputNotFoundError``/``InputUnreadableError`` when the source
        cannot be read, ``ConversionEngineNotFoundError`` when no usable
        LibreOffice is available, ``ConversionTimedOutError`` when the engine
        exceeds ``timeout``, ``ConversionFailedError`` when it fails or does
        not produce a valid PDF, and ``OutputUnwritableError`` when the output
        location cannot be written.
        """
        ...
