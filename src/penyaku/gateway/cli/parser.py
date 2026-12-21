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
from penyaku.domain.signing.model.render_scale import (
    DEFAULT_RENDER_SCALE,
    MAX_RENDER_SCALE,
)
from penyaku.domain.signing.model.signature_placement import DEFAULT_SIGNATURE_WIDTH

PROGRAM = "penyaku"

COMMANDS = ("sign", "convert", "generate", "preview", "mcp")

COORDINATE_SYSTEM_HELP = """\
coordinate system (the same for every tool in this product):
  page numbers are 1-based: --page 1 is the first page.
  the origin is the top-left corner of the page as it is displayed: the CropBox
  is applied first, then the page /Rotate.
  units are points (1 pt = 1/72 inch); x grows to the right, y grows downwards.
  --x/--y is the top-left corner of the signature rectangle; --width/--height extend
  right and down and must be > 0.
  the rectangle must lie entirely inside the visible page (touching the edge is fine).
  the image is stretched to fill the rectangle; the aspect ratio is not kept
  (the caller computes it).
  on rotated or cropped pages the image is still drawn upright at the requested
  visual position.
"""

EXIT_CODES_EPILOG = """\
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
"""

SIGN_EPILOG = COORDINATE_SYSTEM_HELP + "\n" + """\
passphrase sources (the passphrase never appears on the command line):
  --password-file PATH  read it from a file ("-" reads stdin); one trailing newline is removed
  --password-env VAR    read it from the environment variable VAR (unset or empty fails with
                        PASSPHRASE_MISSING)
  neither                prompt on the terminal if the key needs a passphrase and stdin is a
                        TTY; otherwise fail with PASSPHRASE_MISSING

output:
  the signed copy is written atomically as an incremental update; INPUT is never
  modified and the original bytes are the prefix of the output. Encrypted PDFs are
  rejected (ENCRYPTED_PDF_UNSUPPORTED).

""" + EXIT_CODES_EPILOG

PREVIEW_EPILOG = COORDINATE_SYSTEM_HELP + "\n" + """\
how the composite is made (the default mode):
  the signature image is stamped onto a temporary copy of INPUT exactly as
  'penyaku sign --image' stamps it (same placement rules, CropBox and /Rotate
  applied, stretched to fill the rectangle) and that page is rendered as a
  viewer displays it, --scale pixels per point: the picture shows what sign
  will produce. INPUT is never modified; the PNG is written atomically.

interactive mode (--ui):
  serves one self-contained page on a local web server (standard library
  only, no network request) and blocks until the position is confirmed or
  cancelled. The URL is printed on stderr, one line, even with --json. The
  page shows the rendered page with the signature as a draggable element:
  drag it with mouse or touch, nudge it with the arrow keys (1 pt, Shift 10
  pt), resize it by its bottom-right corner (aspect ratio kept); x, y, width
  and height in points are shown live.
  confirm: the rectangle is checked with the rule of sign (entirely on the
           visible page) and printed on stdout, as arguments for
           'penyaku sign --image' or as JSON with --json.
  cancel:  nothing is placed; exit code 130 (Ctrl-C does the same).
  --timeout ends the wait with PREVIEW_TIMEOUT; otherwise the CLI waits as
  long as it takes. A browser is opened when a desktop is available
  (--no-open skips it; not finding one is not an error, the URL is printed).
  security: bound to 127.0.0.1 by default. With any other --host the URL
  carries a random token generated for this run and requests without it are
  refused (403).

""" + EXIT_CODES_EPILOG

JSON_HELP = "print the result (or the failure) as a single JSON object on stdout"

MCP_EPILOG = """\
tools (the names mirror the CLI verbs): sign, convert, generate, preview
  every tool argument mirrors a penyaku CLI option; results and failures are single
  JSON documents on the tool result (stable fields, error code + message + hint).
  human-approval gate: a visible signature needs a one-time confirmation token that
  'preview' mints for the previewed placement (per signer; expires); 'sign' refuses
  a visible placement without it.
  configuration (Claude Desktop / Claude Code): run the command 'penyaku mcp',
  transport stdio. See README.md.

""" + COORDINATE_SYSTEM_HELP + "\n" + EXIT_CODES_EPILOG

GENERATE_EPILOG = f"""\
styles (see --list-styles): {", ".join(style.id for style in ARTWORK_STYLES)}
  --style {AUTO_STYLE} picks by the script of the text: Chinese or mixed text uses
  chinese-running, pure Latin/digit text uses english-calligraphy.

output:
  PNG files with an alpha channel (transparent background unless --background is given),
  named <text-slug>-<style>-<seed>.png in --out-dir; written atomically. With --count N
  one file per candidate, each drawn with its own seed derived from the base seed.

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
        epilog=EXIT_CODES_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[json_option],
    )
    parser.add_argument("--version", action="version", version=f"{PROGRAM} {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    sign = commands.add_parser(
        "sign",
        help="sign a PDF with an image, a certificate, or both",
        description="Write a signed copy of INPUT (INPUT itself is never modified).",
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
        epilog=EXIT_CODES_EPILOG,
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
        help="output PDF (default: <INPUT stem>.signed.pdf next to INPUT); must not be INPUT",
    )
    placement = sign.add_argument_group("placement", "signature rectangle, required with --image")
    placement.add_argument("--page", metavar="N", type=int, help="1-based page number")
    placement.add_argument("--x", metavar="PT", type=float, help="left edge, points from the visible page's left")
    placement.add_argument("--y", metavar="PT", type=float, help="top edge, points from the visible page's top")
    placement.add_argument("--width", metavar="PT", type=float, help="rectangle width in points (> 0)")
    placement.add_argument("--height", metavar="PT", type=float, help="rectangle height in points (> 0)")
    placement.add_argument(
        "--image",
        metavar="PATH",
        help="PNG (transparency supported) or JPEG drawn in the rectangle, stretched to fill it",
    )
    placement.add_argument(
        "--invisible",
        action="store_true",
        help="certificate signature with nothing drawn; excludes --image and the placement options",
    )
    credentials = sign.add_argument_group("credentials", "certificate signature: one of the two forms")
    credentials.add_argument("--pkcs12", metavar="PATH", help="PKCS#12/PFX file with certificate and private key")
    credentials.add_argument("--cert", metavar="PATH", help="PEM certificate (leaf first, then the chain)")
    credentials.add_argument("--key", metavar="PATH", help="PEM private key, encrypted or not")
    passphrase = sign.add_argument_group("passphrase", "where the private key's passphrase comes from (mutually exclusive)")
    passphrase.add_argument("--password-file", metavar="PATH", help='read the passphrase from a file ("-" = stdin)')
    passphrase.add_argument(
        "--password-env",
        metavar="VAR",
        help="read the passphrase from environment variable VAR (unset or empty: PASSPHRASE_MISSING)",
    )
    sign.add_argument("--name", metavar="NAME", help="signer name written into the signature dictionary")
    sign.add_argument("--location", metavar="LOCATION", help="signing location")
    sign.add_argument("--reason", metavar="REASON", help="signing reason")
    sign.add_argument("--contact-info", metavar="INFO", help="signer contact information")
    sign.add_argument(
        "--pades",
        action="store_true",
        help="use the PAdES subfilter ETSI.CAdES.detached (default: adbe.pkcs7.detached)",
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
    preview.add_argument("input", metavar="INPUT", help="PDF document to preview (INPUT itself is never modified)")
    preview.add_argument(
        "-o",
        "--output",
        metavar="PATH",
        help="output PNG of the composite (default: <INPUT stem>.preview.png next to INPUT); "
        "must not be INPUT or --image; not with --ui",
    )
    preview.add_argument(
        "--image",
        metavar="PATH",
        required=True,
        help="PNG (transparency supported) or JPEG drawn in the rectangle, stretched to fill it",
    )
    preview.add_argument(
        "--scale",
        metavar="N",
        type=float,
        default=DEFAULT_RENDER_SCALE,
        help=f"pixels per point, > 0 and at most {MAX_RENDER_SCALE:g} (default: %(default)s = 144 dpi, "
        "an A4 page becomes 1190 x 1684 px)",
    )
    preview.add_argument(
        "--grid",
        action="store_true",
        help="overlay a light coordinate grid labelled in points and the outline of the rectangle",
    )
    preview.add_argument(
        "--ui",
        action="store_true",
        help="interactive mode: a local web page to move the signature, instead of writing the composite",
    )
    placement = preview.add_argument_group(
        "placement", "signature rectangle: required without --ui, the starting rectangle with it"
    )
    placement.add_argument("--page", metavar="N", type=int, required=True, help="1-based page number to show")
    placement.add_argument(
        "--x", metavar="PT", type=float, help="left edge, points from the visible page's left (default with --ui: centred)"
    )
    placement.add_argument(
        "--y", metavar="PT", type=float, help="top edge, points from the visible page's top (default with --ui: centred)"
    )
    placement.add_argument(
        "--width",
        metavar="PT",
        type=float,
        help=f"rectangle width in points (> 0; default with --ui: {DEFAULT_SIGNATURE_WIDTH:g}, shrunk to fit the page)",
    )
    placement.add_argument(
        "--height",
        metavar="PT",
        type=float,
        help="rectangle height in points (> 0; default with --ui: --width times the image's height/width)",
    )
    ui = preview.add_argument_group("ui", "interactive mode (--ui)")
    ui.add_argument(
        "--host",
        metavar="ADDR",
        default=DEFAULT_PREVIEW_HOST,
        help="address to serve the page on (default: %(default)s; any other address requires a token in the URL)",
    )
    ui.add_argument(
        "--port",
        metavar="N",
        type=int,
        default=DEFAULT_PREVIEW_PORT,
        help="TCP port to serve the page on (default: a free port chosen by the operating system)",
    )
    ui.add_argument(
        "--timeout",
        metavar="SECONDS",
        type=float,
        help="seconds to wait for the position to be confirmed or cancelled (> 0; default: no limit)",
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
