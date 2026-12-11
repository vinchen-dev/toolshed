"""Test doubles for lark-attendance: Lark's attendance as the personal bot reads it, and the world that holds
it with the bot that posts and the clock."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import pytest

from shed import ToolContext, ToolError
from shed.lib.manila import parse_manila
from shed.registry import load_tool_module

from .tool import TOOL

inbox = importlib.import_module(f"{load_tool_module('lark-inbox').__package__}.fakes")
login, lark, sign_in, SEND_LIST = inbox.login, inbox.lark, inbox.sign_in, inbox.SEND_LIST

DAY = "2026-12-09"  # a Wednesday
MINUTE, HOUR = 60, 3600
SHIFT_S = 9 * HOUR
RESULTS = "/attendance/v1/user_tasks/query?employee_type=employee_id&ignore_invalid_users=true"


def at(clock: str, day: str = DAY) -> int:
    """A Manila wall-clock time on the day, as epoch seconds."""
    return int(parse_manila(f"{day} {clock}").timestamp())


def shift(
    came: str = "",
    left: str = "",
    *,
    day: str = DAY,
    ends: str = "",
    came_how: str = "",
    left_how: str = "",
    came_why: str = "None",
    left_why: str = "None",
) -> dict[str, Any]:
    """One shift of a day as Lark returns it: a flexible shift that ends nine hours after the clock-in.

    Without a clock-in the shift spans Lark's whole attendance day, as the real tenant answers for a day off.
    """
    starts = at(came[:5], day) if came else at("04:00", day)
    record: dict[str, Any] = {
        "check_in_record_id": "",
        "check_in_result": came_how or ("Normal" if came else "Todo"),
        "check_in_result_supplement": came_why,
        "check_in_shift_time": str(starts),
        "check_out_record_id": "",
        "check_out_result": left_how or ("Normal" if left else "Todo"),
        "check_out_result_supplement": left_why,
        "check_out_shift_time": str(at(ends, day) if ends else starts + (SHIFT_S if came else 24 * HOUR)),
    }
    for side, clock in (("check_in", came), ("check_out", left)):
        if clock:
            kept = {"check_time": str(at(clock, day)), "location_name": "Head Office", "device_id": "DEVICE"}
            record[f"{side}_record_id"], record[f"{side}_record"] = f"id_{side}", kept
    return record


class FakeAttendance:
    """Lark as the personal bot reads it: who the owner is, and their attendance results, newest day first.

    `no_user` is raised when the owner is looked up and `no_results` when the attendance is asked;
    `listed_as` names the list Lark puts the owner on instead of answering.
    """

    def __init__(self) -> None:
        self.user_id = "u_owner"
        self.days: dict[str, list[dict[str, Any]]] = {}
        self.no_user: Exception | None = None
        self.no_results: Exception | None = None
        self.listed_as = ""
        self.calls: list[tuple[str, str, Any]] = []

    def make_client(self, app_id: str, app_secret: str) -> FakeAttendance:
        return self

    def set(self, *records: dict[str, Any], day: str = DAY) -> None:
        """What Lark holds for the day from now on."""
        self.days[day] = list(records)

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        self.calls.append(("GET", path, params))
        if self.no_user is not None:
            raise self.no_user
        user = {"open_id": path.rsplit("/", 1)[1], "name": "Owner"}
        return {"data": {"user": {**user, "user_id": self.user_id} if self.user_id else user}}

    def post(self, path: str, json: dict[str, Any] | None = None) -> Any:
        self.calls.append(("POST", path, json))
        if self.no_results is not None:
            raise self.no_results
        asked = json or {}
        if self.listed_as:
            return {"data": {"user_task_results": [], self.listed_as: asked["user_ids"]}}
        results = [
            {"day": int(day.replace("-", "")), "user_id": asked["user_ids"][0], "records": records}
            for day, records in sorted(self.days.items(), reverse=True)
            if asked["check_date_from"] <= int(day.replace("-", "")) <= asked["check_date_to"]
        ]
        return {"data": {"user_task_results": results}}

    def close(self) -> None:
        pass

    def asked(self) -> list[dict[str, Any]]:
        """The body of each attendance query made."""
        return [body for method, _, body in self.calls if method == "POST"]


class World:
    """Everything outside the tool: Lark's attendance, the bot that posts, the clock and the files."""

    def __init__(self, folder: Path) -> None:
        self.lark = FakeAttendance()
        self.bot = inbox.FakeBot()
        self.now = at("12:00")
        self.folder = folder
        self.logs: list[str] = []

    def run(self, **flags: Any) -> tuple[Any, str]:
        result = TOOL.run(TOOL.input(**flags), ToolContext(cwd=self.folder, log=self.logs.append))
        assert TOOL.render is not None
        return result, TOOL.render(result)

    def check(self, clock: str, day: str = DAY, **flags: Any) -> Any:
        """The scheduled job's run at that Manila time."""
        self.now = at(clock, day)
        return self.run(notify=True, **flags)[0]

    def failed(self, **flags: Any) -> str:
        with pytest.raises(ToolError) as caught:
            self.run(**flags)
        return str(caught.value)


def refusal(code: int, said: str) -> Exception:
    return lark.LarkError(f"POST /attendance/v1/user_tasks/query failed: code={code} msg={said}")
