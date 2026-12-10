"""The record of the owner's Meegle to-do: what was on it at the last run, the assignment changes of the last
seven days and whether each was announced, the spaces and type names already known, the last morning reminder,
and the weekly reports found by the last weekly check.

One owner-only JSON file under the shed's state folder, replaced whole on every save.
"""

from __future__ import annotations

import importlib
from typing import Literal

from pydantic import BaseModel

from shed.registry import load_tool_module

Kind = Literal["assigned", "unassigned", "moved-on"]
State = Literal["waiting", "announced", "off", "quiet"]
"""An alert is still to be posted (waiting) or was posted (announced); alerts were switched off when the
change was found (off); a work item that moved on is never announced (quiet)."""


class Space(BaseModel):
    name: str
    simple_name: str
    lost_at: int | None = None
    """When a lookup by the space's key first found nothing; None while Meegle has it."""
    checked_at: int | None = None


class Held(BaseModel):
    """One work item on the to-do at the last run."""

    key: str
    id: int
    name: str
    space: str
    space_name: str
    type_key: str
    type_name: str
    pattern: str
    step: str
    updated_at: int
    link: str
    joined_at: int | None = None
    """When it joined the to-do; None when it was there before alerts began."""


class Entry(BaseModel):
    """One assignment change and what became of it."""

    found_at: int
    kind: Kind
    state: State
    item: str
    id: int
    name: str
    space_name: str
    type_name: str
    step: str
    link: str
    updated_at: int = 0
    new_owner: str = ""
    reason: str = ""


class WeeklyReport(BaseModel):
    """One work item the owner created in the weekly report's space and type, as the weekly check found it."""

    id: int
    name: str
    status: str
    link: str


class Record(BaseModel):
    began: int | None = None
    """When the first run with --notify took stock; None until then."""
    read_at: int | None = None
    stopped_said: bool = False
    """Whether the owner has been told that alerts stopped for want of working credentials."""
    watched: list[str] = []
    """The spaces read before; a space read for the first time takes stock without announcing."""
    held: dict[str, Held] = {}
    spaces: dict[str, Space] = {}
    """The spaces the connector last listed, by project key."""
    types: dict[str, str] = {}
    """Work item type names by "<space>/<type key>"."""
    times_at: int | None = None
    """When every held item's last-change time was last asked."""
    entries: dict[str, Entry] = {}
    reminder_day: str = ""
    """The Manila date of the last morning reminder, sent or found with nothing untouched."""
    reminder_at: int | None = None
    reminder_count: int = 0
    """How many work items the last reminder listed."""
    reminder_total: int = 0
    """How many work items were open when it was sent."""
    weekly_at: int | None = None
    """When the weekly report was last checked."""
    weekly_of: str = ""
    """The weekly report setting that check used, so a changed setting shows no stale reports."""
    weekly_last: list[WeeklyReport] = []
    weekly_this: list[WeeklyReport] = []


# The module beside lark-login keeps an owner-only record for a tool: read, saved whole, locked.
_STORE = importlib.import_module(f"{load_tool_module('lark-login').__package__}.state").Store(
    "meegle-todo",
    Record,
    "Meegle to-do record",
    "alerts begin afresh, announcing nothing already on the to-do",
)
folder, path, load, save = _STORE.folder, _STORE.path, _STORE.load, _STORE.save
pruned, locked, say_stopped = _STORE.pruned, _STORE.locked, _STORE.say_stopped
