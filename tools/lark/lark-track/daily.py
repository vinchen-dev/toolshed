"""The daily list: when it is due, and the card that lists what is ongoing.

It is due on the first --work run at or after each list hour on a list day, once per hour, so a machine that
was asleep at the hour posts it when it wakes, the same day only. Only the latest hour due is posted.
"""

from __future__ import annotations

import json
from datetime import datetime

from shed.lib.manila import MANILA

from . import record as records
from .settings import Settings

DAILY_ROWS = 50
SATURDAY = 5
NOT_A_DAY = "not a list day"
NOT_DUE = "no list is due"
NOTHING = "nothing ongoing"
BODY = (
    "Oldest first. Resolve one with a Done reaction on the personal bot's message about it, or on the "
    "Tracked tab of the dashboard's Lark messages page."
)
COLUMNS = (
    {"title": "Since", "width": "12%"},
    {"title": "Kind", "width": "11%"},
    {"title": "Group", "width": "18%"},
    {"title": "Who", "width": "16%"},
    {"title": "About", "width": "27%"},
    {"title": "Open", "kind": "link", "width": "16%"},
)
WORDS = {"mention": "mention", "direct": "message", "thread": "thread"}
"""The Open cell's words for a mention, a private message and a thread; an added message says what it is."""


def slot(config: Settings, record: records.Record, at: int) -> tuple[str, str]:
    """(the list hour due now as "<Manila date> <hour>", '') or ('', why none is due)."""
    when = datetime.fromtimestamp(at, MANILA)
    if config.list_days == "weekdays" and when.weekday() >= SATURDAY:
        return "", NOT_A_DAY
    passed = [hour for hour in sorted(config.list_hours) if hour <= when.hour]
    due = f"{when:%Y-%m-%d} {passed[-1]:02d}" if passed else ""
    if not due or record.listed == due:
        return "", NOT_DUE
    return due, ""


def age(seconds: int) -> str:
    """How long ago, in the largest whole unit: minutes, hours or days."""
    minutes = max(seconds // 60, 1)
    if minutes < 60:
        return f"{minutes} min"
    count, unit = (minutes // 60, "hour") if minutes < 24 * 60 else (minutes // (24 * 60), "day")
    return f"{count} {unit}{'' if count == 1 else 's'}"


def _opened_as(item: records.Item) -> str:
    """The words of an item's Open cell."""
    if item.kind in WORDS:
        return WORDS[item.kind]
    return f"{item.forwarded} forwarded" if item.forwarded else item.label


def _row(item: records.Item, at: int) -> list[str]:
    since = age(at - (item.at or item.tracked_at))
    words = _opened_as(item)
    return [
        since,
        item.kind.capitalize(),
        item.group,
        item.who,
        item.note or item.label,
        f"{words} | {item.link}" if item.link else words,
    ]


def message(items: list[records.Item], at: int) -> tuple[str, str, list[str]]:
    """(title, text, card parts) listing the ongoing items oldest first, with a line for any left out."""
    from shed.ui import DEFAULT_PORT  # local: the dashboard module is heavy and only the list needs it

    ordered = sorted(items, key=lambda one: one.at or one.tracked_at)
    rows = [_row(one, at) for one in ordered[:DAILY_ROWS]]
    parts = ["table: " + json.dumps({"columns": COLUMNS, "rows": rows}, ensure_ascii=False)]
    if len(ordered) > DAILY_ROWS:
        page = f"http://127.0.0.1:{DEFAULT_PORT}/page/lark-track"
        where = "on the Tracked tab of the dashboard's Lark messages page"
        parts.append(f"text: and {len(ordered) - DAILY_ROWS} more {where}: {page}")
    return f"{len(ordered)} ongoing on your tracked list", BODY, parts
