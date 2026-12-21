# Scripting and CI

Goal: treat Penyaku as a well-behaved command-line citizen — streams, exit codes, and one JSON object you can parse. Every output below is real output from the current `feat/mcp-server` tree.

## Streams

- **stdout**: results only. One line for `sign`/`convert`/`preview` composites, one line per PNG for `generate`, the sign-argument line for a confirmed `preview --ui`, exactly one JSON object with `--json` (success and failure alike). Nothing else — `out=$(penyaku sign …)` works.
- **stderr**: human status, warnings (e.g. fallback fonts), errors, the `getpass` prompt, the `preview --ui` URL. A successful `--json` run leaves stderr empty except for those warnings and the URL line.

```console
$ out=$(uv run penyaku convert report.docx 2>/dev/null); echo "path=$out"
path=/tmp/penyaku-tour/report.pdf
```

## Exit codes

The same table every `--help` prints:

| Exit | Meaning | Stable codes you may see |
|---|---|---|
| 0 | success | — |
| 1 | unexpected internal error | INTERNAL_ERROR |
| 2 | usage error (bad option combination, unsupported format, page or placement out of range, output conflicts, invalid scale or timeout, artwork option errors) | `USAGE_ERROR`, `UNSUPPORTED_FORMAT`, `INVALID_TIMEOUT`, `INVALID_SCALE`, `INVALID_SIGNATURE_REQUEST`, `INVALID_PLACEMENT`, `PAGE_OUT_OF_RANGE`, `PLACEMENT_OUT_OF_BOUNDS`, `OUTPUT_EQUALS_INPUT`, `UNKNOWN_STYLE`, `EMPTY_TEXT`, `TEXT_TOO_LONG`, `MISSING_GLYPH`, `UNSUPPORTED_CHARACTER` |
| 3 | input missing or unreadable (document, image, certificate, key, password file) or output unwritable | `INPUT_NOT_FOUND`, `INPUT_UNREADABLE`, `OUTPUT_UNWRITABLE` |
| 4 | conversion failed | `CONVERSION_ENGINE_NOT_FOUND`, `CONVERSION_TIMEOUT`, `CONVERSION_FAILED` |
| 5 | signing or preview failed | `ENCRYPTED_PDF_UNSUPPORTED`, `INVALID_PDF`, `INVALID_IMAGE`, `PASSPHRASE_MISSING`, `CREDENTIALS_ERROR`, `SIGNING_FAILED`, `PREVIEW_FAILED`, `PREVIEW_TIMEOUT` |
| 130 | interrupted (Ctrl-C, or Cancel on the preview page) | `PREVIEW_CANCELLED` |

(The table above describes the CLI's exit statuses; the exact stable code for a given failure is authoritative in the `--json` error document, shown next.)

## The JSON envelope

`--json` prints exactly one object on stdout.

Success:

```console
$ uv run penyaku convert report.docx --json -o report-copy.pdf
{"ok": true, "command": "convert", "input": "/tmp/penyaku-tour/report.docx", "output": "/tmp/penyaku-tour/report-copy.pdf", "pages": 1}
```

Failure (here: unsupported format, exit 2):

```console
$ uv run penyaku convert notes.txt --json
{"ok": false, "command": "convert", "error": {"code": "UNSUPPORTED_FORMAT", "category": "usage", "message": "unsupported input format '.txt' (supported: .docx, .xlsx, .pptx, .doc, .xls, .ppt): /tmp/penyaku-tour/notes.txt"}}
```

Rules: exit code 0 exactly when `"ok"` is `true`; the envelope keys are `ok`, `command`, then the command's payload keys (each command's `--help` documents them: [sign](signing.md), [convert](converting.md), [generate](generating-artwork.md), [preview](previewing-placement.md)); on failure an `error` object with `code` (stable, machine-readable), `category` (`usage` / `input` / `conversion` / `signing` / `confirmation` / `internal`), and `message`. Over MCP, tools return the same shape with `"tool"` instead of `"command"` and an extra `hint` — see [Running the MCP server](mcp-server.md).

## Parsing recipes

```console
$ uv run penyaku sign contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 --json -o signed.pdf \
    | jq -r '.output'
/tmp/penyaku-tour/signed.pdf

$ uv run penyaku generate "A. Programmer" --seed 42 --json | jq -r '.images[0].path'
/tmp/penyaku-tour/A.-Programmer-english-calligraphy-1639725926.png

$ uv run penyaku generate "A. Programmer" --seed 42 --json | jq -r '.images[0].missingGlyphs | length'
0
```

```console
$ if uv run penyaku convert notes.txt --json >/tmp/result.json; then
      jq -r '.output' /tmp/result.json
  else
      jq -r '.error.code + ": " + .error.message' /tmp/result.json; exit 1
  fi
UNSUPPORTED_FORMAT: unsupported input format '.txt' (supported: .docx, .xlsx, .pptx, .doc, .xls, .ppt): /tmp/penyaku-tour/notes.txt
```

## CI usage (GitHub Actions)

Penyaku is local and offline; a CI job needs a Python 3.12 runner, uv, and LibreOffice for `convert` (the action below installs it on Ubuntu; on Windows/macOS use the runner's LibreOffice or a cached install). Install Penyaku from PyPI: `uv pip install penyaku` (or run it ad hoc with `uvx penyaku …`); a source checkout plus `uv sync` is the developer path (see [Getting started](getting-started.md)).

```yaml
jobs:
  sign:
    runs-on: ubuntu-latest
    steps:
      - uses: astral-sh/setup-uv@v5
      - name: Install LibreOffice (convert only)
        run: sudo apt-get update && sudo apt-get install -y --no-install-recommends libreoffice
      - name: Install Penyaku from PyPI
        run: uv pip install penyaku
      - name: Convert, preview, sign
        run: |
          uvx penyaku convert "$CI_INPUT" --json > convert.json
          pdf=$(jq -r '.output' convert.json)
          uvx penyaku preview "$pdf" --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 --json > preview.json
          uvx penyaku sign "$pdf" --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 --json > sign.json
          test "$(jq -r '.ok' sign.json)" = "true"
        env:
          CI_INPUT: ${{ vars.CI_INPUT }}
```

(The YAML is configuration, not captured output; the three CLI invocations are the same commands used throughout these tutorials.)

Tips:

- Always pass `--json` in automation and branch on `.ok`; human-mode stdout lines are for interactive use. In CI, `uvx penyaku …` needs no install step; with `uv pip install penyaku` the plain `penyaku …` command works the same.
- Assert the exit code, not stderr text; messages can change wording, exit codes and `error.code` are the contract.
- Use `--timeout` on `convert` so a stuck LibreOffice cannot hang the job; use `--timeout` on `preview --ui` so an unattended run cannot wait forever (`PREVIEW_TIMEOUT`, exit 5).
- Batch several signatures by signing the previous output again ([Signing PDFs → stacking](signing.md#stacking-several-signatures)).

## Current version does not support

- No PyPI package, `uvx`/`pipx` entry, or Homebrew formula (install from source).
- No daemon/server mode besides the stdio MCP server; no HTTP API.
- No parallelism flags, config file, or profiles: state lives entirely in the arguments.
