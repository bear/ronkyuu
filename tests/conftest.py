"""Shared fixtures: a real HTTP server on loopback (httmock cannot do redirects)."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

BIG = b"x" * (2 * 1024 * 1024)

# path -> ("redirect", location) | ("body", content_type, bytes, send_content_length)
ROUTES = {
    "/a": ("redirect", "/b"),
    "/b": ("redirect", "/c"),
    "/short": ("redirect", "/me"),
    "/old": ("redirect", "/dir/new"),
    "/dir/new": ("body", "text/html", b'<html><head><link rel="webmention" href="wm"></head></html>', True),
    "/page": ("body", "text/html", b"<html><body><a href='https://example.org/x'>x</a></body></html>", True),
    "/big": ("body", "text/html", BIG, True),
    "/big-no-length": ("body", "text/html", BIG, False),
}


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
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        if send_length:
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if send_body:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the client gave up on an oversized body

    def do_GET(self):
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
