"""Helpers for the rows of the This machine tab of the dashboard's Settings, shared by the host's checks and
a tool's setup.py."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

from shed.define import SetupRow

AGENT_NAMES = {"claude": "Claude Code", "codex": "Codex"}
UV_SCRIPT = "curl -LsSf https://astral.sh/uv/install.sh | sh"  # the runbook's uv install without Homebrew


def tilde(text: str | Path, home: Path) -> str:
    """The text with the home folder written as ~; a longer folder name that only starts the same is left."""
    return re.sub(rf"{re.escape(str(home))}(?![\w.-])", "~", str(text))


def counted(count: int, one: str, many: str) -> str:
    """The count with the words that agree with it: "1 thing is missing", "2 things are missing"."""
    return f"{count} {one if count == 1 else many}"


def skill_links_row(
    name: str, links: Sequence[tuple[str, str]], folder: Path, home: Path, fix: str
) -> SetupRow:
    """A row for skills linked into one folder; each link is (skill, linked | missing | conflict)."""
    missing = [skill for skill, state in links if state == "missing"]
    in_the_way = [
        f"something else is at `{tilde(folder / s, home)}`" for s, state in links if state == "conflict"
    ]
    label = f"{sum(state == 'linked' for _, state in links)} of {len(links)}"
    if missing:
        detail = "; ".join([f"not linked: {', '.join(missing)}", *in_the_way])
        return SetupRow(name, "missing", label, {"detail": detail}, fix)
    if in_the_way:
        return SetupRow(name, "attention", label, {"detail": "; ".join(in_the_way)})
    return SetupRow(name, "ok", label, {"detail": f"linked in `{tilde(folder, home)}`"})
