"""LocalHttpPlacementEditor: the one-shot page server, driven in-process with urllib (no proxy)."""

from __future__ import annotations

import json
import socket
import threading
import urllib.error
import urllib.request
from io import BytesIO

import pytest
from PIL import Image

from penyaku.domain.signing.errors import (
    PreviewCancelledError,
    PreviewFailedError,
    PreviewTimedOutError,
)
from penyaku.domain.signing.model.page_geometry import PageBox, PageGeometry
from penyaku.domain.signing.model.page_image import PageImage, PageImageSize
from penyaku.domain.signing.model.placement_session import PlacementSession
from penyaku.domain.signing.model.preview_timeout import PreviewTimeout
from penyaku.domain.signing.model.render_scale import RenderScale
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.infrastructure.impl.core.signing.acl.local_placement_editor import (
    LocalHttpPlacementEditor,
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

    def start(host="127.0.0.1", port=0, timeout=None, placement=None, open_browser=False):
        stderr = _Stderr()
        session = PlacementSession(
            source=pdf_fixtures / "three-pages-a4.pdf",
            page=2,
            geometry=A4,
            image=image_fixtures / "signature-transparent.png",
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
    running, http, printed, _ = start_editor(host="0.0.0.0")
    # The URL shows localhost for an unspecified address and carries the token.
    assert printed.startswith("http://localhost:")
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
    assert stderr.text() == url + "\n"  # the URL and nothing else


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
