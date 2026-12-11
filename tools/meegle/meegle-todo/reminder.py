"""The morning reminder: when it is due, and what it lists (every open work item, the untouched ones marked).

It is due on the first run at or after the reminder hour on a reminder day, once per Manila day, so a machine
that was asleep at the hour sends it when it wakes, the same day only.
"""

from __future__ import annotations

import json
from datetime import datetime

from shed.lib.manila import MANILA

from .alerts import lark_alerts
from .record import Held, Record
from .settings import Settings

MAX_ENTRIES = 15
MAX_SPACES = 5
"""A card holds at most five tables, and each space gets one."""
NAME_WIDTH = 120
DAY_MS = 86_400_000
SATURDAY = 5
COLUMNS = (
    {"title": "Work item", "kind": "link", "width": "58%"},
    {"title": "Step", "width": "26%"},
    {"title": "Untouched", "kind": "tag", "width": "16%", "color": "orange"},
)


def today(at: int) -> str:
    return datetime.fromtimestamp(at, MANILA).strftime("%Y-%m-%d")


def why_not_due(config: Settings, record: Record, at: int) -> str:
    """Why the reminder is not due now, or '' when it is."""
    if not config.reminder:
        return "switched off"
    if record.reminder_day == today(at):
        return "already sent today"
    when = datetime.fromtimestamp(at, MANILA)
    if config.reminder_days == "weekdays" and when.weekday() >= SATURDAY:
        return "not due yet"
    return "not due yet" if when.hour < config.reminder_hour else ""


def _row(held: Held, at: int, stale: bool) -> list[str]:
    """One work item as a table row: its name as a link, its type and step, and how long it lay untouched."""
    cut = lark_alerts().cut
    days = (at * 1000 - held.updated_at) // DAY_MS
    untouched = f"{days} day{'' if days == 1 else 's'}" if stale else ""
    step = f"{cut(held.type_name, NAME_WIDTH)} · {cut(held.step, NAME_WIDTH)}"
    return [f"{cut(held.name, NAME_WIDTH)} | {held.link}", step, untouched]


def _grouped(ordered: list[Held]) -> dict[str, list[Held]]:
    """The first items by space, the space with the oldest change first, within the entry and space caps."""
    groups: dict[str, list[Held]] = {}
    listed = 0
    for held in ordered:
        if listed == MAX_ENTRIES:
            break
        if held.space_name in groups or len(groups) < MAX_SPACES:
            groups.setdefault(held.space_name, []).append(held)
            listed += 1
    return groups


def message(items: list[Held], stale: set[str], at: int) -> tuple[str, str, list[str], int]:
    """(title, text, card parts, how many it lists) for the open work items, oldest change first: a table per
    space under its name, the untouched ones (keys in `stale`) marked, and a line for those left out."""
    from shed.ui import DEFAULT_PORT  # local: the dashboard module is heavy and only the reminder needs it

    ordered = sorted(items, key=lambda held: (held.updated_at, held.key))
    groups = _grouped(ordered)
    blocks: list[str] = []
    for space, ones in groups.items():
        rows = [_row(one, at, one.key in stale) for one in ones]
        blocks.append(f"text: **{lark_alerts().cut(space, NAME_WIDTH)}**")
        blocks.append("table: " + json.dumps({"columns": COLUMNS, "rows": rows}, ensure_ascii=False))
    listed = sum(len(ones) for ones in groups.values())
    if len(ordered) > listed:
        page = f"http://127.0.0.1:{DEFAULT_PORT}/page/meegle-todo"
        blocks.append(f"text: and {len(ordered) - listed} more on the dashboard's Meegle to-do page: {page}")
    title = f"{len(ordered)} open on your Meegle to-do"
    marked = sum(1 for held in ordered if held.key in stale)
    # The first space's name is the card's body; every table and later name follows it as a part.
    text = blocks[0].removeprefix("text: ")
    return (f"{title}, {marked} untouched" if marked else title), text, blocks[1:], listed
