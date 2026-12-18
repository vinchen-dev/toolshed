"""meegle-todo's card on the Meegle tab of the dashboard's Settings through its section() and submit(): the
switches, the reminder time, the untouched threshold, the weekly report and the spaces."""

from __future__ import annotations

import importlib
import tomllib
from typing import Any

import pytest

from shed import ToolError
from shed.registry import TOOLS_DIR, load_tool_module
from shed.ui_settings import tool_settings

module = load_tool_module("meegle-todo")
fakes = importlib.import_module(f"{module.__package__}.fakes")
settings_page = importlib.import_module(f"{module.__package__}.settings_page")
BE, FINANCE, MASTER = fakes.BE, fakes.FINANCE, fakes.MASTER
state_item, node_item = fakes.state_item, fakes.node_item


def saved(world: Any) -> dict[str, Any]:
    path = world.folder / "meegle.toml"
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def refused(form: dict[str, str]) -> str:
    with pytest.raises(ToolError) as caught:
        settings_page.submit(form)
    return str(caught.value)


def one_in_each(world: Any) -> None:
    """A work item in each of the three spaces, so the job sees them all."""
    world.meegle.put(
        node_item(1, "Story"), state_item(2, "Task"), state_item(3, "Weekly", space=BE, state="to_do")
    )


def test_the_settings_are_the_meegle_card_and_every_form_saves_there(world: Any) -> None:
    found = tool_settings("meegle-todo", TOOLS_DIR)
    assert found is not None and found.title == "Meegle to-do"

    html = settings_page.section({})

    assert html.count('action="/settings/meegle/meegle-todo"') == 4  # two switches, settings and weekly
    assert "Save settings" in html and 'name="weekly_report"' in html
    assert "<h1" not in html and "<h2" not in html  # the dashboard titles the card


def test_the_switches_save_at_once(world: Any) -> None:
    assert settings_page.submit({"action": "alerts", "state": "off"}) == (
        "Assignment alerts are off; changes are still recorded and won't be announced later"
    )
    assert settings_page.submit({"action": "reminder", "state": "off"}) == "The morning reminder is off"
    assert (saved(world)["alerts"], saved(world)["reminder"]) == (False, False)
    assert settings_page.submit({"action": "alerts", "state": "on"}) == "Assignment alerts are on"
    assert saved(world)["alerts"] is True


def test_saving_the_reminder_time_and_threshold(world: Any) -> None:
    form = {"action": "settings", "reminder_hour": "8", "reminder_days": "every day", "untouched_days": "3"}

    assert settings_page.submit(form) == "Saved: reminder at 08:00 on every day, untouched after 3 days"
    assert {k: saved(world)[k] for k in ("reminder_hour", "reminder_days", "untouched_days")} == {
        "reminder_hour": 8,
        "reminder_days": "every day",
        "untouched_days": 3,
    }
    assert settings_page.submit(form) == "Nothing changed"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("reminder_hour", "x", "The reminder hour must be a whole hour from 0 to 23; nothing was changed"),
        ("reminder_hour", "-1", "The reminder hour must be a whole hour from 0 to 23; nothing was changed"),
        ("reminder_hour", "24", "The reminder hour must be a whole hour from 0 to 23; nothing was changed"),
        ("reminder_days", "monthly", "Reminder days must be weekdays or every day; nothing was changed"),
        ("untouched_days", "0", "Untouched after must be from 1 to 30 days; nothing was changed"),
        ("untouched_days", "31", "Untouched after must be from 1 to 30 days; nothing was changed"),
        ("untouched_days", "x", "Untouched after must be from 1 to 30 days; nothing was changed"),
        ("reminder_hour", "--5", "The reminder hour must be a whole hour from 0 to 23; nothing was changed"),
        (
            "reminder_hour",
            "\u00b2",
            "The reminder hour must be a whole hour from 0 to 23; nothing was changed",
        ),
        ("untouched_days", "\u00b2", "Untouched after must be from 1 to 30 days; nothing was changed"),
    ],
)
def test_a_bad_setting_is_refused_and_nothing_is_written(
    world: Any, field: str, value: str, message: str
) -> None:
    form = {"action": "settings", "reminder_hour": "9", "reminder_days": "weekdays", "untouched_days": "1"}

    assert refused({**form, field: value}) == message
    assert saved(world) == {}


@pytest.mark.parametrize(
    "form",
    [
        {"action": "explode"},
        {"action": "refresh"},
        {},
        {"action": "alerts", "state": "maybe"},
        {"action": "settings", "reminder_hour": "9", "reminder_days": "weekdays"},
    ],
)
def test_an_unknown_request_is_refused(world: Any, form: dict[str, str]) -> None:
    assert refused(form) == "Unknown request; nothing was changed"
    assert saved(world) == {}


def test_the_section_lists_the_spaces_the_job_saw_and_asks_meegle_nothing(world: Any) -> None:
    assert "Spaces appear here once the job has read a work item from them." in settings_page.section({})
    one_in_each(world)
    world.run(notify=True)
    sessions = len(world.claude.sessions)

    html = settings_page.section({})

    assert f'name="watch-{FINANCE}"' in html and "4pzkfw" in html
    assert "Refresh spaces" not in html
    assert "once a day" not in html
    assert len(world.claude.sessions) == sessions


def test_saving_the_spaces_leaves_out_the_unticked_ones_and_keeps_unlisted_ones(world: Any) -> None:
    one_in_each(world)
    world.run(notify=True)
    world.settings('left_out_spaces = ["gone"]\n')

    notice = settings_page.submit({"action": "spaces", f"watch-{MASTER}": "on", f"watch-{BE}": "on"})

    assert notice == "Watching 2 of 3 spaces"
    assert saved(world)["left_out_spaces"] == [FINANCE, "gone"]


def test_a_space_the_job_did_not_list_is_refused(world: Any) -> None:
    one_in_each(world)
    world.run(notify=True)

    message = refused({"action": "spaces", "watch-nope": "on"})

    assert message == '"nope" is not a space Meegle listed; nothing was changed'
    assert saved(world) == {}


def test_a_space_save_before_the_job_has_listed_any_is_refused_and_writes_nothing(world: Any) -> None:
    message = refused({"action": "spaces", f"watch-{MASTER}": "on"})

    assert message == f'"{MASTER}" is not a space Meegle listed; nothing was changed'
    assert saved(world) == {}


def test_the_weekly_report_row_lists_each_space_and_type_the_job_saw(world: Any) -> None:
    one_in_each(world)
    world.run(notify=True)

    html = settings_page.section({})

    assert 'name="weekly_report"' in html
    assert f'<option value="{BE}/task">SNSofttech BE_PH · Task</option>' in html
    assert '<option value="" selected>Off</option>' in html


def test_saving_the_weekly_report_sets_it_and_shows_its_space_as_the_weekly_report(world: Any) -> None:
    one_in_each(world)
    world.run(notify=True)

    notice = settings_page.submit({"action": "weekly", "weekly_report": f"{BE}/task"})

    assert (
        notice
        == "Weekly report: SNSofttech BE_PH · Task. That space is left out of alerts and the morning list"
    )
    assert saved(world)["weekly_report"] == f"{BE}/task"
    html = settings_page.section({})
    assert f'name="watch-{BE}"' not in html and f'name="watch-{FINANCE}"' in html
    assert settings_page.submit({"action": "weekly", "weekly_report": ""}) == "The weekly report check is off"
    assert saved(world)["weekly_report"] == ""


@pytest.mark.parametrize("value", [f"{BE}/story", "nope", f"{BE}/task/x"])
def test_a_weekly_report_the_job_did_not_see_is_refused(world: Any, value: str) -> None:
    one_in_each(world)
    world.run(notify=True)

    assert refused({"action": "weekly", "weekly_report": value}) == (
        "Pick the weekly report from the list; nothing was changed"
    )
    assert "weekly_report" not in saved(world)


def test_saving_the_spaces_keeps_the_weekly_report_space_out_of_the_left_out_list(world: Any) -> None:
    one_in_each(world)
    world.run(notify=True)
    world.settings(f'weekly_report = "{BE}/task"\n')

    notice = settings_page.submit({"action": "spaces", f"watch-{MASTER}": "on", f"watch-{FINANCE}": "on"})

    assert notice == "Watching 2 of 3 spaces"
    assert saved(world)["left_out_spaces"] == []
