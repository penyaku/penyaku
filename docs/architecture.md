# Architecture (Penyaku)

Clean architecture + DDD, three bounded contexts, dependencies pointing inwards only. This document describes the structure as it was finally built; the reasons behind the choices are in `docs/adr/`.

## 1. Bounded contexts and context mapping

| Context | Responsibility | Core model | Ports (ACL) | Adapters |
|---|---|---|---|---|
| `signing` | PDF signing: image signature, visible/invisible certificate signature, incremental update; preview of a placement (composite picture, interactive local page) | `SignatureRequest`, `SignaturePlacement`, `PageGeometry`, `PdfDocument`, `CertificateCredentials`, `SecretPassphrase`, `RenderScale`, `PreviewTimeout`, `PlacementSession`, `PageImage` | `PdfInspectorClient`, `PdfSigningClient`, `PassphrasePromptClient`, `PdfPageRendererClient`, `PlacementEditorClient` | `PypdfPdfInspectorClient`, `PyHankoPdfSigningClient` (+ `CertificateLoader`, `SignatureImageStamp`), `TerminalPassphrasePromptClient`, `PdfiumPdfPageRendererClient` (+ `coordinate_grid`), `LocalHttpPlacementEditor` |
| `conversion` | Office documents to PDF | `OfficeDocument`, `DocumentFormat`, `ConversionRequest`, `ConversionTimeout` | `DocumentConversionClient` | `LibreOfficeDocumentConversionClient` |
| `artwork` | generating artistic signature pictures | `ArtworkText`, `ArtworkStyle`, `ArtworkColor`/`ArtworkPalette`, `ArtworkSize`, `SignatureArtworkRequest`, `ArtworkImage`/`GeneratedArtwork` | `SignatureArtworkGeneratorClient`, `ArtworkStoreClient` | `FontPerturbationArtworkGenerator` (+ `font_library`, `perturbation_renderer`), `PngArtworkStoreClient` |
| `common` (shared kernel) | purely technical content only | — | — | `CoreCliError` and the input/output path errors, `reference_same_file`, `translated_read_errors` |

How the contexts relate:

- The three business contexts **never import each other and share no business model** (guarded by `tests/domain/test_architecture_rules.py`).
- "Generate a signature picture → sign → convert" is a **composition of a process**, not a shared model: `generate` produces file paths and `sign --image` consumes file paths; the composition happens on the CLI caller's side. The only things shared are primitive types such as file paths and the technical exceptions of `domain/common`.
- `preview` belongs to `signing`, not to a context of its own: it shows a `SignaturePlacement` on a page and reuses `PageGeometry`, the placement rules and the stamping of an image signature. Contexts may not import each other (see below), so a separate context would have had to duplicate that model.
- The shared kernel is deliberately minimal: only the exception base class and two purely technical helpers, no business concept at all. Both `signing` and `conversion` need technical rules such as "the output must not be the input" and "the input cannot be read", so they live in the kernel instead of being copied into each context.
- The three contexts are all **downstream in a Customer/Supplier relationship**: PDF is the Published Language (ISO 32000) and `signing` talks to it through an ACL (PyHanko/pypdf, plus PDFium for rendering); LibreOffice, the font files, the terminal and the browser are external systems, isolated behind ACLs.

## 2. Layering and directories

```
src/penyaku/
├── __init__.py  __main__.py
├── composition.py                 # composition root: the only place that instantiates concrete adapters
├── config/                        # environment variables, defaults, soffice path resolution, default timeout,
│                                  # defaults of the preview page (host, port, browser)
├── assets/fonts/<family>/         # bundled OFL fonts + OFL.txt (package data, shipped in the wheel)
├── assets/preview/                # placement_editor.html: the self-contained page of `preview --ui` (package data)
├── domain/                        # standard library only + domain-internal imports (guarded by the AST test)
│   ├── common/                    # shared kernel: errors.py / paths.py / io_errors.py
│   ├── signing/
│   │   ├── model/                 # page_geometry, signature_placement, pdf_document, credentials, signature_request,
│   │   │                          # render_scale, preview_timeout, page_image, placement_session
│   │   ├── application/           # the SignPdf and PreviewSignaturePlacement use cases + param/
│   │   ├── acl/                   # pdf_clients.py: PdfInspectorClient / PdfSigningClient / PassphrasePromptClient /
│   │   │                          # PdfPageRendererClient / PlacementEditorClient
│   │   └── errors.py
│   ├── conversion/
│   │   ├── model/                 # office_document, conversion_request
│   │   ├── application/           # ConvertToPdf + param/
│   │   ├── acl/                   # DocumentConversionClient
│   │   └── errors.py
│   └── artwork/
│       ├── model/                 # artwork_text, artwork_style, artwork_seed, artwork_palette, artwork_size, signature_artwork_request, generated_artwork
│       ├── application/           # GenerateSignatureArtwork + param/
│       ├── acl/                   # SignatureArtworkGeneratorClient / ArtworkStoreClient
│       └── errors.py
├── infrastructure/
│   └── impl/core/                 # mirrors domain one to one
│       ├── common/                # atomic_output (temporary file + rename)
│       ├── signing/acl/           # pdf_inspector (pypdf), pdf_signer (PyHanko), signature_appearance, certificate_loader, passphrase_prompt,
│       │                          # pdf_page_renderer (PDFium), coordinate_grid, local_placement_editor (http.server page)
│       ├── conversion/acl/        # libreoffice_converter
│       └── artwork/acl/           # font_perturbation_generator, perturbation_renderer, font_library, png_artwork_store
├── gateway/cli/                   # argparse entry point
│   ├── main.py                    # parse → dispatch → present → exit code
│   ├── parser.py                  # argument definitions, --help/epilog, CliUsageError
│   ├── passphrase.py              # --password-file / --password-env → SecretPassphrase
│   ├── presenter.py               # human / JSON output, stdout/stderr separation
│   ├── error_mapper.py            # exception → (code, category, exit status)
│   └── commands/                  # sign.py / convert.py / generate.py / preview.py: arguments → use case input → result
└── gateway/mcp/                   # the MCP server (stdio): four tools mirroring the CLI verbs, plus the
                                   # human-approval gate (one-time tokens, ADR 0010); pure Python - the `mcp`
                                   # SDK adapter lives in infrastructure/impl/mcp/, wired by composition
```

Direction of the dependencies (source code):

```
gateway/cli ──► composition ──► infrastructure/impl ──► domain ◄── config
     │                                                      ▲
     └──────────────────► domain ◄──────────────────────────┘
```

- `domain/` imports only the standard library and `penyaku.domain.*`.
- `application/` knows neither `subprocess` nor PIL, pypdf or pyhanko; it uses the ports only.
- `infrastructure/` never imports `gateway`; only `composition.py` may import `infrastructure`.
- `gateway/` depends only on the standard library, `domain`, `config` and `composition` (through which it gets the use cases). The MCP gateway runs the use cases through the same CLI command runners (`gateway/cli/commands/*`) and the same `--json` payloads; the `mcp` SDK itself stays inside `infrastructure/impl/mcp/adapter.py` (handlers injected, so infrastructure never imports the gateway).

## 3. Mapping to the owner's coding standards

| Standard (TypeScript/NextJS) | This project (Python) |
|---|---|
| `src/server/domain/<biz>/{model,application,acl,repo}` | `src/penyaku/domain/<context>/{model,application,acl}`; there is no persistence need, so no `repo` |
| `domain/common` as the explicit shared kernel | `domain/common`: only the technical exception base class + two purely technical helpers |
| `${business}.model.ts` / `.service.ts` / `.acl.ts` | `model/<business>.py`, `application/<use_case>.py`, `acl/<business>_clients.py`; file names in snake_case |
| Models have behaviour, value objects are immutable, entity/VO/aggregate are distinguished | `@dataclass(frozen=True)` value objects + `__post_init__` guarding the invariants; `PdfDocument` entity; `SignatureRequest` / `SignatureArtworkRequest` aggregate roots |
| ACLs end in `Client` and are named after the business | `PdfInspectorClient`, `PdfSigningClient`, `DocumentConversionClient`, `SignatureArtworkGeneratorClient`, `ArtworkStoreClient`, `PassphrasePromptClient`, `PdfPageRendererClient`, `PlacementEditorClient` (`typing.Protocol`) |
| The application layer stays thin, method names use business vocabulary | `SignPdf.sign`, `ConvertToPdf.convert`, `GenerateSignatureArtwork.generate`, `PreviewSignaturePlacement.preview`, `PreviewSignaturePlacement.choose_placement` |
| infrastructure/impl/core mirrors domain | `infrastructure/impl/core/<context>/acl/` |
| impl/application **export instances, not classes** | In Python construction needs runtime configuration (the soffice path, wiring the ports), which maps to: **classes are instantiated only in `composition.py`** and no other module imports a concrete implementation (guarded by the AST test); the use case classes are not instantiated directly by the gateway either |
| The gateway protocol adapter layer only validates and assembles | `gateway/cli/commands/*`: arguments → domain objects → use case input; the presenter is responsible for the output; the exit code mapping is centralised in `error_mapper.py` |
| Tests live in the root `test/` and mirror the structure | `tests/` mirrors `src/penyaku`; `tests/fakes/` holds the doubles; `tests/e2e/` runs the real CLI |
| Doubles classified as Dummy/Stub/Spy/Mock/Fake | `FakePdfInspectorClient`, `FakePdfPageRendererClient` (Fake), `SpyPdfSigningClient` (Spy), `StubPassphrasePromptClient`, `StubPlacementEditorClient` (Stub), `SpyDocumentConversionClient`, `SpySignatureArtworkGenerator`, `SpyArtworkStore` |
| Do not widen exports lightly | No visibility was relaxed for the tests; the tests drive the code only through the public API and the CLI entry point |

## 4. Domain model and invariants

### signing

- `PageBox`: axis-aligned rectangle in user space; the constructor checks finiteness and normalises (`left<=right`, `bottom<=top`).
- `PageGeometry(media_box, crop_box=None, rotation)`: `/Rotate` normalised to 0/90/180/270; `visible_box` = MediaBox ∩ CropBox; `visible_width/height` are the **displayed** dimensions; `visual_to_user_space(x, y)` is a pure function from visual coordinates to PDF user space; `visual_bounds(...)` returns the user-space rectangle covered by a visual rectangle.
- `SignaturePlacement(page, x, y, width, height)`: 1-based page number, finite numbers, `x,y>=0`, `width,height>0`; `ensure_within(geometry)` allows touching the edge (tolerance 1e-6) and, when out of bounds, reports the visible size and the offending edge.
- `PdfDocument(path, page_geometries)`: an entity with at least one page; `geometry_for(page)` raises `PageOutOfRangeError` for a page that does not exist. An encrypted PDF never becomes a `PdfDocument` (it is rejected during inspection).
- `CertificateCredentials`: either PKCS#12 or (certificate + private key), anything else is rejected.
- `SecretPassphrase`: `__slots__` + `repr`/`str` always `********`; only `reveal()` returns the text.
- `SignatureRequest` (aggregate root): image ⇔ placement; no credentials and no image → rejected; `kind` follows from whether credentials are present (`IMAGE` / `CERTIFICATE`), visibility from the placement; the output must not be the input, nor the signature image (symlinks/`samefile` included); `ensure_placeable_on(document)` guards "the page exists + the rectangle lies on the page".
- `RenderScale(value)`: pixels per point, finite, `> 0` and at most 8 (`INVALID_SCALE` otherwise); `PreviewTimeout(seconds)`: finite and `> 0` (`INVALID_TIMEOUT` otherwise).
- `SignaturePlacement.centered_on(page, geometry, image_size, width=150)`: the rectangle the interactive preview starts from — `width` points wide, as tall as the picture's proportions, centred on the displayed page, both sides shrinking together when it would not fit.
- `PlacementSession`: what an interactive editor gets — the document, the 1-based page, its `PageGeometry`, the image, the starting placement and the scale; `PageImage`/`PageImageSize`: a rendered page as PNG bytes and pixel sizes.

### conversion

- `DocumentFormat.from_path`: the extension is matched case-insensitively; unsupported → `UnsupportedDocumentFormatError`.
- `OfficeDocument.from_path`: a directory → `InputUnreadableError`; `default_pdf_output` is the same name with `.pdf`.
- `ConversionTimeout(seconds)`: a finite positive number; `ConversionRequest(source, output)`: the output must not be the input.

### artwork

- `ArtworkText.from_user_input`: NFC + whitespace collapsing; rejects control characters/line breaks/tabs/NBSP/emoji/symbols → `UNSUPPORTED_CHARACTER`; empty → `EMPTY_TEXT`; > 40 characters → `TEXT_TOO_LONG`; `script` looks at letters and digits only (punctuation does not count); `slug` is filesystem safe.
- `ArtworkStyle`: the built-in catalogue `ARTWORK_STYLES` (id, name, description, category, scripts, CJK/Latin fonts); `resolve_artwork_style("auto", text)` chooses deterministically by script.
- `derive_candidate_seed(base, index)`: SHA-256 derivation, independent of `hash()`; `random_seed()` uses `secrets`.
- `ArtworkColor.parse`: `#RGB`/`#RRGGBB`/`#RRGGBBAA`; the background additionally accepts `transparent`.
- `ArtworkSize.fit(content, margin)`: scales proportionally into "the box minus the padding"; with only a width given, the result width == the width.
- `SignatureArtworkRequest`: seed 0..2^31-1, count 1..20; `candidate_seed(i)`, `file_name(seed)`.

## 5. Ports and adapters

| Port (domain) | Implementation (infrastructure) | Notes |
|---|---|---|
| `PdfInspectorClient.inspect(path) -> PdfDocument` | `PypdfPdfInspectorClient` | pypdf reads the page count and geometry; `get_inherited` resolves `/MediaBox`/`/CropBox`/`/Rotate` inheritance; `is_encrypted` → `PdfEncryptedError`; a parse failure → `InvalidPdfError` |
| `PdfSigningClient.stamp_image(request, document)` | `PyHankoPdfSigningClient.stamp_image` | `IncrementalPdfFileWriter` + `/Stamp` annotation + appearance form (with the inverse rotation `/Matrix`) → atomic write |
| `PdfSigningClient.sign_with_certificate(request, document, passphrase)` | `PyHankoPdfSigningClient.sign_with_certificate` | `CertificateLoader` loads the credentials → `PdfSigner` (explicit `subfilter`) → when visible, `SignatureImageStampStyle` serves as the appearance → field names `Signature2`, `Signature3`… → atomic write |
| `PassphrasePromptClient.ask_passphrase()` | `TerminalPassphrasePromptClient` | not a TTY → `PassphraseRequiredError`; the `getpass` prompt goes to stderr |
| `PdfPageRendererClient.render_page(path, page, scale) -> PageImage` | `PdfiumPdfPageRendererClient` | PDFium (pypdfium2) rasterises the page as displayed (CropBox, then `/Rotate`) at `scale` pixels per point; `PreviewFailedError` when PDFium cannot render |
| `PdfPageRendererClient.render_stamped_page(request, document, scale, grid) -> PageImageSize` | `PdfiumPdfPageRendererClient` | stamps the image on a temporary copy with `PyHankoPdfSigningClient.stamp_image` (the code path of `sign --image`), rasterises that page, optionally draws the coordinate grid, writes `request.output` atomically; `signature_image_size` reads a picture's pixel size through the same `load_signature_image` the signer uses |
| `PlacementEditorClient.choose_placement(session, timeout) -> SignaturePlacement` | `LocalHttpPlacementEditor` | one-shot `ThreadingHTTPServer` on `host:port` (default `127.0.0.1`, OS-chosen port) serving the bundled page, the page picture, the signature picture and `/confirm`, `/cancel`; prints the URL on stderr, opens a browser when a desktop session exists, blocks on an `Event` (or the timeout); the handler validates a confirmed rectangle with `SignaturePlacement.ensure_within`; loopback binds answer the loopback names and the address actually bound and refuse every other `Host`, other binds require a per-run random token in every URL; the page's script rounds every change to 0.1 pt and keeps it on the page with the same rule, so its readout is exactly what `/confirm` receives |
| `DocumentConversionClient.convert_to_pdf(request, timeout) -> page_count` | `LibreOfficeDocumentConversionClient` | own temporary directory + own profile; `start_new_session=True`, `killpg` on timeout; checks `%PDF-` and parseability |
| `SignatureArtworkGeneratorClient.generate(request) -> GeneratedArtwork` | `FontPerturbationArtworkGenerator` | loads the font chain → `resolve_glyphs` (missing-glyph fallback/rejection) → renders one PNG per candidate seed |
| `ArtworkStoreClient.save(image, target)` | `PngArtworkStoreClient` | reuses `write_atomically` |

The adapter boundary translates third-party exceptions into domain exceptions (`translated_read_errors`, `CertificateLoader`, `InvalidPdfError`, …); library logging is swallowed by a `NullHandler`, so stderr is reserved for the CLI itself.

## 6. Composition root

`composition.py` is the only place that instantiates concrete classes: `build_sign_pdf()`, `build_convert_to_pdf(settings)`, `build_generate_signature_artwork()`, `build_preview_signature_placement(settings)`, and - lazily, so the CLI commands never pay for the SDK import - `build_mcp_server(handlers)` for the MCP protocol adapter. `gateway/cli/commands/*` call only these factories to get the use cases; the tests build the use cases directly with fake ports. `build_preview_signature_placement` gives the renderer the same signer class `sign` uses, so the composite and the signature cannot drift apart. `config/settings.py` holds the environment variable source (`PENYAKU_SOFFICE`), the default (timeout 120 s) and the defaults of the preview page (`127.0.0.1`, port 0 = chosen by the operating system, open a browser); the soffice lookup order (argument > environment variable > PATH/usual installation locations) lives in `config/soffice.py`, which the conversion adapter calls.

## 7. Flows

### Signing

1. CLI: arguments → `SignatureRequest` (the default output name, the completeness of the placement and the exclusivity of `--invisible` are checked in the CLI; every other combination is rejected by the aggregate root) → `SignPdfParam(request, passphrase?)`.
2. `SignPdf.sign`: `inspector.inspect(source)` (encrypted, corrupt or pageless documents are rejected here) → `request.ensure_placeable_on(document)` → calls `stamp_image` or `sign_with_certificate` by kind.
3. A locked private key without a passphrase → `PassphraseRequiredError` → the use case calls `passphrase_prompt.ask_passphrase()` and tries once more (when stdin is not a TTY the prompt raises itself).
4. The result `SignedPdf(source, output, kind, visible, page, page_count)` is printed by the presenter.

### Conversion

1. CLI: `OfficeDocument.from_path` → `ConversionRequest` → `ConvertToPdfParam(request, timeout)`.
2. The use case only calls `convert_to_pdf(request, timeout)`, which returns `ConvertedPdf(source, output, page_count)`.
3. Adapter: copies the input into a temporary directory (keeping its name) → `soffice --headless --norestore -env:UserInstallation=file://<tmp>/profile --convert-to pdf --outdir <tmp> <copy>` → validates the output → lands it atomically at the target path.

### Previewing a placement

1. CLI: `INPUT`, `--page`, `--image` and the rectangle → either `PreviewParam(SignatureRequest(output = the PNG), scale, grid)` or, with `--ui`, `ChoosePlacementParam(source, page, image, placement?, scale, timeout?)` plus the page settings (`--host`, `--port`, `--no-open`).
2. `PreviewSignaturePlacement.preview`: `inspector.inspect(source)` → `request.ensure_placeable_on(document)` (the guards of `SignPdf`) → `page_renderer.render_stamped_page(...)`, which stamps and rasterises and writes the PNG atomically.
3. `PreviewSignaturePlacement.choose_placement`: `inspect` → `geometry_for(page)` → the given placement, or `SignaturePlacement.centered_on` from the picture's pixel size → `ensure_within` → `placement_editor.choose_placement(PlacementSession, timeout)` → the answer is checked with `ensure_within` again, because the editor is an outside (HTTP) boundary.
4. The presenter prints the composite's path or its JSON, or the confirmed placement as `sign` arguments or JSON. Cancel raises `PreviewCancelledError` (exit 130), an expired `--timeout` `PreviewTimedOutError` (exit 5).

### Generating a signature picture

1. CLI: `ArtworkText` → `resolve_artwork_style` → random/given seed → palette/size/padding → `SignatureArtworkRequest` → `GenerateSignatureArtworkParam(request, out_dir)`.
2. Use case: `generator.generate(request)` returns the count candidates at once → they are named through `request.file_name(seed)` → `store.save`.
3. Adapter: `FontChain` (user fonts → the style's CJK/Latin fonts → the remaining bundled fonts) → `resolve_glyphs` (each character takes the first font on the chain that has its glyph; what the primary font lacks is recorded in `missingGlyphs`, the fallback fonts used in `fallbackFonts`; when no font has it → `MissingGlyphError`, no file is rendered) → `render_signature` (see §9) → `encode_png`.

## 8. Coordinate transformation

Let the visible box be `visible_box = MediaBox ∩ CropBox = [cx0, cy0, cx1, cy1]`, `W = cx1-cx0`, `H = cy1-cy0`, and the page be rotated clockwise by `R`. Visual coordinates `(vx, vy)` have their origin at the top-left corner of the displayed page, y pointing down. They are first mapped to "the unrotated coordinate system of the crop box itself" (origin at the bottom-left corner of the crop box):

| R | fx | fy |
|---|---|---|
| 0 | `vx` | `H - vy` |
| 90 | `vy` | `vx` |
| 180 | `W - vx` | `vy` |
| 270 | `W - vy` | `H - vx` |

User space: `(ux, uy) = (cx0 + fx, cy0 + fy)`. Displayed size: `(H, W)` when `R ∈ {90, 270}`, otherwise `(W, H)`.

The annotation `/Rect` is the axis-aligned bounding box of the four mapped corners of the visual rectangle (`PageGeometry.visual_bounds`). To keep the picture **upright** on a rotated page, the appearance form is drawn in a form space where "the picture is upright, the bottom-left corner is the origin" (BBox `[0 0 w h]`), and `/Matrix [a b c d e f]` maps it into user space. Taking BL=(0,0), TL=(0,h) and TR=(w,h) in form space, they must map to the corresponding corners of the visual rectangle:

```
(e, f) = BL_user
c = (TL_u.x - e)/h      d = (TL_u.y - f)/h
a = (TR_u.x - TL_u.x)/w b = (TR_u.y - TL_u.y)/w
```

The e2e tests verify with `pdftoppm -r 72` (1 px = 1 pt, `-cropbox` when needed) that for R=0/90/180/270 and on pages with a CropBox offset the picture always lands exactly in the given visual rectangle and the top and bottom halves are not swapped.

`preview` adds no second mapping. The composite is produced by stamping first and rasterising the stamped page, so the picture is whatever the formulas above yield, rendered by PDFium; the e2e tests compare it with `pdftoppm -r 144` of the PDF that `sign` wrote (same pixels inside the rectangle on plain, rotated and CropBox-offset pages). The interactive page positions the picture in the browser with `px = pt × scale` (`--scale`, default 2) on a render of the plain page, and the server applies `SignaturePlacement.ensure_within` to the confirmed rectangle — the same function `sign` calls.

## 9. Perturbation rendering of signature pictures and determinism

`perturbation_renderer.render_signature(glyphs, profile, seed, palette, size, padding)` is a pure function:

1. The font size is chosen from the "total em width of the text" so that the line width after 3× supersampling is about three times the target width.
2. Each character is drawn on its own **mode L ink mask**; `random.Random(seed)` decides the per-character scaling (Chinese glyphs ×1.22, Latin ×0.9, plus ±3–20% variation), the rotation (±1.2–12°), the ink alpha and the double-stroke offset that imitates pen pressure.
3. The characters are placed along a wavy + jittered baseline; an advance factor < 1 creates overlap; the calligraphic/cursive styles get a thin quadratic Bézier linking stroke between neighbouring characters.
4. The whole line gets an x shear (slant) and an overall rotation (±1.5–6°).
5. Downsampled with LANCZOS, cropped to the ink by an alpha threshold, fitted and padded through `ArtworkSize.fit` (by default 7.5% of the ink height).
6. Colouring happens once at the end: RGB takes the ink colour everywhere, alpha is the mask → the ink colour is exact with no colour bleeding; with `--background` the result is `alpha_composite`d onto an opaque background.

Where determinism comes from: only `random.Random(seed)`, `secrets` (for the random seed only) and the SHA-256 derived candidate seeds are used; nothing iterates over the undefined order of sets/dicts; the PNG carries no `tIME`/`tEXt`; byte-identical on the same machine with the same Pillow/FreeType version (e2e asserts the same SHA-256 from two subprocesses with different `PYTHONHASHSEED`). The font assets are packaged in the wheel (`penyaku/assets/fonts/`), and a test checks the wheel contents.

AI extension point: `SignatureArtworkGeneratorClient` is a port; AI generation would only need one more adapter, selected in `composition.py`, leaving the domain layer and the use case unchanged. v1 brings in no network/model dependency.

## 10. Error and exit code model

Domain error classes carry only a stable `code` (a class attribute, or an instance attribute for `InvalidArtworkOptionError`); exit codes and categories are mapped in exactly one place, `gateway/cli/error_mapper.py`:

| Category | Exit code | Error classes |
|---|---|---|
| usage | 2 | `CliUsageError`, `InvalidSignatureRequestError`, `InvalidSignaturePlacementError`, `PageOutOfRangeError`, `PlacementOutOfBoundsError`, `OutputConflictsWithInputError`, `UnsupportedDocumentFormatError`, `InvalidConversionTimeoutError`, `InvalidRenderScaleError`, `InvalidPreviewTimeoutError`, every `ArtworkError` |
| input | 3 | `InputNotFoundError`, `InputUnreadableError`, `OutputUnwritableError` |
| conversion | 4 | subclasses of `ConversionError` |
| signing | 5 | subclasses of `SigningError` (including `PreviewFailedError` and `PreviewTimedOutError`) |
| signing | 130 | `PreviewCancelledError`: the human backed out of the interactive preview |
| internal | 1 | any other exception (the `except Exception` of the CLI boundary, no traceback) |

`argparse`'s `error()` is overridden to raise `CliUsageError`, so argument errors also produce the uniform JSON under `--json`. Ctrl-C never reaches the table: `main` returns 130 without printing anything.

## 11. Test strategy

- **Unit tests (fast, no external processes)**: every legal and illegal combination of the domain value objects/aggregates; the mapping table of `PageGeometry` for four rotations × CropBox; the application use cases with Fake/Spy ports verifying call arguments, order and retries; CLI parsing/passphrase sources/error mapping/presenter with `capsys` asserting the stdout/stderr separation and the JSON schema; the pure-function parts of the adapters (the appearance matrix, each failure branch of credential loading).
- **Architecture rules**: AST checks that `domain` imports only the standard library and `domain` internals, that the three contexts do not import each other, that `application` has no technical dependencies, that only `composition.py` wires `infrastructure` and that `gateway` touches no third-party library; the shared kernel is limited to four files.
- **Preview**: the use case with fake ports (the request handed to the renderer carries the placement `SignPdf` stamps; a centred default; cancel and timeout pass through), the PDFium renderer against the fixtures (displayed size × scale on plain, rotated and CropBox pages; the stamp at the pixels `sign`'s e2e test finds; the grid's lines and labels), the page server in-process through `urllib` with a proxy-less opener (the four endpoints and nothing else, refused confirmations keep the session open, the `Host` check of loopback binds including the address actually bound, the token of other binds even with non-ASCII characters, malformed `Content-Length` values, timeout, a taken port), and the page's own scripts run as served in the first JavaScript engine on PATH (node, bun, deno; skipped where there is none): settle cases, a random sweep against the rule of `sign`, and drag/resize/Confirm runs (from the middle, from the right edge and from the bottom edge, where an outward resize changes nothing and an inward one shrinks) whose payload is the readout and is accepted by the real server.
- **Licence audit**: `tests/test_dependency_licenses.py` reads `uv.lock` + the installed metadata and asserts that every dependency is permissively licensed (`certifi` being the one explicitly registered exception).
- **End to end (real CLI subprocesses)**: the `preview` composite against poppler's `pdftoppm` rendering of the signed PDF (pixel for pixel on plain, rotated and CropBox-offset pages), and `preview --ui` as a real process whose URL is read from stderr and whose endpoints are driven with `urllib` (confirm → JSON and exit 0, cancel → 130, out-of-bounds POST refused, `--timeout`, SIGINT, the token of a non-loopback bind, images in the colour modes Pillow converts, another loopback address, probing requests answered with a clean stderr, an A4 page in points); PyHanko signing + poppler `pdfsig` verification (raw output kept), `openssl cms -verify` cross-checks, `pdftoppm` pixel-level position/orientation checks, double signatures and the incremental prefix, six Office formats, soffice arguments/environment variable/missing/timeout/engine failure/concurrency, six styles × four kinds of text, determinism, seed differences, user font fallback, `--list-styles`, fonts in the wheel, the generate → sign chain, reproducibility of the sample pictures.
