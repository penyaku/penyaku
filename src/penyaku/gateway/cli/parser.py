"""Command line syntax: the argparse configuration and the usage error it raises.

``argparse`` normally prints to stderr and exits; here it raises
``CliUsageError`` instead so that ``--json`` mode can report usage errors in
the same JSON shape as every other failure.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from penyaku import __version__
from penyaku.config.settings import (
    DEFAULT_CONVERSION_TIMEOUT_SECONDS,
    DEFAULT_PREVIEW_HOST,
    DEFAULT_PREVIEW_PORT,
)
from penyaku.domain.artwork.model.artwork_seed import MAX_SEED
from penyaku.domain.artwork.model.artwork_size import (
    DEFAULT_WIDTH,
    MAX_PADDING,
    MAX_PIXELS,
    MIN_PIXELS,
)
from penyaku.domain.artwork.model.artwork_style import ARTWORK_STYLES, AUTO_STYLE
from penyaku.domain.artwork.model.artwork_text import MAX_TEXT_LENGTH
from penyaku.domain.artwork.model.signature_artwork_request import MAX_COUNT
from penyaku.domain.signing.model.image_resolution import DEFAULT_MAX_PPI
from penyaku.domain.signing.model.render_scale import (
    DEFAULT_RENDER_SCALE,
    MAX_RENDER_SCALE,
)
from penyaku.domain.signing.model.signature_placement import DEFAULT_SIGNATURE_WIDTH

PROGRAM = "penyaku"

COMMANDS = ("sign", "convert", "generate", "preview", "mcp")

COORDINATE_SYSTEM_HELP = """\
coordinates (all commands): pages are 1-based; origin = the top-left of the page as
  displayed (CropBox first, then /Rotate); units are points (1/72 inch), x rightwards,
  y downwards. --x/--y is the rectangle's top-left; --width/--height extend right and
  down (> 0). The rectangle must lie inside the visible page (edges fine); the image is
  stretched to fill it (aspect ratio not kept; drawn upright on rotated/cropped pages).
"""

EXIT_CODES_EPILOG = """\
exit codes:
  0  success
  2  usage error (bad options, unsupported format, placement or output conflicts, bad scale)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (bad PDF/image, credentials, passphrase, rendering, server)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)
"""

SIGN_EPILOG = (
    COORDINATE_SYSTEM_HELP
    + "\n"
    + """\
resolution of --image: ppi = pixels / (points / 72) per axis (pHYs/JFIF ignored); above 600 ppi
  an axis is resampled to it ('resampled'; --max-ppi 0 keeps every pixel), below 72 ppi warns
  low-resolution, aspect off >= 2 percent warns stretched (docs/adr/0011).

json (--json) keys: input, output (absolute paths), signatureKind (image/certificate), visible
  (anything drawn?), page, pageCount, imageSizePx, imagePpi, imageWarnings (--image only).

output: atomic incremental update; INPUT never modified. Encrypted PDFs: ENCRYPTED_PDF_UNSUPPORTED.

"""
    + EXIT_CODES_EPILOG
    + "\n"
    + """\
examples:
  penyaku sign contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50
  penyaku sign contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 --pkcs12 me.p12 --password-file pass.txt
  penyaku sign contract.pdf --invisible --pkcs12 me.p12 --password-file pass.txt
  penyaku sign contract.pdf --cert me.crt --key me.key --password-env PENYAKU_PASSPHRASE
"""
)

PREVIEW_EPILOG = (
    COORDINATE_SYSTEM_HELP
    + "\n"
    + """\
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

"""
    + EXIT_CODES_EPILOG
    + "\n"
    + """\
examples:
  penyaku preview report.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 --grid
  no desktop (agent workflow; the JSON's page, x, y, width, height feed back to sign):
  penyaku preview report.pdf --image sig.png --page 1 --ui --no-open --timeout 600 --json
"""
)

JSON_HELP = (
    'print the result (or the failure) as one JSON object on stdout; envelope: '
    '{"ok": true|false, "command": ..., on failure "error": {"code", "category", "message"}}'
)

MCP_EPILOG = """\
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

""" + COORDINATE_SYSTEM_HELP + "\n" + """\
examples:
  printf '' | penyaku mcp
  claude mcp add penyaku -- penyaku mcp
"""

CONVERT_EPILOG = (
    COORDINATE_SYSTEM_HELP
    + "\n"
    + """\
json (--json) keys: input, output (absolute paths), pages (page count of the PDF).

"""
    + EXIT_CODES_EPILOG
    + "\n"
    + """\
examples:
  penyaku convert report.docx
  penyaku convert report.docx -o report-copy.pdf
  penyaku convert report.docx --timeout 300 --json
"""
)

GENERATE_EPILOG = (
    f"""\
styles (see --list-styles): {", ".join(style.id for style in ARTWORK_STYLES)}
  --style {AUTO_STYLE} picks by the script of the text: Chinese or mixed text uses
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

limits: text 1..{MAX_TEXT_LENGTH} characters, --count 1..{MAX_COUNT}, --seed 0..{MAX_SEED},
  --width/--height {MIN_PIXELS}..{MAX_PIXELS} px (default width {DEFAULT_WIDTH}), --padding 0..{MAX_PADDING} px.

json (--json) keys: text, style, seed, count, images[] (path, style, seed, width, height,
  missingGlyphs, fallbackFonts, usedFonts); with --list-styles: styles[] (id, name,
  description, category, scripts, fonts).

"""
    + EXIT_CODES_EPILOG
    + "\n"
    + """\
examples:
  penyaku generate "Alice" --seed 7
  penyaku generate "Alice" --style chinese-running --count 3
  penyaku generate --list-styles --json
"""
)

TOP_LEVEL_EPILOG = """\
quick start (copy and run: artwork -> PDF -> placement check -> signed copy):
  penyaku generate "Alice" --seed 7
  penyaku convert report.docx
  penyaku preview report.pdf --image Alice-english-calligraphy-*.png --page 1 --x 72 --y 650 --width 160 --height 120 --grid
  penyaku sign report.pdf --image Alice-english-calligraphy-*.png --page 1 --x 72 --y 650 --width 160 --height 120
  no desktop (agent workflow): penyaku preview report.pdf --image sig.png --page 1 --ui --no-open --timeout 600 --json

json (--json): success {"ok": true, "command": ..., ...}; failure {"ok": false, "command": ...,
  "error": {"code", "category", "message"}}. Exit code 0 exactly when "ok" is true.

run "penyaku <command> --help" for a command's options, JSON keys and examples.

""" + EXIT_CODES_EPILOG


class CliUsageError(Exception):
    """A command line mistake: unknown option, bad value, forbidden combination."""

    code = "USAGE_ERROR"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class CliArgumentParser(argparse.ArgumentParser):
    """``argparse`` parser that raises ``CliUsageError`` instead of exiting."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise CliUsageError(message)


def build_parser() -> argparse.ArgumentParser:
    json_option = argparse.ArgumentParser(add_help=False)
    json_option.add_argument(
        "--json", action="store_true", default=argparse.SUPPRESS, help=JSON_HELP
    )

    parser = CliArgumentParser(
        prog=PROGRAM,
        description=(
            "Penyaku: sign PDFs (image or certificate), preview where a signature goes, "
            "convert Office documents to PDF and generate signature artwork. Errors go to "
            "stderr, results to stdout."
        ),
        epilog=TOP_LEVEL_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[json_option],
    )
    parser.add_argument("--version", action="version", version=f"{PROGRAM} {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    sign = commands.add_parser(
        "sign",
        help="sign a PDF with an image, a certificate, or both",
        description=(
            "Write a signed copy of INPUT (never modified). Three ways, at least one\n"
            "(--image may be combined with credentials):\n"
            "  1. --image PATH with the five placement options (all five or none): the picture is drawn.\n"
            "  2. --invisible: certificate signature with nothing drawn (excludes --image/placement).\n"
            "  3. --pkcs12 PATH, or --cert PATH with --key PATH: certificate signature."
        ),
        epilog=SIGN_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[json_option],
    )
    _add_sign_options(sign)

    convert = commands.add_parser(
        "convert",
        help="convert an Office document to PDF with LibreOffice",
        description=(
            "Write INPUT converted to PDF (INPUT itself is never modified). "
            "Supported: .docx .xlsx .pptx .doc .xls .ppt (case-insensitive)."
        ),
        epilog=CONVERT_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[json_option],
    )
    _add_convert_options(convert)

    generate = commands.add_parser(
        "generate",
        help="generate signature artwork (artistic signature pictures) from a name",
        description=(
            "Draw TEXT as a handwritten-looking signature picture: transparent RGBA PNG, "
            "reproducible with --seed, ready for 'penyaku sign --image'."
        ),
        epilog=GENERATE_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[json_option],
    )
    _add_generate_options(generate)

    preview = commands.add_parser(
        "preview",
        help="preview where a signature image lands: a composite picture, or a local page to move it",
        description=(
            "Show page --page of INPUT with --image in the signature rectangle, at --x/--y/--width/--height "
            "(INPUT itself is never modified)."
        ),
        epilog=PREVIEW_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[json_option],
    )
    _add_preview_options(preview)

    commands.add_parser(
        "mcp",
        help="run the MCP server (stdio): the four tools sign, convert, generate, preview",
        description=(
            "Serve the Model Context Protocol on stdio until the client closes the connection. "
            "The tools mirror the CLI verbs and return structured JSON; signing a visible placement "
            "requires a one-time confirmation token that 'preview' mints (the human-approval gate). "
            "Point your MCP host (Claude Desktop, Claude Code, ...) at 'penyaku mcp'."
        ),
        epilog=MCP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    return parser


def _add_sign_options(sign: argparse.ArgumentParser) -> None:
    sign.add_argument("input", metavar="INPUT", help="PDF document to sign")
    sign.add_argument(
        "-o",
        "--output",
        metavar="PATH",
        help="output PDF (default: <INPUT stem>.signed.pdf; not INPUT)",
    )
    placement = sign.add_argument_group("placement", "the rectangle, required with --image")
    placement.add_argument("--page", metavar="N", type=int, help="1-based page number")
    placement.add_argument("--x", metavar="PT", type=float, help="left edge, points from the page's left")
    placement.add_argument("--y", metavar="PT", type=float, help="top edge, points from the page's top")
    placement.add_argument("--width", metavar="PT", type=float, help="rectangle width, points (> 0)")
    placement.add_argument("--height", metavar="PT", type=float, help="rectangle height, points (> 0)")
    placement.add_argument(
        "--image",
        metavar="PATH",
        help="PNG (alpha supported) or JPEG drawn in the rectangle, stretched to fill",
    )
    placement.add_argument(
        "--max-ppi",
        metavar="N",
        type=float,
        default=DEFAULT_MAX_PPI,
        help="resampling cap in ppi (LANCZOS); 0 = never (default: 600)",
    )
    placement.add_argument(
        "--invisible",
        action="store_true",
        help="certificate signature with nothing drawn (excludes --image/placement)",
    )
    credentials = sign.add_argument_group("credentials", "certificate signature: one of two forms")
    credentials.add_argument("--pkcs12", metavar="PATH", help="PKCS#12/PFX file: certificate and private key")
    credentials.add_argument("--cert", metavar="PATH", help="PEM certificate (leaf first, then chain)")
    credentials.add_argument("--key", metavar="PATH", help="PEM private key (encrypted or not)")
    passphrase = sign.add_argument_group("passphrase", "the key's passphrase comes from one of these (exclusive)")
    passphrase.add_argument("--password-file", metavar="PATH", help='read the passphrase from a file ("-" = stdin)')
    passphrase.add_argument(
        "--password-env",
        metavar="VAR",
        help="passphrase from environment variable VAR (unset or empty: PASSPHRASE_MISSING)",
    )
    sign.add_argument("--name", metavar="NAME", help="signer name in the signature dictionary")
    sign.add_argument("--location", metavar="LOCATION", help="signing location")
    sign.add_argument("--reason", metavar="REASON", help="signing reason")
    sign.add_argument("--contact-info", metavar="INFO", help="signer contact info")
    sign.add_argument(
        "--pades",
        action="store_true",
        help="use the PAdES subfilter (default: adbe.pkcs7.detached)",
    )


def _add_convert_options(convert: argparse.ArgumentParser) -> None:
    convert.add_argument("input", metavar="INPUT", help="Office document: .docx .xlsx .pptx .doc .xls .ppt")
    convert.add_argument(
        "-o", "--output", metavar="PATH", help="output PDF (default: <INPUT stem>.pdf next to INPUT)"
    )
    convert.add_argument(
        "--soffice",
        metavar="PATH",
        help="LibreOffice executable (default: $PENYAKU_SOFFICE, then soffice/libreoffice on PATH "
        "and the usual installation locations)",
    )
    convert.add_argument(
        "--timeout",
        metavar="SECONDS",
        type=float,
        default=DEFAULT_CONVERSION_TIMEOUT_SECONDS,
        help="seconds to tolerate LibreOffice before killing it (> 0; default: %(default)s)",
    )


def _add_generate_options(generate: argparse.ArgumentParser) -> None:
    generate.add_argument(
        "text",
        metavar="TEXT",
        nargs="?",
        help=f"name or short text to draw (1-{MAX_TEXT_LENGTH} characters: CJK, Latin, digits, punctuation)",
    )
    generate.add_argument(
        "--list-styles",
        action="store_true",
        help="list the built-in styles (id, name, category, scripts, fonts) and exit",
    )
    generate.add_argument(
        "--style",
        metavar="STYLE",
        default=AUTO_STYLE,
        help=f"style id or {AUTO_STYLE} (default: chosen by the text's script)",
    )
    generate.add_argument(
        "--count", metavar="N", type=int, default=1, help=f"number of candidates, 1-{MAX_COUNT} (default 1)"
    )
    generate.add_argument(
        "--seed",
        metavar="N",
        type=int,
        help=f"base seed, 0-{MAX_SEED}; the same seed reproduces the same picture (random when omitted)",
    )
    generate.add_argument(
        "--out-dir", metavar="DIR", default=".", help="existing directory for the PNG files (default: current directory)"
    )
    generate.add_argument(
        "--width",
        metavar="PX",
        type=int,
        help=f"picture width in pixels, {MIN_PIXELS}-{MAX_PIXELS} (default {DEFAULT_WIDTH}); height follows the ink",
    )
    generate.add_argument(
        "--height",
        metavar="PX",
        type=int,
        help=f"picture height in pixels, {MIN_PIXELS}-{MAX_PIXELS}; with --width the ink is fitted inside the box",
    )
    generate.add_argument(
        "--ink", metavar="COLOR", help="ink colour #RGB, #RRGGBB or #RRGGBBAA (default #111111)"
    )
    generate.add_argument(
        "--background",
        metavar="COLOR",
        help="background colour (same forms) or 'transparent' (default transparent)",
    )
    generate.add_argument(
        "--font",
        metavar="PATH",
        action="append",
        help="user font (TTF/OTF/TTC) tried before the style's fonts; repeat to build a fallback chain",
    )
    generate.add_argument(
        "--padding",
        metavar="PX",
        type=int,
        help="margin around the ink in pixels (default about 7.5%% of the ink height)",
    )


def _add_preview_options(preview: argparse.ArgumentParser) -> None:
    preview.add_argument("input", metavar="INPUT", help="PDF document to preview (never modified)")
    preview.add_argument(
        "-o",
        "--output",
        metavar="PATH",
        help="output PNG of the composite (default: <INPUT stem>.preview.png); not with --ui",
    )
    preview.add_argument(
        "--image",
        metavar="PATH",
        required=True,
        help="PNG (transparency supported) or JPEG, stretched to fill the rectangle",
    )
    preview.add_argument(
        "--scale",
        metavar="N",
        type=float,
        default=DEFAULT_RENDER_SCALE,
        help=f"pixels per point, > 0, at most {MAX_RENDER_SCALE:g} (default: %(default)s = 144 dpi)",
    )
    preview.add_argument(
        "--grid",
        action="store_true",
        help="overlay a coordinate grid labelled in points and the rectangle outline",
    )
    preview.add_argument(
        "--max-ppi",
        metavar="N",
        type=float,
        default=DEFAULT_MAX_PPI,
        help="resampling cap in ppi (LANCZOS); 0 = never (default: 600)",
    )
    preview.add_argument(
        "--ui",
        action="store_true",
        help="interactive mode: a local web page to move the signature, not a composite picture",
    )
    placement = preview.add_argument_group(
        "placement", "signature rectangle: required without --ui, the starting rectangle with it"
    )
    placement.add_argument("--page", metavar="N", type=int, required=True, help="1-based page number to show")
    placement.add_argument(
        "--x", metavar="PT", type=float, help="left edge, points from the page's left (default --ui: centred)"
    )
    placement.add_argument(
        "--y", metavar="PT", type=float, help="top edge, points from the page's top (default --ui: centred)"
    )
    placement.add_argument(
        "--width",
        metavar="PT",
        type=float,
        help=f"rectangle width in points (> 0; default --ui: {DEFAULT_SIGNATURE_WIDTH:g}, shrunk to fit)",
    )
    placement.add_argument(
        "--height",
        metavar="PT",
        type=float,
        help="rectangle height in points (> 0; default --ui: --width times the image's aspect)",
    )
    ui = preview.add_argument_group("ui", "interactive mode (--ui)")
    ui.add_argument(
        "--host",
        metavar="ADDR",
        default=DEFAULT_PREVIEW_HOST,
        help="address to serve the page on (default: %(default)s; other addresses need a URL token)",
    )
    ui.add_argument(
        "--port",
        metavar="N",
        type=int,
        default=DEFAULT_PREVIEW_PORT,
        help="TCP port to serve the page on (default: a free port chosen by the OS)",
    )
    ui.add_argument(
        "--timeout",
        metavar="SECONDS",
        type=float,
        help="seconds to wait for the position to be confirmed or cancelled (> 0; default: none)",
    )
    ui.add_argument(
        "--no-open",
        action="store_const",
        const=True,
        default=None,
        help="do not open the page in a browser; just print the URL",
    )


def parse_arguments(argv: Sequence[str]) -> argparse.Namespace:
    return build_parser().parse_args(list(argv))
