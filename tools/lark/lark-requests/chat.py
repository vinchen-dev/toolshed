"""Read the default chat as the owner: its newest messages, and one message with the messages inside it."""

from __future__ import annotations

import importlib
from typing import Any
from urllib.parse import quote

from shed.registry import load_tool_module

MESSAGES = "/im/v1/messages"
PAGE = 50
"""How many of the chat's newest messages one run looks at; the most Lark gives in one answer."""


def inbox(module: str) -> Any:
    """One of lark-inbox's modules, which already read Lark as the owner and show its times."""
    return importlib.import_module(f"{load_tool_module('lark-inbox').__package__}.{module}")


def reading() -> Any:
    """lark-inbox's reader: its message type, its two kinds of failure and how they are reported."""
    return inbox("reading")


def manila(at: int) -> str:
    """A time as the Lark tools show it, to the minute in Manila."""
    return str(inbox("alerts").manila(at))


class Chat:
    """One chat as the owner sees it. A failed read is `Refused` or `Unreachable`, as lark-inbox has them."""

    def __init__(self, client: Any, lark_error: type[Exception], chat_id: str) -> None:
        self._client = client
        self._reader = reading().Reader(client, lark_error)
        self._chat_id = chat_id

    def newest(self) -> list[Any]:
        """The chat's newest messages, oldest first."""
        query = {
            "container_id_type": "chat",
            "container_id": self._chat_id,
            "sort_type": "ByCreateTimeDesc",
            "page_size": PAGE,
        }
        data = self._reader.ask(lambda: self._client.get(MESSAGES, query))
        found = [reading().parse(item) for item in reading().items(data)]
        return sorted(found, key=lambda message: message.at)

    def opened(self, message_id: str) -> list[Any]:
        """One message by its id; a merged forward comes with the messages inside it, after it."""
        path = f"{MESSAGES}/{quote(message_id, safe='')}"
        data = self._reader.ask(lambda: self._client.get(path))
        return [reading().parse(item) for item in reading().items(data)]

    def place(self, message: Any) -> str:
        """Where a link opens the chat for a message, its thread's first message for a reply in a thread."""
        return str(self._reader.place(message))
