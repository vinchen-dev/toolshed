"""Test doubles for lark-inbox: Lark as the owner, the personal bot inside lark-send, and the world that
holds both with the clock."""

from __future__ import annotations

import html
import importlib
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from shed import ToolContext, ToolError
from shed.registry import load_tool_module

from . import summaries
from .tool import TOOL

login = load_tool_module("lark-login")
session = importlib.import_module(f"{login.__package__}.session")
lark = importlib.import_module(f"{load_tool_module('lark-approval').__package__}.lark_client")

NOW = 1_765_000_000  # 2025-12-06 13:46:40 in Manila
MINUTE, HOUR, DAY = 60, 3600, 86400
SEND_LIST = (
    '[send]\ndefault = "Owner and bot"\n\n[[send.chats]]\nname = "Owner and bot"\nchat_id = "oc_private"\n'
)
OPS_LINK = "https://applink.larksuite.com/client/chat/open?openChatId=oc_ops"
SEARCH = "/search/v2/message?user_id_type=open_id&page_size=50"


def mention(
    message_id: str,
    words: str = "@_user_1 please look",
    *,
    at: int = NOW - MINUTE,
    chat: str = "oc_ops",
    sender: str = "ou_colleague",
    sender_type: str = "user",
    **more: Any,
) -> dict[str, Any]:
    """One message that names the owner, as Lark returns it by its id."""
    return {
        "message_id": message_id,
        "msg_type": "text",
        "create_time": str(at * 1000),
        "chat_id": chat,
        "sender": {"id": sender, "id_type": "open_id", "sender_type": sender_type},
        "body": {"content": json.dumps({"text": words})},
        "mentions": [{"key": "@_user_1", "id": "ou_owner", "id_type": "open_id", "name": "Owner"}],
        **more,
    }


def private(
    message_id: str,
    words: str = "can you check this?",
    *,
    at: int = NOW - MINUTE,
    chat: str = "oc_dm",
    sender: str = "ou_colleague",
    sender_type: str = "user",
) -> dict[str, Any]:
    """One message in a 1:1 chat of the owner's, as Lark returns it by its id."""
    said = mention(message_id, words, at=at, chat=chat, sender=sender, sender_type=sender_type)
    return {**said, "mentions": []}


class FakeLark:
    """Lark as the owner sees it: the messages that mention them, their 1:1 chats, their groups and those
    groups' members.

    A message, the group list, the member list or the search may be an exception, which is then raised;
    a message set to None is answered with nothing.
    """

    def __init__(self) -> None:
        self.messages: dict[str, Any] = {}
        self.private: dict[str, Any] = {}
        """The messages of the owner's 1:1 chats, which only a search for those chats finds."""
        self.groups: Any = {"oc_ops": "Ops", "oc_team": "Team Alpha", "oc_private": "Owner and bot"}
        self.members: Any = {"ou_colleague": "Colleague", "ou_owner": "Owner"}
        self.search: Exception | None = None
        self.history: dict[str, Any] = {}
        """Chat or thread id to the messages said there that mention nobody, or to the error Lark answers."""
        self.honours_window = True
        self.calls: list[tuple[str, str, Any]] = []

    def add(self, *messages: dict[str, Any]) -> None:
        for message in messages:
            self.messages[message["message_id"]] = message

    def add_private(self, *messages: dict[str, Any]) -> None:
        for message in messages:
            self.private[message["message_id"]] = message

    def _found(self, asked: dict[str, Any]) -> list[str]:
        """Ids of the messages inside the search's window; one Lark will not show has no time.

        As the real tenant does (seen 2026-12-07), a search without both ends of the window is not
        narrowed by time at all, and a page larger than fifty is refused. A search for 1:1 chats finds
        only their messages, and any other only the groups'.
        """
        pool = self.private if asked.get("chat_type") == "p2p_chat" else self.messages
        if not self.honours_window or "start_time" not in asked or "end_time" not in asked:
            return list(pool)
        start, end = int(asked["start_time"]), int(asked["end_time"])
        return [
            message_id
            for message_id, message in pool.items()
            if not isinstance(message, dict) or start <= int(message["create_time"]) // 1000 <= end
        ]

    def post(self, path: str, json: dict[str, Any] | None = None) -> Any:
        self.calls.append(("POST", path, json))
        if self.search is not None:
            raise self.search
        query = parse_qs(urlsplit(path).query)
        size = int(query["page_size"][0])
        if size > 50:
            raise lark.LarkError(f"POST {path} failed: code=1278001 msg=invalid param")
        ids = self._found(json or {})
        at = int(query.get("page_token", ["0"])[0])
        more = at + size < len(ids)
        return {
            "data": {
                "items": ids[at : at + size],
                "has_more": more,
                "page_token": str(at + size) if more else "",
            }
        }

    def _listed(self, asked: dict[str, Any]) -> Any:
        """A group's or a thread's messages, newest first; a group's stop at the end time asked for."""
        container = asked["container_id"]
        field = "thread_id" if asked["container_id_type"] == "thread" else "chat_id"
        known = [*self.messages.values(), *self.private.values()]
        mentions = [m for m in known if isinstance(m, dict) and m.get(field) == container]
        said = self.history.get(container, [])
        if isinstance(said, Exception):
            raise said
        pool = [*said, *mentions]
        if "end_time" in asked:
            pool = [m for m in pool if int(m["create_time"]) // 1000 <= int(asked["end_time"])]
        newest = sorted(pool, key=lambda m: int(m["create_time"]), reverse=True)
        return {"data": {"items": newest[: int(asked["page_size"])], "has_more": False}}

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        self.calls.append(("GET", path, params))
        if path == "/im/v1/messages":
            return self._listed(params or {})
        if path == "/im/v1/chats":
            answer, key = self.groups, "chat_id"
        elif path.endswith("/members"):
            answer, key = self.members, "member_id"
        else:
            message_id = path.rsplit("/", 1)[1]
            answer = self.private[message_id] if message_id in self.private else self.messages[message_id]
            key = ""
        if isinstance(answer, Exception):
            raise answer
        if key:
            items = [{key: one, "name": name} for one, name in answer.items()]
        else:
            items = [] if answer is None else [answer]
        return {"data": {"items": items, "has_more": False}}

    def close(self) -> None:
        pass


_LINK = re.compile(r"\[[^\]]*\]\((https?://[^)]+)\)")


class FakeBot:
    """Stands in for the personal bot's client inside lark-send: records each post, or raises."""

    def __init__(self) -> None:
        self.posts: list[dict[str, Any]] = []
        self.failure: Exception | None = None
        self.no_replacing: Exception | None = None
        """Raised when a card is to be replaced."""
        self.buzzes: list[tuple[str, list[str]]] = []
        """(message id, who was buzzed) of each buzz made."""
        self.no_buzzing: Exception | None = None
        """Raised when the owner is to be buzzed."""

    def make_client(self, app_id: str, app_secret: str) -> FakeBot:
        return self

    def post(self, path: str, json: dict[str, Any] | None = None) -> Any:
        if self.failure is not None:
            raise self.failure
        self.posts.append(json or {})
        return {"code": 0, "data": {"message_id": f"om_sent_{len(self.posts)}"}}

    def patch(self, path: str, json: dict[str, Any] | None = None) -> Any:
        """Replace an earlier card: recorded after the posts, with the id of the message it replaces.

        A buzz comes the same way and is recorded apart.
        """
        if "/urgent_app" in path:
            if self.no_buzzing is not None:
                raise self.no_buzzing
            self.buzzes.append((path.split("/")[-2], (json or {})["user_id_list"]))
            return {"code": 0, "msg": "success", "data": {"invalid_user_id_list": []}}
        if self.failure is not None or self.no_replacing is not None:
            raise self.failure or self.no_replacing or AssertionError
        replaced = path.rsplit("/", 1)[-1]
        first = self.posts[int(replaced.rsplit("_", 1)[-1]) - 1]
        changed = {"receive_id": first["receive_id"], "msg_type": "interactive", "replaces": replaced}
        self.posts.append({**changed, "content": (json or {})["content"]})
        return {"code": 0, "msg": "success"}

    def close(self) -> None:
        pass

    def sent(self) -> list[tuple[str, str, str]]:
        """(chat id, title, text as the owner reads it) of each message posted or card replaced."""
        out = []
        for body in self.posts:
            content = json.loads(body["content"])
            if body["msg_type"] == "interactive":
                read = [
                    part.get("content") or part.get("text", {}).get("content")
                    for part in content["body"]["elements"]
                ]
                title = content.get("header", {}).get("title", {}).get("content", "")
                # Characters sent by number are read as typed, and a link as its address.
                text = html.unescape(_LINK.sub(r"\1", "\n\n".join(one for one in read if one)))
                out.append((body["receive_id"], title, text))
                continue
            said = content["en_us"]
            out.append((body["receive_id"], said["title"], html.unescape(said["content"][0][0]["text"])))
        return out


class World:
    """Everything outside the tool: Lark as the owner, the personal bot, the clock and the files."""

    def __init__(self, folder: Path) -> None:
        self.lark = FakeLark()
        self.bot = FakeBot()
        self.runner: Any = None
        """The stand-in for Claude Code, set by the fixture."""
        self.now = NOW
        self.folder = folder
        self.logs: list[str] = []

    def run(self, **flags: Any) -> tuple[Any, str]:
        result = TOOL.run(TOOL.input(**flags), ToolContext(cwd=self.folder, log=self.logs.append))
        assert TOOL.render is not None
        return result, TOOL.render(result)


def sign_in(access_expires_at: int = 4_000_000_000, refresh_expires_at: int = 4_000_600_000) -> None:
    session.save(
        session.Session(
            access_token="ACCESS-SECRET",
            refresh_token="REFRESH-SECRET",
            access_expires_at=access_expires_at,
            refresh_expires_at=refresh_expires_at,
            open_id="ou_owner",
            name="Owner",
            scopes=["offline_access"],
            saved_at=1_764_000_000,
        )
    )


def reads(world: World) -> list[str]:
    """The paths the tool read as the owner, the search aside."""
    return [path for method, path, _ in world.lark.calls if method == "GET"]


def begun(world: World) -> None:
    """Alerts began a minute ago, with no mention there at the time."""
    world.run(notify=True)
    world.now += MINUTE


def refusal(code: int, said: str) -> Exception:
    return lark.LarkError(f"GET /im/v1/x failed: code={code} msg={said}")


def failed(world: World, **flags: Any) -> str:
    with pytest.raises(ToolError) as caught:
        world.run(**flags)
    return str(caught.value)


def snippets(world: World) -> list[str]:
    """The snippet line of each single mention alert posted."""
    return [text.splitlines()[1] for _, _, text in world.bot.sent()]


def searched(world: World) -> list[tuple[str, Any]]:
    return [(path, body) for method, path, body in world.lark.calls if method == "POST"]


def dev_reply(monkeypatch: pytest.MonkeyPatch, folder: Path, text: str) -> None:
    """The dev-reply skill installed in `folder` with this text, as the one place a summary looks for it."""
    skill = folder / "dev-reply" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(text, encoding="utf-8")
    monkeypatch.setattr(summaries, "SKILL_PLACES", (str(skill),))


def earlier(
    message_id: str, words: str, at: int, sender: str = "ou_colleague", **more: Any
) -> dict[str, Any]:
    """A message in the group that mentions nobody, as one of those said before a mention."""
    return mention(message_id, words, at=at, sender=sender, mentions=[], **more)


def mentioned(world: World, flags: dict[str, Any] | None = None, **more: Any) -> Any:
    """Alerts began, then a colleague mentioned the owner after two other messages; its session started."""
    begun(world)
    world.lark.history["oc_ops"] = [
        earlier("om_h1", "the payout job failed twice", NOW + 10),
        earlier("om_h2", "restarting it now", NOW + 20, sender="ou_stranger"),
    ]
    world.lark.add(mention("om_1", at=NOW + 30, **more))
    world.run(notify=True, summary=True, **(flags or {}))
    return world.runner.started[-1] if world.runner.started else None


def later(world: World, minutes: int = 1, **flags: Any) -> tuple[Any, str]:
    """The scheduled job's next run."""
    world.now += minutes * MINUTE
    return world.run(notify=True, summary=True, **flags)


def texts(world: World) -> list[list[str]]:
    return [text.splitlines() for _, _, text in world.bot.sent()]


def cards(world: World) -> list[dict[str, Any]]:
    """The cards the personal bot was asked to post."""
    found = [json.loads(body["content"]) for body in world.bot.posts if body["msg_type"] == "interactive"]
    return [
        {"title": card["header"]["title"]["content"], "parts": card["body"]["elements"]} for card in found
    ]


ASKED_LINE = (
    "ASKED: <what these messages ask of the owner, judged in whatever language they are written, using the "
    "messages before them only to explain it; one of three words: question when they ask the owner "
    "something or ask them for something (an answer, a decision, an action, a file); investigate when they "
    "ask the owner to look into, check, investigate, debug or find out something; none when they only tell, "
    "announce, thank, greet, confirm or acknowledge>"
)
FORM = [
    "# What to write",
    "",
    "Answer in exactly this form, with nothing before or after it:",
    "",
    "SUMMARY: <one or two short sentences, at most 220 characters: what is being asked of the owner or told "
    "to them. Use the messages before it only where they explain the mention, and leave out background that "
    "does not bear on it. Put double asterisks around the one or two phrases that matter most, such as the "
    "ask, a deadline or a name.>",
    ASKED_LINE,
    "REPLY: <only when ASKED is question or investigate: the message the owner could send back in that "
    "conversation; otherwise the one word none>",
    "",
]
"""The start of what a session is asked to write when replies are on: the form, a summary, what the
messages ask and a reply."""
