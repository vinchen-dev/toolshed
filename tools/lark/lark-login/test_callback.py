from __future__ import annotations

import importlib
import socket
import threading
import urllib.error
import urllib.request
from typing import Any

import pytest

from shed import ToolError
from shed.registry import load_tool_module

module = load_tool_module("lark-login")
callback = importlib.import_module(f"{module.__package__}.callback")


def get(port: int, path: str) -> tuple[int, str]:
    """One browser request to the listener over loopback: (status, body)."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, ""


def test_the_listener_returns_the_callbacks_query_and_tells_the_browser_to_close() -> None:
    seen: dict[str, Any] = {}

    def ready(port: int) -> None:
        def browser() -> None:
            seen["elsewhere"] = get(port, "/favicon.ico")
            seen["callback"] = get(port, "/callback?code=CODE-1&state=STATE-1")

        seen["thread"] = threading.Thread(target=browser)
        seen["thread"].start()

    answer = callback.receive(0, 5, ready)
    seen["thread"].join(5)
    assert answer == {"code": "CODE-1", "state": "STATE-1"}
    assert seen["elsewhere"][0] == 404
    assert seen["callback"] == (
        200,
        "Lark answered. Go back to the terminal to see the result; you can close this tab.",
    )
    assert callback.HOST == "127.0.0.1"


def test_the_listener_gives_up_at_the_deadline() -> None:
    ports: list[int] = []
    assert callback.receive(0, 0.2, ports.append) is None
    assert len(ports) == 1


def test_a_port_that_is_taken_says_how_to_move_the_listener() -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]
        with pytest.raises(ToolError) as caught:
            callback.receive(port, 1, lambda _: None)
    assert str(caught.value) == (
        f"Port {port} is in use, so the sign-in answer cannot be received; free it, or set "
        "SHED_LARK_LOGIN_PORT and add that address to the personal bot's redirect URLs"
    )


def test_the_listener_binds_the_loopback_address_only(monkeypatch: pytest.MonkeyPatch) -> None:
    bound: list[str] = []

    class Recording(callback._Server):
        def server_bind(self) -> None:
            super().server_bind()
            bound.append(self.socket.getsockname()[0])

    monkeypatch.setattr(callback, "_Server", Recording)
    assert callback.receive(0, 0.1, lambda _: None) is None
    assert bound == ["127.0.0.1"]
