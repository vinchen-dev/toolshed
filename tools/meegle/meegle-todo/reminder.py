"""The morning reminder: when it is due, and what it lists (every open work item, the untouched ones marked).

It is due on the first run at or after the reminder hour on a reminder day, once per Manila day, so a machine
that was asleep at the hour sends it when it wakes, the same day only.
"""

from __future__ import annotations

from datetime import datetime

from shed.lib.manila import MANILA

from .alerts import lark_alerts
from .record import Held, Record
from .settings import Settings

MAX_ENTRIES = 15
NAME_WIDTH = 120
DAY_MS = 86_400_000
SATURDAY = 5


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


def _entry(held: Held, at: int, stale: bool) -> str:
    cut = lark_alerts().cut
    where = f"{cut(held.type_name, NAME_WIDTH)} · {cut(held.step, NAME_WIDTH)}"
    if stale:
        days = (at * 1000 - held.updated_at) // DAY_MS
        where += f" · untouched {days} day{'' if days == 1 else 's'}"
    return f"{cut(held.name, NAME_WIDTH)}\n{where}\n{held.link}"


def _text(shown: list[Held], total: int, at: int, page: str, stale: set[str]) -> str:
    """The entries grouped by space, the space with the oldest entry first, and a line for the rest."""
    groups: dict[str, list[Held]] = {}
    for held in shown:
        groups.setdefault(held.space_name, []).append(held)
    parts: list[str] = []
    for space, ones in groups.items():
        parts.append(lark_alerts().cut(space, NAME_WIDTH))
        parts.extend(_entry(one, at, one.key in stale) for one in ones)
    rest = total - len(shown)
    if rest:
        parts.append(f"and {rest} more on the dashboard's Meegle to-do page: {page}")
    return "\n\n".join(parts)


def message(items: list[Held], stale: set[str], at: int, cap: int) -> tuple[str, str, int]:
    """(title, text, how many it lists) for the open work items, oldest change first, the untouched ones (keys
    in `stale`) marked, within the text cap."""
    from shed.ui import DEFAULT_PORT  # local: the dashboard module is heavy and only the reminder needs it

    page = f"http://127.0.0.1:{DEFAULT_PORT}/page/meegle-todo"
    ordered = sorted(items, key=lambda held: (held.updated_at, held.key))
    count = min(len(ordered), MAX_ENTRIES)
    text = _text(ordered[:count], len(ordered), at, page, stale)
    while len(text) > cap and count > 1:
        count -= 1
        text = _text(ordered[:count], len(ordered), at, page, stale)
    title = f"{len(ordered)} open on your Meegle to-do"
    marked = sum(1 for held in ordered if held.key in stale)
    return (f"{title}, {marked} untouched" if marked else title), text, count
