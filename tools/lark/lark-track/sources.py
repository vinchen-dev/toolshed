"""Where tracked messages come from: the mentions and private messages lark-inbox announced, read from its
record, and the threads the owner posted in where someone else posted after them; and how they are resolved,
by the owner's Done reaction on the personal bot's message about one. Each changes the tracked list in place
and returns keys, except the fold of duplicate private items, which returns its note."""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import quote

from shed import ToolError
from shed.registry import load_tool_module

from . import record as records

MENTIONED = "mentioned you"
MESSAGED = "messaged you"
POSTED_AFTER = "posted after you"
MARGIN_S = 3600
"""How far each search for the owner's messages reaches back over the last one, as lark-inbox's does."""
SENT_READS = 50
"""How many of the owner's messages one run reads for their thread; the next run reads the rest."""
THREAD_EVERY_S = 900
THREADS_PER_RUN = 30
THREAD_PAGE = 20
REACTIONS_PER_RUN = 50
REACTIONS_KEPT_S = 7 * records.DAY_S
"""A personal bot's message older than this is no longer read for a Done reaction."""
DONE = "DONE"
"""The type Lark gives the Done reaction (✅)."""
FOLDED = "Folded {n} private-message items tracked as mentions into {m}, one per person"


def inbox(module: str) -> Any:
    """One of lark-inbox's modules: its record, its alerts or its reading of Lark."""
    return importlib.import_module(f"{load_tool_module('lark-inbox').__package__}.{module}")


def _thread_of(reader: Any, message_id: str) -> tuple[str, str]:
    """The thread a mention sits in and the thread's first message, or its own id when Lark will not show it;
    unreachable Lark fails."""
    reading = inbox("reading")
    with reading.reported("a mention's thread", "a mention's message"):
        try:
            message = reader.message(message_id)
        except reading.Refused:
            return message_id, ""
    return message.thread_id or message_id, message.root_id


def _join(record: records.Record, thread_id: str, first_id: str) -> None:
    """Key the item of a thread's first message, tracked by its own id before the thread began, by the thread.
    When the thread has an item too, the ongoing one stays, else the thread's."""
    first = record.items.pop(first_id, None) if first_id and first_id != thread_id else None
    if first is None:
        return
    held = record.items.get(thread_id)
    if held is None or (first.state == "ongoing" and held.state != "ongoing"):
        record.items[thread_id] = first


def _tracked(entry: Any, link: str, at: int) -> records.Item:
    """A new item for an announced mention, or for one person's private messages."""
    return records.Item(
        kind="direct" if entry.direct else "mention",
        tracked_at=at,
        chat_id=entry.chat_id,
        group=entry.group,
        who=entry.sender,
        at=entry.at,
        link=link,
        label=MESSAGED if entry.direct else MENTIONED,
        bot_message=entry.alert_id,
        bot_at=entry.found_at if entry.alert_id else 0,
    )


def _private(record: records.Record, entry: Any, link: str, at: int) -> bool:
    """Keep one item per person for private messages, keyed by the 1:1 chat; True when it joins the list.
    A later alert moves the item to its messages, reopens it if resolved, and makes its own Done the one
    that resolves it."""
    item = record.items.get(entry.chat_id)
    if item is None:
        record.items[entry.chat_id] = _tracked(entry, link, at)
        return True
    reopened = item.state == "resolved"
    item.who, item.at, item.link = entry.sender, entry.at, link
    if entry.alert_id or reopened:
        item.bot_message, item.bot_at = entry.alert_id, entry.found_at if entry.alert_id else 0
    if reopened:
        item.state, item.resolved_at, item.resolved_by, item.tracked_at = "ongoing", 0, "", at
    return reopened


def mentions(record: records.Record, reader: Any, at: int) -> list[str]:
    """Track each mention lark-inbox announced since tracking began, once, and each person whose private
    messages it announced; a tracked mention adds nothing."""
    began = record.began or at
    link = inbox("alerts").link
    taken: list[str] = []
    entries = sorted(inbox("record").load().entries.items(), key=lambda pair: pair[1].at)
    for message_id, entry in entries:
        if entry.state != "announced" or entry.found_at < began or message_id in record.mentions_seen:
            continue
        where = link(entry.chat_id, entry.position)
        if entry.direct:
            record.mentions_seen[message_id] = at
            if _private(record, entry, where, at):
                taken.append(entry.chat_id)
            continue
        key, first = _thread_of(reader, message_id) if entry.in_thread else (message_id, "")
        record.mentions_seen[message_id] = at
        _join(record, key, first)
        if key not in record.items:
            record.items[key] = _tracked(entry, where, at)
            taken.append(key)
    return taken


def _folded(same_chat: list[records.Item]) -> records.Item:
    """One person's item from several: the newest message's sender, time, link and alert, tracked since the
    earliest, ongoing when any was, else resolved as the latest resolved one was."""
    newest = max(same_chat, key=lambda one: one.at)
    ongoing = any(one.state == "ongoing" for one in same_chat)
    last = max(same_chat, key=lambda one: one.resolved_at)
    update = {"kind": "direct", "label": MESSAGED, "tracked_at": min(one.tracked_at for one in same_chat)}
    if ongoing:
        update |= {"state": "ongoing", "resolved_at": 0, "resolved_by": ""}
    else:
        update |= {"state": "resolved", "resolved_at": last.resolved_at, "resolved_by": last.resolved_by}
    return newest.model_copy(update=update)


def fold(record: records.Record) -> str:
    """Fold the items of private messages that lark-inbox saved without their flag, which were tracked as
    mentions, into one private item per person keyed by the 1:1 chat; the note saying so, or ''."""
    private_chat = inbox("record").PRIVATE_CHAT
    strays: dict[str, list[str]] = {}
    for key, item in record.items.items():
        if item.kind == "mention" and item.group == private_chat and item.chat_id:
            strays.setdefault(item.chat_id, []).append(key)
    for chat_id, keys in strays.items():
        same_chat = [record.items.pop(key) for key in keys]
        held = record.items.pop(chat_id, None)
        record.items[chat_id] = _folded([*same_chat, *([held] if held else [])])
    folded = sum(len(keys) for keys in strays.values())
    return FOLDED.format(n=folded, m=len(strays)) if strays else ""


@contextmanager
def noted(notes: list[str], what: str, refused: str) -> Iterator[None]:
    """Report a failed read as lark-inbox does, except that a refusal becomes a note and the run goes on."""
    reading = inbox("reading")
    try:
        with reading.reported(what, refused):
            yield
    except ToolError as exc:
        if not isinstance(exc.__cause__, reading.Refused):
            raise
        notes.append(str(exc))


def threads(
    record: records.Record, reader: Any, names: Any, owner_id: str, at: int, notes: list[str]
) -> list[str]:
    """Track each thread the owner posted in within seven days whose newest message is someone else's."""
    _candidates(record, reader, owner_id, at, notes)
    return _moved(record, reader, names, owner_id, at)


def _candidates(record: records.Record, reader: Any, owner_id: str, at: int, notes: list[str]) -> None:
    """Make a candidate of each thread the owner posted in since the last search, reading each once."""
    began = record.began or at
    ids, complete = reader.sent(
        owner_id, max(began, (record.searched_until or began) - MARGIN_S), at + MARGIN_S
    )
    if not complete:
        notes.append(
            f"The search for your own messages stopped at {len(ids)}; any beyond them are not reached"
        )
    fresh = [message_id for message_id in ids if message_id not in record.sent_seen]
    for message_id in fresh[:SENT_READS]:
        try:
            message = reader.message(message_id)
        except inbox("reading").Refused:
            message = None
        record.sent_seen[message_id] = at
        if message is None or not message.thread_id or message.at < began:
            continue
        known = record.candidates.get(message.thread_id)
        if known is None or message.at > known.owner_at:
            checked = known.checked_at if known else 0
            record.candidates[message.thread_id] = records.Candidate(
                chat_id=message.chat_id, owner_at=message.at, checked_at=checked
            )
    if len(fresh) > SENT_READS:
        notes.append(f"The next run reads {len(fresh) - SENT_READS} more of your own messages")
    elif complete:
        record.searched_until = at


def _moved(record: records.Record, reader: Any, names: Any, owner_id: str, at: int) -> list[str]:
    """Read the candidates due, least recently read first, and track those someone else posted in last."""
    due = sorted(
        (one.checked_at, key)
        for key, one in record.candidates.items()
        if key not in record.items and at - one.checked_at >= THREAD_EVERY_S
    )
    link = inbox("alerts").link
    taken: list[str] = []
    for _, thread_id in due[:THREADS_PER_RUN]:
        candidate = record.candidates[thread_id]
        try:
            said = [one for one in reader.thread(thread_id, THREAD_PAGE) if not one.recalled]
        except inbox("reading").Refused:
            said = []
        candidate.checked_at = at
        newest = said[0] if said else None
        if newest is None or newest.at <= candidate.owner_at:
            continue
        if newest.sender_id == owner_id:
            candidate.owner_at = newest.at
            continue
        _join(record, thread_id, newest.root_id)
        if thread_id in record.items:
            continue
        record.items[thread_id] = records.Item(
            kind="thread",
            tracked_at=at,
            chat_id=candidate.chat_id,
            group=names.group(candidate.chat_id),
            who=names.sender(newest),
            at=newest.at,
            link=link(candidate.chat_id, reader.place(newest)),
            label=POSTED_AFTER,
        )
        taken.append(thread_id)
    return taken


def _table(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def reactions(record: records.Record, ask: Any, owner_id: str, at: int, notes: list[str]) -> list[str]:
    """Resolve each ongoing item whose personal-bot message has the owner's Done reaction, reading the newest
    such messages up to seven days old; `ask(path, params)` reads Lark as the owner."""
    due = sorted(
        (
            (item.bot_at, key)
            for key, item in record.items.items()
            if item.state == "ongoing" and item.bot_message and item.bot_at >= at - REACTIONS_KEPT_S
        ),
        reverse=True,
    )
    reading = inbox("reading")
    refused: list[str] = []
    resolved: list[str] = []
    for _, key in due[:REACTIONS_PER_RUN]:
        item = record.items[key]
        path = f"{reading.MESSAGES}/{quote(item.bot_message, safe='')}/reactions"
        try:
            data = ask(path, {"reaction_type": DONE, "user_id_type": "open_id", "page_size": 50})
        except reading.Refused as exc:
            refused.append(exc.said)
            continue
        done_by = {
            str(_table(one.get("operator")).get("operator_id") or "")
            for one in reading.items(data)
            if _table(one.get("reaction_type")).get("emoji_type") == DONE
        }
        if owner_id in done_by:
            item.state, item.resolved_at, item.resolved_by = "resolved", at, "reaction"
            resolved.append(key)
    if refused:
        count = len(refused)
        notes.append(
            f"Lark would not show the reactions on {count} of the personal bot's messages ({refused[0]})"
        )
    return resolved
