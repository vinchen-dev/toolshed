"""Private messages: one person's messages in a 1:1 chat since the owner last wrote there make one alert.
There is none once the owner has answered, and none while an alert about the same chat still waits for an
answer. Messages from bots are left out."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from shed.registry import load_tool_module

from . import alerts, reading
from . import record as records
from .snippet import snippet

CHAT = "Private chat"
"""What an alert and the tracked list show in place of a group's name."""
HISTORY = 50
"""How many of a chat's newest messages are read to find the owner's last one there."""
BURST_MAX = 10
LINE_LEAST = 20
NO_PERMISSION = (
    "Private messages cannot be read: enable im:message.p2p_msg:get_as_user on the personal bot, publish "
    "a version, then run `shed lark-login`"
)
UNREADABLE = "no permission to read private messages"
ANSWERED = "the owner answered it"
WAITING = "an alert about this chat waits for the owner's answer"
ALERTING = ("announced", "summarising")


@dataclass(frozen=True, slots=True)
class Burst:
    """One person's messages in a 1:1 chat since the owner last wrote there, oldest first."""

    messages: tuple[reading.Message, ...]


@dataclass
class Sorted:
    """What the private messages one run read turned out to be."""

    left_out: dict[str, str] = field(default_factory=dict)
    """Message id to why it gets no alert of its own."""
    refused: dict[str, str] = field(default_factory=dict)
    """Message id to Lark's reason, for a message a later run reads once more."""
    bursts: list[Burst] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _left_out(message: reading.Message, owner_id: str, since: int) -> str:
    """Why a private message is never part of a burst, or '' when it can be."""
    if message.recalled:
        return "recalled"
    if message.sender_id == owner_id:
        return "the owner's own message"
    if message.from_bot:
        return "a bot's message"
    return "older than seven days" if message.at < since else ""


def search(
    reader: reading.Reader, window: tuple[int, int], entries: Mapping[str, records.Entry], notes: list[str]
) -> tuple[list[str], bool]:
    """The owner's private messages not yet sorted, and whether the search read every page. A refused
    search is a note, so the mention alerts go on without them."""
    try:
        ids, complete = reader.private(*window)
    except reading.Refused as exc:
        notes.append(f"Lark refused the search for private messages ({exc.said})")
        return [], True
    if not complete:
        notes.append(f"The search for private messages stopped at {len(ids)}")
    return [m for m in ids if m not in entries or entries[m].state == "refused"], complete


def sort(
    reader: reading.Reader,
    ids: Sequence[str],
    owner_id: str,
    since: int,
    entries: Mapping[str, records.Entry],
) -> Sorted:
    """Read each new private message and sort it: left out, read again later, or in a burst to announce."""
    out = Sorted()
    by_chat: dict[str, list[reading.Message]] = {}
    codes = load_tool_module("lark-app-access").PERMISSION_CODES
    for index, message_id in enumerate(ids):
        try:
            message = reader.message(message_id)
        except reading.Refused as exc:
            if exc.code in codes:
                # Every other private message would be refused the same way, so none is asked for.
                out.left_out.update(dict.fromkeys(ids[index:], UNREADABLE))
                out.notes.append(NO_PERMISSION)
                break
            _refused(out, message_id, exc, entries)
            continue
        why = _left_out(message, owner_id, since)
        if why:
            out.left_out[message_id] = why
        else:
            by_chat.setdefault(message.chat_id, []).append(message)
    for chat_id, new in by_chat.items():
        _chat(reader, chat_id, new, owner_id, since, entries, out)
    return out


def _refused(
    out: Sorted, message_id: str, exc: reading.Refused, entries: Mapping[str, records.Entry]
) -> None:
    """A recalled message is left out; any other refusal is read again once, and then left out."""
    before = entries.get(message_id)
    if exc.code == reading.RECALLED_CODE:
        out.left_out[message_id] = "recalled"
    elif before is not None and before.state == "refused":
        out.left_out[message_id] = exc.said
        out.notes.append(f"Lark would not show the private message {message_id} ({exc.said})")
    else:
        out.refused[message_id] = exc.said


def _chat(
    reader: reading.Reader,
    chat_id: str,
    new: list[reading.Message],
    owner_id: str,
    since: int,
    entries: Mapping[str, records.Entry],
    out: Sorted,
) -> None:
    """Sort one chat's new messages by what the owner last wrote there and by the alerts already made."""
    try:
        history = reader.latest(chat_id, HISTORY)
    except reading.Refused as exc:
        for message in new:
            _refused(out, message.message_id, exc, entries)
        return
    owner_at = max((one.at for one in history if one.sender_id == owner_id), default=0)
    answered = [one for one in new if one.at <= owner_at]
    out.left_out.update(dict.fromkeys((one.message_id for one in answered), ANSWERED))
    waiting = [one for one in new if one.at > owner_at]
    if not waiting:
        return
    if any(
        entry.direct and entry.chat_id == chat_id and entry.state in ALERTING and entry.at > owner_at
        for entry in entries.values()
    ):
        out.left_out.update(dict.fromkeys((one.message_id for one in waiting), WAITING))
        return
    unanswered = {
        one.message_id: one
        for one in [*history, *waiting]
        if one.at > owner_at and not _left_out(one, owner_id, since)
    }
    burst = sorted(unanswered.values(), key=lambda one: one.at)[-BURST_MAX:]
    out.bursts.append(Burst(tuple(burst)))
    first = burst[0].message_id
    out.left_out.update(
        {one.message_id: f"in the alert of {first}" for one in waiting if one.message_id != first}
    )


def shown(burst: Burst, width: int) -> str:
    """The burst's messages, one line each, cut together to about `width` characters, longest first."""
    lines = [snippet(one.kind, one.content, one.mentioned, width) for one in burst.messages]
    return "\n".join(alerts.fitted(lines, width - len(lines) + 1, LINE_LEAST))


def alerts_for(
    reader: reading.Reader, bursts: Sequence[Burst], width: int
) -> tuple[list[tuple[alerts.Found, list[reading.Message]]], reading.Names]:
    """An alert for each burst, keyed by its first message, with the burst's messages, and the names read."""
    names = reading.Names(reader)
    made: list[tuple[alerts.Found, list[reading.Message]]] = []
    for burst in bursts:
        first = burst.messages[0]
        names.private.add(first.chat_id)
        found = alerts.Found(
            message_id=first.message_id,
            at=first.at,
            chat_id=first.chat_id,
            group=CHAT,
            sender=names.sender(first),
            in_thread=False,
            snippet=shown(burst, width),
            position=reader.place(first),
            direct=True,
        )
        made.append((found, list(burst.messages)))
    return made, names
