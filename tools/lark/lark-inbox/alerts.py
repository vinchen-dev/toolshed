"""Mention alerts: what one says on its own and inside a combined alert. The batching beside lark-send
decides how several are combined and the order they are posted in."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from shed.lib.manila import MANILA

SENDER_WIDTH = 30
GROUP_WIDTH = 50
LINK = "https://applink.larksuite.com/client/chat/open?openChatId="


def manila(at: int) -> str:
    return datetime.fromtimestamp(at, MANILA).strftime("%Y-%m-%d %H:%M")


def link(chat_id: str) -> str:
    return LINK + chat_id


def cut(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 1] + "…"


@dataclass(frozen=True, slots=True)
class Found:
    """One mention the tool has read, as the owner is told about it."""

    message_id: str
    at: int
    chat_id: str
    group: str
    sender: str
    in_thread: bool
    snippet: str

    def title(self) -> str:
        sender = cut(self.sender, SENDER_WIDTH)
        return f"{sender[:1].upper()}{sender[1:]} mentioned you in {cut(self.group, GROUP_WIDTH)}"

    def text(self) -> str:
        thread = ", in a thread" if self.in_thread else ""
        return f"{manila(self.at)}{thread}\n{self.snippet}\n{link(self.chat_id)}"

    def entry(self) -> str:
        """This mention inside a combined mention alert."""
        thread = " · in a thread" if self.in_thread else ""
        head = f"{manila(self.at)} · {cut(self.group, GROUP_WIDTH)} · {cut(self.sender, SENDER_WIDTH)}"
        return f"{head}{thread}\n{self.snippet}\n{link(self.chat_id)}"


@dataclass(frozen=True, slots=True)
class Unreadable:
    """A message the search found that Lark would not show, with Lark's reason."""

    message_id: str
    reason: str

    def title(self) -> str:
        return "You were mentioned in a message that could not be read"

    def text(self) -> str:
        return f"Lark would not show it: {self.reason}"

    def entry(self) -> str:
        return f"A mention that could not be read: {self.reason}"


Alert = Found | Unreadable


def heading(count: int) -> str:
    """The title of a combined mention alert."""
    return f"{count} new mention{'' if count == 1 else 's'}"
