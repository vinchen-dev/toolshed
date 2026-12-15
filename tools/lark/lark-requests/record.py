"""The record of what became of each request: one owner-only JSON file under the shed's state folder, with
one folder per request beside it for the files its session reads and writes.

The record holds ids, times and states, never message text; a request's folder does hold it, and goes when
the request is done or, at the latest, when its entry leaves the record.
"""

from __future__ import annotations

import importlib
import shutil
from typing import Literal

from pydantic import BaseModel

from shed.registry import load_tool_module

from .sessions import Home

State = Literal[
    "before",
    "waiting",
    "investigating",
    "done",
    "failed",
    "stopped",
    "empty",
    "link-only",
    "refused",
    "too-old",
    "tracked",
    "untracked",
]
"""How far a request got: before, waiting and investigating come before its session ends, done, failed and
stopped after it, and empty, link-only, refused and too-old never start one. A track request never starts
one either: it is tracked, or untracked when there was nothing to track or tracking is not running."""

OWED: dict[State, str] = {
    "waiting": "waiting",
    "investigating": "investigating",
    "done": "findings",
    "failed": "failed",
    "stopped": "stopped",
    "empty": "empty",
    "link-only": "link-only",
    "refused": "refused",
    "tracked": "tracked",
    "untracked": "untracked",
}
"""The message the personal bot owes the owner for a request in each state."""


class Entry(BaseModel):
    found_at: int
    at: int
    state: State
    why: str = ""
    """Why there are no findings, in Claude Code's words or the tool's; never message text."""
    words: bool = False
    material: int = 0
    started_at: int = 0
    finished_at: int = 0
    pid: int = 0
    session_id: str = ""
    cost: float = 0.0
    told: list[str] = []
    """The messages already posted about it, by the names in OWED."""
    card: str = ""
    """The id of the card that says its session is at work, which its findings then replace."""
    mention: bool = False
    """True when it is a mention of the owner handed over by the mention alerts, not the owner's own ask."""
    direct: bool = False
    """True when what the mention alerts handed over is private messages sent to the owner, not a mention."""
    tracked: str = ""
    """The key, on lark-track's list, of the message a track request tracked or found already tracked."""

    def minutes(self) -> int | None:
        """How long its session ran, once it has ended; at least one."""
        if not self.started_at or not self.finished_at:
            return None
        return max(round((self.finished_at - self.started_at) / 60), 1)


class Record(BaseModel):
    began: int | None = None
    """When the first run with --work took stock; None until then."""
    bot_id: str = ""
    """The personal bot's own id, asked of Lark once."""
    stopped_said: bool = False
    """Whether the owner has been told that requests stopped for want of a sign-in."""
    entries: dict[str, Entry] = {}


# The module beside lark-login keeps an owner-only record for the Lark tools: read, saved whole, locked.
_STORE = importlib.import_module(f"{load_tool_module('lark-login').__package__}.state").Store(
    "lark-requests",
    Record,
    "request record",
    "requests begin afresh, starting nothing that is already there",
)
folder, path, load, save = _STORE.folder, _STORE.path, _STORE.load, _STORE.save
pruned, locked, say_stopped = _STORE.pruned, _STORE.locked, _STORE.say_stopped


def home(message_id: str) -> Home:
    """The folder of one request's files."""
    return Home.named(folder() / "requests", message_id)


def check_home() -> Home:
    """The folder of the session that --check starts."""
    return Home(folder() / "check")


def sweep(record: Record) -> None:
    """Remove the request folders whose request has left the record."""
    names = {home(key).path.name for key in record.entries}
    for one in (folder() / "requests").glob("*"):
        if one.name not in names:
            shutil.rmtree(one, ignore_errors=True)
