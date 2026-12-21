# Troubleshooting and FAQ

Goal: map every common failure to its cause and the next command. Every error block below is real output from the current `feat/mcp-server` tree, run in a scratch directory against the repository's test fixtures. Machine-readable always: rerun the failing command with `--json` and read `error.code` (see [Scripting and CI](scripting-and-ci.md)).

## Sign failures

### `PASSPHRASE_MISSING` — the key needs a passphrase and none was given (exit 5)

```console
$ uv run penyaku sign contract.pdf --cert signer-a.crt.pem --key signer-a-enc.key.pem -o out.pdf
penyaku sign: error: the private key needs a passphrase but stdin is not an interactive terminal; provide the passphrase through a password file or an environment variable instead
```

**Cause**: the private key is encrypted and no passphrase source works — stdin is not a TTY (pipes, CI, nohup).
**Next**: `--password-file pass.txt` (with the passphrase on one line) or `--password-env VAR` with `VAR` exported. With a real terminal you can also omit both and answer the `getpass` prompt.

```console
$ printf 'test-only-passphrase\n' > pass.txt
$ uv run penyaku sign contract.pdf --cert signer-a.crt.pem --key signer-a-enc.key.pem --password-file pass.txt -o out.pdf
```

Note: an unset or empty `--password-env` variable contributes nothing. An unencrypted key signs without it (the option is only a source, not a requirement):

```console
$ uv run penyaku sign contract.pdf --cert signer-a.crt.pem --key signer-a.key.pem --password-env NOT_SET -o out.pdf
/tmp/penyaku-tour/out.pdf
certificate signature (invisible), 3 pages -> /tmp/penyaku-tour/out.pdf
```

### `CREDENTIALS_ERROR` — wrong passphrase (exit 5)

```console
$ printf 'wrong-password\n' > badpass.txt
$ uv run penyaku sign contract.pdf --cert signer-a.crt.pem --key signer-a-enc.key.pem --password-file badpass.txt --json
{"ok": false, "command": "sign", "error": {"code": "CREDENTIALS_ERROR", "category": "signing", "message": "wrong passphrase for private key: /tmp/penyaku-tour/signer-a-enc.key.pem"}}
```

**Cause**: the passphrase does not decrypt the key.
**Next**: check the passphrase file (`cat pass.txt` — exactly one line), the file path, and that `--cert`/`--key` point at the matching pair; with PKCS#12 the same code reports `wrong passphrase for PKCS#12 file: …`. A file that holds no readable key at all is a different message: `private key file contains no readable PEM key: …`.

### `ENCRYPTED_PDF_UNSUPPORTED` — the document itself is encrypted (exit 5)

```console
$ uv run penyaku sign encrypted.pdf --pkcs12 signer-a.p12 --password-file pass.txt --json
{"ok": false, "command": "sign", "error": {"code": "ENCRYPTED_PDF_UNSUPPORTED", "category": "signing", "message": "encrypted PDF is not supported: /tmp/penyaku-tour/encrypted.pdf"}}
```

**Cause**: the input PDF has a password (user or owner). Current version does not support signing encrypted PDFs.
**Next**: remove the encryption first (open in a viewer and export without password, or `qpdf --decrypt encrypted.pdf plain.pdf` — qpdf is not part of Penyaku), then sign `plain.pdf`.

### `INVALID_PDF` — the input is not a readable PDF (exit 5)

```console
$ uv run penyaku sign not-a-pdf.pdf --pkcs12 signer-a.p12 --password-file pass.txt --json
{"ok": false, "command": "sign", "error": {"code": "INVALID_PDF", "category": "signing", "message": "input is not a readable PDF: /tmp/penyaku-tour/not-a-pdf.pdf (Stream has ended unexpectedly)"}}
```

**Cause**: truncated or non-PDF bytes.
**Next**: `head -c 8 file | xxd` — a PDF starts with `%PDF-`; re-export or re-download the file. (xxd is not part of Penyaku.)

### `PAGE_OUT_OF_RANGE` / `PLACEMENT_OUT_OF_BOUNDS` (exit 2)

```console
$ uv run penyaku sign contract.pdf --image sig.png --page 9 --x 10 --y 10 --width 10 --height 10 --json
{"ok": false, "command": "sign", "error": {"code": "PAGE_OUT_OF_RANGE", "category": "usage", "message": "page 9 does not exist: the document has 3 page(s)"}}

$ uv run penyaku preview contract.pdf --image sig.png --page 1 --x 500 --y 1100 --width 150 --height 50 --json
{"ok": false, "command": "preview", "error": {"code": "PLACEMENT_OUT_OF_BOUNDS", "category": "usage", "message": "signature rectangle (x=500, y=1100, width=150, height=50 pt) is outside the visible page 1 (595 x 842 pt, rotation 0): right edge 650 pt exceeds the visible width 595 pt"}}
```

**Cause**: page numbers are 1-based and the rectangle must lie entirely inside the visible page (points, top-left origin — see the [coordinate system](../adr/0004-coordinate-system.md)).
**Next**: use `penyaku preview … --grid` to read off valid coordinates, or pick the page from a viewer.

### `OUTPUT_EQUALS_INPUT` (exit 2)

```console
$ uv run penyaku sign contract.pdf -o contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 --json
{"ok": false, "command": "sign", "error": {"code": "OUTPUT_EQUALS_INPUT", "category": "usage", "message": "output must not be the input document: /tmp/penyaku-tour/contract.pdf"}}
```

**Cause**: the output would overwrite the input (works for the signature image too).
**Next**: choose another output name — the default is `<INPUT stem>.signed.pdf`.

### `INVALID_IMAGE` — the signature image cannot be decoded (exit 5)

```console
$ uv run penyaku preview contract.pdf --image broken.png --page 1 --x 72 --y 720 --width 150 --height 50 --json
{"ok": false, "command": "preview", "error": {"code": "INVALID_IMAGE", "category": "signing", "message": "signature image cannot be decoded as PNG or JPEG: /tmp/penyaku-tour/broken.png (cannot identify image file '/tmp/penyaku-tour/broken.png')"}}
```

**Cause**: only PNG (transparency supported) and JPEG are supported; the file is corrupt, another format (GIF/WebP/SVG), or a decompression bomb (over twice Pillow's pixel safety limit — real, but refused).
**Next**: convert to PNG/JPEG. Current version does not support SVG or animated images.

### `warning: image is low-resolution / stretched / resampled` (exit 0, ADR 0011)

```console
$ uv run penyaku sign contract.pdf --image tiny.png --page 1 --x 72 --y 720 --width 150 --height 50
/tmp/penyaku-tour/contract.signed.pdf
image signature on page 1 of 3, 3 pages -> /tmp/penyaku-tour/contract.signed.pdf
warning: image is low-resolution (20x7 px over 150x50 pt = 10x10 ppi; 72 ppi needs at least 150x50 px, 144 ppi 300x100 px)
warning: image is stretched (20x7 px, aspect 2.86, into a 150x50 pt rectangle, aspect 3.00); keep the image's aspect with --width 150 --height 52.5

$ uv run penyaku sign contract.pdf --image huge.png --page 1 --x 72 --y 720 --width 150 --height 50
/tmp/penyaku-tour/contract.signed.pdf
image signature on page 1 of 3, 3 pages -> /tmp/penyaku-tour/contract.signed.pdf
warning: image was resampled to 1250x417 px (imagePpi in the JSON)
```

**Cause**: the effective resolution is the embedded pixels against the rectangle (`ppi = pixels / (points / 72)` per axis; pHYs/JFIF metadata is ignored). Below 72 ppi warns low-resolution, above 600 ppi resamples (`resampled`; `--max-ppi 0` keeps every pixel), an aspect difference of 2 percent or more warns stretched. Exit code stays 0: the picture signs anyway.
**Next**: read the numbers in the warning and the JSON's `imageSizePx`/`imagePpi`/`imageWarnings`; generate bigger artwork, or pass a rectangle closer to the image's aspect. See [ADR 0011](../adr/0011-image-resolution.md).

## Convert failures

### `CONVERSION_ENGINE_NOT_FOUND` (exit 4)

```console
$ uv run penyaku convert hello.docx --soffice /nonexistent/soffice
penyaku convert: error: LibreOffice executable not found or not executable: /nonexistent/soffice
```

**Cause**: `--soffice`/`PENYAKU_SOFFICE` wrong, or LibreOffice missing.
**Next**: install LibreOffice, then retry with the discovered path (`command -v soffice`); see [Converting documents](converting.md#how-libreoffice-is-found).

### `CONVERSION_TIMEOUT` (exit 4)

```console
$ uv run penyaku convert legacy.ppt --timeout 0.3 --json
{"ok": false, "command": "convert", "error": {"code": "CONVERSION_TIMEOUT", "category": "conversion", "message": "LibreOffice did not convert legacy.ppt within 0.3 s"}}
```

**Cause**: the document took longer than `--timeout` (default 120 s).
**Next**: raise `--timeout`; the whole LibreOffice process group is killed on expiry, so nothing is left running.

### `UNSUPPORTED_FORMAT` (exit 2)

```console
$ uv run penyaku convert notes.txt
penyaku convert: error: unsupported input format '.txt' (supported: .docx, .xlsx, .pptx, .doc, .xls, .ppt): /tmp/penyaku-tour/notes.txt
(run "penyaku convert --help" for usage)
```

**Cause**: the extension is not one of the six supported formats.
**Next**: export to `.docx`/`.xlsx`/`.pptx` (or the legacy three) from your editor.

## Generate failures

### `UNKNOWN_STYLE` (exit 2)

```console
$ uv run penyaku generate "A. Programmer" --seed 42 --style nope
penyaku generate: error: unknown style 'nope'; choose one of: chinese-running, chinese-freehand, english-calligraphy, english-cursive, business-clean, casual-scrawl (or auto)
(run "penyaku generate --help" for usage)
```

**Next**: pick an id from `penyaku generate --list-styles`.

### `UNSUPPORTED_CHARACTER` (exit 2)

```console
$ uv run penyaku generate "A. Programmer 😀" --seed 42 --json
{"ok": false, "command": "generate", "error": {"code": "UNSUPPORTED_CHARACTER", "category": "usage", "message": "character '😀' (U+1F600, category So) is not allowed in a signature text; use letters, digits, ordinary punctuation and single spaces"}}
```

**Cause**: only letters, digits, ordinary punctuation and single spaces are allowed (1–40 characters).
**Next**: drop the emoji/symbol.

### `MISSING_GLYPH` (exit 2)

```console
$ uv run penyaku generate "A. Programmer ᚠ" --seed 42 --json
{"ok": false, "command": "generate", "error": {"code": "MISSING_GLYPH", "category": "usage", "message": "no font can draw 'ᚠ' (tried: Zhi Mang Xing, Great Vibes, Long Cang, Dancing Script, Caveat, ZCOOL XiaoWei); remove the character or supply a font that has it with --font"}}
```

**Cause**: no bundled font covers the character; the message lists every font tried.
**Next**: remove the character or supply a font that has it via `--font` (repeatable).

### `OUTPUT_UNWRITABLE` — `--out-dir` missing (exit 3)

```console
$ uv run penyaku generate "A. Programmer" --seed 42 --out-dir missing-dir
penyaku generate: error: cannot create output file (No such file or directory): /tmp/penyaku-tour/missing-dir
```

**Cause**: `--out-dir` must already exist; Penyaku does not create directories.
**Next**: `mkdir -p missing-dir` and rerun.

## Preview failures

### `PREVIEW_TIMEOUT` (exit 5)

```console
$ uv run penyaku preview contract.pdf --image sig.png --page 1 --ui --no-open --timeout 3 --json
http://127.0.0.1:42777/
{"ok": false, "command": "preview", "error": {"code": "PREVIEW_TIMEOUT", "category": "signing", "message": "the position was neither confirmed nor cancelled within 3 s"}}
```

**Cause**: nobody confirmed or cancelled within `--timeout`.
**Next**: raise `--timeout` (the agent recipe uses `--timeout 600`), or omit it to wait indefinitely; hand the URL from stderr to the person who should confirm.

### `INVALID_SCALE` (exit 2)

```console
$ uv run penyaku preview contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 --scale 99 --json
{"ok": false, "command": "preview", "error": {"code": "INVALID_SCALE", "category": "usage", "message": "scale must be a number of pixels per point > 0 and at most 8, got 99.0"}}
```

**Next**: keep `--scale` in (0, 8].

### 403 from the preview page

**Symptom**: `curl http://host:port/` answers `403` while the page works in the browser.
**Cause**: the server was started with a non-loopback `--host`; every request needs the per-run token embedded in the URL printed on stderr.
**Next**: open the **full** URL including `?token=…` (see [Previewing a placement](previewing-placement.md#non-loopback-hosts-the-per-run-url-token)).

## MCP failures

Tool failures are JSON error results, not process crashes. The `confirmation` category is the human-approval gate ([details](mcp-server.md#a-real-session)):

```json
{"ok": false, "tool": "sign", "error": {"code": "CONFIRMATION_REQUIRED", "category": "confirmation", "message": "a visible signature needs a human-approved confirmation token, and none was given", "hint": "call the 'preview' tool with exactly these arguments; show the returned composite picture to a human; then repeat this call with 'confirm_token' set to the preview result's confirmation.confirmToken"}}
```

```json
{"ok": false, "tool": "sign", "error": {"code": "CONFIRMATION_TOKEN_INVALID", "category": "confirmation", "message": "the confirmation token is unknown, expired or already used", "hint": "run 'preview' again and confirm the fresh composite picture"}}
```

| Code | Cause | Next |
|---|---|---|
| `CONFIRMATION_REQUIRED` | a visible `sign` call without `confirm_token` | run `preview` (with `name`), get human approval, retry with the token |
| `CONFIRMATION_TOKEN_INVALID` | token spent (one-time), expired (TTL, default 900 s), or unknown | run `preview` again and get a fresh approval |
| `CONFIRMATION_MISMATCH` | the sign request differs from the previewed and approved binding (document, image, placement or signer); the token is not burned | sign exactly what was approved, or `preview` the new placement and confirm again |

## FAQ

**Is anything uploaded anywhere?** No. Signing, converting (local LibreOffice), generating and previewing all run on your machine; the MCP transport is stdio, and the `preview --ui` page is a localhost server (token-protected on other hosts).

**Does `penyaku sign` modify the input?** Never — the signed copy is written atomically as an incremental update and the original bytes are its prefix.

**Why is my signature image distorted?** The image is stretched to fill the rectangle; the aspect ratio is not kept. Compute the rectangle from the image's aspect ratio, or preview with `--grid` first ([Previewing a placement](previewing-placement.md)).

**Can I sign a PDF without any visible mark?** Yes — certificate-only or `--invisible` ([Signing PDFs](signing.md#way-2-pkcs12-alone-or-invisible)).

**Can I put several signatures on one PDF?** Yes — sign the previous output again ([Signing PDFs → stacking](signing.md#stacking-several-signatures)).

**Is there a GUI?** Only the local `preview --ui` page for picking a placement. There is no standalone desktop application in this version.

**Where does the passphrase go?** Only into `--password-file` / `--password-env` / the terminal prompt — never onto the command line, and it never appears in stdout, stderr or JSON ([Signing PDFs](signing.md#the-three-passphrase-sources)).

**Is Penyaku on PyPI?** Yes ([pypi.org/project/penyaku](https://pypi.org/project/penyaku/)) — `uvx penyaku …` or `pip install penyaku`; a source checkout is the developer path ([Getting started](getting-started.md#step-1--get-the-source-and-install)).
