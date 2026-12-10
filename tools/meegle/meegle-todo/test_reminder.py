"""meegle-todo's morning reminder through its run(): when it is due, what it lists, and remind_now."""

from __future__ import annotations

import importlib
from typing import Any

import httpx

from shed.registry import load_tool_module

module = load_tool_module("meegle-todo")
fakes = importlib.import_module(f"{module.__package__}.fakes")
send = load_tool_module("lark-send")
BE, DAY, HOUR, NOW = fakes.BE, fakes.DAY, fakes.HOUR, fakes.NOW
state_item, failed = fakes.state_item, fakes.failed
EARLY = NOW - 2 * HOUR  # Monday 08:00 in Manila, before the reminder hour
SATURDAY = NOW + 5 * DAY


def stale(world: Any) -> None:
    """Three work items nobody has changed for days, in two spaces; alerts began at 08:00."""
    world.meegle.put(
        state_item(1, "Oldest", updated=NOW - 5 * DAY),
        state_item(2, "Weekly", space=BE, state="to_do", updated=NOW - 3 * DAY),
        state_item(3, "Newer", updated=NOW - 2 * DAY),
    )
    world.now = EARLY
    world.run(notify=True)


def test_the_reminder_lists_the_open_items_oldest_first_by_space_with_untouched_ones_marked(
    world: Any,
) -> None:
    stale(world)
    world.now = NOW

    todo, _ = world.run(notify=True)

    ((chat, title, text),) = world.bot.sent()
    assert (chat, title) == ("oc_private", "3 open on your Meegle to-do, 3 untouched")
    assert text.split("\n\n") == [
        "Finance AI",
        "Oldest\nTask · In Progress · untouched 5 days\nhttps://project.larksuite.com/4pzkfw/task/detail/1",
        "Newer\nTask · In Progress · untouched 2 days\nhttps://project.larksuite.com/4pzkfw/task/detail/3",
        "SNSofttech BE_PH",
        "Weekly\nTask · To Do · untouched 3 days\nhttps://project.larksuite.com/d2svz8/task/detail/2",
    ]
    assert (todo.reminder, todo.posted) == ("sent", 1)


def test_an_open_item_changed_lately_is_listed_without_the_untouched_mark(world: Any) -> None:
    world.meegle.put(state_item(1, "Stale", updated=NOW - 3 * DAY), state_item(2, "Busy", updated=NOW - HOUR))
    world.now = EARLY
    world.run(notify=True)
    world.now = NOW

    world.run(notify=True)

    ((_, title, text),) = world.bot.sent()
    assert title == "2 open on your Meegle to-do, 1 untouched"
    assert text.split("\n\n") == [
        "Finance AI",
        "Stale\nTask · In Progress · untouched 3 days\nhttps://project.larksuite.com/4pzkfw/task/detail/1",
        "Busy\nTask · In Progress\nhttps://project.larksuite.com/4pzkfw/task/detail/2",
    ]


def test_with_nothing_untouched_the_title_gives_only_the_open_count(world: Any) -> None:
    world.meegle.put(state_item(1, "Busy", updated=NOW - HOUR))
    world.now = EARLY
    world.run(notify=True)
    world.now = NOW

    world.run(notify=True)

    assert [title for _, title, _ in world.bot.sent()] == ["1 open on your Meegle to-do"]


def test_the_reminder_is_sent_once_a_day(world: Any) -> None:
    stale(world)
    world.now = NOW
    world.run(notify=True)
    world.now += HOUR

    todo, _ = world.run(notify=True)

    assert len(world.bot.sent()) == 1
    assert todo.reminder == "already sent today"


def test_no_reminder_before_the_hour_on_a_weekend_or_when_switched_off(world: Any) -> None:
    stale(world)
    assert world.run(notify=True)[0].reminder == "not due yet"
    world.now = SATURDAY
    assert world.run(notify=True)[0].reminder == "not due yet"
    world.settings("reminder = false\n")
    world.now = NOW + DAY

    todo, _ = world.run(notify=True)

    assert todo.reminder == "switched off"
    assert world.bot.sent() == []


def test_every_day_sends_on_a_saturday_too(world: Any) -> None:
    world.settings('reminder_days = "every day"\n')
    stale(world)
    world.now = SATURDAY

    assert world.run(notify=True)[0].reminder == "sent"


def test_a_machine_asleep_all_monday_does_not_send_mondays_reminder_on_tuesday_morning(world: Any) -> None:
    stale(world)
    world.now = EARLY + DAY

    todo, _ = world.run(notify=True)

    assert (todo.reminder, world.bot.sent()) == ("not due yet", [])


def test_with_nothing_open_nothing_is_posted_that_day(world: Any) -> None:
    world.now = EARLY
    world.run(notify=True)
    world.now = NOW
    assert world.run(notify=True)[0].reminder == "nothing open"
    world.meegle.put(state_item(2, "Stale", updated=NOW - 3 * DAY))
    world.now += HOUR

    todo, _ = world.run(notify=True)

    assert todo.reminder == "already sent today"
    assert [title for _, title, _ in world.bot.sent()] == ["Assigned to you: Stale"]


def test_a_long_reminder_lists_fifteen_and_counts_the_rest(world: Any) -> None:
    world.meegle.put(
        *(state_item(n, f"task {n} " + "x" * 120, updated=NOW - (30 - n) * DAY) for n in range(1, 21))
    )
    world.now = EARLY
    world.run(notify=True)
    world.now = NOW

    world.run(notify=True)

    ((_, title, text),) = world.bot.sent()
    assert title == "20 open on your Meegle to-do, 20 untouched"
    assert text.count("https://project.larksuite.com/4pzkfw/task/detail/") == 15
    assert text.endswith(
        "and 5 more on the dashboard's Meegle to-do page: http://127.0.0.1:8765/page/meegle-todo"
    )
    assert len(text) <= send.TEXT_CAP and "[cut:" not in text


def test_remind_now_sends_at_once_even_when_switched_off_and_counts_as_todays(world: Any) -> None:
    world.settings("reminder = false\n")
    stale(world)

    todo, _ = world.run(notify=True, remind_now=True)

    assert (todo.reminder, [title for _, title, _ in world.bot.sent()]) == (
        "sent",
        ["3 open on your Meegle to-do, 3 untouched"],
    )
    world.settings("")
    world.now = NOW
    assert world.run(notify=True)[0].reminder == "already sent today"
    assert len(world.bot.sent()) == 1


def test_remind_now_without_notify_posts_nothing(world: Any) -> None:
    stale(world)

    todo, _ = world.run(remind_now=True)

    assert (todo.reminder, world.bot.sent()) == ("run without --notify", [])


def test_the_untouched_threshold_comes_from_the_settings(world: Any) -> None:
    world.settings("untouched_days = 4\n")
    stale(world)
    world.now = NOW

    todo, _ = world.run(notify=True)

    ((_, title, text),) = world.bot.sent()
    assert title == "3 open on your Meegle to-do, 1 untouched"
    assert "Oldest\nTask · In Progress · untouched 5 days\n" in text
    assert "Newer\nTask · In Progress\n" in text
    assert [i.name for i in todo.items if i.untouched] == ["Oldest"]


def test_a_reminder_that_fails_to_post_is_tried_again_by_the_next_run(world: Any) -> None:
    stale(world)
    world.now = NOW
    world.bot.failure = httpx.ConnectError("down")
    failed(world, notify=True)
    world.bot.failure = None
    world.now += 5 * fakes.MINUTE

    todo, _ = world.run(notify=True)

    assert (todo.reminder, len(world.bot.sent())) == ("sent", 1)


def test_a_very_long_name_is_cut_and_the_reminder_stays_within_the_text_cap(world: Any) -> None:
    world.meegle.put(state_item(1, "y" * 5000, updated=NOW - 3 * DAY))
    world.now = EARLY
    world.run(notify=True)
    world.now = NOW

    world.run(notify=True)

    ((_, _, text),) = world.bot.sent()
    first = text.split("\n\n")[1].splitlines()[0]
    assert first.endswith("…") and len(first) < 200
    assert len(text) <= send.TEXT_CAP and "[cut:" not in text


def test_a_reminder_with_outsized_step_names_keeps_its_line_for_the_rest(world: Any) -> None:
    world.meegle.put(
        *(
            fakes.node_item(n, f"review {n}", node=("node_x", "S" * 5000), updated=NOW - (30 - n) * DAY)
            for n in range(1, 17)
        )
    )
    world.now = EARLY
    world.run(notify=True)
    world.now = NOW

    world.run(notify=True)

    ((_, title, text),) = world.bot.sent()
    assert title == "16 open on your Meegle to-do, 16 untouched"
    assert text.endswith("on the dashboard's Meegle to-do page: http://127.0.0.1:8765/page/meegle-todo")
    assert len(text) <= send.TEXT_CAP and "[cut:" not in text


def mql_ids(world: Any) -> list[list[int]]:
    """The work item ids of each update-time search, per session."""
    out = []
    for session in world.claude.sessions:
        ids: list[int] = []
        for tool, args in session:
            if tool == "search_by_mql":
                ids += [int(n) for n in args["mql"].split("in (")[1].rstrip(")").split(",")]
        out.append(sorted(ids))
    return out


def test_update_times_are_asked_for_all_hourly_and_in_between_only_for_new_items(world: Any) -> None:
    world.meegle.put(state_item(1, "One", updated=NOW - 3 * DAY), state_item(2, "Two", updated=NOW - 3 * DAY))
    world.now = EARLY
    todo, _ = world.run(notify=True)
    assert mql_ids(world)[-1] == [1, 2]
    assert todo.items[0].updated_at == "2025-12-05 10:00:00"
    world.now += 15 * fakes.MINUTE
    world.meegle.put(state_item(3, "Three"))

    world.run(notify=True)

    assert mql_ids(world)[-1] == [3]
    world.now = EARLY + 30 * fakes.MINUTE + HOUR
    world.run(notify=True)
    assert mql_ids(world)[-1] == [1, 2, 3]


def test_the_run_that_sends_the_reminder_asks_every_update_time_first(world: Any) -> None:
    world.meegle.put(
        state_item(1, "Touched since", updated=NOW - 3 * DAY), state_item(2, "Stale", updated=NOW - 3 * DAY)
    )
    world.now = NOW - HOUR - 30 * fakes.MINUTE  # 08:30: the first run asks every time
    world.run(notify=True)
    world.meegle.put(state_item(1, "Touched since", updated=NOW - 40 * fakes.MINUTE))
    world.now = NOW - HOUR  # 09:00, half an hour after the last full ask: only the reminder makes it due

    world.run(notify=True)

    assert mql_ids(world)[-1] == [1, 2]
    ((_, title, text),) = world.bot.sent()
    assert title == "2 open on your Meegle to-do, 1 untouched"
    assert "Stale\nTask · In Progress · untouched" in text
    assert "Touched since\nTask · In Progress\n" in text


def test_a_space_name_with_a_backtick_skips_its_search_with_a_note(world: Any) -> None:
    world.meegle.spaces[BE] = {**world.meegle.spaces[BE], "name": "BE `ops`"}
    world.meegle.put(state_item(1, "Weekly", space=BE, state="to_do"))

    todo, _ = world.run()

    assert mql_ids(world) == [[], []]
    assert "Meegle can't be searched in BE `ops`, whose name has a backtick" in todo.notes
    assert [i.untouched for i in todo.items] == [False]


def test_an_unknown_update_time_is_not_untouched_and_is_not_asked_again_until_the_hourly_ask(
    world: Any,
) -> None:
    world.meegle.put(state_item(1, "No time", updated=NOW - 5 * DAY))
    world.meegle.no_time.add(1)
    world.now = EARLY
    world.run(notify=True)
    world.now += 15 * fakes.MINUTE
    world.claude.sessions.clear()

    todo, _ = world.run(notify=True)

    assert len(world.claude.sessions) == 1
    assert [(i.name, i.untouched) for i in todo.items] == [("No time", False)]
