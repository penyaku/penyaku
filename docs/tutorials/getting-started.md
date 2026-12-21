# Getting started

Goal: install Penyaku from source and produce your first signed PDF in about five minutes. Everything below was executed on the current `feat/mcp-server` tree; outputs are real.

## What Penyaku is

One command line program, `penyaku`, with five subcommands:

- `sign` — write a signed copy of a PDF (signature image, certificate, or both).
- `convert` — convert an Office document to PDF with local LibreOffice.
- `generate` — generate signature artwork (handwriting-style PNGs).
- `preview` — show where a signature will land before you sign.
- `mcp` — run the same four verbs as an MCP server for AI agents ([tutorial](mcp-server.md)).

> Penyaku is on PyPI ([pypi.org/project/penyaku](https://pypi.org/project/penyaku/)): `uvx penyaku --version` runs it without installing and `pip install penyaku` puts it on your `PATH` (there is no Homebrew formula). This tutorial runs from a source checkout instead, so every example works with the repository's own test fixtures. "Current version does not support" notes like this one appear wherever a tutorial mentions something the CLI does not (yet) do.

## Step 1 — get the source and install

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), and — only for `convert` — a local LibreOffice (`soffice`). Everything else is bundled; signing, generating and previewing work fully offline.

```console
$ git clone git@github.com:penyaku/penyaku.git
$ cd penyaku/software/mcp-server
$ uv sync --locked
Resolved 62 packages in 1ms
Checked 58 packages in 0.54ms
```

(Re-run of `uv sync --locked` on an existing environment: already-installed packages are only checked. On a fresh checkout the second line reads `Installed 58 packages in …`; the counts come from the project's lockfile.)

Verify:

```console
$ uv run penyaku --version
penyaku 0.4.1
```

## Step 2 — learn the top-level help

Every subcommand documents itself; `--help` is the contract. The top level:

```console
$ penyaku --help
usage: penyaku [-h] [--json] [--version] COMMAND ...

Penyaku: sign PDFs (image or certificate), preview where a signature goes, convert Office documents to PDF and generate signature artwork. Errors go to stderr, results to stdout.

positional arguments:
  COMMAND
    sign      sign a PDF with an image, a certificate, or both
    convert   convert an Office document to PDF with LibreOffice
    generate  generate signature artwork (artistic signature pictures) from a
              name
    preview   preview where a signature image lands: a composite picture, or a
              local page to move it
    mcp       run the MCP server (stdio): the four tools sign, convert,
              generate, preview

options:
  -h, --help  show this help message and exit
  --json      print the result (or the failure) as one JSON object on stdout;
              envelope: {"ok": true|false, "command": ..., on failure "error":
              {"code", "category", "message"}}
  --version   show program's version number and exit

quick start (copy and run: artwork -> PDF -> placement check -> signed copy):
  penyaku generate "Alice" --seed 7
  penyaku convert report.docx
  penyaku preview report.pdf --image Alice-english-calligraphy-*.png --page 1 --x 72 --y 650 --width 160 --height 120 --grid
  penyaku sign report.pdf --image Alice-english-calligraphy-*.png --page 1 --x 72 --y 650 --width 160 --height 120
  no desktop (agent workflow): penyaku preview report.pdf --image sig.png --page 1 --ui --no-open --timeout 600 --json

json (--json): success {"ok": true, "command": ..., ...}; failure {"ok": false, "command": ...,
  "error": {"code", "category", "message"}}. Exit code 0 exactly when "ok" is true.

run "penyaku <command> --help" for a command's options, JSON keys and examples.

exit codes:
  0  success
  2  usage error (bad options, unsupported format, placement or output conflicts, bad scale)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (bad PDF/image, credentials, passphrase, rendering, server)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)
```

Two rules cover every command: results go to **stdout** (one line, script friendly), errors and status go to **stderr**, and `--json` turns the stdout result into one JSON object. The full [exit code table](scripting-and-ci.md#exit-codes) and the [JSON envelope](scripting-and-ci.md#the-json-envelope) have their own tutorial.

## Step 3 — five minutes to a signed PDF

The tutorial works in a scratch directory and uses the repository's test sample, a 3-page A4 PDF, plus a demo Office document:

```console
$ mkdir -p /tmp/penyaku-tour && cd /tmp/penyaku-tour
$ cp <repo>/tests/fixtures/pdf/three-pages-a4.pdf contract.pdf
$ cp <repo>/tests/fixtures/office/hello.docx report.docx
```

(`<repo>` is your checkout of `software/mcp-server`; any 1-page-or-more PDF works, but page counts in the output below come from this sample.)

**1. Generate artwork** for the signer's name ([details](generating-artwork.md)):

```console
$ uv run penyaku generate "A. Programmer" --seed 42
/tmp/penyaku-tour/A.-Programmer-english-calligraphy-1639725926.png
generated 1 signature picture(s) for 'A. Programmer' in style english-calligraphy (base seed 42) -> /tmp/penyaku-tour
```

stdout is the PNG path; stderr is the human status line. `--seed 42` makes the picture reproducible.

**2. Convert the document** to PDF ([details](converting.md)) — skip it if you already have a PDF:

```console
$ uv run penyaku convert report.docx
/tmp/penyaku-tour/report.pdf
converted /tmp/penyaku-tour/report.docx -> /tmp/penyaku-tour/report.pdf (1 page)
```

**3. Preview the placement** — where will the signature land? ([details](previewing-placement.md)):

```console
$ uv run penyaku preview contract.pdf --image A.-Programmer-english-calligraphy-1639725926.png \
    --page 1 --x 72 --y 650 --width 150 --height 54 --grid
/tmp/penyaku-tour/contract.preview.png
preview of the image signature on page 1 of 3, (x=72, y=650, width=150, height=54 pt) -> /tmp/penyaku-tour/contract.preview.png
```

Open `contract.preview.png`: the rendered page with your artwork stamped in the rectangle and a coordinate grid labelled in points. Nothing was written to `contract.pdf`.

The rectangle matches this picture's aspect (600x216 px, 2.78:1), so both axes land at 288 ppi
and no resolution warning is printed. If `imageWarnings` lists a code, act on it:

- `low-resolution` — an axis is below 72 ppi: the printed line says how many pixels 72 (and 144)
  ppi need; regenerate bigger artwork or shrink the rectangle.
- `resampled` — an axis was above 600 ppi and was scaled down (one stderr line shows the pixel
  change); raise `--max-ppi` (0 = never) or use a larger rectangle.
- `stretched` — the rectangle's aspect differs from the picture's by 2% or more; the warning's
  `--width ... --height ...` suggestion keeps the picture's aspect (no distortion).

**4. Sign** ([details](signing.md)):

```console
$ uv run penyaku sign contract.pdf --image A.-Programmer-english-calligraphy-1639725926.png \
    --page 1 --x 72 --y 650 --width 150 --height 54
/tmp/penyaku-tour/contract.signed.pdf
image signature on page 1 of 3, 3 pages -> /tmp/penyaku-tour/contract.signed.pdf
```

`contract.pdf` was never modified; the signed copy is a new file whose original bytes are its prefix.

## Where to go next

- [Signing PDFs](signing.md) — certificates, passphrases, PAdES, stacking multiple signatures.
- [Previewing a placement](previewing-placement.md) — including the interactive page and the headless agent recipe.
- [Running the MCP server](mcp-server.md) — if a program, not a person, is calling Penyaku.
- [Troubleshooting and FAQ](troubleshooting.md) — when a command exits non-zero.
