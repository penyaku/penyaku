# Architecture (Penyaku)

Clean architecture + DDD, three bounded contexts, dependencies pointing inwards only. This document describes the structure as it was finally built; the reasons behind the choices are in `docs/adr/`.

## 1. Bounded contexts and context mapping

| Context | Responsibility | Core model | Ports (ACL) | Adapters |
|---|---|---|---|---|
| `signing` | PDF signing: image signature, visible/invisible certificate signature, incremental update | `SignatureRequest`, `SignaturePlacement`, `PageGeometry`, `PdfDocument`, `CertificateCredentials`, `SecretPassphrase` | `PdfInspectorClient`, `PdfSigningClient`, `PassphrasePromptClient` | `PypdfPdfInspectorClient`, `PyHankoPdfSigningClient` (+ `CertificateLoader`, `SignatureImageStamp`), `TerminalPassphrasePromptClient` |
| `conversion` | Office documents to PDF | `OfficeDocument`, `DocumentFormat`, `ConversionRequest`, `ConversionTimeout` | `DocumentConversionClient` | `LibreOfficeDocumentConversionClient` |
| `artwork` | generating artistic signature pictures | `ArtworkText`, `ArtworkStyle`, `ArtworkColor`/`ArtworkPalette`, `ArtworkSize`, `SignatureArtworkRequest`, `ArtworkImage`/`GeneratedArtwork` | `SignatureArtworkGeneratorClient`, `ArtworkStoreClient` | `FontPerturbationArtworkGenerator` (+ `font_library`, `perturbation_renderer`), `PngArtworkStoreClient` |
| `common` (shared kernel) | purely technical content only | — | — | `CoreCliError` and the input/output path errors, `reference_same_file`, `translated_read_errors` |

How the contexts relate:

- The three business contexts **never import each other and share no business model** (guarded by `tests/domain/test_architecture_rules.py`).
- "Generate a signature picture → sign → convert" is a **composition of a process**, not a shared model: `generate` produces file paths and `sign --image` consumes file paths; the composition happens on the CLI caller's side. The only things shared are primitive types such as file paths and the technical exceptions of `domain/common`.
- The shared kernel is deliberately minimal: only the exception base class and two purely technical helpers, no business concept at all. Both `signing` and `conversion` need technical rules such as "the output must not be the input" and "the input cannot be read", so they live in the kernel instead of being copied into each context.
- The three contexts are all **downstream in a Customer/Supplier relationship**: PDF is the Published Language (ISO 32000) and `signing` talks to it through an ACL (PyHanko/pypdf); LibreOffice, the font files and the terminal are external systems, isolated behind ACLs.

## 2. Layering and directories

```
src/penyaku/
├── __init__.py  __main__.py
├── composition.py                 # composition root: the only place that instantiates concrete adapters
├── config/                        # environment variables, defaults, soffice path resolution, default timeout
├── assets/fonts/<family>/         # bundled OFL fonts + OFL.txt (package data, shipped in the wheel)
├── domain/                        # standard library only + domain-internal imports (guarded by the AST test)
│   ├── common/                    # shared kernel: errors.py / paths.py / io_errors.py
│   ├── signing/
│   │   ├── model/                 # page_geometry, signature_placement, pdf_document, credentials, signature_request
│   │   ├── application/           # the SignPdf use case + param/ (SignPdfParam, SignedPdf)
│   │   ├── acl/                   # pdf_clients.py: PdfInspectorClient / PdfSigningClient / PassphrasePromptClient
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
│       ├── signing/acl/           # pdf_inspector (pypdf), pdf_signer (PyHanko), signature_appearance, certificate_loader, passphrase_prompt
│       ├── conversion/acl/        # libreoffice_converter
│       └── artwork/acl/           # font_perturbation_generator, perturbation_renderer, font_library, png_artwork_store
└── gateway/cli/                   # argparse entry point
    ├── main.py                    # parse → dispatch → present → exit code
    ├── parser.py                  # argument definitions, --help/epilog, CliUsageError
    ├── passphrase.py              # --password-file / --password-env → SecretPassphrase
    ├── presenter.py               # human / JSON output, stdout/stderr separation
    ├── error_mapper.py            # exception → (code, category, exit status)
    └── commands/                  # sign.py / convert.py / generate.py: arguments → use case input → result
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
- `gateway/` depends only on the standard library, `domain`, `config` and `composition` (through which it gets the use cases).

## 3. Mapping to the owner's coding standards

| Standard (TypeScript/NextJS) | This project (Python) |
|---|---|
| `src/server/domain/<biz>/{model,application,acl,repo}` | `src/penyaku/domain/<context>/{model,application,acl}`; there is no persistence need, so no `repo` |
| `domain/common` as the explicit shared kernel | `domain/common`: only the technical exception base class + two purely technical helpers |
| `${business}.model.ts` / `.service.ts` / `.acl.ts` | `model/<business>.py`, `application/<use_case>.py`, `acl/<business>_clients.py`; file names in snake_case |
| Models have behaviour, value objects are immutable, entity/VO/aggregate are distinguished | `@dataclass(frozen=True)` value objects + `__post_init__` guarding the invariants; `PdfDocument` entity; `SignatureRequest` / `SignatureArtworkRequest` aggregate roots |
| ACLs end in `Client` and are named after the business | `PdfInspectorClient`, `PdfSigningClient`, `DocumentConversionClient`, `SignatureArtworkGeneratorClient`, `ArtworkStoreClient`, `PassphrasePromptClient` (`typing.Protocol`) |
| The application layer stays thin, method names use business vocabulary | `SignPdf.sign`, `ConvertToPdf.convert`, `GenerateSignatureArtwork.generate` |
| infrastructure/impl/core mirrors domain | `infrastructure/impl/core/<context>/acl/` |
| impl/application **export instances, not classes** | In Python construction needs runtime configuration (the soffice path, wiring the ports), which maps to: **classes are instantiated only in `composition.py`** and no other module imports a concrete implementation (guarded by the AST test); the use case classes are not instantiated directly by the gateway either |
| The gateway protocol adapter layer only validates and assembles | `gateway/cli/commands/*`: arguments → domain objects → use case input; the presenter is responsible for the output; the exit code mapping is centralised in `error_mapper.py` |
| Tests live in the root `test/` and mirror the structure | `tests/` mirrors `src/penyaku`; `tests/fakes/` holds the doubles; `tests/e2e/` runs the real CLI |
| Doubles classified as Dummy/Stub/Spy/Mock/Fake | `FakePdfInspectorClient` (Fake), `SpyPdfSigningClient` (Spy), `StubPassphrasePromptClient` (Stub), `SpyDocumentConversionClient`, `SpySignatureArtworkGenerator`, `SpyArtworkStore` |
| Do not widen exports lightly | No visibility was relaxed for the tests; the tests drive the code only through the public API and the CLI entry point |

## 4. Domain model and invariants

### signing

- `PageBox`: axis-aligned rectangle in user space; the constructor checks finiteness and normalises (`left<=right`, `bottom<=top`).
- `PageGeometry(media_box, crop_box=None, rotation)`: `/Rotate` normalised to 0/90/180/270; `visible_box` = MediaBox ∩ CropBox; `visible_width/height` are the **displayed** dimensions; `visual_to_user_space(x, y)` is a pure function from visual coordinates to PDF user space; `visual_bounds(...)` returns the user-space rectangle covered by a visual rectangle.
- `SignaturePlacement(page, x, y, width, height)`: 1-based page number, finite numbers, `x,y>=0`, `width,height>0`; `ensure_within(geometry)` allows touching the edge (tolerance 1e-6) and, when out of bounds, reports the visible size and the offending edge.
- `PdfDocument(path, page_geometries)`: an entity with at least one page; `geometry_for(page)` raises `PageOutOfRangeError` for a page that does not exist. An encrypted PDF never becomes a `PdfDocument` (it is rejected during inspection).
- `CertificateCredentials`: either PKCS#12 or (certificate + private key), anything else is rejected.
- `SecretPassphrase`: `__slots__` + `repr`/`str` always `********`; only `reveal()` returns the text.
- `SignatureRequest` (aggregate root): image ⇔ placement; no credentials and no image → rejected; `kind` follows from whether credentials are present (`IMAGE` / `CERTIFICATE`), visibility from the placement; the output must not be the input (symlinks/`samefile` included); `ensure_placeable_on(document)` guards "the page exists + the rectangle lies on the page".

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
| `DocumentConversionClient.convert_to_pdf(request, timeout) -> page_count` | `LibreOfficeDocumentConversionClient` | own temporary directory + own profile; `start_new_session=True`, `killpg` on timeout; checks `%PDF-` and parseability |
| `SignatureArtworkGeneratorClient.generate(request) -> GeneratedArtwork` | `FontPerturbationArtworkGenerator` | loads the font chain → `resolve_glyphs` (missing-glyph fallback/rejection) → renders one PNG per candidate seed |
| `ArtworkStoreClient.save(image, target)` | `PngArtworkStoreClient` | reuses `write_atomically` |

The adapter boundary translates third-party exceptions into domain exceptions (`translated_read_errors`, `CertificateLoader`, `InvalidPdfError`, …); library logging is swallowed by a `NullHandler`, so stderr is reserved for the CLI itself.

## 6. Composition root

`composition.py` is the only place that instantiates concrete classes: `build_sign_pdf()`, `build_convert_to_pdf(settings)`, `build_generate_signature_artwork()`. `gateway/cli/commands/*` call only these factories to get the use cases; the tests build the use cases directly with fake ports. `config/settings.py` only holds the environment variable source (`PENYAKU_SOFFICE`) and the default (timeout 120 s); the soffice lookup order (argument > environment variable > PATH/usual installation locations) lives in `config/soffice.py`, which the conversion adapter calls.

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
| usage | 2 | `CliUsageError`, `InvalidSignatureRequestError`, `InvalidSignaturePlacementError`, `PageOutOfRangeError`, `PlacementOutOfBoundsError`, `OutputConflictsWithInputError`, `UnsupportedDocumentFormatError`, `InvalidConversionTimeoutError`, every `ArtworkError` |
| input | 3 | `InputNotFoundError`, `InputUnreadableError`, `OutputUnwritableError` |
| conversion | 4 | subclasses of `ConversionError` |
| signing | 5 | subclasses of `SigningError` |
| internal | 1 | any other exception (the `except Exception` of the CLI boundary, no traceback) |

`argparse`'s `error()` is overridden to raise `CliUsageError`, so argument errors also produce the uniform JSON under `--json`.

## 11. Test strategy

- **Unit tests (fast, no external processes)**: every legal and illegal combination of the domain value objects/aggregates; the mapping table of `PageGeometry` for four rotations × CropBox; the application use cases with Fake/Spy ports verifying call arguments, order and retries; CLI parsing/passphrase sources/error mapping/presenter with `capsys` asserting the stdout/stderr separation and the JSON schema; the pure-function parts of the adapters (the appearance matrix, each failure branch of credential loading).
- **Architecture rules**: AST checks that `domain` imports only the standard library and `domain` internals, that the three contexts do not import each other, that `application` has no technical dependencies, that only `composition.py` wires `infrastructure` and that `gateway` touches no third-party library; the shared kernel is limited to four files.
- **Licence audit**: `tests/test_dependency_licenses.py` reads `uv.lock` + the installed metadata and asserts that every dependency is permissively licensed (`certifi` being the one explicitly registered exception).
- **End to end (real CLI subprocesses)**: PyHanko signing + poppler `pdfsig` verification (raw output kept), `openssl cms -verify` cross-checks, `pdftoppm` pixel-level position/orientation checks, double signatures and the incremental prefix, six Office formats, soffice arguments/environment variable/missing/timeout/engine failure/concurrency, six styles × four kinds of text, determinism, seed differences, user font fallback, `--list-styles`, fonts in the wheel, the generate → sign chain, reproducibility of the sample pictures.
