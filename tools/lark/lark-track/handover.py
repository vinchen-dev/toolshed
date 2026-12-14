"""A message the owner asks to track from Lark. lark-requests reads the default chat, hands each track request
over here, and keeps here the id of the confirmation it posts, whose Done reaction resolves the message."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from . import record as records

Outcome = Literal["added", "already", "nothing", "not-running", "own"]


@dataclass(frozen=True, slots=True)
class Target:
    """What a track request points at, as lark-requests read it; never the text of anyone but the owner."""

    key: str
    """The replied message's id, the first forward's id, or the request's own id for a link."""
    label: str
    link: str
    at: int
    """When the tracked message was sent, or the request when only its link is known."""
    group: str = ""
    who: str = ""
    forwarded: int = 0
    bot: bool = False
    """Whether it is one of the personal bot's own messages, which a track request never adds."""


def take(request_id: str, target: Target | None, note: str, now: int) -> tuple[Outcome, str]:
    """Track what one request points at: the outcome and the key of the tracked message.

    The same request handed over again gives what it gave the first time, and adds nothing.
    """
    with records.locked():
        record = records.load()
        if record.began is None:
            return "not-running", ""
        for key, item in record.items.items():
            if item.request == request_id:
                return "added", key
        if target is None:
            return "nothing", ""
        if target.key in record.items:
            return "already", target.key
        # A reply to the personal bot's message about a tracked one points at that one.
        about = next((key for key, item in record.items.items() if item.bot_message == target.key), "")
        if about:
            return "already", about
        if target.bot:
            return "own", ""
        record.items[target.key] = records.Item(
            kind="added",
            tracked_at=now,
            group=target.group,
            who=target.who,
            at=target.at,
            link=target.link,
            note=note,
            label=target.label,
            forwarded=target.forwarded,
            request=request_id,
        )
        records.save(record)
        return "added", target.key


def shown(key: str) -> tuple[str, str]:
    """(what the owner is shown about it, its state) of a tracked message; empty once it left the list."""
    item = records.load().items.get(key)
    return (records.about(item), item.state) if item else ("", "")


def confirmed(request_id: str, message_id: str, now: int) -> None:
    """Keep the id of the personal bot's confirmation of the message one request added."""
    with records.locked():
        record = records.load()
        for item in record.items.values():
            if item.request == request_id and message_id:
                item.bot_message, item.bot_at = message_id, now
                records.save(record)
                return
