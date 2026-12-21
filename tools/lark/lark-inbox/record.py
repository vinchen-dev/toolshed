"""The record of what became of each message that mentioned the owner, and of each private message sent to
them: one owner-only JSON file under the shed's state folder, replaced whole on every save.

It holds ids, times and names, never message text, and an entry leaves seven days after it was found.
"""

from __future__ import annotations

import importlib
from typing import Literal, Self

from pydantic import BaseModel, model_validator

from shed.registry import load_tool_module

PRIVATE_CHAT = "Private chat"
"""What an alert and the tracked list show in place of a group's name for private messages."""

State = Literal["announced", "before", "listed", "left-out", "refused", "summarising", "unreadable"]
"""A mention alert was posted (announced), it was there before alerts began (before), it is in the default
chat and only shown (listed), or it is not a mention of the owner (left-out). Lark would not show it on one
run and the next reads it again (refused), or would not twice and the owner was told so (unreadable)."""


class Entry(BaseModel):
    found_at: int
    state: State
    why: str = ""
    at: int = 0
    chat_id: str = ""
    group: str = ""
    sender: str = ""
    in_thread: bool = False
    position: str = ""
    pid: int = 0
    """The session that writes its summary, while its state is summarising."""
    started_at: int = 0
    alert_id: str = ""
    """The message that announced it on its own; empty when a combined alert did."""
    direct: bool = False
    """Whether it is the first of one person's private messages, which its alert stands for, and not a
    mention."""
    from_bot: bool = False
    """Whether a bot sent it, kept while its summary is written."""

    @model_validator(mode="after")
    def _private_by_its_label(self) -> Self:
        # Until 2026-12-21 a private alert that went through a summary was saved without the flag; its
        # label still says what it is.
        if self.group == PRIVATE_CHAT:
            self.direct = True
        return self


class Record(BaseModel):
    began: int | None = None
    """When the first run with --notify took stock; None until then."""
    searched_until: int | None = None
    """The time of the last search that left nothing behind it."""
    stopped_said: bool = False
    """Whether the owner has been told that alerts stopped for want of a sign-in."""
    entries: dict[str, Entry] = {}


# The module beside lark-login keeps an owner-only record for the Lark tools: read, saved whole, locked.
_STORE = importlib.import_module(f"{load_tool_module('lark-login').__package__}.state").Store(
    "lark-inbox",
    Record,
    "mention record",
    "alerts begin afresh, announcing nothing that is already there",
)
folder, path, load, save = _STORE.folder, _STORE.path, _STORE.load, _STORE.save
pruned, locked, say_stopped = _STORE.pruned, _STORE.locked, _STORE.say_stopped
