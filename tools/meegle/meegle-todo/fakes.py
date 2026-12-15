"""Test doubles for meegle-todo: a fake Claude Code session that answers the listed connector calls the way
the claude.ai Meegle connector answered on 2026-12-09 (synthetic names), the personal bot inside lark-send,
and the world that holds both with the clock."""

from __future__ import annotations

import html
import importlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from shed import ToolContext, ToolError
from shed.lib.shell import ShResult
from shed.registry import load_tool_module

from .tool import TOOL

connector = importlib.import_module(f"{load_tool_module('meegle-todo').__package__}.connector")
# The personal bot's recording client and the send list are the ones lark-inbox's tests use.
inbox = importlib.import_module(f"{load_tool_module('lark-inbox').__package__}.fakes")
FakeBot, SEND_LIST = inbox.FakeBot, inbox.SEND_LIST

OWNER = "7491126018028093443"
OTHER = "7012514555133820947"
NOW = 1_765_159_200  # Monday 2025-12-08 10:00 in Manila
MINUTE, HOUR, DAY = 60, 3600, 86400
MASTER, FINANCE, BE = "68e51b4bd7e0f8a009d95de0", "6a041127868ed0afaf08d56a", "6a03f64f95c8e8c78d5a91ae"
SPACES = {
    MASTER: {"name": "Master", "simple_name": "spaces", "types": [("story", "Story")]},
    FINANCE: {"name": "Finance AI", "simple_name": "4pzkfw", "types": [("task", "Task")]},
    BE: {"name": "SNSofttech BE_PH", "simple_name": "d2svz8", "types": [("task", "Task")]},
}
STATES = {
    "in_progress": "In Progress",
    "dev_done": "Dev Done",
    "testing_done": "Testing Done",
    "to_do": "To Do",
    "done": "Done",
}
NAMES = {OWNER: "Owner", OTHER: "Ana"}


def node_item(
    id_: int,
    name: str,
    *,
    space: str = MASTER,
    type_key: str = "story",
    node: tuple[str, str] = ("node_cr", "Code Review"),
    owners: list[str] | None = None,
    updated: int = NOW - HOUR,
    ahead: tuple[tuple[str, str], ...] = (),
) -> dict[str, Any]:
    """A node-flow work item whose current node is `node`, owned by `owners` (the owner by default). `ahead`
    are nodes not reached yet that the owner also owns, such as the end node Done."""
    held = [OWNER] if owners is None else owners
    return {
        "id": id_,
        "name": name,
        "space": space,
        "type": type_key,
        "pattern": "Node",
        "node": node,
        "owners": held,
        "archived": False,
        "updated": updated,
        "ahead": list(ahead),
    }


def state_item(
    id_: int,
    name: str,
    *,
    space: str = FINANCE,
    type_key: str = "task",
    state: str = "in_progress",
    owners: list[str] | None = None,
    archived: bool = False,
    updated: int = NOW - HOUR,
) -> dict[str, Any]:
    """A state-flow work item in `state`, whose current owners are `owners` (the owner by default)."""
    held = [OWNER] if owners is None else owners
    return {
        "id": id_,
        "name": name,
        "space": space,
        "type": type_key,
        "pattern": "State",
        "state": state,
        "owners": held,
        "archived": archived,
        "updated": updated,
    }


def report(
    id_: int,
    name: str,
    *,
    state: str = "to_do",
    week: str = "last_week",
    space: str = BE,
    type_key: str = "task",
) -> dict[str, Any]:
    """A work item the owner created in `week` (last_week or current_week), as the weekly search finds it."""
    return {"id": id_, "name": name, "space": space, "type": type_key, "state": state, "week": week}


def utc_text(at: int) -> str:
    return datetime.fromtimestamp(at, UTC).strftime("%Y-%m-%d %H:%M:%S")


class FakeMeegle:
    """Meegle behind the connector: the work items, and what each read tool answers about them."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, int], dict[str, Any]] = {}
        self.spaces = dict(SPACES)
        self.no_time: set[int] = set()
        """Ids an update-time search leaves out of its answer."""
        self.unlisted: set[str] = set()
        """Spaces the to-do still shows but a lookup by key finds nothing for."""
        self.lookup_names: dict[str, str] = {}
        """Names a lookup by key gives instead of the to-do's."""
        self.reports: list[dict[str, Any]] = []
        """Work items the owner created last week or this week (see `report`)."""

    def put(self, *items: dict[str, Any]) -> None:
        for one in items:
            self.items[(one["space"], one["id"])] = one

    def drop(self, one: dict[str, Any]) -> None:
        self.items.pop((one["space"], one["id"]))

    def todo(self) -> list[dict[str, Any]]:
        """The owner's to-do as `list_todo` lists it: work items they own a current step of, not finished,
        and one more row for each node ahead they own, listed first as Meegle did on 2026-12-10."""
        out = []
        for one in self.items.values():
            if one["archived"] or one["space"] not in self.spaces:
                continue
            node = one.get("node")
            out.extend(self._row(one, ahead) for ahead in one.get("ahead", []))
            if OWNER in one["owners"]:
                out.append(self._row(one, node))
        return out

    def _row(self, one: dict[str, Any], node: tuple[str, str] | None) -> dict[str, Any]:
        return {
            "work_item_info": {
                "work_item_id": one["id"],
                "work_item_type_key": one["type"],
                "work_item_name": one["name"],
            },
            "project_key": one["space"],
            "project_name": self.spaces[one["space"]]["name"],
            "schedule": {"start_time": "", "end_time": ""},
            "node_info": {
                "node_name": node[1] if node else "",
                "node_state_key": f"node_{node[0]}_{one['id']}" if node else "",
            },
            "state_info": {
                "start_state_key_name": "" if node else STATES[one["state"]],
                "end_state_key_name": "",
            },
        }

    def brief(self, space: str, item_id: str) -> dict[str, Any] | str:
        """`get_workitem_brief`, or the error text Meegle gives for a work item it won't show."""
        one = self.items.get((space, int(item_id)))
        if one is not None and space not in self.spaces:
            return "Meegle API error: no permission to read this space (10001)"
        if one is None:
            return "Meegle API error: work item not found (1000051135)"
        people = [{"key": key, "name": NAMES.get(key, ""), "email": ""} for key in one["owners"]]
        node = one.get("node")
        status = (
            {"key": "sub_stage_x", "name": "Doing"}
            if node
            else {"key": one["state"], "name": STATES[one["state"]]}
        )
        if one["archived"]:
            status = {"key": "done", "name": "Done"}
        return {
            "work_item_attribute": {
                "owned_project": {
                    "key": space,
                    "simple_name": self.spaces[space]["simple_name"],
                    "name": self.spaces[space]["name"],
                },
                "work_item_id": str(one["id"]),
                "work_item_name": one["name"],
                "work_item_type": {
                    "key": one["type"],
                    "name": dict(self.spaces[space]["types"])[one["type"]],
                },
                "work_item_mod": "Node-driven workflow" if node else "State-driven workflow",
                "work_item_status": status,
                "update_time": datetime.fromtimestamp(one["updated"], UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
            "work_item_fields": [
                {"key": "current_status_operator", "name": "Current owner", "value": people}
            ],
            "work_item_current_node": (
                [{"id": node[0], "name": node[1], "owners": people}] if node and not one["archived"] else []
            ),
        }

    def mql(self, space: str, query: str) -> dict[str, Any]:
        """`search_by_mql` for the update times of the work items whose ids the query lists, or for the work
        items the owner created last week or this week."""
        if "RELATIVE_DATETIME_EQ(`start_time`" in query:
            return self._created(space, query)
        listed = re.search(r"in \(([^)]*)\)", query)
        assert listed is not None, query
        ids = [int(n) for n in listed.group(1).split(",")]
        rows = [
            {
                "moql_field_list": [
                    {"key": "work_item_id", "value_type": "long_value", "value": {"long_value": i}},
                    {
                        "key": "updated_at",
                        "value_type": "string_value",
                        "value": {"string_value": utc_text(self.items[(space, i)]["updated"])},
                    },
                ]
            }
            for i in ids
            if (space, i) in self.items and i not in self.no_time
        ]
        return {"list": [{"group_infos": [{"group_id": "1"}], "count": len(rows)}], "data": {"1": rows}}

    def _created(self, space: str, query: str) -> dict[str, Any]:
        assert "`owner` = current_login_user()" in query, query
        week = re.search(r"RELATIVE_DATETIME_EQ\(`start_time`, '(last_week|current_week)'\)", query)
        assert week is not None, query
        table = re.search(r"FROM `([^`]*)`\.`([^`]*)`", query)
        assert table is not None, query
        rows = [
            {
                "moql_field_list": [
                    {"key": "work_item_id", "value_type": "long_value", "value": {"long_value": one["id"]}},
                    {"key": "name", "value_type": "string_value", "value": {"string_value": one["name"]}},
                    {
                        "key": "work_item_status",
                        "value_type": "key_label_value_list",
                        "value": {
                            "key_label_value_list": [{"key": one["state"], "label": STATES[one["state"]]}]
                        },
                    },
                ]
            }
            for one in self.reports
            if one["space"] == space
            and one["week"] == week.group(1)
            and (self.spaces[space]["name"], one["type"]) == (table.group(1), table.group(2))
        ]
        return {"list": [{"group_infos": [{"group_id": "1"}], "count": len(rows)}], "data": {"1": rows}}

    def answer(self, tool: str, args: dict[str, Any]) -> dict[str, Any] | str:
        if tool == "search_project_info":
            # Without a key the real tool lists only recently visited spaces; the tool must not ask that way.
            key = args.get("project_key")
            assert key, "search_project_info was called without a project_key"
            known = None if key in self.unlisted else self.spaces.get(key)
            projects = (
                [
                    {
                        "project_key": key,
                        "name": self.lookup_names.get(key, known["name"]),
                        "simple_name": known["simple_name"],
                    }
                ]
                if known
                else []
            )
            return {
                "projects": projects,
                "pagination": {"page_num": 1, "total": len(projects), "has_more": False},
            }
        if tool == "list_workitem_types":
            types = self.spaces[args["project_key"]]["types"]
            return {"list": [{"type_key": k, "name": n, "is_disable": 2} for k, n in types]}
        if tool == "get_workitem_brief":
            return self.brief(args["project_key"], args["work_item_id"])
        if tool == "search_by_mql":
            return self.mql(args["project_key"], args["mql"])
        raise AssertionError(f"unexpected call {tool} {args}")


class FakeClaude:
    """Stands in for `claude -p`: reads the listed calls (or the paging instruction) from the prompt and
    writes    the stream-json a real session writes, with each connector answer as a tool_result."""

    def __init__(self, meegle: FakeMeegle) -> None:
        self.meegle = meegle
        self.argv: list[list[str]] = []
        self.sessions: list[list[tuple[str, dict[str, Any]]]] = []
        self.errors: dict[str, str] = {}
        """A connector error text to answer for a tool, instead of its data."""
        self.skip: set[str] = set()
        self.no_tools = False
        self.exit_code = 0
        self.timeout = False
        self.garbled: set[str] = set()
        self.stop_paging_after: int | None = None
        self.result_error: str | None = None
        self.extra: list[tuple[str, dict[str, Any], str]] = []
        """Calls the model makes unasked: (tool, arguments, error text, or '' to answer with data)."""
        self.bad_id = False
        self.paging_extra: dict[str, Any] = {}
        """Arguments the model adds to every to-do paging call."""
        self.page_as_text = False
        self.short_page: int | None = None
        """Cut each to-do page to this many items, the total unchanged."""

    def start(self, args: list[str], cwd: Path, env: dict[str, str], timeout: float) -> ShResult:
        self.argv.append(list(args))
        if self.timeout:
            raise ToolError(f"{args[0]} timed out after {timeout}s")
        prompt = args[args.index("-p") + 1]
        calls = self._calls(prompt)
        self.sessions.append(calls)
        lines: list[dict[str, Any]] = [{"type": "system", "subtype": "init"}]
        for n, (tool, call_args) in enumerate(calls):
            if tool in self.skip or self.no_tools:
                continue
            use = {
                "type": "tool_use",
                "id": f"toolu_{n}",
                "name": connector.PREFIX + tool,
                "input": call_args,
            }
            lines.append({"type": "assistant", "message": {"content": [use]}})
            lines.append(
                {"type": "user", "message": {"content": [self._result(f"toolu_{n}", tool, call_args)]}}
            )
        for n, (tool, call_args, error) in enumerate(self.extra):
            use = {
                "type": "tool_use",
                "id": f"extra_{n}",
                "name": connector.PREFIX + tool,
                "input": call_args,
            }
            lines.append({"type": "assistant", "message": {"content": [use]}})
            if error:
                result = {
                    "type": "tool_result",
                    "tool_use_id": f"extra_{n}",
                    "is_error": True,
                    "content": [{"type": "text", "text": error}],
                }
            else:
                result = self._result(f"extra_{n}", tool, call_args)
            lines.append({"type": "user", "message": {"content": [result]}})
        lines.append(
            {
                "type": "result",
                "subtype": self.result_error or "success",
                "is_error": bool(self.result_error),
                "total_cost_usd": 0.0148,
                "duration_ms": 15000,
                "num_turns": len(calls) + 1,
            }
        )
        stdout = "\n".join(json.dumps(line) for line in lines) + "\n"
        return ShResult(stdout=stdout, stderr="", code=self.exit_code)

    def _calls(self, prompt: str) -> list[tuple[str, dict[str, Any]]]:
        if connector.PAGING_MARK in prompt:
            todo = self.meegle.todo()
            pages = max(1, -(-len(todo) // connector.PAGE))
            last = min(pages, connector.MAX_PAGES, self.stop_paging_after or connector.MAX_PAGES)
            numbers: list[Any] = [str(n) if self.page_as_text else n for n in range(1, last + 1)]
            base = {"action": "todo", "todo_scope": "all"}
            return [("list_todo", {**base, "page_num": n, **self.paging_extra}) for n in numbers]
        listed = prompt.split("<calls>")[1].split("</calls>")[0]
        return [(call["tool"], call["args"]) for call in json.loads(listed)]

    def _result(self, use_id: str, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        if tool in self.errors:
            return {
                "type": "tool_result",
                "tool_use_id": use_id,
                "is_error": True,
                "content": [{"type": "text", "text": self.errors[tool]}],
            }
        if tool == "list_todo":
            todo = self.meegle.todo()
            asked = args["page_num"]
            page = int(asked) if str(asked).isdecimal() else 0  # a real page is a number
            if self.bad_id and todo:
                todo = [
                    {**todo[0], "work_item_info": {**todo[0]["work_item_info"], "work_item_id": "abc"}},
                    *todo[1:],
                ]
            data: dict[str, Any] | str = {
                "total": len(todo),
                "list": todo[(page - 1) * connector.PAGE : page * connector.PAGE][: self.short_page],
                "session_id": "s1",
            }
        else:
            data = self.meegle.answer(tool, args)
        if isinstance(data, str):
            return {
                "type": "tool_result",
                "tool_use_id": use_id,
                "is_error": True,
                "content": [{"type": "text", "text": data}],
            }
        text = "not json {" if tool in self.garbled else json.dumps(data)
        content = [{"type": "text", "text": text}, {"type": "text", "text": "log_id: 2026120915000000"}]
        return {"type": "tool_result", "tool_use_id": use_id, "content": content}

    def tools(self, session: int) -> list[str]:
        return [tool for tool, _ in self.sessions[session]]


class World:
    """Everything outside the tool: Meegle behind a fake Claude Code, the bot, the clock and the files."""

    def __init__(self, folder: Path) -> None:
        self.meegle = FakeMeegle()
        self.claude = FakeClaude(self.meegle)
        self.bot = FakeBot()
        self.now = NOW
        self.folder = folder
        self.logs: list[str] = []

    def run(self, **flags: Any) -> tuple[Any, str]:
        result = TOOL.run(TOOL.input(**flags), ToolContext(cwd=self.folder, log=self.logs.append))
        assert TOOL.render is not None
        return result, TOOL.render(result)

    def settings(self, text: str) -> None:
        (self.folder / "meegle.toml").write_text(text, encoding="utf-8")


def failed(world: World, **flags: Any) -> str:
    with pytest.raises(ToolError) as caught:
        world.run(**flags)
    return str(caught.value)


def alerts(world: World) -> list[tuple[str, str, str]]:
    """What was posted, without the morning list (the reminder run posts it whenever anything is open)."""
    return [sent for sent in world.bot.sent() if "open on your Meegle to-do" not in sent[1]]


def buttons(world: World) -> list[tuple[str, str]]:
    """Each button the posted cards carry: its words and the address it opens."""
    out = []
    for body in world.bot.posts:
        elements = (
            json.loads(body["content"])["body"]["elements"] if body["msg_type"] == "interactive" else []
        )
        out += [
            (element["text"]["content"], element["behaviors"][0]["default_url"])
            for element in elements
            if element["tag"] == "button"
        ]
    return out


_LINKED = re.compile(r"\[(.*)\]\((https://[^)]+)\)")
_ADDRESS = re.compile(r"\[[^\]]*\]\((https?://[^)]+)\)")
Space = tuple[str, list[list[str]]]


def _read_row(row: dict[str, Any]) -> list[str]:
    """A table row as the owner reads it: the work item's name and link, its step, and its untouched tag."""
    linked = _LINKED.fullmatch(row["c0"])
    name, link = (linked[1], linked[2]) if linked else (row["c0"], "")
    return [html.unescape(name), link, row["c1"], "".join(tag["text"] for tag in row["c2"])]


def reminders(world: World) -> list[tuple[str, list[Space], str]]:
    """Each morning list posted: its title, each space's name with its table rows, and the closing line."""
    out = []
    for body in world.bot.posts:
        card = json.loads(body["content"])
        title = card.get("header", {}).get("title", {}).get("content", "")
        if body["msg_type"] != "interactive" or "open on your Meegle to-do" not in title:
            continue
        spaces: list[Space] = []
        closing = ""
        for element in card["body"]["elements"]:
            if element["tag"] == "table":
                spaces[-1][1].extend(_read_row(row) for row in element["rows"])
            elif element["content"].startswith("**"):
                spaces.append((html.unescape(element["content"].strip("*")), []))
            else:  # a link reads as its address
                closing = html.unescape(_ADDRESS.sub(r"\1", element["content"]))
        out.append((title, spaces, closing))
    return out
