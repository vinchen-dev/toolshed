from __future__ import annotations

import importlib
from typing import Any

import pytest

from shed.registry import load_tool_module

module = load_tool_module("lark-requests")
fakes = importlib.import_module(f"{module.__package__}.fakes")
ask, message = fakes.ask, fakes.message
begun, investigating = fakes.begun, fakes.investigating
HOUR, DAY = fakes.HOUR, fakes.DAY
NOT_FOUND = "Claude Code was not found on the path or in its usual install places, so no session can start"
AGAIN = "To try again, make the request again: forward the message here and mention me."

REPLACED = "\n\nThis card is replaced by the findings when the investigation ends."


def titles(world: Any) -> list[str]:
    return [title for _, title, _ in world.bot.sent()]


def test_a_second_request_waits_is_told_so_once_and_starts_when_the_first_is_done(world: Any) -> None:
    investigating(world)
    world.lark.add(ask("om_two", "and this one?", at=world.now + 30))
    result, _ = world.work()
    assert world.bot.sent()[1] == (
        "oc_private",
        "Your 13:49 request is waiting",
        "It starts when the request before it is done.",
    )
    assert (result.waiting, result.investigating, len(world.runner.started)) == (1, 1, 1)
    world.work()
    assert len(world.bot.posts) == 2
    world.runner.finish("The first answer.")
    result, _ = world.work()
    assert titles(world)[2:] == ["Findings: why is this failing?", "Investigating your 13:49 request"]
    assert world.bot.sent()[3][2] == "Taking your words. Working in pms, for at most 20 minutes." + REPLACED
    assert (result.waiting, result.investigating, result.done, len(world.runner.started)) == (0, 1, 1, 2)


def test_a_third_request_is_told_how_many_are_before_it(world: Any) -> None:
    investigating(world)
    world.lark.add(ask("om_two", "second", at=world.now + 30), ask("om_three", "third", at=world.now + 40))
    world.work()
    assert world.bot.sent()[2][2] == "It starts when the 2 requests before it are done."


def test_a_session_that_ends_with_an_error_is_reported_once_with_claude_codes_reason(world: Any) -> None:
    investigating(world)
    world.runner.fail("Reached maximum budget ($10)")
    result, text = world.work()
    assert world.bot.sent()[1] == (
        "oc_private",
        "Your 13:48 request failed",
        f"The session gave no findings: Reached maximum budget ($10). {AGAIN}",
    )
    assert (result.failed, result.investigating) == (1, 0)
    assert text.splitlines()[2] == "2025-12-06 13:48  failed  1 message of material  1 min"
    world.work()
    assert (len(world.bot.posts), len(world.runner.started)) == (2, 1)


def test_a_session_whose_process_is_gone_without_an_answer_is_reported_as_failed_once(world: Any) -> None:
    investigating(world)
    world.runner.vanish()
    world.work()
    assert world.bot.sent()[1][1:] == (
        "Your 13:48 request failed",
        f"The session gave no findings: it ended without writing an answer. {AGAIN}",
    )
    world.work()
    assert (len(world.bot.posts), len(world.runner.started)) == (2, 1)


def test_a_session_is_stopped_at_the_time_limit_once_and_the_owner_can_continue_it(world: Any) -> None:
    started = investigating(world)
    world.work(later=19)
    assert (world.runner.stopped, len(world.bot.posts)) == ([], 1)
    result, _ = world.work(later=1)
    assert world.runner.stopped == [started.pid]
    assert world.bot.sent()[1][1:] == (
        "Your 13:48 request was stopped",
        "The session reached the limit of 20 minutes. To continue it: "
        f"cd {world.project} && claude --resume {started.flag('--session-id')[0]}",
    )
    assert [(r.state, r.minutes) for r in result.requests] == [("stopped", 20)]
    assert result.failed == 1
    world.work()
    assert (world.runner.stopped, len(world.bot.posts)) == ([started.pid], 2)


def test_a_session_that_will_not_stop_stays_at_work_and_nothing_else_is_started(world: Any) -> None:
    started = investigating(world)
    world.lark.add(ask("om_two", "and this one?", at=world.now + 30))
    world.runner.stubborn = True
    result, _ = world.work(later=20)
    assert (result.investigating, result.waiting, len(world.runner.started)) == (1, 1, 1)
    assert [title for title in titles(world) if "stopped" in title] == []
    assert "# the session past its time limit is still running; the next run stops it" in world.logs
    world.runner.stubborn = False
    result, _ = world.work()
    assert world.runner.stopped == [started.pid, started.pid]
    assert (result.failed, result.investigating, len(world.runner.started)) == (1, 1, 2)


def test_the_time_limit_is_the_one_the_job_sets(world: Any) -> None:
    started = investigating(world)
    world.work(later=4, minutes=5)
    assert world.runner.stopped == []
    world.work(later=1, minutes=5)
    assert world.runner.stopped == [started.pid]
    assert "limit of 5 minutes" in world.bot.sent()[1][2]


def test_a_request_fails_with_the_reason_when_claude_code_cannot_be_started(world: Any) -> None:
    begun(world)
    world.runner.claude = None
    world.lark.add(ask("om_one", "first", at=world.now + 10))
    result, _ = world.work()
    assert world.bot.sent() == [
        ("oc_private", "Your 13:47 request failed", f"The session gave no findings: {NOT_FOUND}. {AGAIN}")
    ]
    assert (world.runner.started, result.failed) == ([], 1)
    world.runner.claude = "/fake/bin/claude"
    world.runner.refuses = PermissionError(13, "Permission denied")
    world.lark.add(ask("om_two", "second", at=world.now + 10))
    world.work()
    assert world.bot.sent()[1][2] == (
        f"The session gave no findings: Claude Code could not be started (Permission denied). {AGAIN}"
    )


def test_a_request_past_the_days_limit_is_refused_once_and_one_a_day_later_is_started(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "DAILY_CAP", 2)
    begun(world)
    for number in (1, 2):
        world.lark.add(ask(f"om_{number}", f"request {number}", at=world.now + 10))
        world.work()
        world.runner.finish("an answer")
        world.work()
    world.lark.add(ask("om_3", "request 3", at=world.now + 10))
    result, _ = world.work()
    assert world.bot.sent()[-1][1:] == (
        "Your 13:51 request was refused",
        "2 investigations were started in the last 24 hours, which is the limit. "
        "Make the request again later.",
    )
    assert (len(world.runner.started), result.requests[0].state) == (2, "refused")
    assert not (world.folder / "state" / "lark-requests" / "requests" / "om_3").exists()
    posts = len(world.bot.posts)
    world.work()
    assert len(world.bot.posts) == posts
    world.now += DAY
    world.lark.add(ask("om_4", "request 4", at=world.now + 10))
    world.work()
    assert len(world.runner.started) == 3


def test_when_the_first_of_two_requests_cannot_start_the_second_is_started_in_the_same_run(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    begun(world)
    real, calls = world.runner.start, []

    def refuse_the_first(args: list[str], cwd: Any, home: Any) -> int:
        calls.append(home)
        if len(calls) == 1:
            raise PermissionError(13, "Permission denied")
        return real(args, cwd, home)

    monkeypatch.setattr(world.runner, "start", refuse_the_first)
    world.lark.add(ask("om_one", "first", at=world.now + 10), ask("om_two", "second", at=world.now + 20))
    result, _ = world.work()
    assert titles(world) == ["Your 13:47 request failed", "Investigating your 13:48 request"]
    assert (result.failed, result.investigating, result.waiting) == (1, 1, 0)


def test_a_run_cut_short_while_starting_a_session_never_starts_that_request_twice(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    begun(world)
    world.lark.add(ask("om_one", "first", at=world.now + 10))
    real = world.runner.start

    def die(args: list[str], cwd: Any, home: Any) -> int:
        raise RuntimeError("the machine went down")

    monkeypatch.setattr(world.runner, "start", die)
    with pytest.raises(RuntimeError):
        world.work()
    monkeypatch.setattr(world.runner, "start", real)
    result, _ = world.work()
    assert (world.runner.started, result.failed) == ([], 1)
    assert world.bot.sent() == [
        (
            "oc_private",
            "Your 13:47 request failed",
            f"The session gave no findings: it ended without writing an answer. {AGAIN}",
        )
    ]


def test_the_first_run_starts_nothing_for_requests_that_were_already_there(world: Any) -> None:
    world.lark.add(ask("om_old", "an old request", at=world.now - HOUR))
    result, text = world.work()
    assert (world.runner.started, world.bot.posts) == ([], [])
    assert (result.known, result.already_there, result.requests) == (0, 1, [])
    assert text.splitlines()[2] == "1 earlier request was there before work began, and not listed"
    world.work()
    assert (world.runner.started, world.bot.posts) == ([], [])


def test_a_request_made_while_the_machine_was_off_is_started_unless_it_is_a_day_old(world: Any) -> None:
    begun(world)
    world.now += 3 * DAY
    world.lark.add(
        ask("om_stale", "from two days ago", at=world.now - 2 * DAY),
        ask("om_recent", "from two hours ago", at=world.now - 2 * HOUR),
    )
    result, _ = world.work()
    assert [(r.message_id, r.state) for r in result.requests] == [
        ("om_recent", "investigating"),
        ("om_stale", "too-old"),
    ]
    assert (len(world.runner.started), len(world.bot.posts)) == (1, 1)


def test_a_request_recalled_before_its_turn_is_dropped(world: Any) -> None:
    investigating(world)
    world.lark.add(ask("om_two", "never mind this", at=world.now + 30))
    world.work()
    world.lark.add(ask("om_two", "never mind this", at=world.now - 30, deleted=True))
    world.runner.finish("The first answer.")
    result, _ = world.work()
    assert (len(world.runner.started), result.waiting, result.known) == (1, 0, 1)
    world.lark.add(ask("om_gone", "recalled at once", at=world.now + 10, deleted=True))
    world.work()
    assert len(world.runner.started) == 1
