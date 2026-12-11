from __future__ import annotations

import importlib
import os
from pathlib import Path
from typing import Any

import httpx
import pytest

from shed.registry import load_tool, load_tool_module

fakes = importlib.import_module(f"{load_tool_module('lark-attendance').__package__}.fakes")
at, shift, DAY = fakes.at, fakes.shift, fakes.DAY
TOOL = load_tool("lark-attendance")
SCOPE = "Access denied. One of the following scopes is required: [attendance:task:readonly]"


def test_the_registry_loads_the_tool_with_a_description_on_every_input() -> None:
    assert TOOL.name == "lark-attendance"
    assert all(field.description for field in TOOL.input.model_fields.values())


def test_a_day_is_listed_with_its_clock_times_what_lark_made_of_them_and_the_time_worked(world: Any) -> None:
    world.lark.set(shift("09:46:17", "18:52:21"))
    world.now = at("20:00")
    result, _ = world.run(days=1)
    assert [day.model_dump() for day in result.days] == [
        {
            "date": "2026-12-09",
            "weekday": "Wed",
            "clock_in": "09:46",
            "clock_in_result": "Normal",
            "clock_in_supplement": "",
            "clock_out": "18:52",
            "clock_out_result": "Normal",
            "clock_out_supplement": "",
            "shift_end": "18:46",
            "worked": "9h06",
        }
    ]


def test_a_day_off_has_no_times_and_a_supplement_is_named(world: Any) -> None:
    world.lark.set(shift(came_how="NoNeedCheck", left_how="NoNeedCheck"), day="2026-12-08")
    world.lark.set(shift("09:01:56", left_how="NoNeedCheck", left_why="Travel"))
    off, covered = world.run(days=2)[0].days
    assert (off.date, off.clock_in, off.clock_out, off.shift_end, off.worked) == (
        "2026-12-08",
        "",
        "",
        "",
        "",
    )
    assert (off.clock_in_result, off.clock_out_result) == ("NoNeedCheck", "NoNeedCheck")
    assert (covered.clock_in, covered.clock_out, covered.worked) == ("09:01", "", "")
    assert (covered.clock_out_result, covered.clock_out_supplement) == ("NoNeedCheck", "Travel")
    assert (covered.clock_in_supplement, covered.shift_end) == ("", "18:01")


def test_a_day_with_two_shifts_is_two_rows_and_a_day_lark_holds_nothing_for_is_left_out(world: Any) -> None:
    world.lark.set(shift("08:00:00", "12:00:00"), shift("13:00:00", "17:05:00"))
    world.lark.set(day="2026-12-08")
    world.now = at("20:00")
    days = world.run(days=3)[0].days
    assert [(day.date, day.clock_in, day.clock_out, day.worked) for day in days] == [
        ("2026-12-09", "08:00", "12:00", "4h00"),
        ("2026-12-09", "13:00", "17:05", "4h05"),
    ]


@pytest.mark.parametrize(
    ("today", "days", "first", "last"),
    [(DAY, 3, 20261207, 20261209), ("2026-12-02", 7, 20261126, 20261202), (DAY, 1, 20261209, 20261209)],
)
def test_lark_is_asked_as_the_bot_for_the_owners_days_up_to_today(
    world: Any, today: str, days: int, first: int, last: int
) -> None:
    world.now = at("00:30", today)
    world.run(days=days)
    assert world.lark.calls == [
        ("GET", "/contact/v3/users/ou_owner", {"user_id_type": "open_id"}),
        ("POST", fakes.RESULTS, {"user_ids": ["u_owner"], "check_date_from": first, "check_date_to": last}),
    ]


def test_the_days_lark_marks_as_without_a_clock_out_are_named(world: Any) -> None:
    world.lark.set(shift("09:10:00", left_how="Lack", left_why="Leave"), day="2026-12-06")
    world.lark.set(shift("09:23:07", left_how="Lack"), day="2026-12-07")
    world.lark.set(shift("09:44:29", "18:53:29"), day="2026-12-08")
    world.lark.set(shift("09:46:11"))
    result, text = world.run(days=4)
    assert result.no_clock_out == ["2026-12-07"]
    assert "No clock-out on: 2026-12-07\n" in text


@pytest.mark.parametrize(
    ("records", "clock", "said"),
    [
        ([], "12:00", "not clocked in"),
        ([shift(came_how="NoNeedCheck", left_how="NoNeedCheck")], "12:00", "no clock-in needed"),
        ([shift("09:46:17")], "12:00", "clocked in at 09:46, shift ends at 18:46"),
        ([shift("09:46:17")], "18:45", "clocked in at 09:46, shift ends at 18:46"),
        ([shift("09:46:17")], "18:46", "clocked in at 09:46, shift ended at 18:46, no clock-out"),
        ([shift("09:46:17", "18:52:21")], "20:00", "clocked in at 09:46, clocked out at 18:52"),
        ([shift("09:46:17", left_why="Travel")], "19:00", "clocked in at 09:46, clock-out covered (Travel)"),
        ([shift("09:46:17", left_how="NoNeedCheck")], "19:00", "clocked in at 09:46, no clock-out needed"),
        (
            [shift("08:00:00", "12:00:00"), shift("13:00:00")],
            "14:00",
            "clocked in at 13:00, shift ends at 22:00",
        ),
        (
            [shift("08:00:00"), shift("13:00:00", "17:05:00")],
            "18:00",
            "clocked in at 08:00, shift ended at 17:00, no clock-out",
        ),
        (
            [shift("08:00:00", "12:00:00"), shift("13:00:00", "17:05:00")],
            "20:00",
            "clocked in at 13:00, clocked out at 17:05",
        ),
    ],
)
def test_today_is_said_in_words(world: Any, records: list[dict[str, Any]], clock: str, said: str) -> None:
    world.lark.set(*records)
    world.now = at(clock)
    result, text = world.run()
    assert result.today == said
    assert text.splitlines()[0] == f"Today: {said}"


def test_the_listing_reads_as_a_line_for_each_day(world: Any) -> None:
    world.lark.set(shift("09:42:29", left_how="Lack"), day="2026-12-08")
    world.lark.set(shift("09:47:33", left_why="Travel"))
    assert world.run(days=2)[1] == (
        "Today: clocked in at 09:47, clock-out covered (Travel)\n"
        "2026-12-08 Tue  in 09:42 Normal  out --:-- Lack  shift end 18:42\n"
        "2026-12-09 Wed  in 09:47 Normal  out --:-- Todo (Travel)  shift end 18:47\n"
        "No clock-out on: 2026-12-08\n"
        "Reminder: run without --notify\n"
    )


def test_a_worked_day_shows_the_time_worked_and_a_day_off_only_what_lark_made_of_it(world: Any) -> None:
    world.lark.set(shift(came_how="NoNeedCheck", left_how="NoNeedCheck"), day="2026-12-08")
    world.lark.set(shift("09:46:11", "18:58:35"))
    world.now = at("20:00")
    assert world.run(days=2)[1].splitlines()[1:3] == [
        "2026-12-08 Tue  in --:-- NoNeedCheck  out --:-- NoNeedCheck",
        "2026-12-09 Wed  in 09:46 Normal  out 18:58 Normal  worked 9h12  shift end 18:46",
    ]


def test_a_plain_run_posts_and_records_nothing(world: Any, tmp_path: Path) -> None:
    world.lark.set(shift("09:46:17"))
    world.now = at("19:00")
    result, _ = world.run()
    assert (result.reminder, result.posted, result.buzzed) == ("run without --notify", 0, False)
    assert world.bot.posts == []
    assert not (tmp_path / "state").exists()


def test_a_missing_permission_names_the_one_to_enable(world: Any) -> None:
    world.lark.no_results = fakes.refusal(99991672, SCOPE)
    assert world.failed() == (
        "Lark refused to read the attendance (POST /attendance/v1/user_tasks/query failed: code=99991672 "
        f"msg={SCOPE}); enable attendance:task:readonly on the personal bot and publish a version"
    )


def test_another_refusal_is_passed_on_without_a_permission_to_enable(world: Any) -> None:
    world.lark.no_results = fakes.refusal(1225000, "System error")
    assert world.failed() == (
        "Lark refused to read the attendance "
        "(POST /attendance/v1/user_tasks/query failed: code=1225000 msg=System error)"
    )


@pytest.mark.parametrize("broken", ["no_user", "no_results"])
def test_an_unreachable_lark_is_said_plainly(world: Any, broken: str) -> None:
    setattr(world.lark, broken, httpx.ConnectError("no route to open.larksuite.com"))
    assert world.failed() == "Cannot reach Lark to read the attendance (ConnectError)"


def test_without_a_saved_sign_in_the_owner_is_not_known(world: Any) -> None:
    Path(os.environ["SHED_LARK_SESSION"]).unlink()
    assert world.failed() == (
        "No Lark sign-in is saved, so whose attendance to read is not known; run `shed lark-login`"
    )
    assert world.lark.calls == []


def test_a_bot_that_is_not_given_the_owners_user_id_names_the_permission(world: Any) -> None:
    world.lark.user_id = ""
    assert world.failed() == (
        "Lark did not give the owner's user id, which attendance is kept under; enable "
        "contact:user.employee_id:readonly on the personal bot and publish a version"
    )


@pytest.mark.parametrize("listed", ["unauthorized_user_ids", "invalid_user_ids"])
def test_an_owner_the_bot_may_not_read_is_said_with_where_to_allow_it(world: Any, listed: str) -> None:
    world.lark.listed_as = listed
    assert world.failed() == (
        f"Lark lists the owner under {listed}, so the personal bot may not read their attendance; "
        "check the bot's data scope in Lark's Attendance admin"
    )


def test_no_secret_or_place_reaches_the_result_the_text_or_an_error(world: Any) -> None:
    world.lark.set(shift("09:46:17", "18:52:21"))
    result, text = world.run()
    world.lark.no_results = fakes.refusal(99991672, SCOPE)
    seen = result.model_dump_json() + text + world.failed() + "".join(world.logs)
    assert not any(word in seen for word in ("APP-SECRET", "cli_app", "Head Office", "DEVICE", "u_owner"))
