# ADR 0008: PDF page rendering (PDFium through pypdfium2)

- Status: adopted (2026-12-20)
- Guarded by: `tests/test_dependency_licenses.py` (pypdfium2's audited licence expression, and the licence texts that must ship inside its wheel)

## Background

The owner asked for `penyaku preview`: before signing, show where a signature image lands — a composite picture for an agent to look at, and a local page on which a person drags the picture into place. Both need a PDF page rasterised as a viewer displays it (CropBox applied, then `/Rotate`). The runtime dependencies of 0.1.0 (PyHanko, pypdf, Pillow, fontTools) contain no rasteriser.

## Decision

**pypdfium2 5.x** is the page renderer of the `signing` context: ctypes bindings to PDFium (the PDF engine of Chromium), published as `py3-none-<platform>` wheels that bundle the `libpdfium` binary. Linux (glibc and musl), macOS and Windows are covered; nothing has to be installed or configured next to it, and it makes no network request.

How it is used (`penyaku preview`):

- **The composite goes through the real stamping.** `PdfiumPdfPageRendererClient.render_stamped_page` stamps the image on a temporary copy of the document with `PyHankoPdfSigningClient.stamp_image` — the very method `sign --image` runs — and rasterises that page. There is no second coordinate mapping anywhere: CropBox, `/Rotate` and the stretched image are whatever the stamp produces. `tests/e2e/test_preview_e2e.py` compares the composite with poppler's rendering of the PDF that `sign` wrote, pixel for pixel, on a plain page, a page with `/Rotate 270`, and pages with a CropBox offset (with and without rotation).
- **The interactive page shows a plain render of the same page.** The browser positions the picture in the points of the CLI contract (`px = pt × scale`), and the page server validates the confirmed rectangle with the same `SignaturePlacement.ensure_within` that `sign` applies.
- **Licence.** pypdfium2 is `Apache-2.0 OR BSD-3-Clause`; PDFium is BSD-3-Clause; the third-party code compiled into `libpdfium` (FreeType, HarfBuzz, libjpeg-turbo, libopenjpeg, libpng, libtiff, zlib, brotli, ICU, lcms, highway, abseil, simdutf, libyuv, …) is under permissive licences (BSD, Apache-2.0, MIT, Zlib, IJG, Unicode-3.0, FTL, BSL-1.0). Their notice texts travel inside the wheel, under `pypdfium2-<version>.dist-info/licenses/`.
- **Audit.** pypdfium2's PyPI metadata names its licences in prose ("BSD-3-Clause, Apache-2.0, dependency licenses") instead of an SPDX expression. `tests/test_dependency_licenses.py` therefore maps it to the expression that its own licence files state (`Apache-2.0 OR BSD-3-Clause`, `REUSE.toml` and the SPDX headers of its sources) and asserts that those files are really installed. No other package needs such a mapping.

## Alternatives

| Approach | Assessment |
|---|---|
| PyMuPDF | AGPL-3.0 (or a commercial licence): excluded by ADR 0005 |
| poppler's `pdftoppm` as a subprocess, the way `convert` calls LibreOffice | works, but needs poppler installed on every machine (a GPL binary run as an external process), a configurable path with a stable "engine not found" error like `CONVERSION_ENGINE_NOT_FOUND`, and a file on disk to render — the composite would still have to be stamped first. An in-process wheel is one dependency fewer to install and nothing to configure → rejected |
| pdf.js (Node.js), Apache PDFBox (Java), Ghostscript (AGPL or commercial) | another runtime, or a licence problem → no |
| A pure-Python rasteriser | nothing mature exists → no |

## Consequences

- `uv.lock` gains exactly one package, `pypdfium2 5.15.2`, which has no dependencies of its own. The Linux x86_64 wheel is 4.0 MB and installs the `pypdfium2`, `pypdfium2_raw`, `pypdfium2_cli` and `pypdfium2_cfg` packages plus a `pypdfium2` console script that Penyaku does not use.
- The manylinux (glibc), macOS and Windows wheels carry one binary each (`libpdfium.so`, `libpdfium.dylib`, `pdfium.dll`); the glibc build loads the system's `libgcc_s.so.1` dynamically, and nothing under a GPL licence is bundled (checked on the 5.15.2 wheels with `readelf`). The `musllinux` wheels additionally bundle a renamed copy of `libgcc_s` and `libstdc++` — GPL-3.0 **with the GCC Runtime Library Exception**, the standard terms under which every GCC-compiled program is distributed, which impose no obligation on code that merely links them; the exception text travels with them (`BUILD_LICENSES/cibw_musl/libgcc_and_libstdc++.txt`). ICU's notice file mentions the GPL only for ICU's own build-time autoconf scripts, which are not part of the binary.
- Rendering fidelity is PDFium's (Chromium's engine): font hinting and anti-aliasing can differ slightly from poppler or Adobe Reader, and degenerate page boxes (an empty or non-overlapping CropBox) fall back the way PDFium handles them. Placement rules stay the domain's `PageGeometry`, which is what `sign` uses.
- The rendered size is the displayed size times `--scale`, rounded up to whole pixels by PDFium; `--scale` is capped at 8 (576 dpi) so that a large page stays within memory.
- The page of `preview --ui` is served by the standard library (`http.server` + `threading`), no web framework: one HTML file, `src/penyaku/assets/preview/placement_editor.html`, with inline CSS and JavaScript. A Content-Security-Policy with the SHA-256 hashes of those inline blocks allows no external resource and no network request; the server exposes four endpoints and nothing else.
