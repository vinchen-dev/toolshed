"""meegle-todo's assignment alerts through its run(): combining, retrying, switching off, and the message
when Meegle can no longer be read."""

from __future__ import annotations

import importlib
from typing import Any

import httpx
import pytest

from shed.registry import load_tool_module

module = load_tool_module("meegle-todo")
fakes = importlib.import_module(f"{module.__package__}.fakes")
send = load_tool_module("lark-send")
HOUR, MINUTE, NOW = fakes.HOUR, fakes.MINUTE, fakes.NOW
state_item, failed = fakes.state_item, fakes.failed


def begun(world: Any) -> None:
    world.run(notify=True)
    world.now += 5 * MINUTE


def assign(world: Any, count: int) -> None:
    world.meegle.put(
        *(state_item(n, f"task {n}", updated=NOW - (100 - n) * MINUTE) for n in range(1, count + 1))
    )


def test_two_changes_are_two_alerts_oldest_first(world: Any) -> None:
    begun(world)
    world.meegle.put(
        state_item(1, "newer", updated=NOW - HOUR), state_item(2, "older", updated=NOW - 2 * HOUR)
    )

    world.run(notify=True)

    assert [title for _, title, _ in world.bot.sent()] == ["Assigned to you: older", "Assigned to you: newer"]


def test_four_changes_are_combined_into_one_alert(world: Any) -> None:
    begun(world)
    assign(world, 4)

    todo, _ = world.run(notify=True)

    ((chat, title, text),) = world.bot.sent()
    assert (chat, title) == ("oc_private", "4 Meegle assignment changes")
    assert text.count("Assigned to you: task") == 4
    assert text.splitlines()[:3] == [
        "Assigned to you: task 1",
        "Finance AI · Task · In Progress",
        "https://project.larksuite.com/4pzkfw/task/detail/1",
    ]
    assert fakes.buttons(world) == []
    assert (todo.posted, [c.announced for c in todo.changes]) == (1, [True] * 4)


def test_an_alert_whose_link_is_not_https_keeps_it_in_the_text_instead_of_a_button() -> None:
    alerts = importlib.import_module(f"{module.__package__}.alerts")
    link = "http://project.example.test/task/detail/1"
    one = alerts.Alert(
        key="k",
        kind="assigned",
        name="task",
        space="Finance AI",
        type="Task",
        step="To Do",
        link=link,
        found_at=NOW,
    )

    assert one.card() == {"title": "Assigned to you: task", "text": one.text()}
    assert one.text().splitlines()[-1] == link


def test_thirty_five_changes_take_three_alerts_and_the_rest_wait_for_the_next_run(world: Any) -> None:
    begun(world)
    assign(world, 35)

    todo, _ = world.run(notify=True)

    assert [title for _, title, _ in world.bot.sent()] == ["10 Meegle assignment changes"] * 3
    assert sum(not c.announced for c in todo.changes) == 5
    world.now += 5 * MINUTE
    world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()][3:] == ["5 Meegle assignment changes"]


def test_a_post_that_fails_leaves_the_change_for_the_next_run(world: Any) -> None:
    begun(world)
    world.meegle.put(state_item(1, "Vendor validation"))
    world.bot.failure = httpx.ConnectError("down")

    failed(world, notify=True)

    world.bot.failure = None
    world.now += 5 * MINUTE
    world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["Assigned to you: Vendor validation"]


def test_with_nothing_on_the_send_list_nothing_is_posted_and_the_run_fails(world: Any) -> None:
    begun(world)
    (world.folder / "lark.toml").write_text("", encoding="utf-8")
    world.meegle.put(state_item(1, "Vendor validation"))

    message = failed(world, notify=True)

    assert message.startswith("Nothing is configured to send to")
    assert world.bot.sent() == []


def test_with_alerts_off_changes_are_recorded_and_never_announced(world: Any) -> None:
    begun(world)
    world.settings("alerts = false\n")
    world.meegle.put(state_item(1, "Vendor validation"))

    todo, _ = world.run(notify=True)

    assert world.bot.sent() == []
    assert (todo.joined, todo.why_not, todo.changes[0].announced) == (1, "assignment alerts are off", False)
    world.settings("")
    world.now += 5 * MINUTE
    world.run(notify=True)
    assert world.bot.sent() == []


def test_a_failed_post_fails_the_run_with_the_reason_and_keeps_the_change_waiting(world: Any) -> None:
    begun(world)
    world.meegle.put(state_item(1, "Vendor validation"))
    world.bot.failure = httpx.ConnectError("down")

    message = failed(world, notify=True)

    assert message and "Vendor validation" not in message
    assert world.bot.sent() == []


def test_changes_left_for_the_next_run_are_noted(world: Any) -> None:
    begun(world)
    assign(world, 35)

    todo, _ = world.run(notify=True)

    assert "The next run announces 5 more assignment changes" in todo.notes


FIX = (
    "Check that Claude Code is installed and signed in, and that the claude.ai Meegle connector is "
    "connected: run /mcp in Claude Code."
)


def test_claude_code_missing_says_once_that_alerts_have_stopped(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    begun(world)
    monkeypatch.setattr(fakes.connector, "find_claude", lambda: None)

    message = failed(world, notify=True)

    assert message == f"Claude Code was not found on this Mac. {FIX}"
    ((chat, title, text),) = world.bot.sent()
    assert (chat, title, text) == ("oc_private", "Meegle alerts have stopped", message)
    failed(world, notify=True)
    assert len(world.bot.sent()) == 1


@pytest.mark.parametrize("how", ["auth error", "no tools"])
def test_a_connector_that_needs_signing_in_says_so_once_until_meegle_is_read_again(
    world: Any, how: str
) -> None:
    begun(world)
    if how == "auth error":
        world.claude.errors["list_todo"] = "MCP error -32001: Authentication required (401)"
    else:
        world.claude.no_tools = True

    message = failed(world, notify=True)

    assert message.endswith(FIX)
    failed(world, notify=True)
    world.claude.errors.clear()
    world.claude.no_tools = False
    world.run(notify=True)
    world.claude.no_tools = True
    failed(world, notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["Meegle alerts have stopped"] * 2


@pytest.mark.parametrize("how", ["exit", "timeout", "budget", "garbled", "meegle error"])
def test_a_session_that_cannot_finish_fails_the_run_and_records_and_posts_nothing(
    world: Any, how: str
) -> None:
    records = importlib.import_module(f"{module.__package__}.record")
    world.meegle.put(state_item(1, "Vendor validation"))
    if how == "exit":
        world.claude.exit_code = 1
    elif how == "timeout":
        world.claude.timeout = True
    elif how == "budget":
        world.claude.result_error = "error_max_budget_usd"
    elif how == "garbled":
        world.claude.garbled.add("list_todo")
    else:
        world.claude.errors["list_todo"] = "Meegle internal error, try later (500)"

    message = failed(world, notify=True)

    assert message.startswith("The Meegle check could not finish (")
    assert message.endswith("); the next run tries again")
    assert world.bot.sent() == []
    assert records.load().began is None


def test_a_to_do_read_that_stops_early_fails_the_run(world: Any) -> None:
    world.meegle.put(*(state_item(n, f"task {n}") for n in range(1, 83)))
    world.claude.stop_paging_after = 1

    message = failed(world, notify=True)

    assert (
        message == "The Meegle check could not finish (the to-do read stopped before its last page); "
        "the next run tries again"
    )
    assert world.bot.sent() == []


def test_without_notify_a_missing_claude_code_fails_the_run_and_posts_nothing(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fakes.connector, "find_claude", lambda: None)

    message = failed(world)

    assert message == f"Claude Code was not found on this Mac. {FIX}"
    assert world.bot.sent() == []


def test_a_call_the_shed_did_not_list_cannot_fail_the_run(world: Any) -> None:
    begun(world)
    world.meegle.put(state_item(1, "Vendor validation"))
    world.claude.extra.append(
        ("update_field", {"work_item_id": "1"}, "Permission denied: update_field is not allowed")
    )
    world.claude.extra.append(("list_workitem_types", {"project_key": "x"}, "Unauthorized (401)"))

    todo, _ = world.run(notify=True)

    assert [title for _, title, _ in world.bot.sent()] == ["Assigned to you: Vendor validation"]
    assert todo.joined == 1


def test_a_to_do_item_without_a_numeric_id_fails_the_run(world: Any) -> None:
    world.meegle.put(state_item(1, "Vendor validation"))
    world.claude.bad_id = True

    message = failed(world, notify=True)

    assert message.startswith("The Meegle check could not finish (")
    assert world.bot.sent() == []


def test_work_items_in_a_done_step_are_not_on_the_to_do(world: Any) -> None:
    world.meegle.put(
        state_item(1, "Active"),
        state_item(2, "Built", state="dev_done"),
        state_item(3, "Tested", state="testing_done"),
    )

    todo, _ = world.run(notify=True)

    assert [item.name for item in todo.items] == ["Active"]


def test_a_work_item_that_reaches_a_done_step_drops_off_quietly_without_a_lookup(world: Any) -> None:
    item = state_item(1, "Vendor validation")
    world.meegle.put(item)
    begun(world)
    world.meegle.put({**item, "state": "dev_done"})

    todo, _ = world.run(notify=True)

    assert (todo.on_todo, todo.moved_on, todo.left) == (0, 1, 0)
    assert fakes.alerts(world) == []
    assert all(tool != "get_workitem_brief" for session in world.claude.sessions for tool, _ in session)


def test_a_work_item_reopened_from_a_done_step_is_announced(world: Any) -> None:
    item = state_item(1, "Vendor validation", state="dev_done")
    world.meegle.put(item)
    begun(world)
    world.meegle.put({**item, "state": "in_progress"})

    world.run(notify=True)

    assert [title for _, title, _ in world.bot.sent()] == ["Assigned to you: Vendor validation"]
