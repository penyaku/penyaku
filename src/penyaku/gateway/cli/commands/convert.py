"""``penyaku convert``: command line arguments in, a converted PDF out."""

from __future__ import annotations

import argparse
from pathlib import Path

from penyaku.composition import build_convert_to_pdf
from penyaku.config.settings import settings_from_environment
from penyaku.domain.conversion.application.param.convert_to_pdf_param import (
    ConvertedPdf,
    ConvertToPdfParam,
)
from penyaku.domain.conversion.model.conversion_request import (
    ConversionRequest,
    ConversionTimeout,
)
from penyaku.domain.conversion.model.office_document import OfficeDocument


def run_convert(args: argparse.Namespace) -> ConvertedPdf:
    """Translate the parsed arguments into a conversion request and run the ``ConvertToPdf`` use case."""
    source = OfficeDocument.from_path(_absolute(args.input))
    request = ConversionRequest(
        source=source,
        output=source.default_pdf_output if args.output is None else _absolute(args.output),
    )
    settings = settings_from_environment().with_soffice_override(
        None if args.soffice is None else _absolute(args.soffice)
    )
    return build_convert_to_pdf(settings).convert(
        ConvertToPdfParam(request=request, timeout=ConversionTimeout(args.timeout))
    )


def _absolute(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()
