"""LocalHttpPlacementEditor: the one-shot page server, driven in-process with urllib (no proxy).

The page's own placement logic runs in whatever JavaScript engine is on PATH (node, bun, deno), the
way the end-to-end tests use the poppler and LibreOffice tools of the machine.
"""

from __future__ import annotations

import http.client
import json
import shutil
import socket
import subprocess
import threading
import urllib.error
import urllib.request
from io import BytesIO
from urllib.parse import urlsplit

import pytest
from PIL import Image

from penyaku.domain.signing.errors import (
    PreviewCancelledError,
    PreviewFailedError,
    PreviewTimedOutError,
)
from penyaku.domain.signing.model.page_geometry import (
    BOUNDARY_TOLERANCE,
    PageBox,
    PageGeometry,
)
from penyaku.domain.signing.model.page_image import PageImage, PageImageSize
from penyaku.domain.signing.model.placement_session import PlacementSession
from penyaku.domain.signing.model.preview_timeout import PreviewTimeout
from penyaku.domain.signing.model.render_scale import RenderScale
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.infrastructure.impl.core.signing.acl.local_placement_editor import (
    LocalHttpPlacementEditor,
    acceptable_hosts,
    is_loopback,
)

A4 = PageGeometry(PageBox(0, 0, 595, 842))
PAGE_PNG = BytesIO()
Image.new("RGB", (1, 1), (255, 255, 255)).save(PAGE_PNG, format="PNG")
WITHIN = {"x": 120.5, "y": 240, "width": 150.3, "height": 60}


class _TinyRenderer:
    """Hands out a 1 x 1 page picture so the tests exercise the server, not the rasteriser."""

    def render_page(self, pdf_path, page, scale):
        return PageImage(size=PageImageSize(1, 1), png=PAGE_PNG.getvalue())


class _Stderr:
    """Records what the editor prints and wakes the test as soon as the URL line is out."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.printed = threading.Event()

    def write(self, text: str) -> int:
        self.lines.append(text)
        self.printed.set()
        return len(text)

    def flush(self) -> None:
        pass

    def text(self) -> str:
        return "".join(self.lines)


class _Running:
    """The editor blocked in ``choose_placement`` on a thread; ``finish`` collects its outcome."""

    def __init__(self, editor: LocalHttpPlacementEditor, session: PlacementSession, timeout) -> None:
        self.outcome: dict = {}
        self.thread = threading.Thread(target=self._run, args=(editor, session, timeout), daemon=True)
        self.thread.start()

    def _run(self, editor, session, timeout) -> None:
        try:
            self.outcome["placement"] = editor.choose_placement(session, timeout)
        except Exception as error:  # noqa: BLE001 - the test asserts on it
            self.outcome["error"] = error

    def finish(self, timeout: float = 5.0) -> dict:
        self.thread.join(timeout)
        assert not self.thread.is_alive(), "the editor did not return"
        return self.outcome


def _http():
    # The machine may have an HTTP proxy configured; the page server must be addressed directly.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


@pytest.fixture
def start_editor(pdf_fixtures, image_fixtures):
    """Start the editor in a thread; return a function giving (running editor, http client, URL, its stderr)."""
    http = _http()

    def start(host="127.0.0.1", port=0, timeout=None, placement=None, open_browser=False, image=None, geometry=A4):
        stderr = _Stderr()
        session = PlacementSession(
            source=pdf_fixtures / "three-pages-a4.pdf",
            page=2,
            geometry=geometry,
            image=image or image_fixtures / "signature-transparent.png",
            placement=placement or SignaturePlacement(2, 100, 100, 200, 100),
            scale=RenderScale(2),
        )
        editor = LocalHttpPlacementEditor(_TinyRenderer(), host, port, open_browser, stderr=stderr)
        running = _Running(editor, session, timeout)
        assert stderr.printed.wait(5), "the URL was not printed"
        return running, http, stderr.lines[0].strip(), stderr

    return start


def get(http, url, headers=None):
    request = urllib.request.Request(url, headers=headers or {})
    try:
        with http.open(request, timeout=5) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


def post(http, url, payload, content_type="application/json"):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    request = urllib.request.Request(url, data=body, headers={"Content-Type": content_type}, method="POST")
    try:
        with http.open(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_page_resources_state_and_security_headers(start_editor, image_fixtures):
    running, http, url, _ = start_editor()
    status, headers, html = get(http, url)
    assert status == 200 and headers["Content-Type"] == "text/html; charset=utf-8"
    assert headers["Cache-Control"] == "no-store" and headers["X-Frame-Options"] == "DENY"
    policy = headers["Content-Security-Policy"]
    assert "default-src 'none'" in policy and "unsafe-inline" not in policy and "frame-ancestors 'none'" in policy
    assert "script-src 'sha256-" in policy and "connect-src 'self'" in policy
    assert "http://" not in html.decode()  # one self-contained page: no external resource, no absolute URL
    state = json.loads(html.decode().split('id="penyaku-state">', 1)[1].split("</script>", 1)[0])
    assert state == {
        "pageUrl": "/page.png",
        "signatureUrl": "/signature.png",
        "confirmUrl": "/confirm",
        "cancelUrl": "/cancel",
        "pageWidth": 595.0,
        "pageHeight": 842.0,
        "x": 100,
        "y": 100,
        "width": 200,
        "height": 100,
    }
    status, headers, page_png = get(http, url + "page.png")
    assert (status, headers["Content-Type"], page_png) == (200, "image/png", PAGE_PNG.getvalue())
    status, headers, signature = get(http, url + "signature.png")
    assert (status, headers["Content-Type"]) == (200, "image/png")
    assert signature == (image_fixtures / "signature-transparent.png").read_bytes()
    assert post(http, url + "cancel", {}) == (200, {"ok": True, "cancelled": True})
    assert isinstance(running.finish()["error"], PreviewCancelledError)


def test_only_the_four_endpoints_exist(start_editor):
    running, http, url, _ = start_editor()
    assert get(http, url + "elsewhere")[0] == 404
    assert get(http, url + "assets/")[0] == 404
    assert post(http, url, {})[0] == 404
    assert post(http, url + "page.png", {})[0] == 404
    assert post(http, url + "cancel", {})[0] == 200
    running.finish()


def test_confirmed_placement_is_returned_and_the_server_stops(start_editor):
    running, http, url, _ = start_editor()
    assert post(http, url + "confirm", WITHIN) == (200, {"ok": True, **WITHIN})
    assert running.finish()["placement"] == SignaturePlacement(2, 120.5, 240, 150.3, 60)
    # One shot: the server is closed and the port released.
    with pytest.raises(OSError):
        get(http, url)


def test_refused_confirmations_keep_the_session_open(start_editor):
    running, http, url, _ = start_editor()
    status, refused = post(http, url + "confirm", {"x": 500, "y": 700, "width": 200, "height": 100})
    assert status == 422 and refused["error"]["code"] == "PLACEMENT_OUT_OF_BOUNDS"
    status, refused = post(http, url + "confirm", {"x": 10, "y": 10, "width": 0, "height": 10})
    assert status == 422 and refused["error"]["code"] == "INVALID_PLACEMENT"
    assert post(http, url + "confirm", {"x": "10", "y": 10, "width": 20, "height": 10})[0] == 400
    assert post(http, url + "confirm", b"not json")[0] == 400
    assert post(http, url + "confirm", b"x=1", content_type="text/plain")[0] == 415
    assert post(http, url + "confirm", b"x" * 5000)[0] == 413
    assert running.outcome == {} and running.thread.is_alive()
    assert post(http, url + "confirm", {"x": 1, "y": 1, "width": 20, "height": 10})[0] == 200
    assert running.finish()["placement"] == SignaturePlacement(2, 1, 1, 20, 10)


def test_timeout_is_a_preview_timeout_and_the_server_stops(start_editor):
    running, http, url, _ = start_editor(timeout=PreviewTimeout(0.3))
    outcome = running.finish()
    assert isinstance(outcome["error"], PreviewTimedOutError)
    assert "0.3 s" in str(outcome["error"])
    with pytest.raises(OSError):
        get(http, url)


def test_loopback_bind_refuses_requests_that_name_another_host(start_editor):
    running, http, url, _ = start_editor()
    port = url.rsplit(":", 1)[1].strip("/")
    assert get(http, url, headers={"Host": "evil.example:80"})[0] == 403
    assert get(http, url, headers={"Host": f"localhost:{port}"})[0] == 200
    assert post(http, url + "cancel", {})[0] == 200
    running.finish()


def test_non_loopback_bind_requires_the_per_run_token(start_editor):
    running, http, printed, stderr = start_editor(host="0.0.0.0")
    # The URL shows localhost for an unspecified address and carries the token.
    assert printed.startswith("http://localhost:")
    assert "replace the host part" in stderr.text()  # the remote-access hint follows the URL
    address, token = printed.split("?token=")
    assert len(token) >= 24
    assert get(http, address)[0] == 403
    assert get(http, f"{address}?token=wrong")[0] == 403
    assert get(http, address + "page.png")[0] == 403
    assert post(http, address + "confirm", WITHIN)[0] == 403
    assert get(http, printed)[0] == 200
    assert get(http, address + f"page.png?token={token}")[0] == 200
    assert post(http, address + f"confirm?token={token}", WITHIN)[0] == 200
    assert running.finish()["placement"] == SignaturePlacement(2, 120.5, 240, 150.3, 60)


def test_tokens_differ_between_runs(start_editor):
    tokens = set()
    for _ in range(2):
        running, http, printed, _ = start_editor(host="0.0.0.0")
        tokens.add(printed.split("token=", 1)[1])
        assert post(http, printed.replace("/?", "/cancel?"), {})[0] == 200
        running.finish()
    assert len(tokens) == 2


def test_a_taken_port_is_a_preview_failure(image_fixtures):
    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen(1)
    session = PlacementSession(
        source=image_fixtures / "three-pages-a4.pdf",
        page=1,
        geometry=A4,
        image=image_fixtures / "signature-transparent.png",
        placement=SignaturePlacement(1, 0, 0, 10, 10),
        scale=RenderScale(2),
    )
    try:
        with pytest.raises(PreviewFailedError, match="cannot serve the preview page on 127.0.0.1"):
            LocalHttpPlacementEditor(_TinyRenderer(), "127.0.0.1", taken.getsockname()[1], False, stderr=_Stderr()).choose_placement(session, None)
    finally:
        taken.close()


def test_a_browser_that_cannot_be_launched_is_not_an_error(start_editor, monkeypatch):
    def explode(url, new=0):
        raise OSError("no display")

    monkeypatch.setattr("webbrowser.open", explode)
    running, http, url, stderr = start_editor(open_browser=True)
    assert post(http, url + "confirm", {"x": 3, "y": 4, "width": 30, "height": 40})[0] == 200
    assert running.finish()["placement"] == SignaturePlacement(2, 3, 4, 30, 40)
    assert stderr.text() == url + "\n"  # the URL and nothing else (loopback: no hint)


def test_url_uses_brackets_for_the_ipv6_loopback(start_editor):
    if not _ipv6_loopback_available():
        pytest.skip("no IPv6 loopback on this machine")
    running, http, url, _ = start_editor(host="::1")
    assert url.startswith("http://[::1]:")
    assert post(http, url + "cancel", {})[0] == 200
    running.finish()


def _ipv6_loopback_available() -> bool:
    try:
        socket.socket(socket.AF_INET6).bind(("::1", 0))
    except OSError:
        return False
    return True


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("127.0.0.1", True),
        ("127.5.6.7", True),
        ("::1", True),
        ("localhost", True),
        ("0.0.0.0", False),
        ("::", False),
        ("192.168.1.2", False),
        ("mypc.local", False),
    ],
)
def test_is_loopback(host, expected):
    assert is_loopback(host) is expected


# --- signature pictures in the colour modes Pillow converts -------------------------------------------


@pytest.mark.parametrize(
    ("file_name", "mode", "colour", "media_type"),
    [
        ("one-bit.png", "1", 1, "image/png"),
        ("sixteen-bit-grey.png", "I;16", 30000, "image/png"),
        ("cmyk.jpg", "CMYK", (0, 0, 0, 255), "image/jpeg"),
    ],
)
def test_signature_images_of_every_supported_mode_are_served_with_their_type(start_editor, tmp_path, file_name, mode, colour, media_type):
    """Decoding converts these to RGB and used to drop the file format, which crashed the page server."""
    image = tmp_path / file_name
    Image.new(mode, (8, 6), colour).save(image)
    running, http, url, stderr = start_editor(image=image)
    status, headers, served = get(http, url + "signature.png")
    assert (status, headers["Content-Type"], served) == (200, media_type, image.read_bytes())
    assert post(http, url + "confirm", WITHIN) == (200, {"ok": True, **WITHIN})
    assert running.finish()["placement"] == SignaturePlacement(2, 120.5, 240, 150.3, 60)
    assert stderr.text() == url + "\n"


# --- who may talk to a server on a loopback address ---------------------------------------------------


@pytest.mark.parametrize(
    ("host", "port", "accepted"),
    [
        ("127.0.0.2", 8080, {"127.0.0.1:8080", "localhost:8080", "[::1]:8080", "127.0.0.2:8080"}),
        ("::1", 8080, {"127.0.0.1:8080", "localhost:8080", "[::1]:8080"}),
        ("127.0.0.1", 80, {"127.0.0.1", "localhost", "[::1]"}),
    ],
)
def test_a_loopback_server_also_answers_its_own_address(host, port, accepted):
    assert acceptable_hosts(host, port) == frozenset(accepted)
    assert acceptable_hosts("0.0.0.0", 8080) is None and acceptable_hosts("192.168.1.2", 8080) is None


def test_another_loopback_address_is_served_under_its_own_host_header(start_editor):
    """`--host 127.0.0.2` printed a URL that its own server refused with 403: only the fixed loopback names passed."""
    if not _bindable("127.0.0.2"):
        pytest.skip("127.0.0.2 cannot be bound on this machine")
    running, http, url, _ = start_editor(host="127.0.0.2")
    port = url.rsplit(":", 1)[1].strip("/")
    assert url == f"http://127.0.0.2:{port}/"
    assert get(http, url)[0] == 200 and get(http, url + "page.png")[0] == 200
    assert get(http, url, headers={"Host": f"localhost:{port}"})[0] == 200
    assert get(http, url, headers={"Host": f"127.0.0.1:{port}"})[0] == 200
    assert get(http, url, headers={"Host": f"127.0.0.3:{port}"})[0] == 403  # any other address is still refused
    assert get(http, url, headers={"Host": "evil.example"})[0] == 403
    assert post(http, url + "confirm", WITHIN) == (200, {"ok": True, **WITHIN})
    assert running.finish()["placement"] == SignaturePlacement(2, 120.5, 240, 150.3, 60)


def _bindable(address: str) -> bool:
    try:
        socket.socket().bind((address, 0))
    except OSError:
        return False
    return True


# --- malformed requests are answered, not crashed on ---------------------------------------------------


def test_a_token_with_non_ascii_characters_is_refused_without_a_traceback(start_editor, capsys):
    """compare_digest refuses such text; the handler thread used to die on it and send nothing at all."""
    running, http, printed, _ = start_editor(host="0.0.0.0")
    address, _ = printed.split("?token=")
    for query in ("?token=%E4%B8%AD%E6%96%87", "?token=%80%81", "?token=" + "%C3%A9" * 400):
        status, _, body = get(http, address + query)
        assert (status, json.loads(body)["error"]["code"]) == (403, "FORBIDDEN"), query
    assert "Traceback" not in capsys.readouterr().err
    assert post(http, printed.replace("/?", "/cancel?"), {}) == (200, {"ok": True, "cancelled": True})
    assert isinstance(running.finish()["error"], PreviewCancelledError)


def test_a_malformed_content_length_is_a_usage_error(start_editor, capsys):
    """Not a number: the handler used to crash. Negative: it read the body until the client went away."""
    running, http, url, _ = start_editor()
    authority = urlsplit(url).netloc
    body = json.dumps(WITHIN).encode()
    headers = [("Host", authority), ("Content-Type", "application/json")]
    for length in ("abc", "1.5", "-1", "-99999999"):
        status, payload = post_raw(authority, [*headers, ("Content-Length", length)], body)
        assert (status, payload["error"]["code"]) == (400, "USAGE_ERROR"), length
    assert "Traceback" not in capsys.readouterr().err
    assert running.outcome == {} and running.thread.is_alive()  # nothing was decided
    status, payload = post_raw(authority, [*headers, ("Content-Length", str(len(body)))], body)
    assert (status, payload) == (200, {"ok": True, **WITHIN})
    assert running.finish()["placement"] == SignaturePlacement(2, 120.5, 240, 150.3, 60)


def post_raw(authority: str, headers: list[tuple[str, str]], body: bytes) -> tuple[int, dict]:
    """POST /confirm with exactly these header lines (http.client would not let Content-Length be malformed)."""
    host, _, port = authority.rpartition(":")
    connection = http.client.HTTPConnection(host.strip("[]"), int(port), timeout=3)
    try:
        connection.putrequest("POST", "/confirm")
        for name, value in headers:
            connection.putheader(name, value)
        connection.endheaders(message_body=body)  # the connection stays open until the answer
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


# --- the page's own placement logic, run as served in a JavaScript engine ------------------------------

_PLACEMENT_BLOCK = '<script id="penyaku-placement">'
_APP_BLOCK = '<script id="penyaku-app">'
# (page in points, placement as the pointer left it, what Confirm sends): rounding each value on its own
# used to overshoot the page (595.3 on a 595.276 pt page) and the server refused the confirmation.
_SETTLE_CASES = [
    ((595.276, 841.89), {"x": 0.276, "y": 100, "width": 595.276, "height": 50}, {"x": 0, "y": 100, "width": 595.276, "height": 50}),
    ((595.276, 841.89), {"x": 395.9, "y": 0, "width": 200, "height": 50}, {"x": 395.276, "y": 0, "width": 200, "height": 50}),
    ((595.276, 841.89), {"x": 10, "y": 741.94, "width": 100, "height": 100}, {"x": 10, "y": 741.89, "width": 100, "height": 100}),
    ((595, 842), {"x": 395.05, "y": 50, "width": 199.95, "height": 60}, {"x": 395, "y": 50, "width": 200, "height": 60}),
    ((595, 842), {"x": 120.44, "y": 240.05, "width": 150.34, "height": 60}, {"x": 120.4, "y": 240.1, "width": 150.3, "height": 60}),
    ((595, 842), {"x": 5000, "y": -3, "width": 900, "height": 9000}, {"x": 0, "y": 0, "width": 595, "height": 842}),
    ((595, 842), {"x": 100, "y": 100, "width": 0.04, "height": 10}, {"x": 100, "y": 100, "width": 0.1, "height": 10}),
]
_SWEEP_PAGES = [(595, 842), (595.276, 841.89), (842, 595), (100.5, 30.25), (1, 1), (2000, 1234.5)]

_SETTLE_SWEEP = """
const settled = CASES.map((c) => settlePlacement(c.placement, c.page));
const violations = [];
let seed = 20261220;
const random = () => {
  seed = ((Math.imul(seed, 1103515245) + 12345) >>> 0) & 0x7fffffff;
  return seed / 2147483648;
};
for (let round = 0; round < 2000; round++) {
  for (const page of PAGES) {
    const p = settlePlacement(
      { x: (random() - 0.25) * page.width, y: (random() - 0.25) * page.height,
        width: random() * page.width * 1.5, height: random() * page.height * 1.5 },
      page);
    const inside = p.x >= -TOLERANCE && p.y >= -TOLERANCE && p.width > 0 && p.height > 0
      && p.x + p.width <= page.width + TOLERANCE && p.y + p.height <= page.height + TOLERANCE;
    if (!inside) violations.push({ page: page, placement: p });
  }
}
console.log(JSON.stringify({ settled: settled, violations: violations }));
"""

# Enough of a DOM for the page: elements with style, listeners, readout inputs and a fixed workspace size.
_FAKE_DOM = """
class Element {
  constructor(id) {
    this.id = id; this.style = {}; this.listeners = {}; this.textContent = ""; this.value = "";
    this.tagName = "DIV"; this.clientWidth = 1000; this.clientHeight = 1000;
    this.focused = 0; this.blurred = 0;
    const self = this;
    this.classes = new Set();
    this.classList = {
      add: (name) => self.classes.add(name),
      remove: (name) => self.classes.delete(name),
      toggle: (name, force) => { (force === undefined ? !self.classes.has(name) : force) ? self.classes.add(name) : self.classes.delete(name); },
      contains: (name) => self.classes.has(name),
    };
  }
  closest() { return null; }  // no fake element lives inside an input or a button
  addEventListener(type, listener) { (this.listeners[type] = this.listeners[type] || []).push(listener); }
  removeEventListener(type, listener) { this.listeners[type] = (this.listeners[type] || []).filter((other) => other !== listener); }
  fire(type, properties) {
    const event = Object.assign({ preventDefault() {}, target: this, currentTarget: this, pointerId: 1, pointerType: "mouse", button: 0, shiftKey: false, key: "" }, properties);
    return (this.listeners[type] || []).map((listener) => listener(event));
  }
  setPointerCapture() {}
  select() {}
  focus() { this.focused += 1; document.activeElement = this; }
  blur() { this.blurred += 1; if (document.activeElement === this) document.activeElement = null; }
}
const elements = {};
const documentListeners = {};
const INPUT_IDS = ["x", "y", "width", "height"];  // the page marks them as inputs in its markup
const document = {
  activeElement: null,
  getElementById(id) {
    if (!elements[id]) {
      elements[id] = new Element(id);
      if (INPUT_IDS.includes(id)) elements[id].tagName = "INPUT";
    }
    return elements[id];
  },
  addEventListener(type, listener) { (documentListeners[type] = documentListeners[type] || []).push(listener); },
  fire(type, properties) {
    const event = Object.assign({ preventDefault() {}, target: new Element("blank"), shiftKey: false }, properties);
    return (documentListeners[type] || []).map((listener) => listener(event));
  },
};
const window = { addEventListener() {} };
let sent = null;
const fetch = async (url, options) => {
  sent = { url: url, body: JSON.parse(options.body) };
  return { ok: true, status: 200, json: async () => ({ ok: true }) };
};
document.getElementById("penyaku-state").textContent = __STATE__;
"""

_PAGE_SCENARIO = """
(async () => {
  const signature = document.getElementById("signature");
  const handle = document.getElementById("handle");
  const names = ["x", "y", "width", "height"];
  const field = (name) => document.getElementById(name);
  const readout = () => names.map((name) => Number(field(name).value));
  const snapshot = () => ({
    readout: readout(),
    focusState: document.getElementById("hint-state").textContent,
    errorShown: document.getElementById("edit-error").textContent !== "",
    errorText: document.getElementById("edit-error").textContent,
    invalid: names.filter((name) => field(name).classList.contains("invalid")),
    signatureFocused: signature.focused,
  });
  const moves = [];  // the readout after every pointermove, in order
  // One drag: pointerdown, one pointermove per [dx, dy] of the path (CSS pixels), pointerup.
  const drag = (element, path, shift) => {
    element.fire("pointerdown", { clientX: 500, clientY: 500, shiftKey: !!shift });
    for (const [dx, dy] of path) {
      element.fire("pointermove", { clientX: 500 + dx, clientY: 500 + dy, shiftKey: !!shift });
      moves.push(readout());
    }
    const [dx, dy] = path[path.length - 1];
    element.fire("pointerup", { clientX: 500 + dx, clientY: 500 + dy, shiftKey: !!shift });
  };
  const steps = [{ action: "start", ...snapshot() }];
  for (const action of ACTIONS) {
    if (action[0] === "drag") drag(action[1] === "handle" ? handle : signature, action[2], action[3]);
    else if (action[0] === "edit") {
      for (const [name, text] of Object.entries(action[1])) field(name).value = text;
      field("x").focus();
      field("x").fire("focus", {});
      field("x").fire("keydown", { key: "Enter" });
    } else if (action[0] === "blankclick") document.fire("pointerdown", {});
    else if (action[0] === "blurfield") { field(action[1]).blur(); field(action[1]).fire("blur", {}); }
    else if (action[0] === "focusfield") { field(action[1]).focus(); field(action[1]).fire("focus", {}); }
    else signature.fire("keydown", { key: action[1], shiftKey: action[2] });
    steps.push({ action: action, ...snapshot() });
  }
  await Promise.all(document.getElementById("confirm").fire("click", {}));
  console.log(JSON.stringify({ steps: steps, moves: moves, sent: sent }));
})();
"""

def _script(html: str, opening: str) -> str:
    return html.split(opening, 1)[1].split("</script>", 1)[0]


def _served_page(start_editor, **options) -> str:
    running, http, url, _ = start_editor(**options)
    status, _, html = get(http, url)
    assert status == 200
    assert post(http, url + "cancel", {})[0] == 200
    running.finish()
    return html.decode()


_JS_ENGINES = (("node", ()), ("bun", ()), ("deno", ("run",)))


def _run_js(tmp_path, *sources: str) -> dict:
    """Run the sources in the first JavaScript engine on PATH and return the JSON object they print."""
    engine = next(([name, *prefix] for name, prefix in _JS_ENGINES if shutil.which(name)), None)
    if engine is None:
        pytest.skip(f"no JavaScript engine available: {', '.join(name for name, _ in _JS_ENGINES)} all missing; the page's own logic was not run")
    script = tmp_path / "page.js"
    script.write_text("\n".join(sources), encoding="utf-8")
    completed = subprocess.run([*engine, str(script)], capture_output=True, text=True, timeout=60)
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


def test_settling_rounds_first_and_keeps_every_edge_on_the_page(start_editor, tmp_path):
    html = _served_page(start_editor)
    cases = [{"page": {"width": page[0], "height": page[1]}, "placement": placement} for page, placement, _ in _SETTLE_CASES]
    pages = [{"width": width, "height": height} for width, height in _SWEEP_PAGES]
    result = _run_js(
        tmp_path,
        _script(html, _PLACEMENT_BLOCK),
        f"const CASES = {json.dumps(cases)};\nconst PAGES = {json.dumps(pages)};\nconst TOLERANCE = {BOUNDARY_TOLERANCE!r};\n",
        _SETTLE_SWEEP,
    )
    assert result["settled"] == [expected for _, _, expected in _SETTLE_CASES]
    assert result["violations"] == []


def _zoom_of(page) -> float:
    """The page's own fit zoom for the fake 1000 x 1000 workspace, for computing drag paths in CSS pixels."""
    return max(0.2, min(4, min(968 / page[0], 968 / page[1])))


@pytest.mark.parametrize("page", [(595, 842), (595.276, 841.89)], ids=["595 x 842 pt", "595.276 x 841.89 pt"])
def test_a_free_drag_makes_the_flat_signature_strip(start_editor, tmp_path, page):
    """The English treaty strip: drag the corner until the rectangle is 88 x 19 pt, the strip the signature line has."""
    dx, dy = round((88 - 200) * _zoom_of(page), 2), round((19 - 100) * _zoom_of(page), 2)
    actions = [["drag", "signature", [[-200, -100], [-20000, -20000]]], ["drag", "handle", [[dx, dy]]]]
    running, http, url, _ = start_editor(geometry=PageGeometry(PageBox(0, 0, *page)))
    status, _, html = get(http, url)
    state = html.decode().split('id="penyaku-state">', 1)[1].split("</script>", 1)[0]
    result = _run_js(
        tmp_path,
        _FAKE_DOM.replace("__STATE__", json.dumps(state)),
        _script(html.decode(), _PLACEMENT_BLOCK),
        _script(html.decode(), _APP_BLOCK),
        _PAGE_SCENARIO.replace("ACTIONS", json.dumps(actions)),
    )
    assert result["sent"]["body"] == {"x": 0, "y": 0, "width": 88, "height": 19}
    assert post(http, url + "confirm", result["sent"]["body"]) == (200, {"ok": True, **result["sent"]["body"]})
    assert running.finish()["placement"] == SignaturePlacement(2, 0, 0, 88, 19)


def test_a_shift_drag_keeps_the_picture_shape_while_making_a_flat_strip(start_editor, tmp_path):
    """Shift held: the same drag cannot leave the 600 x 368 picture's 2:1 shape (88 x 44, not 88 x 19)."""
    page = (595, 842)
    dx, dy = round((88 - 200) * _zoom_of(page), 2), round((19 - 100) * _zoom_of(page), 2)
    actions = [["drag", "signature", [[-200, -100], [-20000, -20000]]], ["drag", "handle", [[dx, dy]], True]]
    running, http, url, _ = start_editor(geometry=PageGeometry(PageBox(0, 0, *page)))
    status, _, html = get(http, url)
    state = html.decode().split('id="penyaku-state">', 1)[1].split("</script>", 1)[0]
    result = _run_js(
        tmp_path,
        _FAKE_DOM.replace("__STATE__", json.dumps(state)),
        _script(html.decode(), _PLACEMENT_BLOCK),
        _script(html.decode(), _APP_BLOCK),
        _PAGE_SCENARIO.replace("ACTIONS", json.dumps(actions)),
    )
    assert result["sent"]["body"] == {"x": 0, "y": 0, "width": 88, "height": 44}
    assert post(http, url + "confirm", result["sent"]["body"]) == (200, {"ok": True, **result["sent"]["body"]})
    assert running.finish()["placement"] == SignaturePlacement(2, 0, 0, 88, 44)
@pytest.mark.parametrize("page", [(595, 842), (595.276, 841.89)], ids=["595 x 842 pt", "595.276 x 841.89 pt"])
@pytest.mark.parametrize(
    ("actions", "expected"),
    [
        ([["drag", "signature", [[300, 0], [900, 0], [20000, 0]]]], {595: (395, 100, 200, 100), 595.276: (395.276, 100, 200, 100)}),
        ([["drag", "signature", [[300, 0], [900, 0], [20000, 0]]], ["key", "ArrowRight", True], ["key", "ArrowRight", True]], {595: (395, 100, 200, 100), 595.276: (395.276, 100, 200, 100)}),
        # Shift keeps the shape the drag began with (here 2:1), as the resize always used to.
        ([["drag", "signature", [[-200, -100], [-20000, -20000]]], ["drag", "handle", [[30.04, 20], [300, 200], [20000, 20000]], True]], {595: (0, 0, 595, 297.5), 595.276: (0, 0, 595.276, 297.6)}),
        # Without Shift the corner resizes freely in both directions, still kept on the page.
        # On the fractional page the rounded edge (841.9) would leave the page, so the page's own 841.89 wins.
        ([["drag", "signature", [[-200, -100], [-20000, -20000]]], ["drag", "handle", [[30.04, 20], [300, 200], [20000, 20000]]]], {595: (0, 0, 595, 842), 595.276: (0, 0, 595.276, 841.89)}),
        # An edge the rectangle already touches leaves no room to grow: an outward drag changes nothing, an inward one still shrinks.
        (
            [["drag", "signature", [[300, 0], [900, 0], [20000, 0]]], ["drag", "handle", [[40, 20], [300, 150], [20000, 20000]], True]],
            {595: (395, 100, 200, 100), 595.276: (395.276, 100, 200, 100)},
        ),
        (
            [["drag", "signature", [[0, 300], [0, 900], [0, 20000]]], ["drag", "handle", [[40, 20], [300, 150], [20000, 20000]], True]],
            {595: (100, 742, 200, 100), 595.276: (100, 741.89, 200, 100)},
        ),
        # Free resize at an edge: the pinned axis stays, the other one grows to the page edge.
        (
            [["drag", "signature", [[300, 0], [900, 0], [20000, 0]]], ["drag", "handle", [[40, 20], [300, 150], [20000, 20000]]]],
            {595: (395, 100, 200, 742), 595.276: (395.276, 99.99, 200, 741.9)},
        ),
        (
            [["drag", "signature", [[0, 300], [0, 900], [0, 20000]]], ["drag", "handle", [[40, 20], [300, 150], [20000, 20000]]]],
            {595: (100, 742, 495, 100), 595.276: (99.976, 741.89, 495.3, 100)},
        ),
        (
            [["drag", "signature", [[300, 0], [900, 0], [20000, 0]]], ["drag", "handle", [[-57.48, -28.74], [200, 100]], True]],
            {595: (395, 100, 200, 100), 595.276: (395.276, 100, 200, 100)},
        ),
    ],
    ids=[
        "dragged against the right edge",
        "pushed past the right edge with Shift + ArrowRight",
        "Shift drag to the corner keeps the shape and fills the page width",
        "free drag to the corner fills the page",
        "Shift resized outward at the right edge: the width stays",
        "Shift resized outward at the bottom edge: the height stays",
        "free resize outward at the right edge: the width stays, the height runs to the bottom",
        "free resize outward at the bottom edge: the height stays, the width runs to the right",
        "shrunk at the right edge with Shift, then grown back to where it started",
    ],
)
def test_the_page_confirms_what_its_readout_shows_and_the_server_accepts_it(start_editor, tmp_path, page, actions, expected):
    """The whole page script, driven without a browser: the readout is exactly what Confirm sends, and the server takes it."""
    running, http, url, _ = start_editor(geometry=PageGeometry(PageBox(0, 0, *page)))
    status, _, html = get(http, url)
    assert status == 200
    state = html.decode().split('id="penyaku-state">', 1)[1].split("</script>", 1)[0]
    result = _run_js(
        tmp_path,
        _FAKE_DOM.replace("__STATE__", json.dumps(state)),
        _script(html.decode(), _PLACEMENT_BLOCK),
        _script(html.decode(), _APP_BLOCK),
        _PAGE_SCENARIO.replace("ACTIONS", json.dumps(actions)),
    )
    sent = result["sent"]["body"]
    assert (sent["x"], sent["y"], sent["width"], sent["height"]) == expected[page[0]]
    assert result["steps"][0]["readout"] == [100, 100, 200, 100]  # the placement from the command line is shown as given
    assert result["steps"][-1]["readout"] == [sent[name] for name in ("x", "y", "width", "height")]
    assert post(http, url + "confirm", sent) == (200, {"ok": True, **sent})
    assert running.finish()["placement"] == SignaturePlacement(2, *expected[page[0]])


@pytest.mark.parametrize("page", [(595, 842), (595.276, 841.89)], ids=["595 x 842 pt", "595.276 x 841.89 pt"])
def test_a_shift_handle_drag_at_an_edge_shrinks_on_request_and_grows_back_no_further_than_it_started(start_editor, tmp_path, page):
    """Inward it still shrinks (about 50 pt for this drag); outward again it returns to the width the drag began with, not beyond."""
    right = {595: 395, 595.276: 395.276}[page[0]]  # the page's own value at the edge (tidied), as Confirm sends it
    # Shrunk, the rectangle no longer touches the edge, so x is shown rounded like any other value.
    shrunk = [{595: 395, 595.276: 395.3}[page[0]], 100, 150, 75]
    actions = [["drag", "signature", [[300, 0], [900, 0], [20000, 0]]], ["drag", "handle", [[-57.48, -28.74], [200, 100]], True]]
    running, http, url, _ = start_editor(geometry=PageGeometry(PageBox(0, 0, *page)))
    status, _, html = get(http, url)
    assert status == 200
    state = html.decode().split('id="penyaku-state">', 1)[1].split("</script>", 1)[0]
    result = _run_js(
        tmp_path,
        _FAKE_DOM.replace("__STATE__", json.dumps(state)),
        _script(html.decode(), _PLACEMENT_BLOCK),
        _script(html.decode(), _APP_BLOCK),
        _PAGE_SCENARIO.replace("ACTIONS", json.dumps(actions)),
    )
    assert result["moves"][-2:] == [shrunk, [right, 100, 200, 100]]
    assert post(http, url + "confirm", result["sent"]["body"]) == (200, {"ok": True, **result["sent"]["body"]})
    running.finish()


@pytest.mark.parametrize("page", [(595, 842), (595.276, 841.89)], ids=["595 x 842 pt", "595.276 x 841.89 pt"])
def test_a_free_handle_drag_shrinks_in_width_and_height_separately(start_editor, tmp_path, page):
    """Free resize moves each axis by its own pointer distance: the same corner drag shrinks 50 pt in width and 8 pt in height."""
    right = {595: 395, 595.276: 395.276}[page[0]]
    shrunk = [{595: 395, 595.276: 395.3}[page[0]], 100, 150, 92]
    actions = [["drag", "signature", [[300, 0], [900, 0], [20000, 0]]], ["drag", "handle", [[-57.48, -9.2], [200, 100]]]]
    running, http, url, _ = start_editor(geometry=PageGeometry(PageBox(0, 0, *page)))
    status, _, html = get(http, url)
    assert status == 200
    state = html.decode().split('id="penyaku-state">', 1)[1].split("</script>", 1)[0]
    result = _run_js(
        tmp_path,
        _FAKE_DOM.replace("__STATE__", json.dumps(state)),
        _script(html.decode(), _PLACEMENT_BLOCK),
        _script(html.decode(), _APP_BLOCK),
        _PAGE_SCENARIO.replace("ACTIONS", json.dumps(actions)),
    )
    # The second move measures from the drag's origin (200 x 100), so growing 100 px raises the height to 187 pt.
    assert result["moves"][-2:] == [shrunk, [right, 100, 200, 187]]
    assert post(http, url + "confirm", result["sent"]["body"]) == (200, {"ok": True, **result["sent"]["body"]})
    running.finish()
    

@pytest.mark.parametrize(
    ("values", "expected_invalid", "expected_reason"),
    [
        ({"x": "88.4", "y": "700.2", "width": "88.4", "height": "19"}, [], None),
        # The width clamps onto the page only together with x: both are named, either way the rectangle is unchanged.
        ({"x": "88.4", "y": "700.2", "width": "30000", "height": "19"}, ["x", "width"], "width does not stay on the page"),
        ({"x": "abc", "y": "700.2", "width": "88.4", "height": "19"}, ["x"], "x is not a number"),
        ({"x": "88.4", "y": "700.2", "width": "88.4", "height": "-5"}, ["height"], "height is negative"),
        ({"x": "600", "y": "700.2", "width": "88.4", "height": "19"}, ["x"], "x does not stay on the page"),
    ],
)
def test_toolbar_numbers_apply_and_bad_values_are_refused_in_place(start_editor, tmp_path, values, expected_invalid, expected_reason):
    """Enter applies all four numbers through the settle rule; anything the server would refuse keeps the rectangle unchanged."""
    running, http, url, _ = start_editor(geometry=PageGeometry(PageBox(0, 0, 595, 842)))
    status, _, html = get(http, url)
    state = html.decode().split('id="penyaku-state">', 1)[1].split("</script>", 1)[0]
    result = _run_js(
        tmp_path,
        _FAKE_DOM.replace("__STATE__", json.dumps(state)),
        _script(html.decode(), _PLACEMENT_BLOCK),
        _script(html.decode(), _APP_BLOCK),
        _PAGE_SCENARIO.replace("ACTIONS", json.dumps([["edit", values]])),
    )
    step = result["steps"][-1]
    if expected_reason is None:
        assert step["readout"] == [88.4, 700.2, 88.4, 19]
        assert step["errorShown"] is False and step["invalid"] == []
        assert result["sent"]["body"] == {"x": 88.4, "y": 700.2, "width": 88.4, "height": 19}
        assert post(http, url + "confirm", result["sent"]["body"])[0] == 200
        assert running.finish()["placement"] == SignaturePlacement(2, 88.4, 700.2, 88.4, 19)
    else:
        assert step["readout"] == [100, 100, 200, 100]  # refused: the rectangle is unchanged
        assert step["errorShown"] is True and expected_reason in step["errorText"]
        assert step["invalid"] == expected_invalid
        assert result["sent"]["body"] == {"x": 100, "y": 100, "width": 200, "height": 100}  # Confirm still sends the shown values
        assert post(http, url + "confirm", result["sent"]["body"])[0] == 200
        assert running.finish()["placement"] == SignaturePlacement(2, 100, 100, 200, 100)


def test_clicking_the_page_hands_the_keyboard_back_to_the_signature(start_editor, tmp_path):
    """A field steals the arrow keys while it is focused; a click on the page gives them back, and the hint says so."""
    actions = [
        ["focusfield", "x"],
        ["edit", {"x": "120", "y": "100", "width": "200", "height": "100"}],
        ["blankclick", None],
        ["key", "ArrowRight", False],
    ]
    running, http, url, _ = start_editor(geometry=PageGeometry(PageBox(0, 0, 595, 842)))
    status, _, html = get(http, url)
    state = html.decode().split('id="penyaku-state">', 1)[1].split("</script>", 1)[0]
    result = _run_js(
        tmp_path,
        _FAKE_DOM.replace("__STATE__", json.dumps(state)),
        _script(html.decode(), _PLACEMENT_BLOCK),
        _script(html.decode(), _APP_BLOCK),
        _PAGE_SCENARIO.replace("ACTIONS", json.dumps(actions)),
    )
    steps = result["steps"]
    assert steps[0]["focusState"].startswith("Arrow keys move the signature.")  # the page starts with the keyboard on the signature
    assert steps[1]["focusState"].startswith("Editing the numbers")
    assert steps[3]["focusState"].startswith("Arrow keys move the signature.")
    assert steps[3]["signatureFocused"] >= 2  # the blank click focused the signature again
    assert steps[4]["readout"] == [121, 100, 200, 100]  # the arrow key moved the rectangle again
    assert post(http, url + "confirm", result["sent"]["body"]) == (200, {"ok": True, **result["sent"]["body"]})
    running.finish()
