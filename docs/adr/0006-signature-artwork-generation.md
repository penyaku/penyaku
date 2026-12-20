# ADR 0006: Signature picture generation (fonts + perturbation rendering)

- Status: adopted (2026-12-20)

## Background

The owner added the requirement to generate all kinds of signature pictures (artistic signatures): the input is a name or a short text, the output a transparent PNG in a variety of styles with a real handwritten feel — offline, deterministic, lightweight — and directly usable as the input of `sign --image`. It is the third bounded context, `artwork`.

## Decision

**Fonts + parametric perturbation rendering** (Pillow rasterisation + per-style perturbation parameters); no handwriting-data-driven synthesis and no AI generation.

- Domain (`domain/artwork`, standard library only): `ArtworkText` (normalisation/validation/slug/script detection), `ArtworkStyle` (the built-in catalogue, `auto` chosen by script), seed derivation (SHA-256), `ArtworkColor`/`ArtworkPalette`, `ArtworkSize`, `SignatureArtworkRequest`, `ArtworkImage`/`GeneratedArtwork`; the ports `SignatureArtworkGeneratorClient` and `ArtworkStoreClient`; the use case `GenerateSignatureArtwork`.
- Adapter `FontPerturbationArtworkGenerator`: fontTools reads the cmap to decide on glyph coverage and builds the fallback chain (user fonts → the style's primary font → the style's other font → the remaining bundled fonts); `perturbation_renderer` renders.
- Six styles cover four categories: `chinese-running` (Chinese running script), `chinese-freehand` (casual Chinese freehand), `english-calligraphy` (English calligraphy), `english-cursive` (English cursive), `business-clean` (clean business style, Chinese and English), `casual-scrawl` (casual scrawl, Chinese and English).

## Why not another approach

| Approach | Assessment |
|---|---|
| Only setting the text in a different font | does not deliver a "handwritten feel"; the same font and the same text always give the same output |
| Stroke-data-driven synthesis (Make Me a Hanzi / Arphic) | the data licence is not permissive; English cursive/calligraphy are hard to cover; large implementation effort. The task brief explicitly says not to introduce it on our own initiative; not used |
| Online/AI generation | needs a network/model/GPU, which contradicts offline, deterministic and lightweight; not in v1, only the port is kept as the extension point |
| **Fonts + perturbation** | the fonts carry the beauty of the letterforms, the perturbation parameters carry the handwritten feel and the variety; completely offline, deterministic, in milliseconds; **adopted** |

## Perturbation design (D3)

One `PerturbationProfile` per style, every range sampled from `random.Random(seed)`:

- overall slant (x shear 0–0.28), overall rotation (±1.5–6°), per-character rotation (±1.2–12°);
- baseline wave (amplitude 0–12% of the font size, frequency, phase) + per-character vertical jitter;
- advance factor < 1 (0.55–1.04; running script/cursive overlap more visibly);
- per-character size variation (±3–20%), relative scale of Chinese and Latin glyphs (CJK ×1.22, Latin ×0.9);
- per-character ink density variation (alpha 160–255); pen pressure is imitated by two light strokes with a tiny offset layered on top of each other (the overlap reaches full density, one side is heavier);
- the calligraphic/cursive styles get a thin quadratic Bézier linking stroke between neighbouring characters;
- 3× supersampling + LANCZOS downsampling; everything is done on a single-channel ink mask and coloured once at the end (exact ink colour, no colour bleeding).

The difference between seeds of the same style is asserted with SHA-256, the ink bounding box, the ink coverage and pixel differences; `business-clean` has the smallest but non-zero parameter ranges.

## Determinism strategy (D4)

- The only random source is `random.Random(seed)`; when the base seed is omitted, `secrets.randbelow` is used and reported on stderr and in the JSON.
- Candidate seed = SHA-256("Penyaku-artwork-seed-v1:" + base + ":" + index), low 31 bits, never `hash()`.
- No iteration over the undefined order of sets/dicts; the PNG carries no timestamp/text chunks; byte-identical on the same machine with the same Pillow/FreeType version, verified across processes and with different `PYTHONHASHSEED`.

## Missing glyph fallback (D7)

- The text layer rejects: empty, too long, control characters/line breaks/tabs, emoji/symbols (Unicode `So`/`Sk`, `Cc`, `Cf`, whitespace other than the plain space).
- The glyph layer: each character takes the first font on the fallback chain that has its glyph; characters the primary font lacks are written to `missingGlyphs` and the fallback fonts to `fallbackFonts`, with a warning on stderr; when no font has them → `MISSING_GLYPH` and no file is generated. Tofu is never output.

## Relation to the coordinates

Rendering has nothing to do with PDF coordinates: the output is a standalone PNG in pixel coordinates; where it is placed on the PDF is decided by the coordinate system contract of `sign` (ADR 0004). The default width of 600 px placed into a 150–300 pt area corresponds to a 2–4× resolution.

## Extension points

New style: add an `ArtworkStyle` to the domain catalogue and a `PerturbationProfile` with its font mapping to the renderer. AI generation: implement a second adapter of `SignatureArtworkGeneratorClient` and select it in `composition.py`; the domain layer and the use case stay unchanged.
