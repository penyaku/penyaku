"""Exit statuses and the mapping from domain errors to them.

Exit codes are a concern of the command line only, so this is the single
place where a domain error class is tied to a process exit status.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

from penyaku.domain.artwork.errors import ArtworkError
from penyaku.domain.common.errors import (
    CoreCliError,
    InputNotFoundError,
    InputUnreadableError,
    OutputConflictsWithInputError,
    OutputUnwritableError,
)
from penyaku.domain.conversion.errors import (
    ConversionError,
    InvalidConversionTimeoutError,
    UnsupportedDocumentFormatError,
)
from penyaku.domain.signing.errors import (
    InvalidPreviewTimeoutError,
    InvalidRenderScaleError,
    InvalidSignaturePlacementError,
    InvalidSignatureRequestError,
    PageOutOfRangeError,
    PlacementOutOfBoundsError,
    PreviewCancelledError,
    SigningError,
)
from penyaku.gateway.cli.parser import CliUsageError

USAGE = "usage"
INPUT = "input"
CONVERSION = "conversion"
SIGNING = "signing"
INTERNAL = "internal"


class ExitStatus(IntEnum):
    SUCCESS = 0
    INTERNAL_ERROR = 1
    USAGE = 2
    INPUT = 3
    CONVERSION = 4
    SIGNING = 5
    INTERRUPTED = 130


@dataclass(frozen=True)
class Failure:
    """How a failure is reported: the stable code, its category and the exit status."""

    code: str
    category: str
    exit_status: ExitStatus


# Specific classes before their bases: the lookup walks the error's MRO, so a
# UnsupportedDocumentFormatError is a usage error while other conversion
# failures are category "conversion".
_CATEGORIES: dict[type[BaseException], tuple[str, ExitStatus]] = {
    CliUsageError: (USAGE, ExitStatus.USAGE),
    InvalidSignatureRequestError: (USAGE, ExitStatus.USAGE),
    InvalidSignaturePlacementError: (USAGE, ExitStatus.USAGE),
    PageOutOfRangeError: (USAGE, ExitStatus.USAGE),
    PlacementOutOfBoundsError: (USAGE, ExitStatus.USAGE),
    OutputConflictsWithInputError: (USAGE, ExitStatus.USAGE),
    UnsupportedDocumentFormatError: (USAGE, ExitStatus.USAGE),
    InvalidConversionTimeoutError: (USAGE, ExitStatus.USAGE),
    InvalidRenderScaleError: (USAGE, ExitStatus.USAGE),
    InvalidPreviewTimeoutError: (USAGE, ExitStatus.USAGE),
    ArtworkError: (USAGE, ExitStatus.USAGE),
    # The human backed out of the interactive preview: not a failure of any component.
    PreviewCancelledError: (SIGNING, ExitStatus.INTERRUPTED),
    InputNotFoundError: (INPUT, ExitStatus.INPUT),
    InputUnreadableError: (INPUT, ExitStatus.INPUT),
    OutputUnwritableError: (INPUT, ExitStatus.INPUT),
    SigningError: (SIGNING, ExitStatus.SIGNING),
    ConversionError: (CONVERSION, ExitStatus.CONVERSION),
}


def map_failure(error: BaseException) -> Failure:
    """The report for any exception: domain errors by class, anything else is internal."""
    for cls in type(error).__mro__:
        if cls in _CATEGORIES:
            category, exit_status = _CATEGORIES[cls]
            return Failure(code=error.code, category=category, exit_status=exit_status)
    return Failure(code="INTERNAL_ERROR", category=INTERNAL, exit_status=ExitStatus.INTERNAL_ERROR)


def failure_message(error: BaseException) -> str:
    if isinstance(error, CoreCliError | CliUsageError):
        return error.message
    return f"internal error ({type(error).__name__}): {error}"
