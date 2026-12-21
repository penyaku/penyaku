# Running the MCP server

Goal: expose Penyaku's four verbs to an AI agent host over the Model Context Protocol, and understand the human-approval gate for visible signatures. Everything below was executed against a real `penyaku mcp` session on the current `feat/mcp-server` tree.

## The contract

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

## Connecting a host

Claude Code (one line):

```console
$ claude mcp add penyaku -- penyaku mcp
```

Claude Desktop (and any MCP host with JSON config) — `mcpServers` entry (to run the PyPI package without installing it, use `"command": "uvx", "args": ["penyaku", "mcp"]` instead):

```json
{
  "mcpServers": {
    "penyaku": {
      "command": "penyaku",
      "args": ["mcp"]
    }
  }
}
```

Because the transport is stdio, the host launches `penyaku mcp` itself; there is no port, no API key and no network service. The server prints nothing at startup — silence is normal (it speaks MCP on stdin/stdout). The cheapest health check:

```console
$ printf '' | uv run penyaku mcp
$ echo $?
0
```

(Empty stdin = the client closed the connection immediately = clean exit 0.)

Current version does not support: HTTP/SSE transports, MCP resources, prompts or sampling; Penyaku exposes exactly the four tools.

## The four tools and their arguments

Every tool argument mirrors the matching `penyaku` CLI option (snake_case). Real `tools/list` from a live session (property names per tool):

| Tool | Arguments (snake_case) | Mirrors |
|---|---|---|
| `convert` | `input`, `output`, `soffice`, `timeout` | [penyaku convert](converting.md) |
| `generate` | `text`, `list_styles`, `style`, `count`, `seed`, `out_dir`, `width`, `height`, `ink`, `background`, `font`, `padding` | [penyaku generate](generating-artwork.md) |
| `preview` | `input`, `output`, `image`, `page`, `x`, `y`, `width`, `height`, `scale`, `grid`, `max_ppi`, `name` | [penyaku preview](previewing-placement.md) |
| `sign` | `input`, `output`, `page`, `x`, `y`, `width`, `height`, `image`, `max_ppi`, `invisible`, `pkcs12`, `cert`, `key`, `password_file`, `password_env`, `name`, `location`, `reason`, `contact_info`, `pades`, `confirm_token` | [penyaku sign](signing.md) |

Three tool-only details: `preview` takes `name` (the signer a token will be bound to), `sign` takes `confirm_token` (the gate's token) and both image tools take `max_ppi` (the oversampling cap, default 600, 0 = never resample). `preview` runs in composite mode (no `--ui`) and returns the composite as an inline image block plus the `output` path.

The sign and preview results carry `imageSizePx` (the pixels embedded), `imagePpi` (effective ppi per axis) and `imageWarnings` (`resampled` / `low-resolution` / `stretched`) — [ADR 0011](../adr/0011-image-resolution.md).

Results are the same JSON documents the CLI prints with `--json`, with `"tool"` instead of `"command"`; failures carry a `hint` on top of `code`/`category`/`message`. A failing tool is a protocol-level error result — it never kills the server process.

## A real session

Captured from one live stdio session (Python `mcp` SDK client), against the repo's test PDF and artwork; token and hashes are from that run. Paths differ on your machine.

**Generate** (`text`, `seed`, `out_dir` mirror the CLI):

```json
{"ok": true, "tool": "generate", "text": "A. Programmer", "style": "english-calligraphy", "seed": 42, "count": 1, "images": [{"path": "/tmp/penyaku-tour/A.-Programmer-english-calligraphy-1639725926.png", "style": "english-calligraphy", "seed": 1639725926, "width": 600, "height": 216, "missingGlyphs": [], "fallbackFonts": [], "usedFonts": ["Great Vibes"]}]}
```

**Preview with a signer name** — the result carries the composite (`output`, plus an inline image block) and the gate's `confirmation`:

```json
{"ok": true, "tool": "preview", "input": "/tmp/penyaku-tour/contract.pdf", "page": 1, "pageCount": 3, "output": "/tmp/penyaku-tour/contract.preview.png", "imageWidth": 1190, "imageHeight": 1684, "pageWidth": 595.0, "pageHeight": 842.0, "x": 72.0, "y": 720.0, "width": 150.0, "height": 50.0, "scale": 2.0, "grid": false, "imageSizePx": [600, 216], "imagePpi": [288.0, 311.0], "imageWarnings": ["stretched"], "confirmation": {"confirmToken": "Jj1TmMSry4piuU7BM-27w1XnOdvuduSl", "expiresInSeconds": 900, "binding": {"signer": "A. Programmer", "sourceSha256": "abd28c8914581ffede25da871e8ed085b057882393d3886cc67bc540108b9a8c", "imageSha256": "b2ce0576ca8bf92e7506fd6f4968c61837a9e4fe742500e5fcb0633ec62c3859", "page": 1, "x": 72.0, "y": 720.0, "width": 150.0, "height": 50.0}}}
```

The token is one-time and bound to the **content** of the document and image (SHA-256), the placement, and the signer name — not to file paths, so a moved file still matches.

**Sign without a token** — refused:

```json
{"ok": false, "tool": "sign", "error": {"code": "CONFIRMATION_REQUIRED", "category": "confirmation", "message": "a visible signature needs a human-approved confirmation token, and none was given", "hint": "call the 'preview' tool with exactly these arguments; show the returned composite picture to a human; then repeat this call with 'confirm_token' set to the preview result's confirmation.confirmToken"}}
```

**Sign with the token** (`confirm_token`; `name` must repeat the preview's signer) — succeeds:

```json
{"ok": true, "tool": "sign", "input": "/tmp/penyaku-tour/contract.pdf", "output": "/tmp/penyaku-tour/contract.signed.pdf", "signatureKind": "image", "visible": true, "page": 1, "pageCount": 3, "imageSizePx": [600, 216], "imagePpi": [288.0, 311.0], "imageWarnings": ["stretched"]}
```

**Reusing the token** — a spent token is refused (`CONFIRMATION_TOKEN_INVALID`); run `preview` again. Presenting a still-valid token for a **different** placement/document/image/signer reports `CONFIRMATION_MISMATCH` and leaves the token valid for what was actually approved:

```json
{"ok": false, "tool": "sign", "error": {"code": "CONFIRMATION_TOKEN_INVALID", "category": "confirmation", "message": "the confirmation token is unknown, expired or already used", "hint": "run 'preview' again and confirm the fresh composite picture"}}
```

`--invisible` certificate signatures (nothing drawn) are **not** gated in v1: there is no placement a human could look at. The design record is [ADR 0010](../adr/0010-mcp-server.md).

## Token lifetime and limits

- `PENYAKU_MCP_TOKEN_TTL_SECONDS` overrides the token lifetime in seconds; default **900**; values `<= 0` fall back to the default.
- At most **128** tokens are pending at once; the oldest is dropped when the limit is reached.
- `confirmation.expiresInSeconds` reports the active TTL with every preview.

## CLI ↔ tool correspondence

| CLI | Tool call |
|---|---|
| `penyaku convert report.docx -o out.pdf` | `convert {"input": "report.docx", "output": "out.pdf"}` |
| `penyaku generate "A. Programmer" --seed 42` | `generate {"text": "A. Programmer", "seed": 42}` |
| `penyaku preview contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50` | `preview {"input": "contract.pdf", "image": "sig.png", "page": 1, "x": 72, "y": 720, "width": 150, "height": 50}` |
| `penyaku sign contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50` | `sign {"input": "contract.pdf", "image": "sig.png", "page": 1, "x": 72, "y": 720, "width": 150, "height": 50, "confirm_token": "…"}` |

## Next steps

- The CLI-side of every verb: [Signing PDFs](signing.md), [Converting documents](converting.md), [Generating artwork](generating-artwork.md), [Previewing a placement](previewing-placement.md).
- Machine-readable exit codes and JSON: [Scripting and CI](scripting-and-ci.md).
- Gate refusals and their codes: [Troubleshooting](troubleshooting.md).
