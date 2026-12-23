"""Shared fixtures: a real HTTP server on loopback (httmock cannot do redirects)."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

BIG = b"x" * (2 * 1024 * 1024)

# path -> ("redirect", location) | ("body", content_type, bytes, send_content_length[, [(header, value), ...]])
ROUTES = {
    "/a": ("redirect", "/b"),
    "/b": ("redirect", "/c"),
    "/short": ("redirect", "/me"),
    "/old": ("redirect", "/dir/new"),
    "/dir/new": ("body", "text/html", b'<html><head><link rel="webmention" href="wm"></head></html>', True),
    "/page": ("body", "text/html", b"<html><body><a href='https://example.org/x'>x</a></body></html>", True),
    "/big": ("body", "text/html", BIG, True),
    "/big-no-length": ("body", "text/html", BIG, False),
    # webmention endpoint discovery edge cases (see docs/1.0-status.md, section 4.1)
    "/two-link-headers": (
        "body",
        "text/html",
        b"",
        True,
        [("Link", '</first>; rel="webmention"'), ("Link", '</second>; rel="webmention"')],
    ),
    "/one-header-two-values": ("body", "text/html", b"", True, [("Link", '</a>; rel="webmention", </b>; rel="webmention"')]),
    "/comma-in-url": ("body", "text/html", b"", True, [("Link", '</wm?a=1,2>; rel="webmention"')]),
    "/upper-rel-html": ("body", "text/html", b'<link rel="WebMention" href="/up">', True),
    "/upper-rel-header": ("body", "text/html", b"", True, [("Link", '</hdr>; REL="WebMention"')]),
    "/text-body": ("body", "text/plain", b'<link rel="webmention" href="/from-text">', True),
    "/json-body": ("body", "application/json", b'{"note": "<a rel=webmention href=/from-json>x</a>"}', True),
    # pages that advertise an endpoint at a particular address
    "/to-loopback": ("body", "text/html", b'<link rel="webmention" href="http://127.0.0.1:9/wm">', True),
    "/to-localhost": ("body", "text/html", b'<link rel="webmention" href="http://localhost:9/wm">', True),
    "/to-linklocal": ("body", "text/html", b'<link rel="webmention" href="http://169.254.169.254/latest/meta-data">', True),
    "/to-private": ("body", "text/html", b'<link rel="webmention" href="http://10.0.0.5/wm">', True),
    # rules that must keep working while the gaps above are fixed
    "/rel-multi-a": ("body", "text/html", b"", True, [("Link", '</m1>; rel="other webmention"')]),
    "/rel-multi-b": ("body", "text/html", b"", True, [("Link", '</m2>; rel="webmention other"')]),
    "/header-and-html": (
        "body",
        "text/html",
        b'<link rel="webmention" href="/from-html">',
        True,
        [("Link", '</from-header>; rel="webmention"')],
    ),
    "/two-links": ("body", "text/html", b'<link rel="webmention" href="/l1"><link rel="webmention" href="/l2">', True),
    "/xhtml": ("body", "application/xhtml+xml", b'<html><head><link rel="webmention" href="/x"/></head></html>', True),
    "/html-charset": ("body", "text/html; charset=utf-8", b'<link rel="webmention" href="/c">', True),
    # rel=me
    "/relme-link-upper": ("body", "text/html", b'<html><head><link rel="ME" href="https://social.example/@bear"></head></html>', True),
    "/relme-token-case": ("body", "text/html", b'<a rel="Me authn" href="https://social.example/@bear">me</a>', True),
    "/relme-multi": ("body", "text/html", b'<a rel="authn me" href="https://social.example/@bear">me</a>', True),
    "/relme-upper": ("body", "text/html", b'<a rel="ME" href="https://social.example/@bear">me</a>', True),
}

REQUESTS_SEEN = []  # (path, headers) for every GET the server has received


class _Handler(BaseHTTPRequestHandler):
    def _respond(self, send_body):
        route = ROUTES.get(self.path.split("?")[0])
        if route and route[0] == "redirect":
            self.send_response(301)
            self.send_header("Location", route[1])
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body, ctype, send_length = (route[2], route[1], route[3]) if route else (b"", "text/plain", True)
        extra = route[4] if route and len(route) > 4 else []
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        for name, value in extra:
            self.send_header(name, value)
        if send_length:
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if send_body:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the client gave up on an oversized body

    def do_GET(self):
        REQUESTS_SEEN.append((self.path, dict(self.headers)))
        self._respond(True)

    def do_HEAD(self):
        self._respond(False)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def server():
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()
    srv.server_close()
    thread.join()


@pytest.fixture
def requests_seen(server):  # pylint: disable=unused-argument
    """Requests the server received during this test (path, headers)."""
    REQUESTS_SEEN.clear()
    return REQUESTS_SEEN
