"""Read Lark as the owner for the inbox: the search for messages that @ them and for their private
messages, one message by its id, and the group and member names that describe it."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from shed import ToolError
from shed.registry import load_tool_module

PAGE_SIZE = 100
# Lark's documentation allows a hundred ids a page; the real tenant refuses more than fifty (2026-12-07).
SEARCH_PAGE_SIZE = 50
SEARCH_PAGES = 20
NAME_PAGES = 10
SEARCH = f"/search/v2/message?user_id_type=open_id&page_size={SEARCH_PAGE_SIZE}"
MESSAGES = "/im/v1/messages"
CHATS = "/im/v1/chats"
RECALLED_CODE = 230110  # Lark: "Action unavailable as the message has been deleted"
NO_MESSAGE = "Lark returned no message"
REASON_WIDTH = 160
MEMBERS_HINT = "enable im:chat.members:read on the personal bot, then run `shed lark-login`"


class Refused(Exception):
    """Lark answered a read with its own error code."""

    def __init__(self, code: int, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail

    @property
    def said(self) -> str:
        """Lark's own words for the refusal, without the request it answered."""
        words = self.detail.split("msg=", 1)[-1].strip()
        return words if len(words) <= REASON_WIDTH else words[: REASON_WIDTH - 1] + "…"


class Unreachable(Exception):
    """Lark could not be reached, or did not answer as Lark."""


@contextmanager
def reported(what: str, refused: str) -> Iterator[None]:
    """Turn a failed read into what the owner is told: `what` was read, `refused` is what Lark denied."""
    try:
        yield
    except Unreachable as exc:
        raise ToolError(f"Cannot reach Lark to read {what} ({exc}); the next run tries again") from exc
    except Refused as exc:
        raise ToolError(
            f"Lark refused {refused} ({exc.said}); "
            "`shed lark-app-access --user` shows what the sign-in can read"
        ) from exc


@dataclass(frozen=True, slots=True)
class Message:
    message_id: str
    chat_id: str
    sender_id: str
    from_bot: bool
    at: int
    """When it was sent, in epoch seconds."""
    in_thread: bool
    recalled: bool
    kind: str
    content: str
    """The body as Lark stores it: a JSON string whose shape depends on `kind`."""
    mentioned: dict[str, str]
    """Mention placeholder to the name it stands for."""
    mentioned_ids: frozenset[str]
    mentioned_as: dict[str, str]
    """Mention placeholder to the id it stands for."""
    parent_id: str = ""
    """The message this one replies to, when it is a reply."""
    position: str = ""
    """Where the message sits in its chat, as Lark numbers it; empty when Lark gives none."""
    thread_id: str = ""
    root_id: str = ""
    """The first message of the thread this one replies in; empty for a message that is no reply."""


def _table(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _data(body: Any) -> dict[str, Any]:
    return _table(_table(body).get("data"))


def items(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in data.get("items") or [] if isinstance(item, dict)]


def parse(item: dict[str, Any]) -> Message:
    """One message as Lark returns it, in a list or by its id."""
    sender = _table(item.get("sender"))
    named = [m for m in item.get("mentions") or [] if isinstance(m, dict)]
    created = str(item.get("create_time") or "0")
    position = str(item.get("message_position") or "")
    return Message(
        message_id=str(item.get("message_id") or ""),
        chat_id=str(item.get("chat_id") or ""),
        sender_id=str(sender.get("id") or ""),
        from_bot=sender.get("sender_type") == "app",
        at=int(created) // 1000 if created.isdigit() else 0,
        in_thread=bool(item.get("thread_id")),
        recalled=bool(item.get("deleted")),
        kind=str(item.get("msg_type") or ""),
        content=str(_table(item.get("body")).get("content") or ""),
        mentioned={str(m.get("key") or ""): str(m.get("name") or "") for m in named},
        mentioned_ids=frozenset(str(m.get("id") or "") for m in named),
        mentioned_as={str(m.get("key") or ""): str(m.get("id") or "") for m in named},
        parent_id=str(item.get("parent_id") or ""),
        position=position if position.isdigit() else "",
        thread_id=str(item.get("thread_id") or ""),
        root_id=str(item.get("root_id") or ""),
    )


class Reader:
    """Lark as the owner. Every call is a read, and a failure is either Refused or Unreachable."""

    def __init__(self, client: Any, lark_error: type[Exception]) -> None:
        self._client = client
        self._lark_error = lark_error

    def ask(self, call: Callable[[], Any]) -> dict[str, Any]:
        """The data of one answer; a failure becomes Refused or Unreachable."""
        import httpx

        try:
            return _data(call())
        except self._lark_error as exc:
            code = load_tool_module("lark-app-access").code_of(exc)
            if code is None:
                raise Unreachable(str(exc)) from exc
            raise Refused(code, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise Unreachable(type(exc).__name__) from exc

    def search(self, open_id: str, start: int, end: int) -> tuple[list[str], bool]:
        """Ids of the group messages between two times that @ the owner, and whether every page was read."""
        return self._search({"at_chatter_ids": [open_id]}, start, end)

    def sent(self, open_id: str, start: int, end: int) -> tuple[list[str], bool]:
        """Ids of the group messages the owner sent between two times, and whether every page was read."""
        return self._search({"from_ids": [open_id]}, start, end)

    def private(self, start: int, end: int) -> tuple[list[str], bool]:
        """Ids of the messages in the owner's 1:1 chats between two times, whoever sent them, and whether
        every page was read."""
        return self._search({}, start, end, "p2p_chat")

    def _search(
        self, whose: dict[str, list[str]], start: int, end: int, chats: str = "group_chat"
    ) -> tuple[list[str], bool]:
        """Both ends are always sent: the real tenant ignores a start time that comes without an end time."""
        body = {
            "query": "",
            **whose,
            "chat_type": chats,
            "start_time": str(start),
            "end_time": str(end),
        }
        ids: dict[str, None] = {}
        token = ""
        for _ in range(SEARCH_PAGES):
            path = f"{SEARCH}&page_token={quote(token, safe='')}" if token else SEARCH
            data = self.ask(lambda path=path: self._client.post(path, body))
            ids.update(dict.fromkeys(str(item) for item in data.get("items") or []))
            token = str(data.get("page_token") or "")
            if not data.get("has_more") or not token:
                return list(ids), True
        return list(ids), False

    def message(self, message_id: str) -> Message:
        path = f"{MESSAGES}/{quote(message_id, safe='')}"
        found = items(self.ask(lambda: self._client.get(path)))
        if not found:
            raise Refused(0, f"GET {path} failed: code=0 msg={NO_MESSAGE}")
        return parse(found[0])

    def place(self, message: Message) -> str:
        """Where a link opens the group for a message: at it, or at its thread's first message for a reply
        in a thread, which Lark places in the chat only through that first one (seen 2026-12-15)."""
        if message.position or not message.root_id:
            return message.position
        try:
            return self.message(message.root_id).position
        except Refused:
            return ""

    def thread(self, thread_id: str, count: int) -> list[Message]:
        """A thread's newest messages, newest first."""
        query = {
            "container_id_type": "thread",
            "container_id": thread_id,
            "sort_type": "ByCreateTimeDesc",
            "page_size": count,
        }
        found = [parse(item) for item in items(self.ask(lambda: self._client.get(MESSAGES, query)))]
        return sorted(found, key=lambda one: one.at, reverse=True)

    def latest(self, chat_id: str, count: int) -> list[Message]:
        """A chat's newest messages, newest first."""
        query = {
            "container_id_type": "chat",
            "container_id": chat_id,
            "sort_type": "ByCreateTimeDesc",
            "page_size": count,
        }
        found = [parse(item) for item in items(self.ask(lambda: self._client.get(MESSAGES, query)))]
        return sorted(found, key=lambda one: one.at, reverse=True)

    def before(self, message: Message, count: int) -> list[Message]:
        """The messages that led to one, oldest first: those of its thread, or else those of its group."""
        query: dict[str, Any] = {"sort_type": "ByCreateTimeDesc", "page_size": PAGE_SIZE // 2}
        if message.thread_id:
            query |= {"container_id_type": "thread", "container_id": message.thread_id}
        else:
            # Lark takes the end of a time window for a group, and none for a thread.
            query |= {
                "container_id_type": "chat",
                "container_id": message.chat_id,
                "end_time": str(message.at),
            }
        found = [parse(item) for item in items(self.ask(lambda: self._client.get(MESSAGES, query)))]
        earlier = [
            one
            for one in found
            if one.message_id != message.message_id and one.at <= message.at and not one.recalled
        ]
        return sorted(earlier, key=lambda one: one.at)[-count:]

    def _names(self, path: str, params: dict[str, Any], key: str) -> dict[str, str]:
        """Id to name from a paged list, bounded so one huge group cannot hold a run."""
        names: dict[str, str] = {}
        token = ""
        for _ in range(NAME_PAGES):
            page = {**params, "page_size": PAGE_SIZE, **({"page_token": token} if token else {})}
            data = self.ask(lambda page=page: self._client.get(path, page))
            names.update({str(i[key]): str(i.get("name") or "") for i in items(data) if i.get(key)})
            token = str(data.get("page_token") or "")
            if not data.get("has_more") or not token:
                break
        return names

    def groups(self) -> dict[str, str]:
        """Chat id to name for the groups the owner is in."""
        return self._names(CHATS, {}, "chat_id")

    def members(self, chat_id: str) -> dict[str, str]:
        """Open id to name for one group's members."""
        path = f"{CHATS}/{quote(chat_id, safe='')}/members"
        return self._names(path, {"member_id_type": "open_id"}, "member_id")


class Names:
    """Group and sender names for one run's mentions, asked of Lark once each and only when needed."""

    def __init__(self, reader: Reader) -> None:
        self._reader = reader
        self._groups: dict[str, str] | None = None
        self._members: dict[str, dict[str, str]] = {}
        self._members_refused = False
        self.private: set[str] = set()
        """The 1:1 chats among the run's messages, whose members are asked for apart from the groups'."""
        self.notes: list[str] = []

    def group(self, chat_id: str) -> str:
        if self._groups is None:
            try:
                self._groups = self._reader.groups()
            except Refused as exc:
                self._groups = {}
                self.notes.append(f"Group names could not be read ({exc.said})")
        return self._groups.get(chat_id) or "a group"

    def sender(self, message: Message) -> str:
        if message.from_bot:
            return "a bot"
        if message.chat_id in self.private:
            return self._person(message)
        if message.chat_id not in self._members and not self._members_refused:
            try:
                self._members[message.chat_id] = self._reader.members(message.chat_id)
            except Refused as exc:
                self._members_refused = True
                codes = load_tool_module("lark-app-access").PERMISSION_CODES
                hint = f"; {MEMBERS_HINT}" if exc.code in codes else ""
                self.notes.append(f"Sender names could not be read ({exc.said}){hint}")
        return self._members.get(message.chat_id, {}).get(message.sender_id) or "someone"

    def _person(self, message: Message) -> str:
        """Who wrote in a 1:1 chat. A refusal there is noted and leaves the groups' member names alone."""
        if message.chat_id not in self._members:
            try:
                self._members[message.chat_id] = self._reader.members(message.chat_id)
            except Refused as exc:
                self._members[message.chat_id] = {}
                self.notes.append(f"A private chat's member names could not be read ({exc.said})")
        return self._members[message.chat_id].get(message.sender_id) or "someone"
