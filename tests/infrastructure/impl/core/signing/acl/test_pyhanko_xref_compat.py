"""pyhanko_xref_compat: exactly the 65,536 free-list head entry is tolerated.

Pillow (and the example files of the PDF standard itself) write the free-list
head of a classic cross-reference table as ``0000000000 65536 f``; PyHanko's
strict parser rejects every entry whose generation exceeds 0xFFFF before it
reaches its own skip of object 0. The shim filters that one entry; everything
else that PyHanko rejects in strict mode must still be rejected.
"""

from __future__ import annotations

import pytest
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.pdf_utils.misc import PdfReadError, PdfStrictReadError
from pyhanko.pdf_utils.xref import XRefEntry, XRefSectionData, XRefType

from penyaku.infrastructure.impl.core.signing.acl.pyhanko_xref_compat import install

from PIL import Image


def _entry(xref_type: XRefType, idnum: int, generation: int, location: int | None = None) -> XRefEntry:
    return XRefEntry(xref_type=xref_type, location=location, idnum=idnum, generation=generation)


def _process(entries: list[XRefEntry]) -> XRefSectionData:
    install()  # idempotent: importing pdf_signer has already installed it
    data = XRefSectionData()
    data.process_entries(iter(entries), strict=True)
    return data


def test_the_object_0_free_head_with_generation_65536_is_dropped():
    data = _process([_entry(XRefType.FREE, 0, 65536), _entry(XRefType.STANDARD, 1, 0, 144)])
    assert 1 in data.standard_xrefs
    assert 0 not in data.freed  # PyHanko ignores object 0 either way
    assert data.explicit_refs_in_revision == {(1, 0)}


def test_a_free_head_with_65536_parses_like_one_with_65535():
    conventional = XRefSectionData()
    conventional.process_entries(iter([_entry(XRefType.FREE, 0, 65535), _entry(XRefType.STANDARD, 1, 0, 144)]), strict=True)
    data = _process([_entry(XRefType.FREE, 0, 65536), _entry(XRefType.STANDARD, 1, 0, 144)])
    assert data.standard_xrefs == conventional.standard_xrefs
    assert data.freed == conventional.freed
    assert data.explicit_refs_in_revision == conventional.explicit_refs_in_revision


@pytest.mark.parametrize(
    "entry",
    [
        _entry(XRefType.STANDARD, 3, 65536, 100),
        _entry(XRefType.FREE, 2, 65536),
    ],
    ids=["in-use object with an oversized generation", "freed object with an oversized generation"],
)
def test_oversized_generations_on_other_objects_still_raise(entry):
    install()
    data = XRefSectionData()
    with pytest.raises(PdfStrictReadError):
        data.process_entries(iter([entry]), strict=True)


def test_install_wraps_the_original_exactly_once():
    install()
    wrapped = XRefSectionData.process_entries
    install()
    install()
    assert XRefSectionData.process_entries is wrapped
    original = wrapped._penyaku_original  # type: ignore[attr-defined]
    assert not hasattr(original, "_penyaku_original")


def test_pillow_generated_pdf_opens_and_increments_without_touching_the_original_bytes(tmp_path):
    source = tmp_path / "pillow.pdf"
    Image.new("RGB", (1240, 1754), "white").save(source)
    assert b"0000000000 65536 f" in source.read_bytes()
    install()
    output = tmp_path / "out.pdf"
    with open(source, "rb") as stream, open(output, "wb") as sink:
        IncrementalPdfFileWriter(stream).write(sink)
    data = output.read_bytes()
    assert data.startswith(source.read_bytes())  # incremental update: original bytes, original xref head
    assert b"0000000000 65536 f" in data


def test_without_the_shim_pyhanko_still_rejects_the_pillow_xref(tmp_path, monkeypatch):
    """The shim is what makes the file readable; the untouched parser rejects it."""
    source = tmp_path / "pillow.pdf"
    Image.new("RGB", (1240, 1754), "white").save(source)
    monkeypatch.setattr(XRefSectionData, "process_entries", XRefSectionData.process_entries._penyaku_original)  # type: ignore[attr-defined]
    with open(source, "rb"), pytest.raises(PdfReadError, match="Illegal generation 65536"):
        IncrementalPdfFileWriter(open(source, "rb"))
