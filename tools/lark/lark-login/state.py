"""An owner-only JSON record under the shed's state folder, for the Lark tools that keep one: read, replaced
whole on every save, and locked while a run works on it."""

from __future__ import annotations

import fcntl
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

from pydantic import BaseModel, ValidationError

from shed import ToolError

from .session import write_owner_only


class Store[Record: BaseModel]:
    """One tool's record: `what` names it in a message, and `afresh` says what removing its file means.

    The record's model has `entries`, each with the time it was found, and a `stopped_said` flag.
    """

    def __init__(self, tool: str, model: type[Record], what: str, afresh: str) -> None:
        self._tool = tool
        self._model = model
        self._what = what
        self._afresh = afresh

    def folder(self) -> Path:
        """Where the tool keeps its state."""
        return (
            Path(os.environ.get("SHED_STATE_DIR") or Path.home() / ".local" / "state" / "shed") / self._tool
        )

    def path(self) -> Path:
        return self.folder() / "record.json"

    def _unreadable(self, why: str) -> ToolError:
        return ToolError(
            f"Cannot read the {self._what} in {self.path()} ({why}); remove the file and {self._afresh}"
        )

    def load(self) -> Record:
        """The saved record, or an empty one when no run has saved yet."""
        try:
            text = self.path().read_text(encoding="utf-8")
        except FileNotFoundError:
            return self._model()
        except (OSError, UnicodeDecodeError) as exc:
            raise self._unreadable(getattr(exc, "strerror", None) or type(exc).__name__) from exc
        try:
            return self._model.model_validate_json(text)
        except ValidationError as exc:
            raise self._unreadable(f"it is not a {self._what}") from exc

    def save(self, record: Record) -> None:
        """Write the record owner-only and swap it in whole, so a reader never sees half a file."""
        target = self.path()
        try:
            write_owner_only(target, record.model_dump_json())
        except OSError as exc:
            why = exc.strerror or type(exc).__name__
            raise ToolError(f"Could not save the {self._what} to {target} ({why})") from exc

    def pruned(self, record: Record, since: int) -> Record:
        """The record without the entries found before `since`."""
        entries: dict[str, Any] = cast(Any, record).entries
        kept = {key: entry for key, entry in entries.items() if entry.found_at >= since}
        return record.model_copy(update={"entries": kept})

    @contextmanager
    def locked(self) -> Iterator[None]:
        """One working run at a time: a second one waits here, then finds what the first recorded."""
        target = self.folder() / "record.lock"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(target, os.O_WRONLY | os.O_CREAT, 0o600)
        except OSError as exc:
            why = exc.strerror or type(exc).__name__
            raise ToolError(f"Could not lock the {self._what} in {target.parent} ({why})") from exc
        with os.fdopen(fd, "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def say_stopped(
        self, record: Any, post: Callable[[], object], log: Callable[[str], None], what: str
    ) -> None:
        """Tell the owner, once, that `what` stopped for want of a sign-in; a read of Lark resets it."""
        if record.stopped_said:
            return
        try:
            post()
        except ToolError as exc:
            log(f"# could not say that {what} have stopped: {exc}")
            return
        record.stopped_said = True
        self.save(record)
