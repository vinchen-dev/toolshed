"""meegle-todo's weekly report check through its run(): the weekly report space left out of alerts and the
reminder, and last week's and this week's reports looked for each reminder morning, posted only when due."""

from __future__ import annotations

import importlib
from typing import Any

from shed.registry import load_tool_module

module = load_tool_module("meegle-todo")
fakes = importlib.import_module(f"{module.__package__}.fakes")
BE, DAY, HOUR, NOW = fakes.BE, fakes.DAY, fakes.HOUR, fakes.NOW
state_item, report = fakes.state_item, fakes.report
WEEKLY = f'weekly_report = "{BE}/task"\n'
LINK = "https://project.larksuite.com/d2svz8/task/detail"
FRIDAY = NOW + 4 * DAY  # NOW is a Monday


def weekly_space(world: Any) -> None:
    """The weekly report is set, and an item of its space is on the to-do, so the job knows the space."""
    world.settings(WEEKLY)
    world.meegle.put(state_item(50, "Old week", space=BE, state="to_do"))


def weekly_searches(world: Any) -> list[str]:
    return [
        args["mql"]
        for session in world.claude.sessions
        for tool, args in session
        if tool == "search_by_mql" and "RELATIVE_DATETIME_EQ" in args["mql"]
    ]


def test_the_weekly_report_space_is_left_out_of_alerts_and_the_reminder(world: Any) -> None:
    weekly_space(world)
    world.meegle.put(
        state_item(1, "Active"), state_item(2, "Older week", space=BE, state="to_do", updated=NOW - 9 * DAY)
    )
    world.meegle.reports.append(report(9, "Vince", state="dev_done"))
    world.run(notify=True)
    world.meegle.put(state_item(3, "New week", space=BE, state="to_do"))

    todo, _ = world.run(notify=True, remind_now=True)

    assert [item.name for item in todo.items] == ["Active"]
    assert (todo.reminder, todo.joined) == ("sent", 0)
    assert [title for _, title, _ in world.bot.sent()] == ["1 open on your Meegle to-do"] * 2
    assert all("week" not in text for _, _, text in world.bot.sent())


def test_with_no_report_created_last_week_the_reminder_morning_posts_that(world: Any) -> None:
    weekly_space(world)

    todo, text = world.run(notify=True)

    assert world.bot.sent() == [
        (
            "oc_private",
            "Weekly report not created",
            "You haven't created last week's weekly report in SNSofttech BE_PH yet.\n\n"
            "This week: not created yet",
        )
    ]
    assert todo.weekly_report == "not created"
    assert "Weekly report: not created" in text
    query = (
        "SELECT `work_item_id`, `name`, `work_item_status` FROM `SNSofttech BE_PH`.`task` "
        "WHERE `owner` = current_login_user() AND RELATIVE_DATETIME_EQ(`start_time`, '{}')"
    )
    assert weekly_searches(world) == [query.format("last_week"), query.format("current_week")]


def test_a_report_of_last_week_not_set_to_done_is_posted_with_its_step_and_link(world: Any) -> None:
    weekly_space(world)
    world.meegle.reports.append(report(7, "Vince", state="to_do"))

    todo, _ = world.run(notify=True)

    assert world.bot.sent() == [
        (
            "oc_private",
            "Weekly report not done",
            "Last week's weekly report in SNSofttech BE_PH isn't set to done yet.\n\n"
            f"Last week: Vince · To Do\n{LINK}/7\n\nThis week: not created yet",
        )
    ]
    assert todo.weekly_report == "not done"


def test_a_done_report_posts_nothing_before_friday(world: Any) -> None:
    weekly_space(world)
    world.meegle.reports += [report(7, "Vince", state="to_do"), report(8, "Vince again", state="dev_done")]

    todo, _ = world.run(notify=True)

    assert world.bot.sent() == []
    assert todo.weekly_report == "done"


def test_on_friday_a_missing_report_for_this_week_is_posted(world: Any) -> None:
    weekly_space(world)
    world.meegle.reports.append(report(8, "Vince", state="dev_done"))
    world.now = FRIDAY

    todo, _ = world.run(notify=True)

    assert world.bot.sent() == [
        (
            "oc_private",
            "This week's weekly report not created",
            "You haven't created this week's weekly report in SNSofttech BE_PH yet.\n\n"
            f"Last week: Vince · Dev Done\n{LINK}/8\n\nThis week: not created yet",
        )
    ]
    assert todo.weekly_report == "done, this week's not created"


def test_on_friday_a_report_created_this_week_posts_nothing(world: Any) -> None:
    weekly_space(world)
    world.meegle.reports += [report(8, "Vince", state="dev_done"), report(9, "vince", week="current_week")]
    world.now = FRIDAY

    todo, _ = world.run(notify=True)

    assert world.bot.sent() == []
    assert todo.weekly_report == "done"


def test_on_friday_both_weeks_missing_are_one_message(world: Any) -> None:
    weekly_space(world)
    world.now = FRIDAY

    world.run(notify=True)

    assert world.bot.sent() == [
        (
            "oc_private",
            "Weekly report not created",
            "You haven't created last week's weekly report in SNSofttech BE_PH yet.\n\n"
            "You haven't created this week's weekly report in SNSofttech BE_PH yet.\n\n"
            "This week: not created yet",
        )
    ]


def test_a_report_done_this_week_does_not_count_for_last_week(world: Any) -> None:
    weekly_space(world)
    world.meegle.reports.append(report(9, "vince", state="done", week="current_week"))

    todo, _ = world.run(notify=True)

    assert todo.weekly_report == "not created"
    assert world.bot.sent()[0][2].endswith(f"This week: vince · Done\n{LINK}/9")


def test_the_reports_are_looked_for_only_on_the_reminder_run(world: Any) -> None:
    weekly_space(world)
    world.now = NOW - 2 * HOUR  # 08:00, before the reminder hour
    world.run(notify=True)
    assert weekly_searches(world) == []
    world.now = NOW
    world.run(notify=True)
    world.now = NOW + HOUR

    todo, _ = world.run(notify=True)

    assert len(weekly_searches(world)) == 2
    assert todo.weekly_report == ""
    assert [title for _, title, _ in world.bot.sent()] == ["Weekly report not created"]


def test_without_a_weekly_report_set_nothing_is_looked_for(world: Any) -> None:
    world.meegle.put(state_item(50, "Old week", space=BE, state="to_do"))

    world.run(notify=True)

    assert weekly_searches(world) == []
