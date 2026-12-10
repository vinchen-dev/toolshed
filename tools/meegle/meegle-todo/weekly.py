"""The weekly report check: on each reminder morning, the work items the owner created last week and this week
in the weekly report's space and type. A post is due when last week's is missing or not in a Done step, or on
a Friday when this week's is missing.

The two searches go in the details session that the reminder morning runs anyway; posting is the tool's.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any, Literal

from shed.lib.manila import MANILA

from .reading import finished
from .record import WeeklyReport

Verdict = Literal["done", "not created", "not done"]
Week = Literal["last_week", "current_week"]
WEEKS: tuple[Week, Week] = ("last_week", "current_week")
FRIDAY = 4
TITLES: dict[Verdict, str] = {
    "not created": "Weekly report not created",
    "not done": "Weekly report not done",
}
HEADLINES: dict[Verdict, str] = {
    "not created": "You haven't created last week's weekly report in {space} yet.",
    "not done": "Last week's weekly report in {space} isn't set to done yet.",
}
THIS_WEEK_TITLE = "This week's weekly report not created"
THIS_WEEK_MISSING = "You haven't created this week's weekly report in {space} yet."


def friday(at: int) -> bool:
    """Whether `at` is a Friday in Manila."""
    return datetime.fromtimestamp(at, MANILA).weekday() == FRIDAY


def query(space_name: str, type_key: str, week: Week) -> str:
    """The MQL for the work items of this type that the owner created in `week`, with their status."""
    return (
        f"SELECT `work_item_id`, `name`, `work_item_status` FROM `{space_name}`.`{type_key}` "
        f"WHERE `owner` = current_login_user() AND RELATIVE_DATETIME_EQ(`start_time`, '{week}')"
    )


def reports(rows: Sequence[dict[str, dict[str, Any]]], link: Callable[[int], str]) -> list[WeeklyReport]:
    """The reports in a search's rows; a row without a numeric id is skipped."""
    out: list[WeeklyReport] = []
    for fields in rows:
        item_id = fields.get("work_item_id", {}).get("long_value")
        if not isinstance(item_id, int):
            continue
        labels = fields.get("work_item_status", {}).get("key_label_value_list") or [{}]
        status = str(labels[0].get("label") or "") if isinstance(labels[0], dict) else ""
        name = str(fields.get("name", {}).get("string_value") or item_id)
        out.append(WeeklyReport(id=item_id, name=name, status=status, link=link(item_id)))
    return out


def verdict(last: Sequence[WeeklyReport]) -> Verdict:
    """Done when any of last week's reports is in a Done step."""
    if not last:
        return "not created"
    return "done" if any(finished(one.status) for one in last) else "not done"


def message(
    said: Verdict,
    last: Sequence[WeeklyReport],
    this: Sequence[WeeklyReport],
    space_name: str,
    this_missing: bool,
) -> tuple[str, str] | None:
    """(title, text) when a post is due, else None: what is missing, then both weeks' reports and steps."""
    if said == "done" and not this_missing:
        return None
    parts = [] if said == "done" else [HEADLINES[said].format(space=space_name)]
    parts += [THIS_WEEK_MISSING.format(space=space_name)] if this_missing else []
    parts += [f"Last week: {one.name} · {one.status}\n{one.link}" for one in last]
    parts += [f"This week: {one.name} · {one.status}\n{one.link}" for one in this] or [
        "This week: not created yet"
    ]
    return (THIS_WEEK_TITLE if said == "done" else TITLES[said]), "\n\n".join(parts)
