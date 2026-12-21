"""End-to-end preview: the composite is what sign produces (checked against poppler), and the interactive page."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from io import BytesIO

import pytest
from PIL import Image

from tests.conftest import render_page
from tests.support.pixels import bbox_of, region_is_color

pytestmark = pytest.mark.e2e

BLUE = (0, 0, 220)
GREEN = (0, 200, 0)
WHITE = (255, 255, 255)
TOP_BOTTOM = "signature-top-bottom.png"
SCALE = 2
# (fixture, page, -cropbox, displayed size in pt, rectangle origin): the cases tests/e2e/test_sign_e2e.py checks for sign
PLACEMENTS = [
    ("three-pages-a4.pdf", 2, False, (595, 842), (100, 100)),
    ("rotated-270-inherited.pdf", 1, False, (842, 595), (100, 50)),
    ("rotated-90-cropbox.pdf", 1, True, (500, 400), (150, 60)),
    ("cropbox-offset.pdf", 1, True, (400, 500), (50, 60)),
]


def rectangle(page, x, y, width=200, height=100) -> list[str]:
    return ["--page", str(page), "--x", str(x), "--y", str(y), "--width", str(width), "--height", str(height)]


def sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(image: Image.Image) -> Image.Image:
    return image.convert("RGB")


def load_file(path) -> Image.Image:
    with Image.open(path) as image:
        return load(image)


def within(actual, expected, tolerance) -> bool:
    return actual is not None and all(abs(a - e) <= tolerance for a, e in zip(actual, expected, strict=True))


def region_difference(first: Image.Image, second: Image.Image) -> tuple[int, float, float]:
    """(largest channel difference, mean channel difference, share of channel values differing by more than 24)."""
    assert first.size == second.size
    differences = [abs(a - b) for a, b in zip(first.tobytes(), second.tobytes(), strict=True)]
    return max(differences), sum(differences) / len(differences), sum(d > 24 for d in differences) / len(differences)


# --- the composite: what sign produces, at the pixels -----------------------------------------------------


@pytest.mark.parametrize(("fixture", "page", "cropbox", "size", "origin"), PLACEMENTS)
def test_composite_shows_exactly_what_sign_produces_on_rotated_and_cropped_pages(run_cli, pdf_fixtures, image_fixtures, tmp_path, fixture, page, cropbox, size, origin):
    source, image = pdf_fixtures / fixture, image_fixtures / TOP_BOTTOM
    x, y = origin
    before = sha256(source)
    preview, signed = tmp_path / "preview.png", tmp_path / "signed.pdf"
    result = run_cli("preview", source, "--image", image, *rectangle(page, x, y), "-o", preview, "--json")
    assert result.exit_code == 0, result.stderr
    document = json.loads(result.stdout)
    assert (document["pageWidth"], document["pageHeight"]) == (size[0], size[1])
    assert (document["imageWidth"], document["imageHeight"]) == (size[0] * SCALE, size[1] * SCALE)
    assert (document["x"], document["y"], document["width"], document["height"]) == (x, y, 200, 100)
    assert run_cli("sign", source, "--image", image, *rectangle(page, x, y), "-o", signed).exit_code == 0
    assert sha256(source) == before

    composite, signed_page = load_file(preview), render_page(signed, page, cropbox=cropbox, dpi=SCALE * 72)
    assert composite.size == signed_page.size == (size[0] * SCALE, size[1] * SCALE)
    for picture in (composite, signed_page):
        assert within(bbox_of(picture, BLUE), (2 * x, 2 * y, 2 * x + 399, 2 * y + 98), 1)
        assert within(bbox_of(picture, GREEN), (2 * x, 2 * y + 101, 2 * x + 399, 2 * y + 199), 1)
        assert picture.getpixel((2 * x + 200, 2 * y + 50)) == BLUE and picture.getpixel((2 * x + 200, 2 * y + 150)) == GREEN
    # The signature rectangle pixel for pixel: PDFium (the preview) against poppler's rendering of the signed PDF.
    box = (2 * x, 2 * y, 2 * (x + 200), 2 * (y + 100))
    largest, mean, share = region_difference(composite.crop(box), signed_page.crop(box))
    assert mean < 1.0 and share < 0.02, (largest, mean, share)
    # A margin strip of the page outside the rectangle is the same page in both renderings.
    margin = (0, 0, 2 * (x - 20), 2 * (y + 100))
    largest, mean, share = region_difference(composite.crop(margin), signed_page.crop(margin))
    assert mean < 1.0 and share < 0.02, (largest, mean, share)


def test_composite_reports_resampled_like_sign(run_cli, pdf_fixtures, tmp_path):
    """The preview's resolution fields describe the same preparation the stamp does."""
    source = tmp_path / "contract.pdf"
    source.write_bytes((pdf_fixtures / "three-pages-a4.pdf").read_bytes())
    image = tmp_path / "huge.png"
    Image.new("RGB", (6000, 2000), (0, 200, 0)).save(image)
    output = tmp_path / "preview.png"
    document = json.loads(run_cli("preview", source, "--image", image, *rectangle(1, 100, 100), "-o", output, "--json").stdout)
    assert document["imageSizePx"] == [1667, 556]
    assert document["imagePpi"] == [600.1, 400.3]
    assert document["imageWarnings"] == ["resampled", "stretched"]
    signed = tmp_path / "signed.pdf"
    sign_document = json.loads(run_cli("sign", source, "--image", image, *rectangle(1, 100, 100), "-o", signed, "--json").stdout)
    assert (sign_document["imageSizePx"], sign_document["imagePpi"], sign_document["imageWarnings"]) == (
        document["imageSizePx"], document["imagePpi"], document["imageWarnings"],
    )


@pytest.mark.parametrize("mode", ["rgb", "1-bit", "alpha-source"])
def test_composite_of_a_pillow_generated_pdf(run_cli, image_fixtures, tmp_path, mode):
    """Pillow-written PDFs (65536 free-list head, ADR 0009) preview through the same stamping path."""
    from tests.support.pdf_sources import make_pillow_pdf, pillow_page_size

    source = make_pillow_pdf(tmp_path / "pillow.pdf", mode)
    width, height = pillow_page_size(mode)
    preview, signed = tmp_path / "preview.png", tmp_path / "signed.pdf"
    arguments = ["--image", image_fixtures / TOP_BOTTOM, *rectangle(1, 100, 700, 150, 60), "-o", preview, "--json"]
    result = run_cli("preview", source, *arguments)
    assert result.exit_code == 0, result.stderr
    document = json.loads(result.stdout)
    assert (document["pageWidth"], document["pageHeight"]) == (width, height)
    assert (document["imageWidth"], document["imageHeight"]) == (width * SCALE, height * SCALE)
    assert run_cli("sign", source, "--image", image_fixtures / TOP_BOTTOM, *rectangle(1, 100, 700, 150, 60), "-o", signed).exit_code == 0
    composite, signed_page = load_file(preview), render_page(signed, 1, dpi=SCALE * 72)
    assert composite.size == signed_page.size == (width * SCALE, height * SCALE)
    box = (2 * 100, 2 * 700, 2 * 250, 2 * 760)
    largest, mean, share = region_difference(composite.crop(box), signed_page.crop(box))
    assert mean < 1.0 and share < 0.02, (largest, mean, share)


def test_composite_of_a_jpeg_signature(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    preview, signed = tmp_path / "preview.png", tmp_path / "signed.pdf"
    arguments = ["--image", image_fixtures / "signature-red.jpg", *rectangle(1, 300, 400, 120, 60)]
    assert run_cli("preview", pdf_fixtures / "three-pages-a4.pdf", *arguments, "-o", preview).exit_code == 0
    assert run_cli("sign", pdf_fixtures / "three-pages-a4.pdf", *arguments, "-o", signed).exit_code == 0
    composite, signed_page = load_file(preview), render_page(signed, 1, dpi=SCALE * 72)
    for picture in (composite, signed_page):
        assert within(bbox_of(picture, (220, 0, 0), tolerance=16), (600, 800, 839, 919), 1)
        assert region_is_color(picture, (610, 810, 830, 910), (220, 0, 0), tolerance=16)
    largest, mean, share = region_difference(composite.crop((600, 800, 840, 920)), signed_page.crop((600, 800, 840, 920)))
    assert mean < 2.0 and share < 0.05, (largest, mean, share)


@pytest.mark.parametrize(("scale", "size"), [("1", (595, 842)), (None, (1190, 1684)), ("1.5", (893, 1263)), ("0.5", (298, 421))])
def test_composite_pixel_size_is_the_page_size_times_the_scale(run_cli, pdf_fixtures, image_fixtures, tmp_path, scale, size):
    output = tmp_path / "preview.png"
    arguments = ["preview", pdf_fixtures / "three-pages-a4.pdf", "--image", image_fixtures / TOP_BOTTOM, *rectangle(1, 100, 100), "-o", output, "--json"]
    result = run_cli(*arguments, *(["--scale", scale] if scale else []))
    assert result.exit_code == 0, result.stderr
    document = json.loads(result.stdout)
    assert (document["imageWidth"], document["imageHeight"]) == size
    assert document["scale"] == float(scale or 2)
    assert load_file(output).size == size


def test_composite_default_output_streams_grid_and_json(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    source = tmp_path / "contract.pdf"
    source.write_bytes((pdf_fixtures / "three-pages-a4.pdf").read_bytes())
    output = tmp_path / "contract.preview.png"
    result = run_cli("preview", source, "--image", image_fixtures / "signature-transparent.png", *rectangle(2, 100, 100), "--grid")
    assert result.exit_code == 0, result.stderr
    assert result.stdout == f"{output}\n"
    assert result.stderr == f"preview of the image signature on page 2 of 3, (x=100, y=100, width=200, height=100 pt) -> {output}\n"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["contract.pdf", "contract.preview.png"]
    document = json.loads(run_cli("preview", source, "--image", image_fixtures / "signature-transparent.png", *rectangle(2, 100, 100), "-o", output, "--grid", "--json").stdout)
    assert set(document) == {
        "ok", "command", "input", "page", "pageCount", "output", "imageWidth", "imageHeight",
        "pageWidth", "pageHeight", "x", "y", "width", "height", "scale", "grid",
        "imageSizePx", "imagePpi", "imageWarnings",
    }
    assert (document["ok"], document["command"], document["input"], document["output"], document["pageCount"], document["grid"]) == (
        True, "preview", str(source), str(output), 3, True,
    )
    composite = load_file(output)
    # The opaque centre of the 200 x 100 picture (pixels 40..160 x 20..80) fills 80 x 60 pt of the rectangle.
    assert within(bbox_of(composite, GREEN), (2 * 140, 2 * 120, 2 * 261 - 1, 2 * 181 - 1), 1)
    # --grid drew a light line every 50 pt (100 px) and labelled it in points; the line is not the paper colour.
    for line in (100, 200, 500):
        assert composite.getpixel((2 * line, 1430)) != WHITE and composite.getpixel((2 * line + 1, 1430)) == WHITE
        assert composite.getpixel((1130, 2 * line)) != WHITE and composite.getpixel((1130, 2 * line + 1)) == WHITE
    plain = tmp_path / "plain.png"
    arguments = ["preview", source, "--image", image_fixtures / "signature-transparent.png", *rectangle(2, 100, 100), "-o", plain]
    assert run_cli(*arguments).exit_code == 0
    assert load_file(plain).getpixel((200, 1430)) == WHITE  # without --grid there is no line
    assert json.loads(run_cli(*arguments, "--json").stdout)["grid"] is False


@pytest.mark.parametrize(
    ("arguments", "code", "exit_code"),
    [
        (["--image", "red", *rectangle(4, 0, 0, 10, 10)], "PAGE_OUT_OF_RANGE", 2),
        (["--image", "red", *rectangle(0, 0, 0, 10, 10)], "INVALID_PLACEMENT", 2),
        (["--image", "red", *rectangle(1, 500, 800, 200, 100)], "PLACEMENT_OUT_OF_BOUNDS", 2),
        (["--image", "broken", *rectangle(1, 0, 0, 10, 10)], "INVALID_IMAGE", 5),
        (["--image", "missing.png", *rectangle(1, 0, 0, 10, 10)], "INPUT_NOT_FOUND", 3),
        (["--image", "red", *rectangle(1, 0, 0, 10, 10), "--scale", "0"], "INVALID_SCALE", 2),
        (["--image", "red", *rectangle(1, 0, 0, 10, 10), "--scale", "-2"], "INVALID_SCALE", 2),
        (["--image", "red", *rectangle(1, 0, 0, 10, 10), "--scale", "nan"], "INVALID_SCALE", 2),
        (["--image", "red", *rectangle(1, 0, 0, 10, 10), "--scale", "9"], "INVALID_SCALE", 2),
        (["--image", "red", *rectangle(1, 0, 0, 10, 10), "--scale", "abc"], "USAGE_ERROR", 2),
        (["--image", "red", "--page", "1", "--y", "0", "--width", "10", "--height", "10"], "USAGE_ERROR", 2),
        (["--image", "red", "--x", "10", "--y", "10", "--width", "10", "--height", "10"], "USAGE_ERROR", 2),
        (["--image", "red", "--page", "1", "--x", "10", "--y", "10", "--height", "10"], "USAGE_ERROR", 2),
        (["--image", "red", *rectangle(1, 0, 0, 10, 10), "--host", "0.0.0.0"], "USAGE_ERROR", 2),
        (["--image", "red", *rectangle(1, 0, 0, 10, 10), "--port", "8080"], "USAGE_ERROR", 2),
        (["--image", "red", *rectangle(1, 0, 0, 10, 10), "--timeout", "30"], "USAGE_ERROR", 2),
        (["--image", "red", *rectangle(1, 0, 0, 10, 10), "--no-open"], "USAGE_ERROR", 2),
        (["--image", "red", "--ui", "--grid", "--no-open", *rectangle(1, 0, 0, 10, 10)], "USAGE_ERROR", 2),
        (["--image", "red", "--ui", "-o", "x.png", "--no-open", *rectangle(1, 0, 0, 10, 10)], "USAGE_ERROR", 2),
        (["--image", "red", "--ui", "--port", "70000", "--no-open", *rectangle(1, 0, 0, 10, 10)], "USAGE_ERROR", 2),
        (["--image", "red", "--ui", "--timeout", "0", "--no-open", *rectangle(1, 0, 0, 10, 10)], "INVALID_TIMEOUT", 2),
        (["--image", "red", "--ui", "--timeout", "inf", "--no-open", *rectangle(1, 0, 0, 10, 10)], "INVALID_TIMEOUT", 2),
        (["--image", "red", "--ui", "--x", "1", "--no-open"], "USAGE_ERROR", 2),
        (["--image", "red", "--ui", "--no-open", *rectangle(1, 500, 800, 200, 100)], "PLACEMENT_OUT_OF_BOUNDS", 2),
        (["--image", "red", "--ui", "--no-open", *rectangle(9, 0, 0, 10, 10)], "PAGE_OUT_OF_RANGE", 2),
        (["--image", "broken", "--ui", "--no-open", "--page", "1", "--timeout", "5"], "INVALID_IMAGE", 5),
        (["--image", "red", "--ui", "--no-open", "--page", "1"], None, None),
    ],
)
def test_error_codes_and_exit_codes(run_cli, pdf_fixtures, image_fixtures, tmp_path, arguments, code, exit_code):
    resolved = [str(image_fixtures / "broken.png") if a == "broken" else str(image_fixtures / "signature-red.jpg") if a == "red" else a for a in arguments]
    if code is None:  # nothing decides: the timeout ends the wait
        resolved += ["--timeout", "1"]
        code, exit_code = "PREVIEW_TIMEOUT", 5
    result = run_cli("--json", "preview", pdf_fixtures / "three-pages-a4.pdf", *resolved, *([] if "--ui" in resolved else ["-o", tmp_path / "out.png"]))
    assert result.exit_code == exit_code, (arguments, result.stderr)
    document = json.loads(result.stdout)
    assert (document["ok"], document["command"], document["error"]["code"]) == (False, "preview", code)
    assert document["error"]["category"] == {2: "usage", 3: "input", 5: "signing"}[exit_code]
    assert list(tmp_path.iterdir()) == []


def test_missing_unreadable_and_encrypted_inputs(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    image = image_fixtures / "signature-red.jpg"
    result = run_cli("--json", "preview", tmp_path / "missing.pdf", "--image", image, *rectangle(1, 0, 0, 10, 10))
    assert result.exit_code == 3 and json.loads(result.stdout)["error"]["code"] == "INPUT_NOT_FOUND"
    result = run_cli("--json", "preview", tmp_path, "--image", image, *rectangle(1, 0, 0, 10, 10))
    assert result.exit_code == 3 and json.loads(result.stdout)["error"]["code"] == "INPUT_UNREADABLE"
    for name, code in (("encrypted.pdf", "ENCRYPTED_PDF_UNSUPPORTED"), ("not-a-pdf.pdf", "INVALID_PDF")):
        result = run_cli("--json", "preview", pdf_fixtures / name, "--image", image, *rectangle(1, 0, 0, 10, 10), "-o", tmp_path / "out.png")
        assert result.exit_code == 5 and json.loads(result.stdout)["error"]["code"] == code
    human = run_cli("preview", tmp_path / "missing.pdf", "--image", image, *rectangle(1, 0, 0, 10, 10))
    assert human.exit_code == 3 and human.stdout == "" and human.stderr.startswith("penyaku preview: error: input PDF not found")
    assert list(tmp_path.iterdir()) == []


def test_output_conflicts_and_unwritable_output(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    pdf, image = pdf_fixtures / "three-pages-a4.pdf", image_fixtures / "signature-red.jpg"
    for output in (pdf, image):
        result = run_cli("--json", "preview", pdf, "--image", image, *rectangle(1, 0, 0, 10, 10), "-o", output)
        assert result.exit_code == 2 and json.loads(result.stdout)["error"]["code"] == "OUTPUT_EQUALS_INPUT"
    assert "signature image" in result.stderr
    result = run_cli("--json", "preview", pdf, "--image", image, *rectangle(1, 0, 0, 10, 10), "-o", "/nonexistent-dir/out.png")
    assert result.exit_code == 3 and json.loads(result.stdout)["error"]["code"] == "OUTPUT_UNWRITABLE"
    assert list(tmp_path.iterdir()) == []


# --- the interactive page -------------------------------------------------------------------------


class _Ui:
    """A running ``penyaku preview … --ui``: its URL, an HTTP client that bypasses proxies, and its end."""

    def __init__(self, arguments: list[str], env: dict[str, str] | None) -> None:
        merged = os.environ.copy()
        merged["PYTHONDONTWRITEBYTECODE"] = "1"
        merged.update(env or {})
        self.process = subprocess.Popen(
            [sys.executable, "-m", "penyaku", "preview", *arguments],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=merged,
        )
        self.url = self.process.stderr.readline().strip()
        assert self.url.startswith("http://"), self.url
        self.http = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def finish(self, timeout: float = 10) -> tuple[int, str, str]:
        """(exit code, stdout, stderr with the URL line put back in front)."""
        stdout, stderr = self.process.communicate(timeout=timeout)
        return self.process.returncode, stdout, self.url + "\n" + stderr


def start_ui(*arguments, env=None) -> _Ui:
    return _Ui(list(arguments), env)


def get(http, url, headers=None) -> tuple[int, dict, bytes]:
    try:
        with http.open(urllib.request.Request(url, headers=headers or {}), timeout=10) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


def post(http, url, payload) -> tuple[int, dict]:
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with http.open(request, timeout=10) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def ui_arguments(pdf_fixtures, image_fixtures, *extra, page=2, image=TOP_BOTTOM, source=None) -> list[str]:
    return [str(source or pdf_fixtures / "three-pages-a4.pdf"), "--image", str(image_fixtures / image), "--page", str(page), "--ui", "--no-open", *extra]


def page_state(html: bytes) -> dict:
    return json.loads(html.decode().split('id="penyaku-state">', 1)[1].split("</script>", 1)[0])


def test_the_page_shows_the_rendered_page_the_signature_and_the_starting_rectangle(pdf_fixtures, image_fixtures):
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures))
    try:
        status, headers, html = get(ui.http, ui.url)
        assert status == 200 and headers["Content-Type"] == "text/html; charset=utf-8"
        assert "unsafe-inline" not in headers["Content-Security-Policy"] and "frame-ancestors 'none'" in headers["Content-Security-Policy"]
        state = page_state(html)
        # Without --x/--y the 200 x 100 picture starts centred, 150 pt wide with its own proportions.
        assert (state["pageWidth"], state["pageHeight"], state["x"], state["y"], state["width"], state["height"]) == (595.0, 842.0, 222.5, 383.5, 150.0, 75.0)
        status, headers, page_png = get(ui.http, ui.url + state["pageUrl"])
        assert (status, headers["Content-Type"]) == (200, "image/png")
        assert load(Image.open(BytesIO(page_png))).size == (1190, 1684)  # the same renderer and default scale as the composite
        status, _, signature = get(ui.http, ui.url + state["signatureUrl"])
        assert (status, signature) == (200, (image_fixtures / TOP_BOTTOM).read_bytes())
        assert get(ui.http, ui.url + "elsewhere")[0] == 404
        assert post(ui.http, ui.url + "cancel", {}) == (200, {"ok": True, "cancelled": True})
    finally:
        code, stdout, stderr = ui.finish()
    assert code == 130 and stdout == ""
    assert stderr == ui.url + "\npenyaku preview: error: the placement was cancelled: no position was chosen\n"


def test_a_given_rectangle_is_the_starting_point(pdf_fixtures, image_fixtures):
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, "--x", "10", "--y", "20", "--width", "80", "--height", "40"))
    try:
        _, _, html = get(ui.http, ui.url)
        state = page_state(html)
        assert (state["x"], state["y"], state["width"], state["height"]) == (10.0, 20.0, 80.0, 40.0)
        assert post(ui.http, ui.url + "cancel", {})[0] == 200
    finally:
        code, stdout, _ = ui.finish()
    assert code == 130 and stdout == ""


def test_confirmed_position_lands_where_the_page_showed_it(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    """The page's own picture with the signature over the rectangle equals the PDF signed with that rectangle."""
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, "--json"))
    x, y, width, height = 120.5, 240, 187, 93.5
    try:
        _, _, page_png = get(ui.http, ui.url + "page.png")
        assert post(ui.http, ui.url + "confirm", {"x": x, "y": y, "width": width, "height": height}) == (
            200, {"ok": True, "x": x, "y": y, "width": width, "height": height},
        )
    finally:
        code, stdout, stderr = ui.finish()
    assert code == 0 and stderr == ui.url + "\n"
    assert json.loads(stdout) == {
        "ok": True, "command": "preview", "input": str(pdf_fixtures / "three-pages-a4.pdf"), "page": 2, "pageCount": 3,
        "x": x, "y": y, "width": width, "height": height,
    }

    # What the page shows: the rendered page, with the signature element stretched over the rectangle.
    shown = load(Image.open(BytesIO(page_png)))
    element = load_file(image_fixtures / TOP_BOTTOM).resize((round(width * SCALE), round(height * SCALE)), Image.BOX)
    box = (round(x * SCALE), round(y * SCALE), round(x * SCALE) + element.width, round(y * SCALE) + element.height)
    shown.paste(element, box[:2])
    centre = (box[0] + element.width // 2, box[1] + element.height // 2)
    assert shown.getpixel((centre[0], box[1] + 20)) == BLUE and shown.getpixel((centre[0], box[3] - 20)) == GREEN

    # Signing with the confirmed rectangle puts the picture right there ...
    arguments = ["--page", "2", "--x", str(x), "--y", str(y), "--width", str(width), "--height", str(height)]
    signed, preview = tmp_path / "signed.pdf", tmp_path / "preview.png"
    assert run_cli("sign", pdf_fixtures / "three-pages-a4.pdf", "--image", image_fixtures / TOP_BOTTOM, *arguments, "-o", signed).exit_code == 0
    signed_page = render_page(signed, 2, dpi=SCALE * 72)
    assert signed_page.getpixel((centre[0], box[1] + 20)) == BLUE and signed_page.getpixel((centre[0], box[3] - 20)) == GREEN
    blue = bbox_of(signed_page, BLUE)
    assert (blue[0], blue[1]) == (box[0], box[1]) and abs(blue[2] - (box[2] - 1)) <= 1 and abs(blue[3] - (box[1] + element.height // 2 - 3)) <= 2
    largest, mean, share = region_difference(shown.crop(box), signed_page.crop(box))
    assert mean < 4.0 and share < 0.05, (largest, mean, share)

    # ... and so does the composite of the same arguments.
    assert run_cli("preview", pdf_fixtures / "three-pages-a4.pdf", "--image", image_fixtures / TOP_BOTTOM, *arguments, "-o", preview).exit_code == 0
    assert bbox_of(load_file(preview), BLUE) == blue
    largest, mean, share = region_difference(load_file(preview).crop(box), signed_page.crop(box))
    assert mean < 1.0 and share < 0.02, (largest, mean, share)


def test_non_json_confirmation_prints_arguments_for_sign(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, page=3, image="signature-red.jpg"))
    try:
        assert post(ui.http, ui.url + "confirm", {"x": 120.5, "y": 240, "width": 150, "height": 60})[0] == 200
    finally:
        code, stdout, stderr = ui.finish()
    assert code == 0
    assert stdout == "--page 3 --x 120.5 --y 240 --width 150 --height 60\n"
    assert stderr.startswith(ui.url + "\n") and "confirmed on page 3 of 3: (x=120.5, y=240, width=150, height=60 pt)" in stderr
    # The line is ready to be pasted after the image.
    signed = tmp_path / "signed.pdf"
    assert run_cli("sign", pdf_fixtures / "three-pages-a4.pdf", "--image", image_fixtures / "signature-red.jpg", *stdout.split(), "-o", signed).exit_code == 0
    assert within(bbox_of(render_page(signed, 3), (220, 0, 0), tolerance=16), (121, 240, 270, 299), 1)


def test_out_of_bounds_and_malformed_confirmations_are_refused_until_cancelled(pdf_fixtures, image_fixtures):
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, "--json"))
    try:
        status, refused = post(ui.http, ui.url + "confirm", {"x": 500, "y": 700, "width": 200, "height": 100})
        assert (status, refused["error"]["code"]) == (422, "PLACEMENT_OUT_OF_BOUNDS")
        assert "exceeds the visible width" in refused["error"]["message"]
        assert post(ui.http, ui.url + "confirm", {"x": 0, "y": 0, "width": -5, "height": 10})[1]["error"]["code"] == "INVALID_PLACEMENT"
        assert post(ui.http, ui.url + "confirm", {"x": "left", "y": 0, "width": 5, "height": 10})[1]["error"]["code"] == "USAGE_ERROR"
        assert ui.process.poll() is None  # a refusal is not a decision
        assert post(ui.http, ui.url + "cancel", {})[0] == 200
    finally:
        code, stdout, _ = ui.finish()
    assert code == 130 and json.loads(stdout)["error"]["code"] == "PREVIEW_CANCELLED"


def test_timeout_ends_the_wait_and_ctrl_c_interrupts_it(pdf_fixtures, image_fixtures):
    started = time.monotonic()
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, "--json", "--timeout", "1"))
    code, stdout, stderr = ui.finish()
    assert code == 5 and time.monotonic() - started < 10
    document = json.loads(stdout)
    assert (document["ok"], document["error"]["code"], document["error"]["category"]) == (False, "PREVIEW_TIMEOUT", "signing")
    assert "within 1 s" in document["error"]["message"]
    assert stderr == ui.url + "\npenyaku preview: error: the position was neither confirmed nor cancelled within 1 s\n"

    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, "--json"))
    ui.process.send_signal(signal.SIGINT)
    code, stdout, stderr = ui.finish()
    assert code == 130 and stdout == "" and stderr == ui.url + "\n"
    with pytest.raises(OSError):
        get(ui.http, ui.url)  # the port was released


def test_without_a_timeout_the_cli_waits(pdf_fixtures, image_fixtures):
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, "--json"))
    try:
        time.sleep(1.5)
        assert ui.process.poll() is None
        assert post(ui.http, ui.url + "confirm", {"x": 1, "y": 2, "width": 30, "height": 40})[0] == 200
    finally:
        code, stdout, _ = ui.finish()
    assert code == 0 and json.loads(stdout)["y"] == 2


def test_no_browser_is_launched_without_a_desktop(pdf_fixtures, image_fixtures, tmp_path):
    """Headless (no DISPLAY, no WAYLAND_DISPLAY): nothing is launched and the URL is the only thing on stderr."""
    launched = tmp_path / "launched"
    browser = tmp_path / "fake-browser"
    browser.write_text(f"#!/bin/sh\ntouch {launched}\n")
    browser.chmod(0o755)
    arguments = [argument for argument in ui_arguments(pdf_fixtures, image_fixtures, "--json") if argument != "--no-open"]
    ui = start_ui(*arguments, env={"DISPLAY": "", "WAYLAND_DISPLAY": "", "BROWSER": f"{browser} %s"})
    try:
        assert get(ui.http, ui.url)[0] == 200
        time.sleep(0.5)
        assert not launched.exists()
        assert post(ui.http, ui.url + "cancel", {})[0] == 200
    finally:
        code, _, stderr = ui.finish()
    assert code == 130 and stderr.startswith(ui.url + "\n")
    assert not launched.exists()


def test_a_browser_is_opened_with_the_url_when_a_desktop_exists(pdf_fixtures, image_fixtures, tmp_path):
    marker = tmp_path / "opened-with"
    browser = tmp_path / "fake-browser"
    browser.write_text(f"#!/bin/sh\nprintf '%s' \"$1\" > {marker}\n")
    browser.chmod(0o755)
    arguments = [argument for argument in ui_arguments(pdf_fixtures, image_fixtures, "--json") if argument != "--no-open"]
    ui = start_ui(*arguments, env={"DISPLAY": ":99", "BROWSER": f"{browser} %s"})
    try:
        for _ in range(50):  # the browser is opened from a side thread
            if marker.exists():
                break
            time.sleep(0.1)
        assert marker.read_text() == ui.url
        assert post(ui.http, ui.url + "cancel", {})[0] == 200
    finally:
        code, _, stderr = ui.finish()
    assert code == 130 and stderr.startswith(ui.url + "\n")


def test_a_missing_browser_is_not_an_error(pdf_fixtures, image_fixtures):
    arguments = [argument for argument in ui_arguments(pdf_fixtures, image_fixtures, "--json") if argument != "--no-open"]
    ui = start_ui(*arguments, env={"DISPLAY": ":99", "BROWSER": "/nonexistent-browser %s"})
    try:
        assert get(ui.http, ui.url)[0] == 200
        assert post(ui.http, ui.url + "confirm", {"x": 3, "y": 4, "width": 30, "height": 40})[0] == 200
    finally:
        code, stdout, stderr = ui.finish()
    assert code == 0 and json.loads(stdout)["x"] == 3
    assert stderr == ui.url + "\n"


def test_non_loopback_host_serves_only_with_the_per_run_token(pdf_fixtures, image_fixtures):
    if not _can_bind(("0.0.0.0", 0)):
        pytest.skip("binding 0.0.0.0 is not permitted on this machine")
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, "--json", "--host", "0.0.0.0"))
    try:
        address, token = ui.url.split("?token=")
        assert address.startswith("http://localhost:") and len(token) >= 24
        assert get(ui.http, address)[0] == 403
        assert get(ui.http, f"{address}?token=wrong")[0] == 403
        assert post(ui.http, address + "confirm", {"x": 1, "y": 1, "width": 20, "height": 10})[0] == 403
        assert get(ui.http, ui.url)[0] == 200
        assert post(ui.http, address + f"confirm?token={token}", {"x": 1, "y": 1, "width": 20, "height": 10})[0] == 200
    finally:
        code, stdout, _ = ui.finish()
    assert code == 0 and json.loads(stdout)["x"] == 1


def test_loopback_host_refuses_requests_naming_another_machine(pdf_fixtures, image_fixtures):
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, "--json"))
    try:
        assert get(ui.http, ui.url, headers={"Host": "attacker.example"})[0] == 403
        assert post(ui.http, ui.url + "cancel", {})[0] == 200
    finally:
        code, _, _ = ui.finish()
    assert code == 130


def test_port_in_use_is_a_preview_failure(run_cli, pdf_fixtures, image_fixtures):
    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen(1)
    try:
        result = run_cli("preview", *ui_arguments(pdf_fixtures, image_fixtures, "--json", "--port", str(taken.getsockname()[1])))
    finally:
        taken.close()
    assert result.exit_code == 5
    document = json.loads(result.stdout)
    assert (document["error"]["code"], document["error"]["category"]) == ("PREVIEW_FAILED", "signing")
    assert "cannot serve the preview page on 127.0.0.1" in document["error"]["message"] and "in use" in document["error"]["message"].lower()


def _can_bind(address: tuple[str, int]) -> bool:
    try:
        socket.socket().bind(address)
    except OSError:
        return False
    return True


@pytest.mark.parametrize(
    ("file_name", "mode", "colour", "media_type"),
    [
        ("one-bit.png", "1", 1, "image/png"),
        ("sixteen-bit-grey.png", "I;16", 30000, "image/png"),
        ("cmyk.jpg", "CMYK", (0, 0, 0, 255), "image/jpeg"),
    ],
)
def test_the_page_serves_signature_images_of_every_supported_mode(pdf_fixtures, image_fixtures, tmp_path, file_name, mode, colour, media_type):
    """Scans and Photoshop exports (1-bit, 16-bit, CMYK) are decoded through a converted copy; `--ui` used to end in INTERNAL_ERROR."""
    image = tmp_path / file_name
    Image.new(mode, (40, 24), colour).save(image)
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, "--json", page=1, image=image))
    try:
        status, headers, served = get(ui.http, ui.url + "signature.png")
        assert (status, headers["Content-Type"], served) == (200, media_type, image.read_bytes())
        assert post(ui.http, ui.url + "confirm", {"x": 3, "y": 4, "width": 30, "height": 40}) == (200, {"ok": True, "x": 3, "y": 4, "width": 30, "height": 40})
    finally:
        code, stdout, stderr = ui.finish()
    assert code == 0 and json.loads(stdout)["x"] == 3, stderr


def test_another_loopback_address_serves_the_url_the_cli_prints(pdf_fixtures, image_fixtures):
    """`--host 127.0.0.2`: the URL on stderr used to be refused by its own server (Host was checked against 127.0.0.1 only)."""
    if not _can_bind(("127.0.0.2", 0)):
        pytest.skip("127.0.0.2 cannot be bound on this machine")
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, "--json", "--host", "127.0.0.2"))
    try:
        assert ui.url.startswith("http://127.0.0.2:") and "token" not in ui.url
        assert get(ui.http, ui.url)[0] == 200 and get(ui.http, ui.url + "page.png")[0] == 200
        assert get(ui.http, ui.url, headers={"Host": "attacker.example"})[0] == 403
        assert post(ui.http, ui.url + "confirm", {"x": 1, "y": 2, "width": 30, "height": 40}) == (200, {"ok": True, "x": 1, "y": 2, "width": 30, "height": 40})
    finally:
        code, stdout, stderr = ui.finish()
    assert code == 0 and json.loads(stdout)["x"] == 1
    assert stderr == ui.url + "\n"


def test_probing_requests_are_refused_and_the_cli_stderr_stays_clean(pdf_fixtures, image_fixtures):
    """A non-ASCII token and a malformed Content-Length used to crash the handler thread: tracebacks on stderr, no answer."""
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, "--json", "--host", "0.0.0.0"))
    try:
        address, token = ui.url.split("?token=")
        for query in ("?token=%E4%B8%AD%E6%96%87", "?token=%80%81", "?token=" + "%C3%A9" * 400):
            status, _, body = get(ui.http, address + query)
            assert (status, json.loads(body)["error"]["code"]) == (403, "FORBIDDEN"), query
        host, _, port = address.rstrip("/").removeprefix("http://").rpartition(":")
        body = json.dumps({"x": 1, "y": 2, "width": 30, "height": 40}).encode()
        for length in ("abc", "1.5", "-1", "-99999999"):
            status, _, refused = post_raw(host, int(port), f"/confirm?token={token}", [("Content-Type", "application/json"), ("Content-Length", length)], body)
            assert (status, json.loads(refused)["error"]["code"]) == (400, "USAGE_ERROR"), length
        status, _, _ = post_raw(host, int(port), f"/confirm?token={token}", [("Content-Type", "application/json"), ("Content-Length", str(len(body)))], body)
        assert status == 200
    finally:
        code, stdout, stderr = ui.finish()
    assert code == 0 and json.loads(stdout)["y"] == 2
    assert stderr == ui.url + "\n"  # the URL and nothing else: no traceback from a handler thread


def post_raw(host: str, port: int, path: str, headers: list[tuple[str, str]], body: bytes) -> tuple[int, dict, bytes]:
    """POST with exactly these header lines (http.client would not let Content-Length be malformed)."""
    connection = http.client.HTTPConnection(host, port, timeout=5)
    try:
        connection.putrequest("POST", path)
        for name, value in headers:
            connection.putheader(name, value)
        connection.endheaders(message_body=body)  # the connection stays open until the answer
        response = connection.getresponse()
        return response.status, dict(response.headers), response.read()
    finally:
        connection.close()


def test_an_a4_page_in_points_keeps_its_fractional_size_and_its_edges(run_cli, pdf_fixtures, image_fixtures, tmp_path):
    """595.276 x 841.89 pt: the page is shown with its exact size and a rectangle on its edges is confirmed as such."""
    from pypdf import PdfWriter

    source = tmp_path / "a4.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=595.276, height=841.89)
    with source.open("wb") as stream:
        writer.write(stream)
    ui = start_ui(*ui_arguments(pdf_fixtures, image_fixtures, "--json", page=1, source=source))
    try:
        state = page_state(get(ui.http, ui.url)[2])
        assert (state["pageWidth"], state["pageHeight"]) == (595.276, 841.89)
        confirmed = {"x": 395.276, "y": 741.89, "width": 200, "height": 100}
        assert post(ui.http, ui.url + "confirm", confirmed) == (200, {"ok": True, **confirmed})
    finally:
        code, stdout, _ = ui.finish()
    assert code == 0
    document = json.loads(stdout)
    assert (document["x"], document["y"], document["width"], document["height"]) == (395.276, 741.89, 200, 100)
    # What the page printed is what `sign` places, on that same fractional page.
    signed = tmp_path / "signed.pdf"
    placement = ["--page", "1", "--x", str(document["x"]), "--y", str(document["y"]), "--width", "200", "--height", "100"]
    assert run_cli("sign", source, "--image", image_fixtures / TOP_BOTTOM, *placement, "-o", signed).exit_code == 0
    assert within(bbox_of(render_page(signed, 1, dpi=144), BLUE), (round(395.276 * 2), round(741.89 * 2), round(395.276 * 2) + 399, round(741.89 * 2) + 98), 2)
