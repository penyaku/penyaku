"""Interactive placement on a local web page, standard library only (``http.server`` + ``threading``).

The page is one self-contained HTML document: no external resource, no network
request (a Content-Security-Policy enforces both). The server offers exactly four
things: the page, the rendered PDF page, the signature image, and the
confirm/cancel endpoints; anything else is a 404. Bound to the loopback address
it is reachable without a token (requests whose ``Host`` names another machine
are refused, which stops DNS rebinding); bound to any other address every URL
carries a random per-run token and requests without it get a 403.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import socket
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TextIO
from urllib.parse import SplitResult, parse_qs, urlencode, urlsplit

from penyaku.domain.common.io_errors import (
    translated_read_errors,
)
from penyaku.domain.signing.acl.pdf_clients import PdfPageRendererClient
from penyaku.domain.signing.errors import (
    PreviewCancelledError,
    PreviewFailedError,
    PreviewTimedOutError,
    SigningError,
)
from penyaku.domain.signing.model.placement_session import PlacementSession
from penyaku.domain.signing.model.preview_timeout import PreviewTimeout
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.infrastructure.impl.core.signing.acl.signature_appearance import (
    load_signature_image,
)

_TOKEN_BYTES = 24
_MAX_BODY_BYTES = 4096
_SIGNATURE_MEDIA_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg"}
_LOOPBACK_NAMES = ("127.0.0.1", "localhost", "[::1]")


def _read_template() -> str:
    from importlib.resources import files

    return files("penyaku.assets.preview").joinpath("placement_editor.html").read_text(encoding="utf-8")


def _csp_hash(block: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(block.encode("utf-8")).digest()).decode("ascii") + "'"


def _inline_block(template: str, start: str, end: str) -> str:
    begin = template.index(start) + len(start)
    return template[begin : template.index(end, begin)]


_TEMPLATE = _read_template()
_SCRIPT_BLOCKS = ('<script id="penyaku-placement">', '<script id="penyaku-app">')
# The hashes of the inline blocks let the page run scripts and styles without 'unsafe-inline'.
_CONTENT_SECURITY_POLICY = "; ".join(
    (
        "default-src 'none'",
        "img-src 'self' data:",
        "script-src "
        + " ".join(_csp_hash(_inline_block(_TEMPLATE, start, "</script>")) for start in _SCRIPT_BLOCKS),
        "style-src " + _csp_hash(_inline_block(_TEMPLATE, "<style>", "</style>")),
        "connect-src 'self'",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    )
)


def is_loopback(host: str) -> bool:
    """Whether a server bound to ``host`` can only be reached from this machine."""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:  # a machine name is not trusted to be local
        return False


def acceptable_hosts(host: str, port: int) -> frozenset[str] | None:
    """The ``Host`` headers a server bound to ``host`` answers, or ``None`` when any address may reach it.

    On a loopback address that is the loopback names plus the address actually bound (``127.0.0.2``
    is not ``127.0.0.1``), each followed by the port unless it is 80; every other ``Host`` is refused.
    """
    if not is_loopback(host):
        return None
    own = f"[{host}]" if ":" in host else host
    suffix = "" if port == 80 else f":{port}"
    return frozenset(name + suffix for name in (*_LOOPBACK_NAMES, own))


class LocalHttpPlacementEditor:
    """``PlacementEditorClient`` that serves the bundled page on a one-shot local HTTP server.

    ``choose_placement`` blocks until the page confirms or cancels the position
    (or ``timeout`` expires), prints the URL on stderr as soon as the server
    listens, and opens the page in a browser when ``open_browser`` is set (failing
    to open one is not an error).
    """

    def __init__(
        self,
        renderer: PdfPageRendererClient,
        host: str,
        port: int,
        open_browser: bool,
        stderr: TextIO | None = None,
    ) -> None:
        self._renderer = renderer
        self._host = host
        self._port = port
        self._open_browser = open_browser
        self._stderr = stderr

    def _stream(self) -> TextIO:
        return sys.stderr if self._stderr is None else self._stderr

    def _say(self, line: str) -> None:
        stream = self._stream()
        stream.write(line)
        stream.flush()

    def choose_placement(
        self, session: PlacementSession, timeout: PreviewTimeout | None
    ) -> SignaturePlacement:
        page = self._renderer.render_page(session.source, session.page, session.scale)
        with load_signature_image(session.image) as image:
            media_type = _SIGNATURE_MEDIA_TYPES[image.format]
        with translated_read_errors(session.image, "signature image"):
            signature = session.image.read_bytes()
        token = None if is_loopback(self._host) else secrets.token_urlsafe(_TOKEN_BYTES)
        try:
            server = _EditorServer(
                (self._host, self._port),
                _Resources(_page_html(session, token), page.png, signature, media_type, token, session),
            )
        except OSError as error:
            raise PreviewFailedError(
                f"cannot serve the preview page on {self._host}:{self._port} ({error.strerror or error})"
            ) from None
        outcome = server.resources.outcome
        url = server.url()
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
        try:
            self._say(f"{url}\n")
            if token is not None:
                self._say(
                    "remote access: replace the host part of this URL with an address "
                    "that reaches this machine; the token is what protects the page\n"
                )
            if self._open_browser and has_desktop():
                _open_in_browser(url)
            decided = _wait_for(outcome.decided, None if timeout is None else timeout.seconds)
        finally:
            server.shutdown()
            server.server_close()
        if not decided:
            raise PreviewTimedOutError(
                f"the position was neither confirmed nor cancelled within {timeout.seconds:g} s"
            )
        if outcome.cancelled:
            raise PreviewCancelledError("the placement was cancelled: no position was chosen")
        return outcome.placement


def has_desktop() -> bool:
    """Whether a graphical session exists to open a browser in (always true off Linux, where there is no way to ask)."""
    if not sys.platform.startswith("linux"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _wait_for(decided: threading.Event, seconds: float | None) -> bool:
    """Wait for the page's decision; polled in short slices so that Ctrl-C reaches the main thread on every platform."""
    deadline = None if seconds is None else time.monotonic() + seconds
    while True:
        slice_ = 0.5 if deadline is None else min(0.5, max(0.0, deadline - time.monotonic()))
        if decided.wait(slice_):
            return True
        if deadline is not None and time.monotonic() >= deadline:
            return False


def _open_in_browser(url: str) -> None:
    # Some browsers make webbrowser wait until they exit, so it never runs on the thread that waits for the page.
    def attempt() -> None:
        try:
            webbrowser.open(url, new=2)
        except (OSError, webbrowser.Error):
            pass  # nothing to open the page with: the URL on stderr is all the user needs

    threading.Thread(target=attempt, daemon=True).start()


class _Outcome:
    """What the page decided; the event wakes the waiting CLI once it has."""

    def __init__(self) -> None:
        self.decided = threading.Event()
        self.cancelled = False
        self.placement: SignaturePlacement | None = None


class _Resources:
    def __init__(
        self,
        html: str,
        page_png: bytes,
        signature: bytes,
        signature_media_type: str,
        token: str | None,
        session: PlacementSession,
    ) -> None:
        self.html = html.encode("utf-8")
        self.page_png = page_png
        self.signature = signature
        self.signature_media_type = signature_media_type
        self.token = token
        self.session = session
        self.outcome = _Outcome()
        self.acceptable_hosts: frozenset[str] | None = None


class _EditorServer(ThreadingHTTPServer):
    daemon_threads = True
    resources: _Resources

    def __init__(self, address: tuple[str, int], resources: _Resources) -> None:
        self.resources = resources
        if ":" in address[0]:
            self.address_family = socket.AF_INET6
        super().__init__(address, _EditorRequestHandler)
        host, port = self.server_address[:2]
        resources.acceptable_hosts = acceptable_hosts(host, port)

    def url(self) -> str:
        host, port = self.server_address[:2]
        shown = "localhost" if host in ("0.0.0.0", "::", "") else host
        if ":" in shown:
            shown = f"[{shown}]"
        url = f"http://{shown}:{port}/"
        if self.resources.token is not None:
            url += "?" + urlencode({"token": self.resources.token})
        return url


class _EditorRequestHandler(BaseHTTPRequestHandler):
    server: _EditorServer

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - signature of the base class
        pass  # stderr belongs to the CLI

    def do_GET(self) -> None:  # noqa: N802 - name required by http.server
        self._safely(self._get)

    def do_POST(self) -> None:  # noqa: N802
        self._safely(self._post)

    def _safely(self, handle) -> None:
        try:
            handle()
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass  # the browser went away; nothing to report

    def _get(self) -> None:
        request = urlsplit(self.path)
        if not self._granted(request):
            return
        resources = self.server.resources
        if request.path == "/":
            self._send(200, resources.html, "text/html; charset=utf-8")
        elif request.path == "/page.png":
            self._send(200, resources.page_png, "image/png")
        elif request.path == "/signature.png":
            self._send(200, resources.signature, resources.signature_media_type)
        else:
            self._refuse(404, "NOT_FOUND", f"there is nothing at {request.path}")

    def _post(self) -> None:
        request = urlsplit(self.path)
        if not self._granted(request):
            return
        if request.path not in ("/confirm", "/cancel"):
            self._refuse(404, "NOT_FOUND", f"there is nothing at {request.path}")
        elif not self.headers.get("Content-Type", "").startswith("application/json"):
            self._refuse(415, "UNSUPPORTED_MEDIA_TYPE", "send application/json")
        elif request.path == "/cancel":
            self.server.resources.outcome.cancelled = True
            self._finish({"ok": True, "cancelled": True})
        else:
            self._confirm()

    def _confirm(self) -> None:
        session = self.server.resources.session
        try:
            values = self._placement_values()
        except _Refusal as refusal:
            self._refuse(refusal.status, refusal.code, refusal.message)
            return
        try:
            # The same rule `penyaku sign` applies: a valid rectangle, entirely on the visible page.
            placement = SignaturePlacement(session.page, **values)
            placement.ensure_within(session.geometry)
        except SigningError as error:
            self._refuse(422, error.code, error.message)
            return
        self.server.resources.outcome.placement = placement
        self._finish({"ok": True, **values})

    def _placement_values(self) -> dict[str, float]:
        try:
            length = max(0, int(self.headers.get("Content-Length") or 0))  # a negative one must not read on and on
        except ValueError:
            raise _Refusal(400, "USAGE_ERROR", "Content-Length must be a whole number of bytes") from None
        if length > _MAX_BODY_BYTES:
            raise _Refusal(413, "PAYLOAD_TOO_LARGE", "the request body is too long")
        try:
            payload = json.loads(self.rfile.read(length) or b"null")
            values = {name: payload[name] for name in ("x", "y", "width", "height")}
        except (ValueError, TypeError, KeyError) as error:
            raise _Refusal(400, "USAGE_ERROR", "send JSON with x, y, width and height") from error
        for name, value in values.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise _Refusal(400, "USAGE_ERROR", f"{name} must be a number")
        return values

    def _granted(self, request: SplitResult) -> bool:
        """The token check of non-loopback binds and the ``Host`` check of loopback binds."""
        resources = self.server.resources
        if resources.token is not None:
            given = parse_qs(request.query).get("token", [""])[0]
            # Compared as bytes: compare_digest refuses text that carries non-ASCII characters, and a query may.
            if not hmac.compare_digest(given.encode("utf-8"), resources.token.encode("ascii")):
                self._refuse(403, "FORBIDDEN", "a valid token is required in the URL")
                return False
        host = self.headers.get("Host")
        if resources.acceptable_hosts is not None and host not in resources.acceptable_hosts:
            self._refuse(403, "FORBIDDEN", f"Host {host!r} is not this server")
            return False
        return True

    def _finish(self, payload: dict) -> None:
        """Send the answer, then wake the CLI: the response is out before the server stops."""
        self._send(200, json.dumps(payload).encode("utf-8"), "application/json")
        self.server.resources.outcome.decided.set()

    def _refuse(self, status: int, code: str, message: str) -> None:
        refused = json.dumps({"ok": False, "error": {"code": code, "message": message}})
        self._send(status, refused.encode("utf-8"), "application/json")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", _CONTENT_SECURITY_POLICY)
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)


class _Refusal(Exception):
    """A request the page server answers with an error status."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _page_html(session: PlacementSession, token: str | None) -> str:
    def url(path: str) -> str:
        return path if token is None else f"{path}?{urlencode({'token': token})}"

    placement = session.placement
    state = {
        "pageUrl": url("/page.png"),
        "signatureUrl": url("/signature.png"),
        "confirmUrl": url("/confirm"),
        "cancelUrl": url("/cancel"),
        "pageWidth": session.geometry.visible_width,
        "pageHeight": session.geometry.visible_height,
        "x": placement.x,
        "y": placement.y,
        "width": placement.width,
        "height": placement.height,
    }
    # "<" is escaped so the data block can never be closed early from inside.
    return _TEMPLATE.replace("__PENYAKU_STATE__", json.dumps(state).replace("<", "\\u003c"), 1)
