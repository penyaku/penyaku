"""Errors of the conversion bounded context; ``code`` is the stable CLI error code."""

from __future__ import annotations

from penyaku.domain.common.errors import CoreCliError


class ConversionError(CoreCliError):
    """Base class of conversion failures."""


class UnsupportedDocumentFormatError(ConversionError):
    """The input's extension is not one of the supported Office formats."""

    code = "UNSUPPORTED_FORMAT"


class InvalidConversionTimeoutError(ConversionError):
    """The requested timeout is not a positive number of seconds."""

    code = "INVALID_TIMEOUT"


class ConversionEngineNotFoundError(ConversionError):
    """No usable LibreOffice executable (``soffice``) could be found."""

    code = "CONVERSION_ENGINE_NOT_FOUND"


class ConversionTimedOutError(ConversionError):
    """LibreOffice did not finish within the timeout."""

    code = "CONVERSION_TIMEOUT"


class ConversionFailedError(ConversionError):
    """LibreOffice failed or produced something that is not a valid PDF."""

    code = "CONVERSION_FAILED"
