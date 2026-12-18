"""The daily list's settings, a card on the Lark tab of the dashboard's Settings: the hours and days
lark-track posts the tracked list to the default chat. It reads and writes only lark-track's settings file,
and the dashboard serves the card to this machine only.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from shed import ToolError
from shed.ui import esc

from . import settings
from .page import UNCHANGED, UNKNOWN
from .settings import Settings

TITLE = "Daily list in Lark"
ROUTE = "/settings/lark/lark-track"
BAD_HOURS = "List hours are one to four whole hours from 0 to 23, separated by commas; nothing was changed"
BAD_DAYS = "List days must be weekdays or every day; nothing was changed"
LIST_HELP = (
    "Posted to your default chat at each hour, only when something is ongoing. A list missed while the Mac "
    "was asleep is posted when it wakes, the same day."
)
# The dashboard has no style for a text field or a select, so the section carries its own.
FIELD = (
    'style="font:inherit;font-size:13px;min-height:28px;padding:2px 8px;border:1px solid var(--line-strong);'
    'border-radius:6px;background:var(--surface);color:inherit"'
)


def _list_form(config: Settings) -> str:
    hours = ", ".join(str(hour) for hour in config.list_hours)
    days = "".join(
        f'<option value="{value}"{" selected" if value == config.list_days else ""}>{value}</option>'
        for value in ("weekdays", "every day")
    )
    return (
        f'<p class="muted">{esc(LIST_HELP)}</p>'
        f'<form method="post" action="{ROUTE}" '
        'style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">'
        '<input type="hidden" name="action" value="list">'
        f'<label for="list_hours">Hours</label><input id="list_hours" type="text" name="list_hours" '
        f'value="{esc(hours)}" {FIELD}>'
        f'<label for="list_days">Days</label><select id="list_days" name="list_days" {FIELD}>{days}</select>'
        '<button class="primary" type="submit">Save</button></form>'
    )


def section(query: Mapping[str, str]) -> str:
    """When the daily list is posted, with a form to change it."""
    return _list_form(settings.load())


def _hours(text: str) -> list[int]:
    """One to four whole hours from 0 to 23, separated by commas, in order; anything else is refused."""
    parts = [one.strip() for one in text.split(",")]
    if not 1 <= len(parts) <= 4 or not all(re.fullmatch(r"[0-9]{1,2}", one) for one in parts):
        raise ToolError(BAD_HOURS)
    hours = sorted({int(one) for one in parts})
    if hours[-1] > 23:
        raise ToolError(BAD_HOURS)
    return hours


def _at_hours(hours: list[int]) -> str:
    shown = [f"{hour:02d}:00" for hour in hours]
    return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} and {shown[-1]}"


def submit(form: Mapping[str, str]) -> str:
    """Save the list's hours and days and say so; every value is checked before anything is written."""
    if form.get("action") != "list" or "list_hours" not in form or "list_days" not in form:
        raise ToolError(UNKNOWN)
    hours = _hours(form["list_hours"])
    days = form["list_days"]
    if days not in ("weekdays", "every day"):
        raise ToolError(BAD_DAYS)
    config = settings.load()
    changed = config.model_copy(update={"list_hours": hours, "list_days": days})
    if changed == config:
        return UNCHANGED
    settings.save(changed)
    return f"Saved: the list at {_at_hours(hours)} on {days}"
