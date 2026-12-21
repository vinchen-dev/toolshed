"""Mention alerts: what one says on its own and inside a combined alert. The batching beside lark-send
decides how several are combined and the order they are posted in."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from shed.lib.manila import MANILA

SENDER_WIDTH = 30
GROUP_WIDTH = 50
LOG_PLAIN_WIDTH = 500
"""How much of each log line a plain alert shows, and of each line listed as an issue."""
NO_ISSUE = "None found: no line reports a failure."
FOLLOWS = "The findings will follow in this chat."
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


def fitted(lines: Sequence[str], budget: int, least: int) -> tuple[str, ...]:
    """The lines cut so that together they fit the budget: the longest give way first, none below `least`."""
    low, high = least, max((len(line) for line in lines), default=least)
    while low < high:
        middle = (low + high + 1) // 2
        if sum(min(len(line), middle) for line in lines) <= budget:
            low = middle
        else:
            high = middle - 1
    return tuple(cut(line, low) for line in lines)


@dataclass(frozen=True, slots=True)
class Logs:
    """The log lines of a proposal's dealings with its merchant, exactly as proposal-logs returned them."""

    head: str
    """Which proposal in which environment, which way the money goes and how many lines name it."""
    lines: tuple[str, ...] = ()
    """Every line to and from the merchant, oldest first."""
    issues: tuple[str, ...] = ()
    """The lines of the whole trail that report a failure."""
    reading: str = ""
    """What went wrong, as the session that read the logs put it; empty when it saw nothing wrong."""
    link: str = ""
    """The same search in the SLS console."""

    def wrong(self) -> list[str]:
        """What the issues section says: the session's reading, then the lines that report a failure."""
        said = [self.reading] if self.reading else []
        return [*said, *(cut(line, LOG_PLAIN_WIDTH) for line in self.issues)] or [NO_ISSUE]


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
    logs: Logs | None = None
    """The log lines of the proposal the mention asked about, when the session read its logs."""
    investigating: str = ""
    """What an investigation was started to find out, when the messages ask for one."""
    reply: str = ""
    """A draft of what the owner could answer, when one was asked for and written."""
    direct: bool = False
    """Whether it is a private message, or several in a row, and not a mention in a group."""
    from_bot: bool = False
    """Whether a bot sent it, so it gets a summary and never a reply or an investigation."""

    def _said(self) -> str:
        """The summary, when one was written, above the start of the message."""
        if not self.summary:
            return self.snippet
        lines = [f"Summary: {self.summary.replace('**', '')}"]
        if self.logs:
            first, *rest = self.logs.wrong()
            lines.append(f"From the logs: {self.logs.head}")
            lines += [cut(line, LOG_PLAIN_WIDTH) for line in self.logs.lines]
            lines += [f"Issues: {first}", *rest]
            if self.logs.link:
                lines.append(f"Logs: {self.logs.link}")
        if self.investigating:
            lines.append(f"Investigating: {self.investigating} {FOLLOWS}")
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
        if self.logs:
            parts += ["rule", "text: **From the logs**", f"plain: {self.logs.head}"]
            if self.logs.lines:
                parts.append("block: " + "\n\n".join(self.logs.lines))
            parts += ["rule", "text: **Issues**", "plain: " + "\n".join(self.logs.wrong())]
        if self.logs and self.logs.link:
            parts += ["rule", f"button: Open the logs in SLS | {self.logs.link}"]
        if self.investigating:
            parts += ["rule", "text: **Investigating**", f"plain: {self.investigating} {FOLLOWS}"]
        if self.reply:
            parts += ["rule", "text: **Suggested reply**", f"quote: {self.reply}"]
        parts.append(f"button: View Details | {link(self.chat_id, self.position)}")
        title = f"Message from {sender}" if self.direct else f"Mention in {cut(self.group, GROUP_WIDTH)}"
        return {
            "title": title,
            "text": f"**{sender[:1].upper()}{sender[1:]}**  {manila(self.at)}{thread}",
            "card": True,
            "part": parts,
        }

    def title(self) -> str:
        sender = cut(self.sender, SENDER_WIDTH)
        if self.direct:
            return f"{sender[:1].upper()}{sender[1:]} messaged you"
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
