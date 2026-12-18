from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

type SetupState = Literal["ok", "attention", "missing", "absent"]
"""ok: set up. attention: works now but will not last, or does not match. missing. absent: not used here."""


@dataclass(frozen=True, slots=True)
class ToolContext:
    """Runtime information handed to every tool invocation."""

    cwd: Path
    """Directory the caller invoked the tool from. Resolve relative paths against it."""

    log: Callable[[str], None]
    """Progress or diagnostic output. Goes to stderr so stdout stays machine-readable."""


@dataclass(frozen=True, slots=True)
class Tool[I: BaseModel, R]:
    """One tool. Assign an instance to ``TOOL`` in ``tools/<name>/tool.py``."""

    name: str
    """Kebab-case name. Must equal the folder name under tools/."""

    description: str
    """One or two sentences an agent can use to decide when to call this tool."""

    input: type[I]
    """Pydantic model. Drives CLI flags, the MCP input schema and validation."""

    run: Callable[[I, ToolContext], R]
    """Does the work. Returns JSON-serialisable data (pydantic models are fine); never prints."""

    render: Callable[[R], str] | None = None
    """Optional human-friendly rendering for terminal output. Defaults to pretty JSON."""

    examples: tuple[str, ...] = ()
    """Example invocations shown by ``shed help <name>``."""

    version: str = "0.1.0"
    """The tool's own version. Bump it when the inputs or result shape change, and note it in CHANGELOG.md."""


@dataclass(frozen=True, slots=True)
class SetupRow:
    """One piece of the machine's setup on the This machine tab of the dashboard's Settings."""

    name: str
    state: SetupState
    label: str
    """Short text on the state pill, such as "installed", "9 of 9" or "not permanent"."""

    cells: dict[str, str]
    """The section's other columns by title, as plain text; words in backticks show as code."""

    fix: str = ""
    """The command that fixes the piece, shown with a copy button; empty when there is none."""


@dataclass(frozen=True, slots=True)
class SetupSection:
    """A table on the This machine tab of Settings. A tool adds its own from ``sections()`` in a ``setup.py``
    beside it."""

    title: str
    note: str
    columns: tuple[str, ...]
    """Titles of the cell columns, in order, after the name and state columns."""

    rows: list[SetupRow]
    name_title: str = "piece"
    state_title: str = "state"
    empty: str = ""
    """Shown in place of the table when there are no rows."""
