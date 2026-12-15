"""The tracked list: each tracked message with its state, the threads the owner posted in that may become one,
and how far the job has read. One owner-only JSON file under the shed's state folder, replaced whole on
every save.

It holds ids, times, names, links and the owner's own notes, never text written by anyone else. An ongoing
tracked message never leaves it; a resolved one leaves 30 days after it was resolved.
"""

from __future__ import annotations

import importlib
from typing import Literal

from pydantic import BaseModel

from shed.registry import load_tool_module

DAY_S = 86_400
RESOLVED_KEPT_S = 30 * DAY_S
CANDIDATE_KEPT_S = 7 * DAY_S
SEEN_KEPT_S = 8 * DAY_S
"""Longer than lark-inbox keeps a mention, so a mention it still holds is never taken twice."""

Kind = Literal["mention", "direct", "thread", "added"]
State = Literal["ongoing", "resolved"]
How = Literal["", "reaction", "dashboard"]


class Item(BaseModel):
    """One tracked message, keyed in the record by its thread, by its 1:1 chat for one person's private
    messages, or else by its message id."""

    kind: Kind
    state: State = "ongoing"
    tracked_at: int
    resolved_at: int = 0
    resolved_by: How = ""
    chat_id: str = ""
    group: str = ""
    who: str = ""
    at: int = 0
    """When the message was sent, in epoch seconds."""
    link: str = ""
    note: str = ""
    """The owner's own words from a track request; empty for any other kind."""
    label: str = ""
    """What it is when there is no note: "mentioned you", "posted after you", "message link"…"""
    forwarded: int = 0
    bot_message: str = ""
    """The personal bot's message about it, whose Done reaction resolves it."""
    bot_at: int = 0
    request: str = ""
    """The track request that added it."""


class Candidate(BaseModel):
    """A thread the owner posted in, which becomes tracked once someone else posts after them."""

    chat_id: str
    owner_at: int
    checked_at: int = 0


class Record(BaseModel):
    began: int | None = None
    """When the first run with --work took stock; None until then."""
    searched_until: int | None = None
    worked_at: int = 0
    stopped_said: bool = False
    """Whether the owner has been told that tracking stopped for want of a sign-in."""
    listed: str = ""
    """The last daily-list slot handled, as "<Manila date> <hour>"."""
    items: dict[str, Item] = {}
    candidates: dict[str, Candidate] = {}
    mentions_seen: dict[str, int] = {}
    """Mention message ids already taken from lark-inbox's record, with when."""
    sent_seen: dict[str, int] = {}
    """The owner's own messages already read for their thread, with when; searches overlap."""


def about(item: Item) -> str:
    """What the owner is shown about an item: their note, or what it is when there is none."""
    if not item.note:
        return item.label
    return f"{item.note} · {item.forwarded} forwarded messages" if item.forwarded > 1 else item.note


def pruned(record: Record, now: int) -> Record:
    """The record without what has aged out; an ongoing tracked message never does."""
    items = {
        key: item
        for key, item in record.items.items()
        if item.state == "ongoing" or item.resolved_at >= now - RESOLVED_KEPT_S
    }
    candidates = {
        key: one for key, one in record.candidates.items() if one.owner_at >= now - CANDIDATE_KEPT_S
    }
    seen = {key: at for key, at in record.mentions_seen.items() if at >= now - SEEN_KEPT_S}
    sent = {key: at for key, at in record.sent_seen.items() if at >= now - SEEN_KEPT_S}
    update = {"items": items, "candidates": candidates, "mentions_seen": seen, "sent_seen": sent}
    return record.model_copy(update=update)


# The module beside lark-login keeps an owner-only record for a tool: read, saved whole, locked.
_STORE = importlib.import_module(f"{load_tool_module('lark-login').__package__}.state").Store(
    "lark-track",
    Record,
    "tracked list",
    "tracking begins afresh, with an empty list",
)
path, load, save = _STORE.path, _STORE.load, _STORE.save
locked, say_stopped = _STORE.locked, _STORE.say_stopped
