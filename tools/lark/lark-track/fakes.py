"""Test doubles for lark-track: Lark as the owner and the personal bot, borrowed from lark-inbox's fakes, and
the world that holds them with the clock and a way to plant tracked messages."""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

import pytest

from shed import ToolContext, ToolError
from shed.lib.manila import parse_manila
from shed.registry import load_tool_module

from . import record as records
from .tool import TOOL

inbox = importlib.import_module(f"{load_tool_module('lark-inbox').__package__}.fakes")
inbox_records = importlib.import_module(f"{load_tool_module('lark-inbox').__package__}.record")
login, session, sign_in, SEND_LIST = inbox.login, inbox.session, inbox.sign_in, inbox.SEND_LIST
NOW, MINUTE, HOUR, DAY = inbox.NOW, inbox.MINUTE, inbox.HOUR, inbox.DAY
OPS_LINK = inbox.OPS_LINK
CHAT_LINK = "https://applink.larksuite.com/client/chat/open?openChatId=oc_private"
DM_LINK = "https://applink.larksuite.com/client/chat/open?openChatId=oc_dm"


def at(clock: str, day: str = "2025-12-08") -> int:
    """A Manila wall-clock time on a day, by default Monday 8 December 2025, as epoch seconds."""
    return int(parse_manila(f"{day} {clock}").timestamp())


def alerted(message_id: str, *, found_at: int, state: str = "announced", **fields: Any) -> None:
    """Add a mention to lark-inbox's record as its job left it: by default sent in Ops by a colleague a
    minute before it was found, and announced."""
    saved = inbox_records.load()
    entry = {"at": found_at - MINUTE, "chat_id": "oc_ops", "group": "Ops", "sender": "Colleague", **fields}
    saved.entries[message_id] = inbox_records.Entry(found_at=found_at, state=state, **entry)
    inbox_records.save(saved)


def item(kind: records.Kind = "mention", *, age: int = HOUR, now: int = NOW, **fields: Any) -> records.Item:
    """A tracked message seen `age` seconds before `now`, about a message sent at the same time."""
    return records.Item(kind=kind, tracked_at=now - age, at=now - age, **fields)


def plant(**items: records.Item) -> None:
    """Save a record that holds these tracked messages, by key, as if the job had begun a day before NOW."""
    records.save(records.Record(began=NOW - DAY, items=items))


def card_rows(world: World, post: int = -1) -> list[list[Any]]:
    """The cells of each row of the table in one posted card, column by column."""
    body = json.loads(world.bot.posts[post]["content"])["body"]["elements"]
    [table] = [part for part in body if part["tag"] == "table"]
    names = [column["name"] for column in table["columns"]]
    return [[row[name] for name in names] for row in table["rows"]]


def said(message_id: str, *, at: int, sender: str = "ou_owner", **more: Any) -> dict[str, Any]:
    """A group message as Lark returns it, by default the owner's in Ops; `thread_id` puts it in a thread."""
    sender_type = "app" if sender.startswith("cli_") else "user"
    return inbox.mention(
        message_id, "words", at=at, sender=sender, sender_type=sender_type, mentions=[], **more
    )


class FakeLark(inbox.FakeLark):
    """Lark as lark-inbox's tests have it, whose search also keeps to the senders it is asked for, and which
    knows the reactions on a message: (emoji type, who gave it) by message id, or the error Lark answers."""

    def __init__(self) -> None:
        super().__init__()
        self.reactions: dict[str, Any] = {}

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        if not path.endswith("/reactions"):
            return super().get(path, params)
        self.calls.append(("GET", path, params))
        answer = self.reactions.get(path.split("/")[-2], [])
        if isinstance(answer, Exception):
            raise answer
        kind = (params or {}).get("reaction_type")
        items = [
            {
                "reaction_id": f"r_{n}",
                "operator": {
                    "operator_id": who,
                    "operator_type": "app" if who.startswith("cli_") else "user",
                },
                "action_time": "0",
                "reaction_type": {"emoji_type": emoji},
            }
            for n, (emoji, who) in enumerate(answer)
            if not kind or emoji == kind
        ]
        return {"data": {"items": items, "has_more": False}}

    def _found(self, asked: dict[str, Any]) -> list[str]:
        found = super()._found(asked)
        senders = asked.get("from_ids")
        if not senders:
            return found
        return [
            message_id
            for message_id in found
            if isinstance(self.messages[message_id], dict)
            and self.messages[message_id]["sender"]["id"] in senders
        ]


class World:
    """Everything outside the tool: Lark as the owner, the personal bot, the clock and the files."""

    def __init__(self, folder: Path) -> None:
        self.lark = FakeLark()
        self.bot = inbox.FakeBot()
        self.now = NOW
        self.folder = folder
        self.logs: list[str] = []

    def run(self, **flags: Any) -> tuple[Any, str]:
        result = TOOL.run(TOOL.input(**flags), ToolContext(cwd=self.folder, log=self.logs.append))
        assert TOOL.render is not None
        return result, TOOL.render(result)


def begun(world: World) -> None:
    """Tracking began a minute ago, with nothing there at the time."""
    world.run(work=True)
    world.now += MINUTE


def threads_read(world: World) -> list[str]:
    """The threads read, in order, by every run so far."""
    return [
        asked["container_id"]
        for method, path, asked in world.lark.calls
        if method == "GET" and path == "/im/v1/messages" and asked["container_id_type"] == "thread"
    ]


def reactions_read(world: World) -> list[str]:
    """The messages whose reactions were read, in order, by every run so far."""
    return [path.split("/")[-2] for method, path, _ in world.lark.calls if path.endswith("/reactions")]


def failed(world: World, **flags: Any) -> str:
    with pytest.raises(ToolError) as caught:
        world.run(**flags)
    return str(caught.value)
