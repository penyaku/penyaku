"""Office document formats and the documents that carry them."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path

from penyaku.domain.common.errors import InputUnreadableError
from penyaku.domain.conversion.errors import UnsupportedDocumentFormatError


class DocumentFormat(enum.Enum):
    """Office formats LibreOffice can turn into PDF; the value is the file extension."""

    DOCX = ".docx"
    XLSX = ".xlsx"
    PPTX = ".pptx"
    DOC = ".doc"
    XLS = ".xls"
    PPT = ".ppt"

    @classmethod
    def from_path(cls, path: Path) -> DocumentFormat:
        """The format of a document path (extension matched case-insensitively).

        Raises ``UnsupportedDocumentFormatError`` for anything else.
        """
        suffix = path.suffix.lower()
        for document_format in cls:
            if document_format.value == suffix:
                return document_format
        supported = ", ".join(document_format.value for document_format in cls)
        raise UnsupportedDocumentFormatError(
            f"unsupported input format {suffix!r} (supported: {supported}): {path}"
        )


@dataclass(frozen=True)
class OfficeDocument:
    """An Office document on disk that can be converted to PDF."""

    path: Path
    format: DocumentFormat

    @classmethod
    def from_path(cls, path: Path) -> OfficeDocument:
        """Open a path as a convertible document; directories and unknown formats are rejected."""
        if path.is_dir():
            raise InputUnreadableError(f"input is a directory, not a document: {path}")
        return cls(path=path, format=DocumentFormat.from_path(path))

    @property
    def default_pdf_output(self) -> Path:
        """Where the PDF goes when no output is requested: same name, ``.pdf``."""
        return self.path.with_suffix(".pdf")
