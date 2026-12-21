# Previewing a placement

Goal: with `penyaku preview`, see exactly where a signature will land before signing — as a rendered composite picture, or by moving it on a local interactive page — and learn the headless recipe agents use. All commands were run on the current `feat/mcp-server` tree against the repo's 3-page test PDF.

Setup (from [Getting started](getting-started.md)):

```console
$ mkdir -p /tmp/penyaku-tour && cd /tmp/penyaku-tour
$ cp <repo>/tests/fixtures/pdf/three-pages-a4.pdf contract.pdf
$ uv run penyaku generate "A. Programmer" --seed 42
/tmp/penyaku-tour/A.-Programmer-english-calligraphy-1639725926.png
generated 1 signature picture(s) for 'A. Programmer' in style english-calligraphy (base seed 42) -> /tmp/penyaku-tour
```

## The contract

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

## Composite mode: the picture that predicts `sign`

The image is stamped onto a temporary copy of the PDF exactly as `penyaku sign --image` will stamp it, then that page is rendered at `--scale` pixels per point — the picture **is** what sign will produce:

```console
$ uv run penyaku preview contract.pdf --image A.-Programmer-english-calligraphy-1639725926.png \
    --page 2 --x 72 --y 720 --width 150 --height 50 --grid --scale 3 -o page2.png
/tmp/penyaku-tour/page2.png
preview of the image signature on page 2 of 3, (x=72, y=720, width=150, height=50 pt) -> /tmp/penyaku-tour/page2.png
```

- `--grid` overlays a coordinate grid labelled in points plus the rectangle outline — the fastest way to read off a good `--x/--y`.
- `--scale` trades file size for detail (2 px/pt = 144 dpi default; 8 is the max).
- Without `-o` the composite is `<INPUT stem>.preview.png`; the output must not be the input or the image.
- With `--json` the stdout line becomes one object (keys: `input`, `page`, `pageCount`, `output`, `imageWidth`, `imageHeight`, `pageWidth`, `pageHeight`, `x`, `y`, `width`, `height`, `scale`, `grid`, plus `imageSizePx`, `imagePpi` and `imageWarnings` for the signature image — [ADR 0011](../adr/0011-image-resolution.md)).

Out-of-bounds rectangles are rejected before anything is rendered (exit 2):

```console
$ uv run penyaku preview contract.pdf --image A.-Programmer-english-calligraphy-1639725926.png \
    --page 1 --x 500 --y 1100 --width 150 --height 50
penyaku preview: error: signature rectangle (x=500, y=1100, width=150, height=50 pt) is outside the visible page 1 (595 x 842 pt, rotation 0): right edge 650 pt exceeds the visible width 595 pt
(run "penyaku preview --help" for usage)
```

(`--scale 99` fails the same way: "scale must be a number of pixels per point > 0 and at most 8".)

## Interactive mode: move it on a local page

`--ui` serves one self-contained page on a local web server (standard library only, no network requests) and blocks until a human confirms or cancels. On the page the signature is draggable (mouse, touch, arrow keys: 1 pt, Shift for 10 pt) and resizable at its bottom-right corner (aspect ratio kept); x, y, width and height are shown live in points.

```console
$ uv run penyaku preview contract.pdf --image A.-Programmer-english-calligraphy-1639725926.png --page 1 --ui
http://127.0.0.1:39145/
```

(The URL goes to stderr; a browser opens automatically when a desktop is available. `--port N` fixes the port instead of a free one.)

- **Confirm** → the rectangle is checked with the rule of `sign` and printed on stdout as ready-to-paste arguments for `penyaku sign --image` (with `--json`: one JSON object instead).
- **Cancel** (or Ctrl-C) → exit code 130, nothing placed.
- **Defaults with `--ui`**: omitting `--x/--y` centres the signature; `--width` defaults to 150 pt (shrunk to fit the page); `--height` defaults to the image's aspect ratio. Without `--ui` the four placement options are required.
- `--timeout SECONDS` ends the wait with `PREVIEW_TIMEOUT` (exit 5); without it the CLI waits as long as it takes.

A real run where nobody confirms (timeout, JSON mode) — note the URL on stderr and the failure JSON on stdout:

```console
$ uv run penyaku preview contract.pdf --image A.-Programmer-english-calligraphy-1639725926.png \
    --page 1 --ui --no-open --timeout 3 --json
http://127.0.0.1:42777/
{"ok": false, "command": "preview", "error": {"code": "PREVIEW_TIMEOUT", "category": "signing", "message": "the position was neither confirmed nor cancelled within 3 s"}}
```

## The headless recipe for agents

No desktop, no human at the machine right now? Serve the page, print the URL, and hand the URL to the person; when they confirm, the JSON's placement is exactly what `sign` consumes:

```console
$ uv run penyaku preview contract.pdf --image A.-Programmer-english-calligraphy-1639725926.png \
    --page 1 --ui --no-open --timeout 600 --json
http://127.0.0.1:39145/
… waits for the person; then on stdout:
{"ok": true, "command": "preview", "input": "/tmp/penyaku-tour/contract.pdf", "page": 1, "pageCount": 3, "x": 84.0, "y": 702.5, "width": 150.0, "height": 54.2}
```

(The `"… waits for the person"` line is prose, not output; the success JSON's field names here mirror the tool's documented schema — `x`, `y`, `width`, `height`, `page`, `pageCount`, `input`. On a real confirmation, stdout carries exactly that object and nothing else, and stderr carries the status line.)

The mapping is one-to-one:

| preview `--ui` result field | sign option |
|---|---|
| `page` | `--page` |
| `x` | `--x` |
| `y` | `--y` |
| `width` | `--width` |
| `height` | `--height` |

so the follow-up is:

```console
$ uv run penyaku sign contract.pdf --image A.-Programmer-english-calligraphy-1639725926.png \
    --page 1 --x 84 --y 702.5 --width 150 --height 54.2
```

Without `--json`, a confirmed `--ui` run prints that argument line directly on stdout, ready to paste after `--image`:

```console
$ uv run penyaku preview contract.pdf --image sig.png --page 1 --ui
http://127.0.0.1:39145/
--page 1 --x 84 --y 702.5 --width 150 --height 54.2
```

(The two confirmation outputs above illustrate the documented shape of a human-confirmed run; the timeout runs earlier in this page are unedited.)

## Non-loopback hosts: the per-run URL token

`--ui` serves `127.0.0.1` by default. Any other `--host` (e.g. to reach the page from another machine or container) mints a random token for this run and puts it in the URL; requests without it are refused:

```console
$ uv run penyaku preview contract.pdf --image A.-Programmer-english-calligraphy-1639725926.png \
    --page 1 --ui --no-open --timeout 20 --host 0.0.0.0 --port 47911
http://localhost:47911/?token=zz4uLILYJ_pu4QPBxe9w2EcyP90SSxCY
remote access: replace the host part of this URL with an address that reaches this machine; the token is what protects the page
```

Real HTTP behaviour of that run (token from the printed URL):

```console
$ curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:47911/
403
$ curl -s -o /dev/null -w "%{http_code}\n" "http://127.0.0.1:47911/?token=zz4uLILYJ_pu4QPBxe9w2EcyP90SSxCY"
200
```

Current version does not support: HTTPS on the preview server (it is plain HTTP on localhost / token-protected other hosts), more than one signature per `--ui` session, or editing the document from the page.

## Next steps

- Feed the confirmed rectangle into [Signing PDFs](signing.md).
- Let an agent drive the same flow over MCP: [Running the MCP server](mcp-server.md).
