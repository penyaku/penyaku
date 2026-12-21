# Generating artwork

Goal: produce reproducible signature artwork with `penyaku generate` — styles, seeds, counts, sizes, colours, fonts — and know the hard limits. All commands were run on the current `feat/mcp-server` tree.

## Start here

The complete contract:

```console
$ penyaku generate --help
usage: penyaku generate [-h] [--json] [--list-styles] [--style STYLE]
                        [--count N] [--seed N] [--out-dir DIR] [--width PX]
                        [--height PX] [--ink COLOR] [--background COLOR]
                        [--font PATH] [--padding PX]
                        [TEXT]

Draw TEXT as a handwritten-looking signature picture: transparent RGBA PNG, reproducible with --seed, ready for 'penyaku sign --image'.

positional arguments:
  TEXT                name or short text to draw (1-40 characters: CJK, Latin,
                      digits, punctuation)

options:
  -h, --help          show this help message and exit
  --json              print the result (or the failure) as one JSON object on
                      stdout; envelope: {"ok": true|false, "command": ..., on
                      failure "error": {"code", "category", "message"}}
  --list-styles       list the built-in styles (id, name, category, scripts,
                      fonts) and exit
  --style STYLE       style id or auto (default: chosen by the text's script)
  --count N           number of candidates, 1-20 (default 1)
  --seed N            base seed, 0-2147483647; the same seed reproduces the
                      same picture (random when omitted)
  --out-dir DIR       existing directory for the PNG files (default: current
                      directory)
  --width PX          picture width in pixels, 64-4096 (default 600); height
                      follows the ink
  --height PX         picture height in pixels, 64-4096; with --width the ink
                      is fitted inside the box
  --ink COLOR         ink colour #RGB, #RRGGBB or #RRGGBBAA (default #111111)
  --background COLOR  background colour (same forms) or 'transparent' (default
                      transparent)
  --font PATH         user font (TTF/OTF/TTC) tried before the style's fonts;
                      repeat to build a fallback chain
  --padding PX        margin around the ink in pixels (default about 7.5% of
                      the ink height)

styles (see --list-styles): chinese-running, chinese-freehand, english-calligraphy, english-cursive, business-clean, casual-scrawl
  --style auto picks by the script of the text: Chinese or mixed text uses
  chinese-running, pure Latin/digit text uses english-calligraphy.

output:
  PNG files with an alpha channel (transparent background unless --background is given),
  named <text-slug>-<style>-<seed>.png in --out-dir; written atomically. With --count N
  one file per candidate, each drawn with its own seed derived from the base seed. The
  seed in a file name is that derived per-candidate seed, not the --seed value
  (--seed 7 gives names like Alice-english-calligraphy-358550648.png); take the file
  name from --json's images[].path (or stderr) instead of assembling it.

determinism:
  the same text, style, seed, size, colours and fonts always give byte-identical PNG
  files. Without --seed a random seed is chosen and reported (stderr and JSON).

fonts and missing characters:
  each character is drawn by the first font that has it: --font files first, then the
  style's fonts, then the bundled fallback fonts. Characters the primary font lacks are
  reported as missingGlyphs/fallbackFonts (and warned about on stderr); characters no
  font can draw, or that are not letters/digits/punctuation (emoji, control characters),
  fail with MISSING_GLYPH or UNSUPPORTED_CHARACTER and nothing is written.

limits: text 1..40 characters, --count 1..20, --seed 0..2147483647,
  --width/--height 64..4096 px (default width 600), --padding 0..1024 px.

json (--json) keys: text, style, seed, count, images[] (path, style, seed, width, height,
  missingGlyphs, fallbackFonts, usedFonts); with --list-styles: styles[] (id, name,
  description, category, scripts, fonts).

exit codes:
  0  success
  2  usage error (bad option combination, unsupported format, page or placement out of range,
     output equals the input or the signature image, invalid scale or timeout)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (encrypted or corrupt PDF, invalid image, credentials or
     passphrase problem, page rendering, preview server or timeout)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)

examples:
  penyaku generate "Alice" --seed 7
  penyaku generate "Alice" --style chinese-running --count 3
  penyaku generate --list-styles --json
```

## The six styles

```console
$ uv run penyaku generate --list-styles
chinese-running    中文行书手写  [handwriting; cjk+latin]  fonts: Zhi Mang Xing, Dancing Script
                   Flowing Chinese running-script handwriting with linked strokes and a forward lean.
chinese-freehand   中文随性手写  [handwriting; cjk+latin]  fonts: Long Cang, Caveat
                   Loose, brushy Chinese freehand with a wandering baseline and uneven ink.
english-calligraphy 英文花体  [calligraphy; latin+cjk]  fonts: Zhi Mang Xing, Great Vibes
                   Ornate Latin calligraphy with swashes and a continuous baseline stroke.
english-cursive    英文连笔手写  [handwriting; latin+cjk]  fonts: Long Cang, Dancing Script
                   Joined-up Latin cursive with a strong slant and lively baseline.
business-clean     简约商务  [business; cjk+latin]  fonts: ZCOOL XiaoWei
                   Restrained, legible strokes with only a hint of hand movement; suits CJK and Latin.
casual-scrawl      随性潦草  [casual; cjk+latin]  fonts: Long Cang, Caveat
                   Quick, uneven scrawl: strong per-character rotation, tight spacing and ink variation.
```

(The two columns per row are the style's Chinese name — a data value, not translated prose — and its description.) With `--json` the same list is machine-readable under the `styles` key.

`--style auto` (the default) picks by the text's script: Chinese or mixed text → `chinese-running`, pure Latin/digits → `english-calligraphy`:

```console
$ uv run penyaku generate "王明" --seed 7
/tmp/penyaku-tour/王明-chinese-running-358550648.png
generated 1 signature picture(s) for '王明' in style chinese-running (base seed 7) -> /tmp/penyaku-tour

$ uv run penyaku generate "A. Programmer" --seed 42
/tmp/penyaku-tour/A.-Programmer-english-calligraphy-1639725926.png
generated 1 signature picture(s) for 'A. Programmer' in style english-calligraphy (base seed 42) -> /tmp/penyaku-tour
```

Pick any style explicitly:

```console
$ uv run penyaku generate "A. Programmer" --seed 42 --style english-cursive
/tmp/penyaku-tour/A.-Programmer-english-cursive-1639725926.png
generated 1 signature picture(s) for 'A. Programmer' in style english-cursive (base seed 42) -> /tmp/penyaku-tour

$ uv run penyaku generate "A. Programmer" --seed 42 --style business-clean
/tmp/penyaku-tour/A.-Programmer-business-clean-1639725926.png
generated 1 signature picture(s) for 'A. Programmer' in style business-clean (base seed 42) -> /tmp/penyaku-tour

$ uv run penyaku generate "王明" --seed 7 --style casual-scrawl
/tmp/penyaku-tour/王明-casual-scrawl-358550648.png
generated 1 signature picture(s) for '王明' in style casual-scrawl (base seed 7) -> /tmp/penyaku-tour
```

An unknown style is a usage error (exit 2) with the valid ids in the message:

```console
$ uv run penyaku generate "A. Programmer" --seed 42 --style nope
penyaku generate: error: unknown style 'nope'; choose one of: chinese-running, chinese-freehand, english-calligraphy, english-cursive, business-clean, casual-scrawl (or auto)
(run "penyaku generate --help" for usage)
```

## Reproducibility: the seed, and the file-name seed

`--seed` fixes the base seed; the same text + style + seed + size + colours + fonts give byte-identical PNGs:

```console
$ mkdir -p r1 r2
$ uv run penyaku generate "A. Programmer" --seed 42 --out-dir r1
/tmp/penyaku-tour/r1/A.-Programmer-english-calligraphy-1639725926.png
generated 1 signature picture(s) for 'A. Programmer' in style english-calligraphy (base seed 42) -> /tmp/penyaku-tour/r1
$ uv run penyaku generate "A. Programmer" --seed 42 --out-dir r2
/tmp/penyaku-tour/r2/A.-Programmer-english-calligraphy-1639725926.png
generated 1 signature picture(s) for 'A. Programmer' in style english-calligraphy (base seed 42) -> /tmp/penyaku-tour/r2
$ sha256sum r1/*.png r2/*.png
b2ce0576ca8bf92e7506fd6f4968c61837a9e4fe742500e5fcb0633ec62c3859  r1/A.-Programmer-english-calligraphy-1639725926.png
b2ce0576ca8bf92e7506fd6f4968c61837a9e4fe742500e5fcb0633ec62c3859  r2/A.-Programmer-english-calligraphy-1639725926.png
```

Two things about names:

- **The seed in the file name is not `--seed`'s value.** Each candidate draws with its own seed derived from the base seed (`--seed 7` gave `…-english-calligraphy-358550648.png` above). Do not assemble the name yourself; take it from stdout (the first line), from stderr's status line, or from `--json`'s `images[].path`:

```console
$ uv run penyaku generate "A. Programmer" --seed 42 --json
{"ok": true, "command": "generate", "text": "A. Programmer", "style": "english-calligraphy", "seed": 42, "count": 1, "images": [{"path": "/tmp/penyaku-tour/A.-Programmer-english-calligraphy-1639725926.png", "style": "english-calligraphy", "seed": 1639725926, "width": 600, "height": 216, "missingGlyphs": [], "fallbackFonts": [], "usedFonts": ["Great Vibes"]}]}
```

- **`--out-dir` must already exist** (`OUTPUT_UNWRITABLE`, exit 3 if missing):

```console
$ uv run penyaku generate "A. Programmer" --seed 42 --out-dir missing-dir
penyaku generate: error: cannot create output file (No such file or directory): /tmp/penyaku-tour/missing-dir
```

## Candidates: --count

`--count N` draws N candidates; each gets its own derived seed, so the pictures differ (all reproducible from the same base seed):

```console
$ uv run penyaku generate "A. Programmer" --seed 7 --count 3
/tmp/penyaku-tour/A.-Programmer-english-calligraphy-358550648.png
/tmp/penyaku-tour/A.-Programmer-english-calligraphy-1654235200.png
/tmp/penyaku-tour/A.-Programmer-english-calligraphy-642204960.png
generated 3 signature picture(s) for 'A. Programmer' in style english-calligraphy (base seed 7) -> /tmp/penyaku-tour
```

## Size, colours, padding, fonts

Fixed canvas with `--width`/`--height` (the ink is fitted inside), or `--width` alone (height follows the ink):

```console
$ uv run penyaku generate "A. Programmer" --seed 42 --width 600 --height 200
/tmp/penyaku-tour/A.-Programmer-english-calligraphy-1639725926.png
generated 1 signature picture(s) for 'A. Programmer' in style english-calligraphy (base seed 42) -> /tmp/penyaku-tour
```

Ink and background colours (`#RGB`, `#RRGGBB`, `#RRGGBBAA`; background defaults to transparent):

```console
$ uv run penyaku generate "A. Programmer" --seed 42 --ink "#1a237e" --background "#e8eaf6"
/tmp/penyaku-tour/A.-Programmer-english-calligraphy-1639725926.png
generated 1 signature picture(s) for 'A. Programmer' in style english-calligraphy (base seed 42) -> /tmp/penyaku-tour
```

Margin around the ink:

```console
$ uv run penyaku generate "A. Programmer" --seed 42 --padding 40
/tmp/penyaku-tour/A.-Programmer-english-calligraphy-1639725926.png
generated 1 signature picture(s) for 'A. Programmer' in style english-calligraphy (base seed 42) -> /tmp/penyaku-tour
```

User fonts via `--font` (repeatable, tried in order before the style's fonts; TTF/OTF/TTC). Penyaku bundles its fonts under `src/penyaku/assets/fonts/`:

```console
$ uv run penyaku generate "A. Programmer" --seed 42 \
    --font src/penyaku/assets/fonts/greatvibes/GreatVibes-Regular.ttf
/tmp/penyaku-tour/A.-Programmer-english-calligraphy-1639725926.png
generated 1 signature picture(s) for 'A. Programmer' in style english-calligraphy (base seed 42) -> /tmp/penyaku-tour
```

If your `--font` files lack a character, the bundled fallback fonts step in and the JSON (plus a stderr warning) says so — real run with a Latin-only font first in the chain and Chinese text:

```console
$ uv run penyaku generate "李雷" --seed 42 --font src/penyaku/assets/fonts/greatvibes/GreatVibes-Regular.ttf
warning: '李', '雷' drawn with fallback fonts (Zhi Mang Xing)
/tmp/penyaku-tour/李雷-chinese-running-1639725926.png
generated 1 signature picture(s) for '李雷' in style chinese-running (base seed 42) -> /tmp/penyaku-tour
```

## Character rules

Text is 1–40 characters: letters, digits, ordinary punctuation, single spaces. Emoji and control characters are rejected (`UNSUPPORTED_CHARACTER`, exit 2, nothing written):

```console
$ uv run penyaku generate "A. Programmer 😀" --seed 42
penyaku generate: error: character '😀' (U+1F600, category So) is not allowed in a signature text; use letters, digits, ordinary punctuation and single spaces
(run "penyaku generate --help" for usage)
```

A character no bundled font has is `MISSING_GLYPH` (exit 2) and lists the fonts tried — supply your own font with `--font`:

```console
$ uv run penyaku generate "A. Programmer ᚠ" --seed 42
penyaku generate: error: no font can draw 'ᚠ' (tried: Zhi Mang Xing, Great Vibes, Long Cang, Dancing Script, Caveat, ZCOOL XiaoWei); remove the character or supply a font that has it with --font
(run "penyaku generate --help" for usage)
```

## Next steps

- Put the PNG on a page: [Signing PDFs](signing.md) (image signatures) and [Previewing a placement](previewing-placement.md).
- Style samples are rendered in the main [README](../../README.md#styles).
