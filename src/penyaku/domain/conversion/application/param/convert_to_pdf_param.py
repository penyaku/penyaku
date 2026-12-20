"""Input and output of the ``ConvertToPdf`` use case."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from penyaku.domain.conversion.model.conversion_request import (
    ConversionRequest,
    ConversionTimeout,
)


@dataclass(frozen=True)
class ConvertToPdfParam:
    """What the caller asks for: the conversion request and how long to tolerate the engine."""

    request: ConversionRequest
    timeout: ConversionTimeout


@dataclass(frozen=True)
class ConvertedPdf:
    """The outcome of a successful conversion."""

    source: Path
    output: Path
    page_count: int
