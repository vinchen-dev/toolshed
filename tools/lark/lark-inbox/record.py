"""The record of what became of each message that mentioned the owner: one owner-only JSON file under the
shed's state folder, replaced whole on every save.

It holds ids, times and names, never message text, and an entry leaves seven days after it was found.
"""

from __future__ import annotations

import fcntl
import importlib
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from shed import ToolError
from shed.registry import load_tool_module

State = Literal["announced", "before", "listed", "left-out", "refused", "unreadable"]
"""A mention alert was posted (announced), it was there before alerts began (before), it is in the default
chat and only shown (listed), or it is not a mention of the owner (left-out). Lark would not show it on one
run and the next reads it again (refused), or would not twice and the owner was told so (unreadable)."""


class Entry(BaseModel):
    found_at: int
    state: State
    why: str = ""
    at: int = 0
    chat_id: str = ""
    group: str = ""
    sender: str = ""
    in_thread: bool = False


class Record(BaseModel):
    began: int | None = None
    """When the first run with --notify took stock; None until then."""
    searched_until: int | None = None
    """The time of the last search that left nothing behind it."""
    stopped_said: bool = False
    """Whether the owner has been told that alerts stopped for want of a sign-in."""
    entries: dict[str, Entry] = {}


def folder() -> Path:
    return Path(os.environ.get("SHED_STATE_DIR") or Path.home() / ".local" / "state" / "shed") / "lark-inbox"


def path() -> Path:
    return folder() / "record.json"


def load() -> Record:
    """The saved record, or an empty one when no run has saved yet."""
    try:
        text = path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return Record()
    except (OSError, UnicodeDecodeError) as exc:
        raise _unreadable(getattr(exc, "strerror", None) or type(exc).__name__) from exc
    try:
        return Record.model_validate_json(text)
    except ValidationError as exc:
        raise _unreadable("it is not a mention record") from exc


def _unreadable(why: str) -> ToolError:
    return ToolError(
        f"Cannot read the mention record in {path()} ({why}); remove the file and alerts begin afresh, "
        "announcing nothing that is already there"
    )


def save(record: Record) -> None:
    """Write the record owner-only and swap it in whole, so a reader never sees half a file."""
    target = path()
    session = importlib.import_module(f"{load_tool_module('lark-login').__package__}.session")
    try:
        session.write_owner_only(target, record.model_dump_json())
    except OSError as exc:
        why = exc.strerror or type(exc).__name__
        raise ToolError(f"Could not save the mention record to {target} ({why})") from exc


def pruned(record: Record, since: int) -> Record:
    """The record without the entries found before `since`."""
    kept = {key: entry for key, entry in record.entries.items() if entry.found_at >= since}
    return record.model_copy(update={"entries": kept})


@contextmanager
def locked() -> Iterator[None]:
    """One announcing run at a time: a second one waits here, then finds what the first recorded."""
    target = folder() / "record.lock"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(target, os.O_WRONLY | os.O_CREAT, 0o600)
    except OSError as exc:
        why = exc.strerror or type(exc).__name__
        raise ToolError(f"Could not lock the mention record in {target.parent} ({why})") from exc
    with os.fdopen(fd, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield
