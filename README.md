# Penyaku

English | [简体中文](https://github.com/penyaku/penyaku/blob/main/README_ZH.md)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/penyaku/penyaku/blob/main/LICENSE) ![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg) [![Model Context Protocol](https://img.shields.io/badge/MCP-compatible-5C2D91.svg)](https://modelcontextprotocol.io) [![PyPI](https://img.shields.io/pypi/v/penyaku)](https://pypi.org/project/penyaku/) [![penyaku MCP server](https://glama.ai/mcp/servers/@penyaku/penyaku/badges/score.svg)](https://glama.ai/mcp/servers/@penyaku/penyaku)

Docs & landing page: https://www.penyaku.com/

**Penyaku is a local-first e-signature CLI and an MCP server for AI agents.** Sign PDFs with a picture or a certificate — the PAdES subfilter included — preview exactly where a signature will land before you commit, convert Office documents to PDF, and generate artistic signature pictures. Everything runs offline on your own machine, and a GUI or a service only has to run `penyaku` as a black-box process.

![Penyaku demo: generate a signature, preview where it lands, sign the PDF](https://github.com/penyaku/penyaku/blob/main/docs/demo.gif)

## Why Penyaku

- **Local-first, offline.** Documents and signature pictures never leave the machine: no account, no daemon, no network requests. The `preview --ui` page is served from `127.0.0.1` and loads nothing from outside; the only external program, LibreOffice, runs locally for `convert`.
- **Human-in-the-loop.** An AI agent cannot push a visible signature through on its own: `preview` renders a composite picture of the exact placement, the MCP server refuses a visible placement until a person has approved that picture, and `sign` then repeats it with the one-time confirmation token (the human-approval gate).
- **Deterministic.** `--json` prints exactly one stable JSON object per run — success or failure — exit codes and error codes are stable, and `generate` reproduces byte-identical PNG files for the same `--seed`.

## Install and upgrade

Prerequisite: Python 3.12 or newer — unless you use uv, which fetches its own Python.

**Option A — uvx (recommended: nothing installed, always current).** Install uv once: macOS/Linux `curl -LsS https://astral.sh/uv/install.sh | sh`, Windows `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`. Then run:

```sh
uvx penyaku --version        # penyaku 0.4.1
```

Upgrading is a no-op — uvx always runs the newest release. To pin an exact version for reproducibility: `uvx --from penyaku==0.4.1 penyaku <verb>`. If a release was published minutes ago and the uv index cache still serves the old one, force a refresh: `uvx --refresh-package penyaku <verb>`.

**Option B — uv tool (a persistent `penyaku` command).** `uv tool install penyaku` — without a `==` pin: a pinned installation refuses `uv tool upgrade` and tells you to reinstall with `uv tool install penyaku@latest`. Upgrade: `uv tool upgrade penyaku`.

**Option C — pip / venv (you already have Python 3.12+).**

```sh
python3 -m venv ~/.venvs/penyaku && ~/.venvs/penyaku/bin/pip install penyaku
```

Upgrade cheat sheet:

| how you installed | upgrade with |
| --- | --- |
| uvx | nothing (always newest); stale cache: add `--refresh-package penyaku` |
| uv tool | `uv tool upgrade penyaku` (install without a pin) |
| pip | `pip install -U penyaku` |

Only `convert` (Office → PDF) needs LibreOffice; on `CONVERSION_ENGINE_NOT_FOUND` install it or point at it with `--soffice PATH` / `PENYAKU_SOFFICE`.

## Quickstart

```sh
uvx penyaku --version
uvx penyaku generate --list-styles
uvx penyaku generate "Alice" --seed 7
```

The first signature picture is one command: `uvx penyaku generate "Alice" --seed 7` writes a transparent PNG into the current directory, with the style chosen automatically from the text's script. The source checkout (see Development and testing below) is the developer path: `uv sync --locked` installs exactly what `uv.lock` pins (dev dependencies included), `uv run penyaku …` runs the CLI inside that virtual environment, and `make verify` runs `uv sync --locked`, `pytest` and `uv build` in one command (cases that need LibreOffice, poppler or OpenSSL are skipped when the tool is missing; `uv build` puts the wheel and the sdist into `dist/`).

`convert` needs LibreOffice (`soffice`) installed on the machine; `sign`, `preview` and `generate` need no external program.

The whole flow in six commands (the output directory must already exist):

```sh
mkdir -p ./sig
penyaku generate "John Smith" --seed 2024 --out-dir ./sig
penyaku convert contract.docx
penyaku preview contract.pdf --image ./sig/John-Smith-chinese-running-*.png \
    --page 1 --x 400 --y 700 --width 150 --height 60 --grid -o preview.png
penyaku sign contract.pdf --image ./sig/John-Smith-chinese-running-*.png \
    --page 1 --x 400 --y 700 --width 150 --height 60
penyaku sign contract.pdf --pkcs12 signer.p12 --password-file pw.txt
```

1. Generate a signature picture (a transparent PNG).
2. Optional: convert an Office document to PDF.
3. Check where the picture lands before signing: `preview` writes a composite picture for an agent to look at, `preview --ui` opens a local page where a person drags the picture into place and gets the final arguments.
4. Stamp the picture onto the PDF at the given position.
5. Optional: add a digital signature.

## MCP server for AI agents

For agent hosts, Penyaku is also an MCP server: `penyaku mcp` speaks the Model Context Protocol on stdio (the official `mcp` Python SDK, MIT), and the four verbs — sign, convert, generate, preview — become same-named tools, so an agent can sign PDFs, convert documents and generate artwork without any desktop (design record: [ADR 0010](https://github.com/penyaku/penyaku/blob/main/docs/adr/0010-mcp-server.md)).

```console
$ penyaku mcp --help
usage: penyaku mcp [-h]

Serve the Model Context Protocol on stdio until the client closes the connection. The tools mirror the CLI verbs and return structured JSON; signing a visible placement requires a one-time confirmation token that 'preview' mints (the human-approval gate). Point your MCP host (Claude Desktop, Claude Code, ...) at 'penyaku mcp'.

options:
  -h, --help  show this help message and exit

tools: sign, convert, generate, preview (the names mirror the CLI verbs; every tool
  argument mirrors the matching penyaku CLI option, snake_case: password_file,
  confirm_token, ...). Results and failures are single JSON documents with the same
  fields as 'penyaku <command> --json' (plus "tool" instead of "command", and a "hint"
  inside "error").

human-approval gate (visible signatures):
  1. call preview with the signer's name in 'name': the result carries
     confirmation.confirmToken, a one-time token bound to that signer, the document
     content, the image content and the placement (it expires; see
     confirmation.expiresInSeconds and confirmation.binding).
  2. show the composite to a human and get their approval.
  3. call sign for exactly that placement, repeating 'name' and passing the token as
     confirm_token. Without a valid token a visible sign is refused (error category
     "confirmation": CONFIRMATION_REQUIRED, CONFIRMATION_TOKEN_INVALID,
     CONFIRMATION_MISMATCH). --invisible signatures are not gated.

configuration:
  Claude Code:            claude mcp add penyaku -- penyaku mcp
  Claude Desktop (JSON):  {"mcpServers": {"penyaku": {"command": "penyaku", "args": ["mcp"]}}}

PENYAKU_MCP_TOKEN_TTL_SECONDS: token lifetime in seconds (default 900; values <= 0 fall
  back to the default); at most 128 tokens are pending at once, the oldest is dropped.

startup: transport stdio; the server prints nothing at startup and waits on stdin -
  silence is normal.

process exit codes (a failing tool does not exit the process):
  0    the client closed the connection (stdin EOF)
  130  interrupted (Ctrl-C)
  1    unexpected internal error (reported on stderr)
  every tool failure comes back inside the protocol as a tool result
  {"ok": false, ..., "error": {"code", "category", "message", "hint"}}.

coordinates (all commands): pages are 1-based; origin = the top-left of the page as
  displayed (CropBox first, then /Rotate); units are points (1/72 inch), x rightwards,
  y downwards. --x/--y is the rectangle's top-left; --width/--height extend right and
  down (> 0). The rectangle must lie inside the visible page (edges fine); the image is
  stretched to fill it (aspect ratio not kept; drawn upright on rotated/cropped pages).

examples:
  printf '' | penyaku mcp
  claude mcp add penyaku -- penyaku mcp
```

Every tool argument mirrors a CLI option (`input`, `output`, `page`, `x`, `y`, `width`, `height`, `image`, `pkcs12`, `password_file`, `password_env`, …), every result is the same single JSON document `--json` prints — with `tool` in place of `command` — and a failure carries `code`, `category`, `message` and a `hint` that says what to do instead. The coordinate contract is the same as everywhere else. The server keeps no state beyond the gate's in-memory tokens (below) and makes no network request.

A `preview` result (the composite also travels as an image content block, so a person sees it directly in the host UI):

```json
{
  "ok": true,
  "tool": "preview",
  "input": "/contracts/contract.pdf",
  "page": 1,
  "pageCount": 3,
  "output": "/contracts/contract.preview.png",
  "imageWidth": 1190,
  "imageHeight": 1684,
  "pageWidth": 595.0,
  "pageHeight": 842.0,
  "x": 200.0,
  "y": 300.0,
  "width": 150.0,
  "height": 50.0,
  "scale": 2.0,
  "grid": false,
  "confirmation": {
    "confirmToken": "u3Kx8sQ2pLmV_y7NwRtZ0aBcD9eF1gHi4jKl6mNo8pQr",
    "expiresInSeconds": 900,
    "binding": {
      "signer": "",
      "sourceSha256": "abd28c8914581ffede25da871e8ed085b057882393d3886cc67bc540108b9a8c",
      "imageSha256": "28be3537e9575cb773b49152d1b0aecff3fb552c9f8c834a54f5ab37d6a6a5e1",
      "page": 1,
      "x": 200.0,
      "y": 300.0,
      "width": 150.0,
      "height": 50.0
    }
  }
}
```

### The human-approval gate

Signing through MCP defaults to two steps: nothing with a visible placement signs in a single call.

1. `preview` renders the composite picture and mints a one-time token in `confirmation.confirmToken`, bound to the signer (`name`, `""` when absent), the SHA-256 of the document and of the signature picture **as previewed** (content, not path: moving a file is fine, changing it is not), and the placement. The token expires after 900 seconds; the environment variable `PENYAKU_MCP_TOKEN_TTL_SECONDS` (a number of seconds > 0) overrides the TTL, and at most 128 tokens are pending at once (the oldest is dropped).
2. The person looks at the composite picture and approves (or not).
3. `sign` repeats the very same arguments plus `confirm_token`. The server re-hashes the actual files at signing time and compares the whole binding: any difference — document content, picture content, placement, signer — fails with `CONFIRMATION_MISMATCH` and leaves the token valid for what was actually approved. An unknown, expired or already-used token fails with `CONFIRMATION_TOKEN_INVALID`; a missing token with `CONFIRMATION_REQUIRED`. The first sign attempt that validates consumes the token, even if the signing itself then fails. Tokens live only in the server process's memory: a server restart clears them, and nothing is written anywhere.

Tokens are per signer: `sign` must repeat the `name` the token was minted for, so two parallel jobs cannot spend each other's approvals. Error JSON, with the gate's own `confirmation` category:

```json
{"ok": false, "tool": "sign", "error": {"code": "CONFIRMATION_REQUIRED", "category": "confirmation", "message": "a visible signature needs a human-approved confirmation token, and none was given", "hint": "call the 'preview' tool with exactly these arguments; show the returned composite picture to a human; then repeat this call with 'confirm_token' set to the preview result's confirmation.confirmToken"}}
```

Invisible certificate signatures (`invisible`, nothing drawn) are **not** gated in this version: there is no placement a person could look at, and a metadata-only confirmation could be completed by the agent itself. This is a deliberate v1 scope decision; the design record and the alternatives are in [ADR 0010](https://github.com/penyaku/penyaku/blob/main/docs/adr/0010-mcp-server.md).

### Connecting Claude Desktop / Claude Code

With Penyaku installed from PyPI (or ad hoc via `uvx`, which downloads and caches it on first use):

```json
{
  "mcpServers": {
    "penyaku": {
      "command": "uvx",
      "args": ["penyaku", "mcp"]
    }
  }
}
```

Claude Code reads the same shape; the quickest way is:

```console
$ claude mcp add penyaku -- uvx penyaku mcp
```

Developers running from a source checkout instead point the command at it: `"command": "uv", "args": ["run", "--directory", "/absolute/path/to/this/repo", "penyaku", "mcp"]`, and `claude mcp add penyaku -- uv run --directory /absolute/path/to/this/repo penyaku mcp`.

The passphrase of a certificate key never travels through the model: pass a file with `password_file` or an environment variable with `password_env` — the variable must be set in the `penyaku mcp` process's environment.

## Commands

The rest of the command surface, one reference section per command: the top-level `penyaku` (global options and exit codes), `sign`, `convert`, `generate` and `preview`; `penyaku mcp` is described above.

Every subsection first shows the complete `--help` output of the command, captured at a terminal width of 80 columns (argparse wraps its help to the terminal width), and then explains what the help text does not say.

### `penyaku` — the top level

```console
$ penyaku --version
penyaku 0.4.1
```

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

`--json` is accepted before or after the subcommand: `penyaku --json sign …` and `penyaku sign --json …` are the same.

### `penyaku sign` — sign a PDF

```console
$ penyaku sign --help
usage: penyaku sign [-h] [--json] [-o PATH] [--page N] [--x PT] [--y PT]
                    [--width PT] [--height PT] [--image PATH] [--max-ppi N]
                    [--invisible] [--pkcs12 PATH] [--cert PATH] [--key PATH]
                    [--password-file PATH] [--password-env VAR] [--name NAME]
                    [--location LOCATION] [--reason REASON]
                    [--contact-info INFO] [--pades]
                    INPUT

Write a signed copy of INPUT (never modified). Three ways, at least one
(--image may be combined with credentials):
  1. --image PATH with the five placement options (all five or none): the picture is drawn.
  2. --invisible: certificate signature with nothing drawn (excludes --image/placement).
  3. --pkcs12 PATH, or --cert PATH with --key PATH: certificate signature.

positional arguments:
  INPUT                 PDF document to sign

options:
  -h, --help            show this help message and exit
  --json                print the result (or the failure) as one JSON object
                        on stdout; envelope: {"ok": true|false, "command":
                        ..., on failure "error": {"code", "category",
                        "message"}}
  -o PATH, --output PATH
                        output PDF (default: <INPUT stem>.signed.pdf; not
                        INPUT)
  --name NAME           signer name in the signature dictionary
  --location LOCATION   signing location
  --reason REASON       signing reason
  --contact-info INFO   signer contact info
  --pades               use the PAdES subfilter (default: adbe.pkcs7.detached)

placement:
  the rectangle, required with --image

  --page N              1-based page number
  --x PT                left edge, points from the page's left
  --y PT                top edge, points from the page's top
  --width PT            rectangle width, points (> 0)
  --height PT           rectangle height, points (> 0)
  --image PATH          PNG (alpha supported) or JPEG drawn in the rectangle,
                        stretched to fill
  --max-ppi N           resampling cap in ppi (LANCZOS); 0 = never (default:
                        600)
  --invisible           certificate signature with nothing drawn (excludes
                        --image/placement)

credentials:
  certificate signature: one of two forms

  --pkcs12 PATH         PKCS#12/PFX file: certificate and private key
  --cert PATH           PEM certificate (leaf first, then chain)
  --key PATH            PEM private key (encrypted or not)

passphrase:
  the key's passphrase comes from one of these (exclusive)

  --password-file PATH  read the passphrase from a file ("-" = stdin)
  --password-env VAR    passphrase from environment variable VAR (unset or
                        empty: PASSPHRASE_MISSING)

coordinates (all commands): pages are 1-based; origin = the top-left of the page as
  displayed (CropBox first, then /Rotate); units are points (1/72 inch), x rightwards,
  y downwards. --x/--y is the rectangle's top-left; --width/--height extend right and
  down (> 0). The rectangle must lie inside the visible page (edges fine); the image is
  stretched to fill it (aspect ratio not kept; drawn upright on rotated/cropped pages).

resolution of --image: ppi = pixels / (points / 72) per axis (pHYs/JFIF ignored); above 600 ppi
  an axis is resampled to it ('resampled'; --max-ppi 0 keeps every pixel), below 72 ppi warns
  low-resolution, aspect off >= 2 percent warns stretched (docs/adr/0011).

json (--json) keys: input, output (absolute paths), signatureKind (image/certificate), visible
  (anything drawn?), page, pageCount, imageSizePx, imagePpi, imageWarnings (--image only).

output: atomic incremental update; INPUT never modified. Encrypted PDFs: ENCRYPTED_PDF_UNSUPPORTED.

exit codes:
  0  success
  2  usage error (bad options, unsupported format, placement or output conflicts, bad scale)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (bad PDF/image, credentials, passphrase, rendering, server)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)

examples:
  penyaku sign contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50
  penyaku sign contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 --pkcs12 me.p12 --password-file pass.txt
  penyaku sign contract.pdf --invisible --pkcs12 me.p12 --password-file pass.txt
  penyaku sign contract.pdf --cert me.crt --key me.key --password-env PENYAKU_PASSPHRASE
```

Three ways to sign:

| Way | Arguments | Effect |
|---|---|---|
| Image signature | `--image` + placement, no certificate | the picture is stamped into the rectangle; no digital signature |
| Visible certificate signature | certificate + `--image` + placement | digital signature, and the picture is shown in the rectangle |
| Invisible certificate signature | certificate, no image and no placement (`--invisible` is optional) | digital signature only |

- Output: `-o/--output`, default `<INPUT stem>.signed.pdf` next to the input. It **must not be the input, nor the `--image` file** (`OUTPUT_EQUALS_INPUT`). The output is written atomically (temporary file + rename); the input is never modified; the output is the input bytes plus one incremental update, so signatures that already exist stay valid.
- Credentials, in one of two forms: `--pkcs12` with a `.p12` or `.pfx` file, or `--cert chain.pem --key key.pem` (PEM, leaf certificate first; the private key may be encrypted).
- Signature dictionary metadata: `--name`, `--location`, `--reason`, `--contact-info`.
- `--pades`: sign with the `ETSI.CAdES.detached` subfilter (PAdES); the default is `adbe.pkcs7.detached`.
- `--image` and the placement belong together, and the five placement options `--page`, `--x`, `--y`, `--width`, `--height` are given together or not at all.
- `--json` on success:

```json
{"ok": true, "command": "sign", "input": "/abs/in.pdf", "output": "/abs/in.signed.pdf",
 "signatureKind": "image", "visible": true, "page": 1, "pageCount": 3}
```

`signatureKind` is `image` or `certificate`; `page` is `null` when nothing is placed.

#### Coordinate system contract (the same for every tool)

- Page numbers are **1-based** (`--page 1` is the first page).
- The origin is the **top-left corner of the page as the user sees it**: the `/CropBox` is applied first, then the `/Rotate` rotation.
- Units are **points** (1 pt = 1/72 inch); X grows to the right, Y downwards. `--x`/`--y` is the top-left corner of the rectangle; `--width`/`--height` extend to the right and downwards (> 0).
- The rectangle must lie entirely inside the visible page (touching the edge is allowed, floating-point tolerance 1e-6), otherwise `PLACEMENT_OUT_OF_BOUNDS`.
- The picture is **stretched to fill** the rectangle; the aspect ratio is not kept (the caller computes it).
- On rotated or cropped pages the picture still appears **upright** at the requested visual position (the appearance's `/Matrix` pre-rotates it the other way).

#### Passphrases (the passphrase never appears on the command line)

| Source | Behaviour |
|---|---|
| `--password-file PATH` | read the passphrase from a file; one trailing newline is removed; `-` reads stdin |
| `--password-env VAR` | read the passphrase from the environment variable `VAR` (unset or empty: signing fails with `PASSPHRASE_MISSING`, exit code 5) |
| neither | if the private key needs a passphrase and stdin is a TTY, prompt with `getpass` (the prompt goes to stderr); otherwise `PASSPHRASE_MISSING` |

The two options are mutually exclusive. An unencrypted private key does not ask for a passphrase (one that is given is ignored). The passphrase never reaches stdout, stderr, the JSON output or exception messages.

### `penyaku convert` — Office to PDF

```console
$ penyaku convert --help
usage: penyaku convert [-h] [--json] [-o PATH] [--soffice PATH]
                       [--timeout SECONDS]
                       INPUT

Write INPUT converted to PDF (INPUT itself is never modified). Supported: .docx .xlsx .pptx .doc .xls .ppt (case-insensitive).

positional arguments:
  INPUT                 Office document: .docx .xlsx .pptx .doc .xls .ppt

options:
  -h, --help            show this help message and exit
  --json                print the result (or the failure) as one JSON object
                        on stdout; envelope: {"ok": true|false, "command":
                        ..., on failure "error": {"code", "category",
                        "message"}}
  -o PATH, --output PATH
                        output PDF (default: <INPUT stem>.pdf next to INPUT)
  --soffice PATH        LibreOffice executable (default: $PENYAKU_SOFFICE,
                        then soffice/libreoffice on PATH and the usual
                        installation locations)
  --timeout SECONDS     seconds to tolerate LibreOffice before killing it (>
                        0; default: 120.0)

coordinates (all commands): pages are 1-based; origin = the top-left of the page as
  displayed (CropBox first, then /Rotate); units are points (1/72 inch), x rightwards,
  y downwards. --x/--y is the rectangle's top-left; --width/--height extend right and
  down (> 0). The rectangle must lie inside the visible page (edges fine); the image is
  stretched to fill it (aspect ratio not kept; drawn upright on rotated/cropped pages).

json (--json) keys: input, output (absolute paths), pages (page count of the PDF).

exit codes:
  0  success
  2  usage error (bad options, unsupported format, placement or output conflicts, bad scale)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (bad PDF/image, credentials, passphrase, rendering, server)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)

examples:
  penyaku convert report.docx
  penyaku convert report.docx -o report-copy.pdf
  penyaku convert report.docx --timeout 300 --json
```

- Supported extensions (case-insensitive): `.docx .xlsx .pptx .doc .xls .ppt`. The output defaults to `<INPUT stem>.pdf`, must not be the input, and is written atomically.
- LibreOffice lookup order: `--soffice` > environment variable `PENYAKU_SOFFICE` > autodetection (`soffice`/`libreoffice` on `PATH`, plus the usual installation locations: `/Applications/LibreOffice.app/Contents/MacOS/soffice` on macOS, `C:\Program Files\LibreOffice\program\soffice.exe` and `C:\Program Files (x86)\LibreOffice\program\soffice.exe` on Windows). Not found or not executable: `CONVERSION_ENGINE_NOT_FOUND`.
- `--timeout SECONDS` (default 120, must be > 0): when it expires, the whole LibreOffice process group is killed (`CONVERSION_TIMEOUT`).
- Each conversion runs `soffice --headless --norestore --convert-to pdf` in its own temporary directory with its own user profile (`-env:UserInstallation=file://…`): concurrent conversions do not interfere and nothing is left behind in the user's directories.
- The result must start with `%PDF-` and be parseable, otherwise `CONVERSION_FAILED`; a non-zero LibreOffice exit is `CONVERSION_FAILED` as well (with the tail of its stderr in the message).
- `--json` on success:

```json
{"ok": true, "command": "convert", "input": "/abs/hello.docx", "output": "/abs/hello.pdf", "pages": 1}
```

### `penyaku generate` — generate signature artwork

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
  2  usage error (bad options, unsupported format, placement or output conflicts, bad scale)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (bad PDF/image, credentials, passphrase, rendering, server)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)

examples:
  penyaku generate "Alice" --seed 7
  penyaku generate "Alice" --style chinese-running --count 3
  penyaku generate --list-styles --json
```

| Option | Meaning |
|---|---|
| `TEXT` | name or short text (1–40 characters: Chinese, Latin letters, digits, ordinary punctuation, single spaces) |
| `--style STYLE` | style id or `auto` (default): Chinese or mixed text → `chinese-running`, pure Latin/digit text → `english-calligraphy` |
| `--count N` | number of candidates, 1–20 (default 1); each candidate is drawn with its own seed derived from the base seed |
| `--seed N` | 0–2147483647; the same seed reproduces the same bytes. When omitted, a random seed is chosen and reported (stderr and JSON) |
| `--out-dir DIR` | output directory, which must already exist (default: current directory) |
| `--width/--height PX` | 64–4096 px. Give only one and the other side follows the ink's proportions; give both and the ink is fitted into the box. Default width 600 px |
| `--ink COLOR` | ink colour `#RGB`/`#RRGGBB`/`#RRGGBBAA`, default `#111111` |
| `--background COLOR` | background colour (same forms) or `transparent` (default: transparent, a real alpha channel in RGBA) |
| `--font PATH` | user font (TTF/OTF/TTC); repeat it to build a fallback chain; tried before the style's fonts |
| `--padding PX` | margin around the ink in pixels, 0–1024; default about 7.5% of the ink height |
| `--list-styles` | list the styles (`TEXT` is not needed) |

Output: an RGBA PNG with a transparent background (unless `--background` is given), cropped to the ink plus its margin, drawn at 3× supersampling and downsampled with LANCZOS, written atomically. File name `<text slug>-<style>-<seed>.png` (the slug replaces spaces and characters forbidden in file names with `-`, at most 24 characters). Without `--json`, stdout carries one absolute output path per line and the summary goes to stderr.

`--json` on success:

```json
{"ok": true, "command": "generate", "text": "John Smith", "style": "english-calligraphy", "seed": 2024, "count": 2,
 "images": [{"path": "/abs/John-Smith-english-calligraphy-1515668215.png", "style": "english-calligraphy", "seed": 1515668215,
             "width": 600, "height": 254, "missingGlyphs": [], "fallbackFonts": [], "usedFonts": ["Great Vibes"]},
            {"path": "/abs/John-Smith-english-calligraphy-1726514324.png", "style": "english-calligraphy", "seed": 1726514324,
             "width": 600, "height": 252, "missingGlyphs": [], "fallbackFonts": [], "usedFonts": ["Great Vibes"]}]}
```

`missingGlyphs` and `fallbackFonts` are explained below, under "Text validation and missing-glyph fallback".

```console
$ penyaku generate --list-styles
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

`--list-styles --json` prints `{"ok": true, "command": "generate", "styles": [{"id", "name", "description", "category", "scripts", "fonts"}]}`.

#### From signature picture to signed PDF

```sh
penyaku generate --list-styles
penyaku generate "John Smith" --style chinese-running --seed 2024 --out-dir ./sig
penyaku generate "John Smith" --count 3 --seed 7 --out-dir ./candidates
penyaku generate "王小明" --style business-clean --ink "#1a2b3c" --background "#ffffff" --width 900
penyaku generate "José García" --font /path/to/MyHandwriting.ttf --seed 3
penyaku convert contract.docx -o contract.pdf
penyaku sign contract.pdf --image "./sig/John-Smith-chinese-running-1515668215.png" \
    --page 1 --x 400 --y 700 --width 150 --height 60 -o contract-signed.pdf
```

1. See what the styles look like.
2. One picture (the output directory must already exist: `mkdir -p ./sig ./candidates` first).
3. Three candidates.
4. Ink colour, background colour and width of your own.
5. A user font, with the bundled fonts as fallback.
6. Convert first, when the document is not a PDF yet.
7. Stamp the picture at the signature position.

#### Styles

| id | Name | Category | Suited text | Fonts | Samples (seed 2024) |
|---|---|---|---|---|---|
| `chinese-running` | 中文行书手写 | handwriting | mainly Chinese, Latin and digits too | Zhi Mang Xing + Dancing Script | [zh](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/chinese-running-zh.png) · [en](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/chinese-running-en.png) |
| `chinese-freehand` | 中文随性手写 | handwriting | mainly Chinese, Latin and digits too | Long Cang + Caveat | [zh](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/chinese-freehand-zh.png) · [en](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/chinese-freehand-en.png) |
| `english-calligraphy` | 英文花体 | calligraphy | mainly Latin and digits, Chinese too | Zhi Mang Xing + Great Vibes | [zh](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/english-calligraphy-zh.png) · [en](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/english-calligraphy-en.png) |
| `english-cursive` | 英文连笔手写 | handwriting | mainly Latin and digits, Chinese too | Long Cang + Dancing Script | [zh](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/english-cursive-zh.png) · [en](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/english-cursive-en.png) |
| `business-clean` | 简约商务 | business | Chinese and English alike | ZCOOL XiaoWei | [zh](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/business-clean-zh.png) · [en](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/business-clean-en.png) |
| `casual-scrawl` | 随性潦草 | casual | Chinese and English alike | Long Cang + Caveat | [zh](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/casual-scrawl-zh.png) · [en](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/casual-scrawl-en.png) |

Every style has its own perturbation parameters (overall slant of 0–16°, global rotation of ±1.5–6°, per-character rotation of ±1.2–12°, a wavy and jittered baseline, compressed or overlapping letter spacing, per-character size and ink-density variation, a double stroke that imitates pen pressure, and linking strokes for the calligraphic and cursive styles), all driven by the seed: the same style with a different seed is visibly different, and `business-clean` varies subtly but noticeably. The sample pictures are what `penyaku generate "<text>" --style <id> --seed 2024` produces for the text `张伟` (`-zh`) and `Zhang San` (`-en`); `tests/e2e/test_examples.py` checks that they are reproduced byte for byte.

#### Font licensing

The bundled fonts are all under the **SIL Open Font License 1.1** (free for commercial use), taken unmodified from Google Fonts. The files and their `OFL.txt` live in `src/penyaku/assets/fonts/`, about 16.5 MB in total. Font names, files, source URLs, licences and copyright notices are registered one by one in [THIRD_PARTY_LICENSES.md](https://github.com/penyaku/penyaku/blob/main/THIRD_PARTY_LICENSES.md) §3. The three Chinese fonts each cover all GB2312 hanzi (6763 characters), ASCII and the common Chinese punctuation marks.

#### Text validation and missing-glyph fallback

- Rejected with exit code 2: empty or whitespace-only text → `EMPTY_TEXT`; more than 40 characters → `TEXT_TOO_LONG`; line breaks, tabs, control characters, emoji and other symbols (every Unicode category starting with `C`, plus `So`, `Sk` and `Me`, and any whitespace other than the plain space) → `UNSUPPORTED_CHARACTER`; a style that does not exist → `UNKNOWN_STYLE`; an out-of-range count, seed, size, colour or padding → `INVALID_COUNT` / `INVALID_SEED` / `INVALID_SIZE` / `INVALID_COLOR` / `INVALID_PADDING`; a font file that is not a loadable TrueType/OpenType font → `INVALID_FONT`. The text is normalised first (NFC, runs of whitespace collapsed to one space, surrounding whitespace removed).
- Glyph resolution order: `--font` user fonts → the style's font for the character's script → the style's other font → the remaining bundled fonts. A character the primary font lacks but a fallback font has is rendered normally and reported in the JSON as `missingGlyphs` (characters) and `fallbackFonts` (fonts), with a warning on stderr at the same time; a missing glyph is **never drawn as a box**.
- A character that no font has (for example the rare hanzi `龘`) → `MISSING_GLYPH`, and no file is written.

### `penyaku preview` — preview where a signature goes

```console
$ penyaku preview --help
usage: penyaku preview [-h] [--json] [-o PATH] --image PATH [--scale N]
                       [--grid] [--max-ppi N] [--ui] --page N [--x PT]
                       [--y PT] [--width PT] [--height PT] [--host ADDR]
                       [--port N] [--timeout SECONDS] [--no-open]
                       INPUT

Show page --page of INPUT with --image in the signature rectangle, at --x/--y/--width/--height (INPUT itself is never modified).

positional arguments:
  INPUT                 PDF document to preview (never modified)

options:
  -h, --help            show this help message and exit
  --json                print the result (or the failure) as one JSON object
                        on stdout; envelope: {"ok": true|false, "command":
                        ..., on failure "error": {"code", "category",
                        "message"}}
  -o PATH, --output PATH
                        output PNG of the composite (default: <INPUT
                        stem>.preview.png); not with --ui
  --image PATH          PNG (transparency supported) or JPEG, stretched to
                        fill the rectangle
  --scale N             pixels per point, > 0, at most 8 (default: 2.0 = 144
                        dpi)
  --grid                overlay a coordinate grid labelled in points and the
                        rectangle outline
  --max-ppi N           resampling cap in ppi (LANCZOS); 0 = never (default:
                        600)
  --ui                  interactive mode: a local web page to move the
                        signature, not a composite picture

placement:
  signature rectangle: required without --ui, the starting rectangle with it

  --page N              1-based page number to show
  --x PT                left edge, points from the page's left (default --ui:
                        centred)
  --y PT                top edge, points from the page's top (default --ui:
                        centred)
  --width PT            rectangle width in points (> 0; default --ui: 150,
                        shrunk to fit)
  --height PT           rectangle height in points (> 0; default --ui: --width
                        times the image's aspect)

ui:
  interactive mode (--ui)

  --host ADDR           address to serve the page on (default: 127.0.0.1;
                        other addresses need a URL token)
  --port N              TCP port to serve the page on (default: a free port
                        chosen by the OS)
  --timeout SECONDS     seconds to wait for the position to be confirmed or
                        cancelled (> 0; default: none)
  --no-open             do not open the page in a browser; just print the URL

coordinates (all commands): pages are 1-based; origin = the top-left of the page as
  displayed (CropBox first, then /Rotate); units are points (1/72 inch), x rightwards,
  y downwards. --x/--y is the rectangle's top-left; --width/--height extend right and
  down (> 0). The rectangle must lie inside the visible page (edges fine); the image is
  stretched to fill it (aspect ratio not kept; drawn upright on rotated/cropped pages).

how the composite is made (default mode): the image is stamped onto a temporary copy of INPUT
  exactly as 'penyaku sign --image' stamps it (same rules, CropBox and /Rotate applied,
  stretched to fill, at --scale px per point), written atomically.

--ui serves a self-contained local page (no network request) and blocks until the
  position is confirmed or cancelled (cancel: exit code 130); the URL goes to stderr,
  even with --json. The signature is draggable and resizable (aspect kept); confirm
  applies the rule of sign. default bind 127.0.0.1; any other --host serves with a
  per-run URL token and refuses (403) requests without it (--no-open skips the browser).

json (--json) keys, composite mode: input, page, pageCount, output, imageWidth,
  imageHeight, pageWidth, pageHeight, x, y, width, height, scale, grid, imageSizePx,
  imagePpi, imageWarnings (the image's pixels, ppi and warnings; same rules as sign).
json (--json) keys, --ui: input, page, pageCount, x, y, width, height (the
  --page/--x/--y/--width/--height of sign; without --json stdout is that line).

exit codes:
  0  success
  2  usage error (bad options, unsupported format, placement or output conflicts, bad scale)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (bad PDF/image, credentials, passphrase, rendering, server)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)

examples:
  penyaku preview report.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 --grid
  no desktop (agent workflow; the JSON's page, x, y, width, height feed back to sign):
  penyaku preview report.pdf --image sig.png --page 1 --ui --no-open --timeout 600 --json
```

Two modes, one coordinate system. `preview` never modifies INPUT and never signs anything.

- **Composite (the default)**: the signature image is stamped onto a temporary copy of INPUT through the very code path of `sign --image` (same placement rules, CropBox and `/Rotate` applied, stretched to fill the rectangle), and that page is rendered as a viewer displays it. The picture therefore shows exactly what `sign` will produce; the e2e tests compare it, pixel for pixel, with poppler's rendering of the signed PDF on plain, rotated and cropped pages. With `--grid` a light coordinate grid labelled in points (origin top-left, the coordinates of the contract above) and the outline of the rectangle are drawn over the page, so a position can be read off the picture.
- **Interactive (`--ui`)**: a local web page served by the CLI itself (standard library only). The page shows the rendered page with the signature as a draggable element: drag it with mouse or touch; resize it by its bottom-right corner freely in width and height — hold Shift while dragging to keep the rectangle's shape instead, and the corner's 24 × 24 px hit area always resizes, never moves the rectangle; type exact numbers into x, y, width, height (pt, decimals allowed) and press Enter to apply all four, while a value that is not a number, is negative, or would leave the page is refused in place with the rectangle unchanged; click anywhere on the page outside a field or button to hand the keyboard back to the signature and nudge with the arrow keys (1 pt, Shift + arrow 10 pt); the bold lead of the hint line always says which of these the keyboard is doing. As you move, resize or apply numbers, each value is rounded to 0.1 pt and the rectangle is kept on the page, so the numbers shown are exactly the ones **Confirm** sends (a rectangle pulled to an edge keeps the page's own size there, e.g. 595.276 pt on an A4 page); a position given with `--x/--y` is sent as given until you touch it. **Confirm** checks the rectangle with the rule of `sign` (entirely inside the visible page) and prints the position; **Cancel** places nothing. The CLI blocks until one of the two happens. The URL is printed on stderr, on its own line, even with `--json`; a browser is opened when a desktop session exists (`--no-open` skips it, and finding no browser is not an error).

| Option | Meaning |
|---|---|
| `--page N` | required: the 1-based page to show |
| `--image PATH` | required: the PNG or JPEG signature picture, the file `sign` will use |
| `-o/--output PATH` | composite only: the output PNG, default `<INPUT stem>.preview.png` next to INPUT; must not be INPUT or the `--image` file; written atomically |
| `--x`, `--y`, `--width`, `--height` | the rectangle in points. Without `--ui` all four are required. With `--ui` they are optional (all four or none): none means centred, `--width` 150 pt and `--height` following the picture's proportions, shrunk to fit a smaller page |
| `--scale N` | pixels per point, > 0 and at most 8 (default 2 = 144 dpi; an A4 page becomes 1190 × 1684 px): the size of the composite, and of the page picture in `--ui` |
| `--grid` | composite only: draw a light coordinate grid labelled in points and the outline of the rectangle |
| `--ui` | interactive mode instead of the composite; excludes `-o/--output` and `--grid` |
| `--host ADDR` | `--ui` only: the address to serve the page on (default `127.0.0.1`). With any other address the URL carries a random token generated for this run, and requests without it are refused |
| `--port N` | `--ui` only: the TCP port, 0–65535 (default 0: a free port chosen by the operating system) |
| `--timeout SECONDS` | `--ui` only: give up after that many seconds with `PREVIEW_TIMEOUT` (> 0; default: wait as long as it takes) |
| `--no-open` | `--ui` only: do not open a browser, just print the URL |

`--json` on success, composite mode:

```json
{"ok": true, "command": "preview", "input": "/abs/in.pdf", "page": 2, "pageCount": 3, "output": "/abs/preview.png",
 "imageWidth": 1190, "imageHeight": 1684, "pageWidth": 595.0, "pageHeight": 842.0,
 "x": 100.0, "y": 100.0, "width": 200.0, "height": 100.0, "scale": 2.0, "grid": true}
```

`pageWidth`/`pageHeight` are the visible size of the page in points, `imageWidth`/`imageHeight` the pixel size of the PNG (the page size times `scale`), and `x`/`y`/`width`/`height` the rectangle in points: the values `sign` receives.

`--json` on success, interactive mode (after Confirm):

```json
{"ok": true, "command": "preview", "input": "/abs/in.pdf", "page": 3, "pageCount": 3,
 "x": 120.5, "y": 240.0, "width": 150.0, "height": 60.0}
```

Without `--json` the interactive mode prints the position as one line of arguments, ready to be pasted after `penyaku sign INPUT --image PATH`:

```text
--page 3 --x 120.5 --y 240 --width 150 --height 60
```

Agents without a desktop: run `penyaku preview … --ui --no-open --timeout 600 --json`, hand the URL from stderr to the person (or open it in a browser tool), and read the JSON from stdout once they confirm.

The page server offers exactly four things — the page, the page picture, the signature picture and the confirm/cancel endpoints — and answers 404 to everything else; there is no directory listing. The page is one self-contained HTML document whose Content-Security-Policy permits no external resource and no network request. It is bound to `127.0.0.1` by default, and requests whose `Host` header is neither a loopback name nor the address actually bound (`127.0.0.2` with `--host 127.0.0.2`) are refused. With any other `--host`, every URL carries a random token generated for this run (192 bits) and requests without it are refused.

#### From preview to signed PDF

```sh
penyaku preview contract.pdf --image ./sig/John-Smith-chinese-running-*.png \
    --page 3 --x 120.5 --y 240 --width 150 --height 60 --grid
penyaku preview contract.pdf --image ./sig/John-Smith-chinese-running-*.png --page 3 --ui
penyaku sign contract.pdf --image ./sig/John-Smith-chinese-running-*.png \
    --page 3 --x 120.5 --y 240 --width 150 --height 60
```

1. A composite picture for an agent to check (or adjust) the coordinates.
2. A local page for a person to place the picture; it prints `--page 3 --x 120.5 --y 240 --width 150 --height 60`.
3. Sign with exactly the arguments that were previewed.

## Output, JSON and exit codes

### stdout and stderr

- **stdout** carries results only. With `--json`: exactly one JSON object, on success as well as on failure. Without `--json`: nothing on failure; on success the absolute output path, one line for `sign`, `convert` and the composite of `preview`, one line per picture for `generate`, and one line of `sign` arguments for `preview --ui`, so `out=$(penyaku sign …)` works.
- **stderr** carries human-readable status, warnings and errors, including the passphrase prompt. A successful `--json` run leaves it empty, except for the fallback-font warnings of `generate` and the URL line of `preview --ui` (printed as soon as the page server listens, so an agent can hand it to a person).
- Without `--json`, a failure prints `penyaku <command>: error: <message>` on stderr, followed by `(run "penyaku <command> --help" for usage)` in the case of a usage error; when no command is known (no arguments, or an unknown command) it prints `penyaku: error: <message>` followed by `(run "penyaku --help" for usage)`. Internal errors never print a traceback.

### JSON

One object per run, on a single line; characters outside ASCII (a Chinese name, for instance) are printed as they are, not `\u`-escaped.

Keys of a successful run:

| Command | Keys |
|---|---|
| `sign` | `ok`, `command`, `input`, `output`, `signatureKind`, `visible`, `page`, `pageCount` |
| `convert` | `ok`, `command`, `input`, `output`, `pages` |
| `generate` | `ok`, `command`, `text`, `style`, `seed`, `count`, `images` |
| `generate --list-styles` | `ok`, `command`, `styles` |
| `preview` | `ok`, `command`, `input`, `page`, `pageCount`, `output`, `imageWidth`, `imageHeight`, `pageWidth`, `pageHeight`, `x`, `y`, `width`, `height`, `scale`, `grid` |
| `preview --ui` | `ok`, `command`, `input`, `page`, `pageCount`, `x`, `y`, `width`, `height` |

Each element of `images` has `path`, `style`, `seed`, `width`, `height`, `missingGlyphs`, `fallbackFonts` and `usedFonts`; each element of `styles` has `id`, `name`, `description`, `category`, `scripts` and `fonts`.

A failed run with `--json`:

```json
{"ok": false, "command": "sign", "error": {"code": "PAGE_OUT_OF_RANGE", "category": "usage", "message": "page 4 does not exist: the document has 3 page(s)"}}
```

`command` is `null` when the failure happens while the command line is parsed. The human-readable error is written to stderr at the same time.

### Exit codes and stable error codes

| Exit code | Meaning | Category | Stable error codes |
|---|---|---|---|
| `0` | success | — | — |
| `2` | usage error: option combination, unsupported format, page or placement out of range, output equals input or the signature image, invalid text, scale or timeout | `usage` | `USAGE_ERROR` `INVALID_SIGNATURE_REQUEST` `INVALID_PLACEMENT` `PAGE_OUT_OF_RANGE` `PLACEMENT_OUT_OF_BOUNDS` `OUTPUT_EQUALS_INPUT` `UNSUPPORTED_FORMAT` `INVALID_TIMEOUT` `INVALID_SCALE` `EMPTY_TEXT` `TEXT_TOO_LONG` `UNSUPPORTED_CHARACTER` `MISSING_GLYPH` `UNKNOWN_STYLE` `INVALID_COUNT` `INVALID_SEED` `INVALID_SIZE` `INVALID_PADDING` `INVALID_COLOR` `INVALID_FONT` |
| `3` | input missing or unreadable; output path not writable | `input` | `INPUT_NOT_FOUND` `INPUT_UNREADABLE` `OUTPUT_UNWRITABLE` |
| `4` | conversion failed | `conversion` | `CONVERSION_ENGINE_NOT_FOUND` `CONVERSION_TIMEOUT` `CONVERSION_FAILED` |
| `5` | signing or preview failed: encrypted or corrupt PDF, invalid image, credentials or passphrase problem, page could not be rendered, preview page could not be served, preview timed out | `signing` | `ENCRYPTED_PDF_UNSUPPORTED` `INVALID_PDF` `INVALID_IMAGE` `PASSPHRASE_MISSING` `CREDENTIALS_ERROR` `SIGNING_FAILED` `PREVIEW_FAILED` `PREVIEW_TIMEOUT` |
| `1` | unexpected internal error (no traceback) | `internal` | `INTERNAL_ERROR` |
| `130` | interrupted: Ctrl-C (prints nothing), or Cancel on the `preview --ui` page (reports `PREVIEW_CANCELLED`) | `signing` | `PREVIEW_CANCELLED` |

The `category` of a JSON failure is the third column: `usage`, `input`, `conversion`, `signing` or `internal`. A run interrupted with Ctrl-C exits with `130` without printing anything; Cancel on the `preview --ui` page exits with `130` and reports `PREVIEW_CANCELLED`.

## Known limitations

- Encrypted PDFs are not supported: `/Encrypt` is detected and reported as `ENCRYPTED_PDF_UNSUPPORTED`; no attempt is made to open them.
- No TSA timestamp, no PAdES-LT/LTA, no certificate revocation check (`--pades` only switches the subfilter).
- `convert` handles one file per run; there is no batch mode and no server. The only UI is the one-shot local page of `preview --ui`: it places one picture on one page and never signs.
- `preview` shows an image signature only; a certificate signature looks exactly like the picture given with `--image`, placed the same way, so it has no preview of its own.
- Pictures are stretched to the rectangle without keeping the aspect ratio; a visible certificate signature needs a picture (there is no default signature appearance).
- A signature picture is a handwriting-style rendering of fonts plus perturbation, not handwriting synthesis or AI generation; every candidate is a single line of text.
- **The one exception in dependency licensing**: PyHanko's hard dependency chain brings in `certifi` (MPL-2.0, an unmodified root-certificate bundle under file-level weak copyleft, which does not extend to this project's code). This delivery keeps PyHanko and registers `certifi` as its only non-permissive item; the owner has confirmed accepting this exception (2026-12-20). Should that ever change, the only ways out are a different signing library or a maintained branch without `certifi`. Licence texts and copyright notices: [THIRD_PARTY_LICENSES.md](https://github.com/penyaku/penyaku/blob/main/THIRD_PARTY_LICENSES.md), section 「已知例外」 (known exception) and 「附录 A」 (Appendix A).
- Conversion fidelity depends on the local LibreOffice and its fonts, especially for the legacy `.doc`/`.xls`/`.ppt` formats.

## Documentation

- **Tutorials** (English, copy-and-run): the [docs index](https://github.com/penyaku/penyaku/blob/main/docs/README.md) lists them all — [Getting started](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/getting-started.md), [Signing PDFs](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/signing.md), [Converting documents](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/converting.md), [Generating artwork](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/generating-artwork.md), [Previewing a placement](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/previewing-placement.md), [Running the MCP server](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/mcp-server.md), [Scripting and CI](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/scripting-and-ci.md), [Troubleshooting and FAQ](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/troubleshooting.md).
- Design: [docs/architecture.md](https://github.com/penyaku/penyaku/blob/main/docs/architecture.md) and the [decision records](https://github.com/penyaku/penyaku/blob/main/docs/adr/0010-mcp-server.md) (index: [docs/README.md](https://github.com/penyaku/penyaku/blob/main/docs/README.md)).

## Development and testing

> Keep both READMEs in step: whenever the command surface changes (options, help text, output, exit codes), update `README.md` and `README_ZH.md` together. `tests/gateway/cli/test_readme_consistency.py` compares the command output documented here with the real CLI.

```sh
make verify
make test
make fixtures
make build
```

- `make verify`: `uv sync --locked` + `pytest` + `uv build`.
- `make test`: tests only; `PYTEST_ARGS="-k sign"` narrows the run.
- `make fixtures`: regenerates `tests/fixtures` (needs `soffice`).
- `make build`: wheel + sdist into `dist/`.

- Layering and bounded contexts: [docs/architecture.md](https://github.com/penyaku/penyaku/blob/main/docs/architecture.md). Decision records in [docs/adr/](https://github.com/penyaku/penyaku/blob/main/docs/adr/): [0001 language and stack](https://github.com/penyaku/penyaku/blob/main/docs/adr/0001-language-and-stack.md), [0002 PDF signing library](https://github.com/penyaku/penyaku/blob/main/docs/adr/0002-pdf-signing-library.md), [0003 LibreOffice conversion adapter](https://github.com/penyaku/penyaku/blob/main/docs/adr/0003-libreoffice-conversion-adapter.md), [0004 coordinate system](https://github.com/penyaku/penyaku/blob/main/docs/adr/0004-coordinate-system.md), [0005 dependency licences](https://github.com/penyaku/penyaku/blob/main/docs/adr/0005-dependency-licenses.md), [0006 signature artwork generation](https://github.com/penyaku/penyaku/blob/main/docs/adr/0006-signature-artwork-generation.md), [0007 bundled fonts and licences](https://github.com/penyaku/penyaku/blob/main/docs/adr/0007-fonts-and-licenses.md), [0008 PDF page rendering](https://github.com/penyaku/penyaku/blob/main/docs/adr/0008-pdf-page-rendering.md).
- The tests live in `tests/` at the repository root and mirror the layout of `src/penyaku`. `tests/fakes/` holds the test doubles by role (Fake / Spy / Stub). `tests/e2e/` runs the real CLI, PyHanko, PDFium and LibreOffice through subprocesses and verifies the results independently with poppler (`pdfsig`, `pdfinfo`, `pdftotext`, `pdftoppm`, `pdfimages`) and `openssl cms -verify`; a case is skipped when its platform tool is missing, and on the reference machine everything runs for real.
- Fixture documentation: [tests/fixtures/README.md](https://github.com/penyaku/penyaku/blob/main/tests/fixtures/README.md) (every certificate and passphrase is TEST ONLY).
- The dependency licence audit is guarded by `tests/test_dependency_licenses.py`; the dependency rules (the domain imports only the standard library, and so on) by `tests/domain/test_architecture_rules.py`. The READMEs are checked against the real CLI by `tests/gateway/cli/test_readme_consistency.py`.

## Dependency licences

| Direct dependency | Version | Licence | Used for |
|---|---|---|---|
| pyhanko | 0.38.x | MIT | PDF signing (PKCS#7 detached / PAdES), incremental update |
| pypdf | 6.x | BSD-3-Clause | reading the page count and the page geometry, encryption detection |
| pillow | 12.x | MIT-CMU | PNG/JPEG decoding, rendering the signature pictures |
| fonttools | 4.x | MIT | font cmap glyph-coverage checks |
| pypdfium2 | 5.x | Apache-2.0 OR BSD-3-Clause (PDFium inside: BSD-3-Clause) | page rendering for `preview` |

The transitive dependencies (asn1crypto, cryptography, lxml, aiohttp, …) all carry permissive licences (MIT, Apache-2.0, BSD-3-Clause, PSF-2.0, MIT-0). pypdfium2 has no dependencies of its own; its wheels for glibc Linux, macOS and Windows bundle only the PDFium binary, while its musl Linux wheels also bundle the GCC runtime libraries (GPL-3.0 with the GCC Runtime Library Exception, the standard terms for GCC-compiled programs), see [ADR 0008](https://github.com/penyaku/penyaku/blob/main/docs/adr/0008-pdf-page-rendering.md). **The only non-permissive item is `certifi` (MPL-2.0)**: a mandatory transitive dependency of `pyhanko-certvalidator`, an unmodified root-certificate bundle under file-level weak copyleft, which does not extend to this project's code. This delivery keeps PyHanko and registers that exception; the owner has confirmed accepting it (2026-12-20). Should that ever change, the only ways out are a different signing library or a maintained branch without `certifi` (see [THIRD_PARTY_LICENSES.md](https://github.com/penyaku/penyaku/blob/main/THIRD_PARTY_LICENSES.md), section 「已知例外」 and 「附录 A」 for the full licence text). The complete audit table (runtime + development + fonts) is in the same file.

**LibreOffice is an external process, not a dependency.** `convert` runs the LibreOffice executable installed on the user's machine as a subprocess; it is neither distributed with nor linked into Penyaku, so LibreOffice's own MPL-2.0 licence imposes no obligation on this project. The owner has confirmed having no objection to calling LibreOffice as a subprocess (2026-12-20).

## FAQ

**Does Penyaku need an account, a service or internet access?**
No. It runs locally and offline, with no network requests, and there is no daemon either — every command is one process. Only `convert` needs an external program (LibreOffice, `soffice`), and the `preview --ui` page is served from `127.0.0.1` and loads nothing from outside.

**Can an AI agent sign a PDF without a human?**
Not with a visible placement: over MCP, `preview` must show a person the composite picture first, and `sign` needs the one-time confirmation token minted for exactly that previewed placement. Invisible certificate signatures (`--invisible`) are not gated in this version — a deliberate v1 scope decision (see [ADR 0010](https://github.com/penyaku/penyaku/blob/main/docs/adr/0010-mcp-server.md)).

**Is Penyaku on PyPI?**
Yes: [pypi.org/project/penyaku](https://pypi.org/project/penyaku/) — install with `uvx penyaku …` (no install step) or `pip install penyaku`; a source checkout (`uv sync --locked`, then `uv run penyaku …`) works too and is the developer path.

**Which formats does it handle?**
`sign` and `preview` work on PDF; `convert` turns `.docx .xlsx .pptx .doc .xls .ppt` into PDF; signature pictures are PNG (transparency supported) or JPEG; `generate` draws 1–40 characters of text.

**Is the generated signature AI handwriting synthesis?**
No. It is a handwriting-style rendering of bundled SIL-OFL fonts plus seed-driven perturbation — the same text, style and `--seed` always give byte-identical PNG files.
