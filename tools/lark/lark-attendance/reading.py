"""The owner's attendance as Lark keeps it, read by the personal bot.

Lark answers one result for each day, with a record for each shift of that day: the clock-in and clock-out it
kept, what it made of each (Normal, Late, Lack, NoNeedCheck…), the supplement that explains one (Travel,
Leave…) and when the shift starts and ends. Where a clock was made and on which device is never read.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from shed import ToolError
from shed.registry import load_tool_module

USER_PATH = "/contact/v3/users/{open_id}"
RESULTS_PATH = "/attendance/v1/user_tasks/query?employee_type=employee_id&ignore_invalid_users=true"
READ_PERMISSION = "attendance:task:readonly"
ID_PERMISSION = "contact:user.employee_id:readonly"
REFUSED_LISTS = ("unauthorized_user_ids", "invalid_user_ids")
SETTLED = frozenset({"NoNeedCheck", "SystemCheck", "Normal", "Early", "Late"})
"""What Lark makes of a clock that leaves nothing to do: it needs none, or it has one."""
MISSING = "Lack"
NO_SUPPLEMENT = "None"
ENABLE = "on the personal bot and publish a version"


class Refused(ToolError):
    """Lark will not let the bot read the attendance until the owner changes something."""


@dataclass(frozen=True, slots=True)
class Shift:
    """One shift of one day; a time is epoch seconds, or 0 when Lark has none."""

    day: str
    clock_in: int
    clock_in_result: str
    clock_in_supplement: str
    clock_out: int
    clock_out_result: str
    clock_out_supplement: str
    ends: int

    def owes_clock_out(self) -> bool:
        """Clocked in, with a clock-out that Lark still expects and that no request covers."""
        expected = self.clock_out_result not in SETTLED and not self.clock_out_supplement
        return bool(self.clock_in) and not self.clock_out and expected


def _seconds(value: object) -> int:
    digits = str(value or "")
    return int(digits) if digits.isdigit() else 0


def _supplement(value: object) -> str:
    said = str(value or "")
    return "" if said == NO_SUPPLEMENT else said


def _shift(day: str, record: dict[str, Any]) -> Shift:
    came, left = (record.get(f"check_{side}_record") or {} for side in ("in", "out"))
    return Shift(
        day=day,
        clock_in=_seconds(came.get("check_time")),
        clock_in_result=str(record.get("check_in_result") or ""),
        clock_in_supplement=_supplement(record.get("check_in_result_supplement")),
        clock_out=_seconds(left.get("check_time")),
        clock_out_result=str(record.get("check_out_result") or ""),
        clock_out_supplement=_supplement(record.get("check_out_result_supplement")),
        ends=_seconds(record.get("check_out_shift_time")),
    )


class Reader:
    """Reads as the personal bot through the client given; the caller closes that client."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def _asked(self, call: Callable[[], Any], permission: str) -> dict[str, Any]:
        import httpx

        lark = load_tool_module("lark-send").client_module()
        try:
            answer = call()
        except lark.LarkError as exc:
            status, detail = load_tool_module("lark-app-access").classify(exc)
            if status == "scope-missing":
                raise Refused(
                    f"Lark refused to read the attendance ({detail}); enable {permission} {ENABLE}"
                ) from exc
            raise ToolError(f"Lark refused to read the attendance ({detail})") from exc
        except httpx.HTTPError as exc:
            raise ToolError(f"Cannot reach Lark to read the attendance ({type(exc).__name__})") from exc
        data = answer.get("data") if isinstance(answer, dict) else None
        return data if isinstance(data, dict) else {}

    def user_id(self, open_id: str) -> str:
        """The owner's user id in their company, which Lark keeps attendance under."""
        path = USER_PATH.format(open_id=open_id)
        data = self._asked(lambda: self._client.get(path, {"user_id_type": "open_id"}), ID_PERMISSION)
        user = data.get("user")
        found = str(user.get("user_id") or "") if isinstance(user, dict) else ""
        if not found:
            raise Refused(
                "Lark did not give the owner's user id, which attendance is kept under; "
                f"enable {ID_PERMISSION} {ENABLE}"
            )
        return found

    def shifts(self, user_id: str, first: date, last: date) -> list[Shift]:
        """Every shift of the days from `first` to `last`, oldest day first."""
        body = {
            "user_ids": [user_id],
            "check_date_from": int(f"{first:%Y%m%d}"),
            "check_date_to": int(f"{last:%Y%m%d}"),
        }
        data = self._asked(lambda: self._client.post(RESULTS_PATH, body), READ_PERMISSION)
        for name in REFUSED_LISTS:
            if user_id in (data.get(name) or []):
                raise Refused(
                    f"Lark lists the owner under {name}, so the personal bot may not read their attendance; "
                    "check the bot's data scope in Lark's Attendance admin"
                )
        results = [one for one in data.get("user_task_results") or [] if isinstance(one, dict)]
        found: list[Shift] = []
        for result in sorted(results, key=lambda one: _seconds(one.get("day"))):
            day = f"{datetime.strptime(str(result.get('day')), '%Y%m%d'):%Y-%m-%d}"
            found.extend(_shift(day, record) for record in result.get("records") or [])
        return found
