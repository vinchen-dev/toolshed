from __future__ import annotations

import importlib
import os
from pathlib import Path
from typing import Any

import httpx
import pytest

from shed.registry import load_tool_module

fakes = importlib.import_module(f"{load_tool_module('lark-attendance').__package__}.fakes")
at, shift = fakes.at, fakes.shift
CHAT = "oc_private"
SOON = "You clocked in at 09:46. Remember to clock out when you leave."
ENDED = "Clock out: your shift ended at 18:46"
OWED = "You clocked in at 09:46 and Lark has no clock-out for today."
LAST = "This is the last one today."
NO_BUZZ = (
    "PATCH /im/v1/messages/om_sent_1/urgent_app failed: code=99991672 msg=Access denied. "
    "One of the following scopes is required: [im:message.urgent, im:message.urgent:app_send]"
)
NO_READ = "Access denied. One of the following scopes is required: [attendance:task:readonly]"


def then(clock: str) -> str:
    return f"The next one comes at {clock} unless you clock out."


def notes(world: Any) -> list[str]:
    """The note under each reminder posted."""
    return [text.split("\n\n")[1] for _, _, text in world.bot.sent()]


def test_nothing_is_posted_before_the_first_reminder_time(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    result = world.check("18:15")
    assert (result.posted, result.reminder) == (0, "next reminder at 18:16")
    assert result.today == "clocked in at 09:46, shift ends at 18:46"
    assert world.bot.posts == []


def test_thirty_minutes_before_the_shift_ends_the_owner_is_reminded_and_buzzed(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    result = world.check("18:16")
    assert (result.posted, result.buzzed, result.reminder) == (1, True, "sent, 1 of 4")
    assert world.bot.sent() == [
        (CHAT, "Your shift ends in 30 minutes, at 18:46", f"{SOON}\n\nReminder 1 of 4. {then('18:41')}")
    ]
    assert world.bot.buzzes == [("om_sent_1", ["ou_owner"])]
    assert result.notes == []


def test_the_owner_is_reminded_twice_before_the_end_at_the_end_and_a_last_time_after_it(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    said = [world.check(clock).reminder for clock in ("18:16", "18:30", "18:41", "18:46", "18:50", "18:51")]
    assert said == [
        "sent, 1 of 4",
        "next reminder at 18:41",
        "sent, 2 of 4",
        "sent, 3 of 4",
        "next reminder at 18:51",
        "sent, 4 of 4",
    ]
    assert world.bot.sent() == [
        (CHAT, "Your shift ends in 30 minutes, at 18:46", f"{SOON}\n\nReminder 1 of 4. {then('18:41')}"),
        (CHAT, "Your shift ends in 5 minutes, at 18:46", f"{SOON}\n\nReminder 2 of 4. {then('18:46')}"),
        (CHAT, ENDED, f"{OWED}\n\nReminder 3 of 4. {then('18:51')}"),
        (CHAT, ENDED, f"{OWED}\n\nReminder 4 of 4. {LAST}"),
    ]
    assert [message for message, _ in world.bot.buzzes] == [f"om_sent_{n}" for n in (1, 2, 3, 4)]
    for clock in ("18:52", "19:30", "23:00"):
        late = world.check(clock)
        assert (late.posted, late.reminder) == (0, "no more reminders today")
    assert len(world.bot.sent()) == 4


def test_a_clock_out_ends_the_reminders(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    assert world.check("18:16").posted == 1
    assert world.check("18:41").posted == 1
    assert world.check("18:46").posted == 1
    world.lark.set(shift("09:46:17", "18:48:35"))
    done = world.check("18:51")
    assert (done.posted, done.reminder) == (0, "no clock-out is owed")
    assert done.today == "clocked in at 09:46, clocked out at 18:48"
    assert len(world.bot.sent()) == 3


def test_leaving_early_ends_them_too(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    assert world.check("18:16").posted == 1
    world.lark.set(shift("09:46:17", "18:40:00", left_how="Early"))
    assert [world.check(clock).posted for clock in ("18:41", "18:46", "18:51")] == [0, 0, 0]


@pytest.mark.parametrize(
    ("clock", "said", "title", "note"),
    [
        (
            "18:43",
            "sent, 2 of 4",
            "Your shift ends in 3 minutes, at 18:46",
            f"Reminder 2 of 4. {then('18:46')}",
        ),
        (
            "18:45",
            "sent, 2 of 4",
            "Your shift ends in 1 minute, at 18:46",
            f"Reminder 2 of 4. {then('18:46')}",
        ),
        (
            "18:20",
            "sent, 1 of 4",
            "Your shift ends in 26 minutes, at 18:46",
            f"Reminder 1 of 4. {then('18:41')}",
        ),
        ("18:49", "sent, 3 of 4", ENDED, f"Reminder 3 of 4. {then('18:51')}"),
        ("21:00", "sent, 4 of 4", ENDED, f"Reminder 4 of 4. {LAST}"),
    ],
)
def test_a_machine_that_was_asleep_sends_only_the_latest_reminder_that_is_due(
    world: Any, clock: str, said: str, title: str, note: str
) -> None:
    world.lark.set(shift("09:46:17"))
    assert world.check(clock).reminder == said
    assert [(heading, text.split("\n\n")[1]) for _, heading, text in world.bot.sent()] == [(title, note)]


def test_the_minutes_left_are_rounded_up_so_a_reminder_never_says_less_than_is_left(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    world.now = at("18:16") + 37
    world.run(notify=True)
    assert world.bot.sent()[0][1] == "Your shift ends in 30 minutes, at 18:46"


def test_the_reminder_times_can_be_set(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    times = {"before": [10], "after": [15, 2]}
    said = [world.check(clock, **times).reminder for clock in ("18:35", "18:36", "18:46", "18:48", "19:01")]
    assert said == ["next reminder at 18:36", "sent, 1 of 4", "sent, 2 of 4", "sent, 3 of 4", "sent, 4 of 4"]
    assert [title for _, title, _ in world.bot.sent()] == [
        "Your shift ends in 10 minutes, at 18:46",
        ENDED,
        ENDED,
        ENDED,
    ]
    assert notes(world) == [
        f"Reminder 1 of 4. {then('18:46')}",
        f"Reminder 2 of 4. {then('18:48')}",
        f"Reminder 3 of 4. {then('19:01')}",
        f"Reminder 4 of 4. {LAST}",
    ]


def test_with_no_times_before_or_after_there_is_one_reminder_at_the_end(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    assert world.check("18:45", before=[], after=[]).reminder == "next reminder at 18:46"
    assert world.check("18:46", before=[], after=[]).reminder == "sent, 1 of 1"
    assert world.check("19:00", before=[], after=[]).reminder == "no more reminders today"
    assert notes(world) == [f"Reminder 1 of 1. {LAST}"]


def test_a_time_given_twice_is_one_reminder(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    assert world.check("18:41", before=[5, 5], after=[5, 5]).reminder == "sent, 1 of 3"


@pytest.mark.parametrize("times", [{"before": [0]}, {"before": [721]}, {"after": [0]}, {"after": [-5]}])
def test_a_reminder_time_must_be_some_minutes_from_the_end(world: Any, times: dict[str, list[int]]) -> None:
    world.lark.set(shift("09:46:17"))
    world.now = at("18:46")
    assert world.failed(notify=True, **times) == "--before and --after take minutes from 1 to 720"
    assert world.lark.calls == []


@pytest.mark.parametrize(
    ("record", "today"),
    [
        (shift("09:46:17", left_why="Travel"), "clocked in at 09:46, clock-out covered (Travel)"),
        (
            shift("09:46:17", left_how="Lack", left_why="Leave"),
            "clocked in at 09:46, clock-out covered (Leave)",
        ),
        (shift("09:46:17", left_how="NoNeedCheck"), "clocked in at 09:46, no clock-out needed"),
        (shift("09:46:17", "17:00:00", left_how="Early"), "clocked in at 09:46, clocked out at 17:00"),
        (shift("09:46:17", "18:50:00", left_how="Todo"), "clocked in at 09:46, clocked out at 18:50"),
        (shift(), "not clocked in"),
        (shift(came_how="NoNeedCheck", left_how="NoNeedCheck"), "no clock-in needed"),
    ],
)
def test_no_reminder_when_no_clock_out_is_owed(world: Any, record: dict[str, Any], today: str) -> None:
    world.lark.set(record)
    result = world.check("19:00")
    assert (result.posted, result.reminder, result.today) == (0, "no clock-out is owed", today)
    assert world.bot.posts == []


def test_a_clock_out_lark_marks_as_missing_after_the_shift_is_still_reminded(world: Any) -> None:
    world.lark.set(shift("09:46:17", left_how="Lack"))
    assert world.check("18:46").reminder == "sent, 3 of 4"


def test_lark_is_not_asked_again_until_the_next_reminder_time(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    first = world.check("10:00")
    assert [day.clock_in for day in first.days] == ["09:46"]
    for clock in ("10:01", "12:00", "18:15"):
        quiet = world.check(clock)
        assert (quiet.today, quiet.reminder) == (
            "clocked in at 09:46, shift ends at 18:46",
            "next reminder at 18:16",
        )
        assert quiet.days == []
    assert len(world.lark.asked()) == 1
    assert world.check("18:16").posted == 1
    assert world.check("18:40").posted == 0
    assert len(world.lark.asked()) == 2
    assert world.check("18:41").posted == 1
    assert len(world.lark.asked()) == 3


def test_while_no_clock_out_is_owed_lark_is_asked_every_ten_minutes(world: Any) -> None:
    world.lark.set(shift())
    for clock in ("08:00", "08:05", "08:09"):
        world.check(clock)
    assert len(world.lark.asked()) == 1
    world.lark.set(shift("08:09:30"))
    assert world.check("08:10").today == "clocked in at 08:09, shift ends at 17:09"
    assert len(world.lark.asked()) == 2


def test_after_the_last_reminder_lark_is_asked_every_ten_minutes(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    world.check("18:51")
    for clock in ("18:52", "19:00"):
        world.check(clock)
    assert len(world.lark.asked()) == 1
    world.lark.set(shift("09:46:17", "19:00:30"))
    assert world.check("19:01").reminder == "no clock-out is owed"
    assert len(world.lark.asked()) == 2


def test_only_today_is_asked_for_and_the_owner_is_looked_up_once(world: Any) -> None:
    world.lark.set(shift())
    world.check("08:00", days=7)
    world.check("08:10", days=7)
    asked = [(body["check_date_from"], body["check_date_to"]) for body in world.lark.asked()]
    assert asked == [(20261209, 20261209)] * 2
    assert [method for method, _, _ in world.lark.calls].count("GET") == 1


def test_a_new_day_starts_afresh(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    assert world.check("21:00").reminder == "sent, 4 of 4"
    assert world.check("21:30").reminder == "no more reminders today"
    world.lark.set(shift("09:42:29", day="2026-12-10"), day="2026-12-10")
    early = world.check("10:00", day="2026-12-10")
    assert (early.posted, early.reminder) == (0, "next reminder at 18:12")
    assert world.check("18:12", day="2026-12-10").reminder == "sent, 1 of 4"
    assert [title for _, title, _ in world.bot.sent()] == [ENDED, "Your shift ends in 30 minutes, at 18:42"]


def test_a_new_day_keeps_who_the_owner_is_and_that_they_were_told_of_a_stop(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    world.check("10:00")
    world.lark.no_results = fakes.refusal(99991672, NO_READ)
    for clock, day in (("18:46", fakes.DAY), ("09:00", "2026-12-10")):
        world.now = at(clock, day)
        world.failed(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["Clock-out reminders have stopped"]
    assert [method for method, _, _ in world.lark.calls].count("GET") == 1


def test_without_a_saved_sign_in_the_owner_is_told_once_that_the_reminders_stopped(world: Any) -> None:
    Path(os.environ["SHED_LARK_SESSION"]).unlink()
    world.now = at("10:00")
    why = world.failed(notify=True)
    assert why == "No Lark sign-in is saved, so whose attendance to read is not known; run `shed lark-login`"
    world.now = at("10:01")
    world.failed(notify=True)
    assert world.bot.sent() == [(CHAT, "Clock-out reminders have stopped", why)]
    assert world.lark.calls == []


def test_a_shift_lark_gives_no_end_for_is_not_reminded(world: Any) -> None:
    record = shift("09:46:17")
    record["check_out_shift_time"] = ""
    world.lark.set(record)
    result = world.check("23:00")
    assert (result.posted, result.reminder) == (0, "Lark gives no end for the shift")
    assert result.today == "clocked in at 09:46, no clock-out"


def test_a_refused_buzz_leaves_the_reminder_posted_and_says_what_to_enable(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    world.bot.no_buzzing = fakes.lark.LarkError(NO_BUZZ)
    result = world.check("18:46")
    assert (result.posted, result.buzzed, result.reminder) == (1, False, "sent, 3 of 4")
    assert result.notes == [
        f"The reminder was posted without a buzz: Lark refused the buzz ({NO_BUZZ}); enable "
        "im:message.urgent on the personal bot and publish a version"
    ]
    assert world.check("18:51").reminder == "sent, 4 of 4"


def test_a_reminder_that_could_not_be_posted_is_tried_again_by_the_next_run(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    world.bot.failure = fakes.lark.LarkError("POST /im/v1/messages failed: code=230001 msg=bad request")
    world.now = at("18:46")
    assert world.failed(notify=True).startswith("Lark refused the message to Owner and bot")
    world.bot.failure = None
    assert world.check("18:47").reminder == "sent, 3 of 4"
    assert len(world.bot.sent()) == 1


def test_the_owner_is_told_once_when_the_bot_may_no_longer_read_the_attendance(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    world.lark.no_results = fakes.refusal(99991672, NO_READ)
    world.now = at("10:00")
    why = world.failed(notify=True)
    assert why.endswith("enable attendance:task:readonly on the personal bot and publish a version")
    world.now = at("10:01")
    assert world.failed(notify=True) == why
    assert world.bot.sent() == [(CHAT, "Clock-out reminders have stopped", why)]
    assert world.bot.buzzes == []
    world.lark.no_results = None
    assert world.check("10:02").reminder == "next reminder at 18:16"
    world.lark.no_results = fakes.refusal(99991672, NO_READ)
    world.now = at("18:16")
    world.failed(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["Clock-out reminders have stopped"] * 2


@pytest.mark.parametrize(
    ("failure", "said"),
    [
        (httpx.ConnectError("no route"), "Cannot reach Lark to read the attendance (ConnectError)"),
        (
            fakes.refusal(1225000, "System error"),
            "Lark refused to read the attendance "
            "(POST /attendance/v1/user_tasks/query failed: code=1225000 msg=System error)",
        ),
    ],
)
def test_a_failure_the_owner_cannot_fix_fails_the_run_without_telling_them(
    world: Any, failure: Exception, said: str
) -> None:
    world.lark.set(shift("09:46:17"))
    world.lark.no_results = failure
    world.now = at("18:46")
    assert world.failed(notify=True) == said
    assert world.bot.posts == []
    world.lark.no_results = None
    assert world.check("18:47").reminder == "sent, 3 of 4"


def test_a_quiet_run_reads_as_today_and_why_nothing_was_posted(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    world.check("10:00")
    world.now = at("12:00")
    assert world.run(notify=True)[1] == (
        "Today: clocked in at 09:46, shift ends at 18:46\nReminder: next reminder at 18:16\n"
    )


def test_a_run_that_reminded_says_so_with_its_notes(world: Any) -> None:
    world.lark.set(shift("09:46:17"))
    world.bot.no_buzzing = fakes.lark.LarkError(NO_BUZZ)
    world.now = at("18:46")
    text = world.run(notify=True)[1]
    assert text.splitlines()[0] == "Today: clocked in at 09:46, shift ended at 18:46, no clock-out"
    assert "Reminder: sent, 3 of 4 (posted to the default chat, not buzzed)\n" in text
    assert text.splitlines()[-1].startswith("note: The reminder was posted without a buzz: ")
