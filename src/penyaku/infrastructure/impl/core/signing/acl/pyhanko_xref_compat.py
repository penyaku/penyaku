"""Compatibility shim for PyHanko's strict cross-reference parser.

PyHanko 0.38 rejects cross-reference entries whose generation exceeds 0xFFFF
before it reaches its own unconditional skip of object 0
(``XRefSectionData.process_entries`` raises ``PdfStrictReadError``). The
free-list head entry (object 0) of a classic table carries exactly such a
generation in the wild: Pillow writes ``0000000000 65536 f``, and the example
files of the PDF standard itself do the same (ISO 32000-2:2020, 7.5.4), while
the normative text names 65,535. Every mainstream reader (pypdf, poppler,
pdf.js, qpdf) accepts both values, and PyHanko discards the object-0 entry
either way, so rejecting the file on it only locks out PDFs that PyHanko could
read perfectly well.

The shim therefore filters that one benign entry out of the entry stream
before PyHanko sees it, leaving strict mode otherwise untouched: any other
entry with a generation above 0xFFFF still raises ``PdfStrictReadError``, and
a file that is corrupt in any other way keeps failing exactly as before. The
parse result is identical to what a 65,535-head file yields, so incremental
writing (fresh xref section appended, original bytes preserved) is unaffected.

Install it once, where the PyHanko writer is built (``pdf_signer.py``).
"""

from __future__ import annotations

from collections.abc import Iterator

from pyhanko.pdf_utils import xref as _xref
from pyhanko.pdf_utils.xref import XRefEntry, XRefType

_INSTALLED = "_penyaku_xref_compat"


def _is_benign_free_head(entry: XRefEntry) -> bool:
    """The object-0 free-list head whose next-generation sentinel exceeds 0xFFFF."""
    return entry.idnum == 0 and entry.xref_type == XRefType.FREE and entry.generation > 0xFFFF


def install() -> None:
    """Make ``XRefSectionData.process_entries`` tolerate the 65,536 free-list head (idempotent)."""
    original = getattr(_xref.XRefSectionData.process_entries, "_penyaku_original", None)
    if original is None:
        original = _xref.XRefSectionData.process_entries

        def process_entries(self, entries: Iterator[XRefEntry], strict: bool):  # type: ignore[no-untyped-def]
            if strict:
                entries = (entry for entry in entries if not _is_benign_free_head(entry))
            return original(self, entries, strict)

        process_entries._penyaku_original = original  # type: ignore[attr-defined]
        _xref.XRefSectionData.process_entries = process_entries  # type: ignore[method-assign]
