"""Reading the owner's Meegle to-do through the claude.ai Meegle connector: the one place that knows how the
connector answers.

`list_todo` is Meegle's own "My to-do". What else a run needs (the spaces, type names, why a work item left,
and last-change times) is asked in one more session, only when it is due.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

from . import connector
from .connector import Answer, Call, SessionFailed

DOMAIN = "project.larksuite.com"
LEFT_PER_RUN = 20
TIMES_BATCH = 50
NOT_FOUND = re.compile(r"not found|permission|1000051135|10001", re.IGNORECASE)
DONE = re.compile(r"\bdone\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Found:
    """One work item on the owner's to-do, as the connector listed it."""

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
    """Meegle's last-updated time, in milliseconds; 0 until it is known."""
    link: str


@dataclass(frozen=True, slots=True)
class Gone:
    """Why a work item left the to-do: its step has other owners (unassigned), or is over (moved-on)."""

    kind: Literal["unassigned", "moved-on"]
    owners: tuple[str, ...] = ()
    reason: str = ""


UNREADABLE = Gone("unassigned", reason="You can no longer see it")


class Item(Protocol):
    """What a lookup needs of a work item, held or just found."""

    @property
    def key(self) -> str: ...
    @property
    def id(self) -> int: ...
    @property
    def space(self) -> str: ...
    @property
    def space_name(self) -> str: ...
    @property
    def type_key(self) -> str: ...
    @property
    def pattern(self) -> str: ...
    @property
    def step(self) -> str: ...


@dataclass(slots=True)
class Details:
    """What the second session found; empty parts were not asked."""

    spaces: dict[str, tuple[str, str] | None] = field(default_factory=dict)
    """Each space looked up by its key: (name, simple name), or None when Meegle has none for the owner."""
    types: dict[str, str] = field(default_factory=dict)
    """"<space>/<type key>" to the type's name."""
    gone: dict[str, Gone] = field(default_factory=dict)
    times: dict[str, int] = field(default_factory=dict)
    weekly: dict[str, list[dict[str, dict[str, Any]]]] = field(default_factory=dict)
    """The weekly report searches' rows, by query; empty when they were not asked."""


def finished(step: str) -> bool:
    """Whether a step is finished work: its name says Done (Dev Done, Testing Done, Done)."""
    return bool(DONE.search(step))


def _one_per_item(found: Iterable[Found]) -> list[Found]:
    """One entry per work item, in the order listed. A node flow is listed once per node the owner holds,
    its end node Done included before it is reached, so an unfinished step wins over a finished one."""
    kept: dict[str, Found] = {}
    for one in found:
        before = kept.get(one.key)
        if before is None or (finished(before.step) and not finished(one.step)):
            kept[one.key] = one
    return list(kept.values())


def link(simple_name: str, type_key: str, item_id: int) -> str:
    return f"https://{DOMAIN}/{simple_name}/{type_key}/detail/{item_id}"


def _utc_ms(text: str) -> int:
    """Meegle's `YYYY-MM-DD HH:MM:SS` time, which it gives in UTC, as milliseconds; 0 when it isn't one."""
    try:
        return int(datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC).timestamp() * 1000)
    except ValueError:
        return 0


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


class Reader:
    """Reads through the connector; `spaces` and `types` are what the record already knows."""

    def __init__(
        self,
        spaces: dict[str, tuple[str, str]],
        types: dict[str, str],
        cwd: Path,
        log: Callable[[str], None],
    ) -> None:
        self.spaces = spaces
        self.types = types
        self.cwd = cwd
        self.log = log
        self.notes: list[str] = []

    def todo(self, held_times: dict[str, int]) -> list[Found]:
        """The whole to-do, page by page; a page missing in the middle fails the run."""
        answers = connector.session([], page_todo=True, cwd=self.cwd, log=self.log)
        pages = sorted(answers, key=lambda answer: connector.page_number(answer) or 0)
        rows: list[dict[str, Any]] = []
        total = None
        for number, page in enumerate(pages, start=1):
            if page.error:
                raise SessionFailed(f"list_todo said: {page.error}")
            data = _dict(page.data)
            listed = [row for row in data.get("list") or [] if isinstance(row, dict)]
            if connector.page_number(page) != number or (total is not None and data.get("total") != total):
                raise SessionFailed("the to-do pages did not line up")
            total = data.get("total")
            rows.extend(listed)
            if len(listed) < connector.PAGE:
                if isinstance(total, int) and len(rows) < total:
                    raise SessionFailed("the to-do read came back with fewer items than its total")
                break
        else:
            self._check_last_page(len(pages), total)
        return _one_per_item(self._found(row, held_times) for row in rows)

    def _check_last_page(self, pages: int, total: Any) -> None:
        """Every page came back full: at the page bound that is a note, before it the read stopped early."""
        if pages >= connector.MAX_PAGES and not (isinstance(total, int) and total <= pages * connector.PAGE):
            self.notes.append(
                f"The to-do read stopped at {pages * connector.PAGE} work items; "
                "any beyond them are not listed"
            )
        elif isinstance(total, int) and total > pages * connector.PAGE:
            raise SessionFailed("the to-do read stopped before its last page")

    def _found(self, row: dict[str, Any], held_times: dict[str, int]) -> Found:
        info = _dict(row.get("work_item_info"))
        node = str(_dict(row.get("node_info")).get("node_name") or "")
        state = str(_dict(row.get("state_info")).get("start_state_key_name") or "")
        raw_id = info.get("work_item_id")
        if not str(raw_id).isdecimal():
            raise SessionFailed("a to-do item came without a work item id")
        item_id = int(str(raw_id))
        space = str(row.get("project_key") or "")
        type_key = str(info.get("work_item_type_key") or "")
        key = f"{space}/{item_id}"
        step = node or state
        return Found(
            key=key,
            id=item_id,
            name=str(info.get("work_item_name") or item_id),
            space=space,
            space_name=str(row.get("project_name") or self.spaces.get(space, (space, ""))[0]),
            type_key=type_key,
            type_name=self.types.get(f"{space}/{type_key}", type_key),
            pattern="Node" if node else "State",
            step=step,
            updated_at=held_times.get(key, 0),
            link=link(self.spaces.get(space, ("", space))[1], type_key, item_id),
        )

    def details(
        self,
        *,
        spaces: Sequence[str],
        type_spaces: Sequence[str],
        left: Sequence[Item],
        times: Sequence[Item],
        weekly: Sequence[Call] = (),
    ) -> Details:
        """One session for what is due: the spaces, type names, why items left, last-change times, and the
        weekly report searches."""
        calls: list[Call] = []
        # Without a key, search_project_info lists only recently visited spaces, so each is asked by key.
        calls += [Call("search_project_info", {"project_key": space}) for space in spaces]
        calls += [Call("list_workitem_types", {"project_key": space}) for space in type_spaces]
        asked = list(left[:LEFT_PER_RUN])
        if len(left) > LEFT_PER_RUN:
            more = len(left) - LEFT_PER_RUN
            self.notes.append(f"The next run looks at {more} more work items that left the to-do")
        calls += [
            Call("get_workitem_brief", {"project_key": one.space, "work_item_id": str(one.id)})
            for one in asked
        ]
        searches = self._time_calls(times)
        calls += [call for call, _ in searches]
        calls += weekly
        found = Details()
        if not calls:
            return found
        for answer in connector.session(calls, cwd=self.cwd, log=self.log):
            self._take(answer, found, asked, searches, weekly)
        return found

    def _time_calls(self, items: Sequence[Item]) -> list[tuple[Call, dict[int, str]]]:
        """One search per space and type, fifty ids at a time, each with the record keys of its ids."""
        groups: dict[tuple[str, str, str], list[Item]] = {}
        for one in items:
            groups.setdefault((one.space, one.space_name, one.type_key), []).append(one)
        out: list[tuple[Call, dict[int, str]]] = []
        for (space, name, type_key), ones in groups.items():
            if "`" in name or "`" in type_key:
                self.notes.append(f"Meegle can't be searched in {name}, whose name has a backtick")
                continue
            for begin in range(0, len(ones), TIMES_BATCH):
                batch = ones[begin : begin + TIMES_BATCH]
                ids = ", ".join(str(one.id) for one in batch)
                query = (
                    f"SELECT `work_item_id`, `updated_at` FROM `{name}`.`{type_key}` "
                    f"WHERE `work_item_id` in ({ids})"
                )
                keys = {one.id: one.key for one in batch}
                out.append((Call("search_by_mql", {"project_key": space, "mql": query}), keys))
        return out

    def _take(
        self,
        answer: Answer,
        found: Details,
        asked: Sequence[Item],
        searches: Sequence[tuple[Call, dict[int, str]]],
        weekly: Sequence[Call],
    ) -> None:
        if answer.tool == "get_workitem_brief":
            one = next((o for o in asked if str(o.id) == str(answer.args.get("work_item_id"))), None)
            if one is None:
                return
            if answer.error and not NOT_FOUND.search(answer.error):
                raise SessionFailed(f"get_workitem_brief said: {answer.error}")
            found.gone[one.key] = (
                UNREADABLE if answer.error else gone(one.pattern, one.step, _dict(answer.data))
            )
            return
        if answer.error:
            raise SessionFailed(f"{answer.tool} said: {answer.error}")
        data = _dict(answer.data)
        if answer.tool == "search_project_info":
            key = str(answer.args.get("project_key"))
            projects = [p for p in data.get("projects") or [] if isinstance(p, dict)]
            match = next((p for p in projects if str(p.get("project_key")) == key), None)
            found.spaces[key] = (
                (str(match.get("name") or ""), str(match.get("simple_name") or "")) if match else None
            )
        elif answer.tool == "list_workitem_types":
            space = str(answer.args.get("project_key"))
            for kind in data.get("list") or []:
                if isinstance(kind, dict) and kind.get("type_key"):
                    found.types[f"{space}/{kind['type_key']}"] = str(kind.get("name") or kind["type_key"])
        elif answer.tool == "search_by_mql":
            query = answer.args.get("mql")
            if any(query == call.args["mql"] for call in weekly):
                found.weekly[str(query)] = mql_rows(data)
                return
            keys = next((keys for call, keys in searches if call.args.get("mql") == query), {})
            found.times.update(_times(data, keys))


def mql_rows(data: dict[str, Any]) -> list[dict[str, dict[str, Any]]]:
    """An MQL answer's rows, each as field key to its value."""
    out: list[dict[str, dict[str, Any]]] = []
    for rows in _dict(data.get("data")).values():
        for row in rows if isinstance(rows, list) else []:
            fields = _dict(row).get("moql_field_list") or []
            out.append({str(f.get("key")): _dict(f.get("value")) for f in fields if isinstance(f, dict)})
    return out


def _times(data: dict[str, Any], keys: dict[int, str]) -> dict[str, int]:
    """Update times from an MQL answer, by record key."""
    out: dict[str, int] = {}
    for fields in mql_rows(data):
        item_id = fields.get("work_item_id", {}).get("long_value")
        stamp = _utc_ms(str(fields.get("updated_at", {}).get("string_value") or ""))
        if isinstance(item_id, int) and item_id in keys and stamp:
            out[keys[item_id]] = stamp
    return out


def gone(pattern: str, step: str, brief: dict[str, Any]) -> Gone:
    """Why a work item left: its step still current with other owners, or its step over."""
    attribute = _dict(brief.get("work_item_attribute"))
    if pattern == "Node" or "Node" in str(attribute.get("work_item_mod") or ""):
        nodes = [n for n in brief.get("work_item_current_node") or [] if isinstance(n, dict)]
        same = next((n for n in nodes if n.get("name") == step), None)
        if same is None:
            return Gone("moved-on")
        return Gone("unassigned", owners=_names(same.get("owners")))
    if _dict(attribute.get("work_item_status")).get("name") != step:
        return Gone("moved-on")
    fields = [f for f in brief.get("work_item_fields") or [] if isinstance(f, dict)]
    owners = next((f.get("value") for f in fields if f.get("key") == "current_status_operator"), [])
    return Gone("unassigned", owners=_names(owners))


def _names(people: Any) -> tuple[str, ...]:
    return tuple(str(_dict(p).get("name") or "someone else") for p in people or [])
