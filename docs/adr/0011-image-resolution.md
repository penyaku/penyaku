# 0011 — Signature image resolution: effective ppi, resampling cap, warnings

- Status: adopted (2026-12-22)
- Deciders: owner (via [NUC]ES-PM)
- Context: the owner asked whether signing accounts for PDF resolution. It did
  not: the image was embedded at its own pixel count whatever the rectangle, so
  a 6000x2000 picture in a 200x100 pt rectangle landed at 2160 ppi (bloated
  file) and a 20x7 picture landed at 7 ppi (blocky print) with no signal in
  either direction. pHYs/JFIF density metadata is embedded in many images but
  describes nothing about where the image will be placed, and pyHanko ignores
  it anyway.

## Decision

The **effective resolution** of a signature image is per axis:

    ppi = embedded pixels / (rectangle points / 72)

The rectangle and the image's pixel count decide it; the metadata never does.
`pHYs` and JFIF density remain ignored (today and on purpose): the same pixels
stretched over a different rectangle are a different resolution.

Three behaviours hang off that definition, shared by every visible-signing
path (image sign, certificate sign with placement, preview composite, `--ui`
default box, MCP sign/preview), all fed by one preparation step:

1. **Resampling cap (default 600 ppi).** When either axis exceeds the cap, the
   image is resampled down (LANCZOS, alpha preserved) by one factor that lands
   the larger axis exactly on the cap — the aspect ratio is kept, pixel counts
   round half up. `--max-ppi 0` disables resampling entirely; an explicit
   `--max-ppi` above 600 is honoured as given. A resampled image reports
   `resampled` and prints one stderr line (original -> embedded pixels).
2. **Low-resolution warning (72 ppi).** Any axis below 72 ppi prints one
   stderr warning with the current pixels, the rectangle, both ppi values, the
   pixel counts 72 ppi needs and the counts 144 ppi would want. Exit code and
   behaviour are unchanged: the agent or user decides.
3. **Stretch warning (2 percent).** A rectangle whose aspect differs from the
   image's pixel aspect by 2 percent or more prints a warning suggesting a
   rectangle that keeps the image's aspect. The image is still stretched to
   fill, as before; only the signal is new.

The JSON of `sign` and `preview` (and the MCP payloads) gains `imageSizePx`
(embedded pixels), `imagePpi` (effective ppi, one per axis) and `imageWarnings`
(the codes above). The interactive `--ui` mode draws the same prepared pixels;
its default box keeps the original aspect, which resampling preserves.

A Pillow `DecompressionBombError` (image over twice the pixel safety limit) is
mapped to `INVALID_IMAGE` (exit 5) instead of crashing as an internal error.

`generate` PNGs stay without pHYs metadata: their bytes are reproducible and
the placement, not the file, decides the resolution.

## Consequences

- Agents get the numbers to judge print quality before signing, and the PDFs
  stop carrying absurd oversampling for free.
- The pixel count embedded in the PDF can now differ from the source file's;
  `imageSizePx` is the truth. `pdfimages -list` confirms it.
- `--max-ppi` (and the MCP `max_ppi`) is the only new knob; there is no
  `--min-ppi`: low resolution warns instead of refusing, because a signature
  picture at 40 ppi may still be exactly what the user wants.
