"""The conversion request: which document, how long to tolerate, where the PDF goes."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from penyaku.domain.common.errors import OutputConflictsWithInputError
from penyaku.domain.common.paths import reference_same_file
from penyaku.domain.conversion.errors import InvalidConversionTimeoutError
from penyaku.domain.conversion.model.office_document import OfficeDocument


@dataclass(frozen=True)
class ConversionTimeout:
    """How long the conversion engine may run before it is killed."""

    seconds: float

    def __post_init__(self) -> None:
        if not isinstance(self.seconds, (int, float)) or isinstance(self.seconds, bool) \
                or not math.isfinite(self.seconds) or self.seconds <= 0:
            raise InvalidConversionTimeoutError(
                f"timeout must be a positive number of seconds, got {self.seconds!r}"
            )


@dataclass(frozen=True)
class ConversionRequest:
    """Convert ``source`` and write the PDF to ``output`` (never the source itself)."""

    source: OfficeDocument
    output: Path

    def __post_init__(self) -> None:
        if reference_same_file(self.output, self.source.path):
            raise OutputConflictsWithInputError(
                f"output must not be the input document: {self.source.path}"
            )
