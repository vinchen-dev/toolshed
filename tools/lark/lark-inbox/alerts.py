"""Mention alerts: what one says on its own and inside a combined alert. The batching beside lark-send
decides how several are combined and the order they are posted in."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from shed.lib.manila import MANILA

SENDER_WIDTH = 30
GROUP_WIDTH = 50
LINK = "https://applink.larksuite.com/client/chat/open?openChatId="


def manila(at: int) -> str:
    return datetime.fromtimestamp(at, MANILA).strftime("%Y-%m-%d %H:%M")


def link(chat_id: str, position: str = "") -> str:
    """A link that opens the group, at the message when its position in the chat is known.

    The position parameter is the one Lark's own CLI builds a message link with; Lark does not document it.
    """
    return f"{LINK}{chat_id}&position={position}" if position else LINK + chat_id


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
    position: str = ""
    summary: str = ""
    reply: str = ""
    """A draft of what the owner could answer, when one was asked for and written."""

    def _said(self) -> str:
        """The summary, when one was written, above the start of the message."""
        if not self.summary:
            return self.snippet
        lines = [f"Summary: {self.summary.replace('**', '')}"]
        if self.reply:
            lines.append(f"Suggested reply: {' '.join(self.reply.split())}")
        return "\n".join([*lines, self.snippet])

    def card(self) -> dict[str, Any]:
        """This mention as a card for lark-send, laid out as Lark previews a message: who and when, the
        message, then the summary when there is one and a button that opens the group at the message."""
        thread = ", in a thread" if self.in_thread else ""
        sender = cut(self.sender, SENDER_WIDTH)
        parts = [f"plain: {self.snippet}", "rule"]
        if self.summary:
            parts.append(f"text: {self.summary}")
        if self.reply:
            parts += ["rule", "text: **Suggested reply**", f"quote: {self.reply}"]
        parts.append(f"button: View Details | {link(self.chat_id, self.position)}")
        return {
            "title": f"Mention in {cut(self.group, GROUP_WIDTH)}",
            "text": f"**{sender[:1].upper()}{sender[1:]}**  {manila(self.at)}{thread}",
            "card": True,
            "part": parts,
        }

    def title(self) -> str:
        sender = cut(self.sender, SENDER_WIDTH)
        return f"{sender[:1].upper()}{sender[1:]} mentioned you in {cut(self.group, GROUP_WIDTH)}"

    def text(self) -> str:
        thread = ", in a thread" if self.in_thread else ""
        return f"{manila(self.at)}{thread}\n{self._said()}\n{link(self.chat_id, self.position)}"

    def entry(self) -> str:
        """This mention inside a combined mention alert."""
        thread = " · in a thread" if self.in_thread else ""
        head = f"{manila(self.at)} · {cut(self.group, GROUP_WIDTH)} · {cut(self.sender, SENDER_WIDTH)}"
        return f"{head}{thread}\n{self._said()}\n{link(self.chat_id, self.position)}"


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
