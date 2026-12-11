"""The record of today's clock-out reminders: what the last read of Lark found, when to ask again, and how
many reminders went out.

One owner-only JSON file under the shed's state folder, replaced whole on every save. Only a run with
--notify writes it.
"""

from __future__ import annotations

import importlib

from pydantic import BaseModel

from shed.registry import load_tool_module


class Record(BaseModel):
    user_id: str = ""
    """The owner's user id in their company, which Lark keeps attendance under; asked once."""
    day: str = ""
    """The Manila date the fields below are about; a new day starts them afresh."""
    read_at: int | None = None
    next_read: int = 0
    """Lark is not asked again before this time."""
    today: str = ""
    """Today in words, as of the last read."""
    waiting: str = ""
    """Why the last read posted nothing, which holds until the next one."""
    reminded: int = 0
    reminded_at: int | None = None
    stopped_said: bool = False
    """Whether the owner has been told that the reminders stopped because Lark refuses the read."""


# The module beside lark-login keeps an owner-only record for a tool: read, saved whole, locked.
_STORE = importlib.import_module(f"{load_tool_module('lark-login').__package__}.state").Store(
    "lark-attendance",
    Record,
    "attendance record",
    "today's reminders begin afresh",
)
load, save, locked, say_stopped = _STORE.load, _STORE.save, _STORE.locked, _STORE.say_stopped
