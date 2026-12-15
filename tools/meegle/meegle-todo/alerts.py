"""Assignment alerts: what one says on its own, and as an entry of a combined alert."""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any

from shed.registry import load_tool_module

from .record import Entry

LABELS = {"assigned": "Assigned to you", "unassigned": "No longer assigned to you"}
BUTTON = "View Details"


def lark_alerts() -> Any:
    """lark-inbox's alert helpers: a time as the Lark tools show it, and the cut that keeps a name short."""
    return importlib.import_module(f"{load_tool_module('lark-inbox').__package__}.alerts")


@dataclass(frozen=True, slots=True)
class Alert:
    """One assignment change, as the owner is told about it; `key` is its entry in the record."""

    key: str
    kind: str
    name: str
    space: str
    type: str
    step: str
    link: str
    found_at: int
    new_owner: str = ""
    reason: str = ""

    @classmethod
    def of(cls, key: str, entry: Entry) -> Alert:
        return cls(
            key=key,
            kind=entry.kind,
            name=entry.name,
            space=entry.space_name,
            type=entry.type_name,
            step=entry.step,
            link=entry.link,
            found_at=entry.found_at,
            new_owner=entry.new_owner,
            reason=entry.reason,
        )

    def _where(self) -> str:
        return f"{self.space} · {self.type} · {self.step}"

    def _who(self) -> str:
        if self.reason:
            return self.reason
        return f"Now owned by {self.new_owner}" if self.new_owner else "Nobody owns this step now"

    def title(self) -> str:
        label = LABELS[self.kind]
        cap = int(load_tool_module("lark-send").TITLE_CAP)
        return f"{label}: {lark_alerts().cut(self.name, cap - len(label) - 2)}"

    def _said(self) -> str:
        lines = [self._where()]
        if self.kind == "unassigned":
            lines.append(self._who())
        return "\n".join([*lines, f"Found {lark_alerts().manila(self.found_at)}"])

    def text(self) -> str:
        return f"{self._said()}\n{self.link}"

    def card(self) -> dict[str, Any]:
        """This change on its own as lark-send input, its link a button as in the mention alerts."""
        if not self.link.startswith("https://"):
            return {"title": self.title(), "text": self.text()}
        return {"title": self.title(), "text": self._said(), "part": [f"button: {BUTTON} | {self.link}"]}

    def entry(self) -> str:
        """This change inside a combined alert."""
        where = self._where() + (f" · {self._who()}" if self.kind == "unassigned" else "")
        return f"{LABELS[self.kind]}: {self.name}\n{where}\n{self.link}"


def heading(count: int) -> str:
    return f"{count} Meegle assignment change{'' if count == 1 else 's'}"
