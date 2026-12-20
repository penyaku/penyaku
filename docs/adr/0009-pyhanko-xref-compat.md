# ADR 0009: Tolerate the 65,536 free-list head entry when reading PDFs with PyHanko

- Status: adopted (2026-12-21)
- Related: ADR 0002 (PyHanko is the signing library)

## Context

PDFs that Pillow writes (`Image.save("x.pdf")`, PDF 1.4, classic cross-reference
table) carry the free-list head entry `0000000000 65536 f`: object 0, free, next
generation 65536. The normative text of the standard names 65,535 for that entry
(ISO 32000-2:2020, 7.5.4), but the standard's own example files write 65536, so
do documents produced by many other tools, and every mainstream reader (pypdf,
poppler, pdf.js, qpdf) accepts both. Pillow is a runtime dependency of penyaku
(signature artwork), and image-only PDFs converted from scans with Pillow are the
most common input an agent hands to `sign`.

PyHanko 0.38 checks `generation > 0xFFFF` at the top of
`XRefSectionData.process_entries` and raises `PdfStrictReadError` before its own
unconditional skip of object 0, so every such file was rejected with
`INVALID_PDF` (`Illegal generation 65536 for object ID 0.`) by `sign` and
`preview` alike — since v0.1.0.

## Decision

- A small compatibility shim, `infrastructure/.../acl/pyhanko_xref_compat.py`,
  filters exactly one entry shape out of the stream PyHanko parses: object 0,
  xref type FREE, generation above 0xFFFF. It is installed once where the
  PyHanko writer is built (`pdf_signer.py`), is a no-op for files without that
  entry, and leaves strict mode otherwise untouched: any other entry with a
  generation above 0xFFFF still raises, and files corrupt in any other way keep
  failing with `INVALID_PDF`. No exception is swallowed globally.
- PyHanko discards the object-0 entry regardless (`if xref_entry.idnum == 0:
  continue`), so the parse result is identical to what a 65,535-head file
  yields. Incremental writing is unaffected: PyHanko appends its own
  cross-reference section and preserves the original bytes, so it never writes
  an entry for object 0 and never rewrites the original table.
- Covered by tests that generate PDFs with Pillow live (RGB, 1-bit, and an
  RGBA-source PNG) and sign/preview them, plus a unit test that pins both the
  tolerated entry and the still-rejected shapes (`Illegal generation ...` for a
  non-zero object, corrupt files → `INVALID_PDF`).

## Alternatives

| Approach | Assessment |
|---|---|
| `IncrementalPdfFileWriter(stream, strict=False)` | drops the whole strict mode: pyHanko substitutes nulls for broken objects and the CLI would accept damaged PDFs silently |
| Rewrite the offending bytes before parsing (65536 → 65535) | byte surgery on offsets we do not own; a content stream can contain the same 20 bytes |
| Report upstream and wait | blocks the most common agent input on an external fix |

## Consequences

- The shim follows PyHanko's internals (`XRefSectionData.process_entries`);
  like the other version-specific spots named in ADR 0002, it must be
  re-checked on a PyHanko upgrade. The installed wrapper keeps a reference to
  the original method, and installing twice does not wrap twice.
- The lock file pins `pyhanko>=0.38,<0.39`, so the wrapped shape cannot drift
  within a lockfile release.
