"""The localhost listener that receives Lark's redirect at the end of the sign-in."""

from __future__ import annotations

import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import TCPServer
from typing import cast
from urllib.parse import parse_qsl, urlsplit

from shed import ToolError

HOST = "127.0.0.1"
PATH = "/callback"
PAGE = "Lark answered. Go back to the terminal to see the result; you can close this tab."
REQUEST_TIMEOUT_S = 5  # a connection that sends nothing cannot hold the listener past this


class _Server(HTTPServer):
    answer: dict[str, str] | None = None

    def server_bind(self) -> None:
        """Bind without http.server's reverse-DNS lookup of the address, which can hang behind a VPN."""
        TCPServer.server_bind(self)
        host, port = self.socket.getsockname()[:2]
        self.server_name = str(host)
        self.server_port = int(port)


class _Handler(BaseHTTPRequestHandler):
    timeout = REQUEST_TIMEOUT_S

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path != PATH:
            self.send_error(404)
            return
        cast(_Server, self.server).answer = dict(parse_qsl(url.query))
        body = PAGE.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        """Say nothing: the request line carries the sign-in code."""


def receive(port: int, timeout_s: float, ready: Callable[[int], None]) -> dict[str, str] | None:
    """Wait on 127.0.0.1 for Lark's redirect: its query parameters, or None when none came in time."""
    try:
        server = _Server((HOST, port), _Handler)
    except OSError as exc:
        raise ToolError(
            f"Port {port} is in use, so the sign-in answer cannot be received; free it, or set "
            "SHED_LARK_LOGIN_PORT and add that address to the personal bot's redirect URLs"
        ) from exc
    with server:
        ready(server.server_port)
        deadline = time.monotonic() + timeout_s
        while server.answer is None:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            server.timeout = left
            server.handle_request()
        return server.answer
