"""lark-track's card on the Lark tab of the dashboard's Settings through its section() and submit(): the
hours and days the daily list is posted."""

from __future__ import annotations

import importlib
import tomllib
from typing import Any

import pytest

from shed import ToolError
from shed.registry import TOOLS_DIR, load_tool_module
from shed.ui_settings import tool_settings

module = load_tool_module("lark-track")
settings_page = importlib.import_module(f"{module.__package__}.settings_page")


def refused(form: dict[str, str]) -> str:
    with pytest.raises(ToolError) as caught:
        settings_page.submit(form)
    return str(caught.value)


def settings_file(world: Any) -> dict[str, Any]:
    path = world.folder / "lark-track.toml"
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def test_the_daily_list_is_a_lark_settings_card_with_its_help_fields_and_save(world: Any) -> None:
    found = tool_settings("lark-track", TOOLS_DIR)
    assert found is not None and found.title == "Daily list in Lark"

    shown = settings_page.section({})

    assert (
        "Posted to your default chat at each hour, only when something is ongoing. "
        "A list missed while the Mac was asleep is posted when it wakes, the same day."
    ) in shown
    assert '<form method="post" action="/settings/lark/lark-track"' in shown
    assert 'name="list_hours" value="9, 17"' in shown and '<option value="weekdays" selected>' in shown
    assert '<button class="primary" type="submit">Save</button>' in shown and "<h2" not in shown


def test_the_list_hours_and_days_are_saved_and_shown(world: Any) -> None:
    assert settings_page.submit({"action": "list", "list_hours": "9, 17", "list_days": "weekdays"}) == (
        "Nothing changed"
    )
    assert settings_file(world) == {}
    said = settings_page.submit({"action": "list", "list_hours": "17,8, 12", "list_days": "every day"})
    assert said == "Saved: the list at 08:00, 12:00 and 17:00 on every day"
    assert settings_file(world) == {"list_hours": [8, 12, 17], "list_days": "every day"}
    assert settings_page.submit({"action": "list", "list_hours": " 9 ", "list_days": "weekdays"}) == (
        "Saved: the list at 09:00 on weekdays"
    )
    assert 'name="list_hours" value="9"' in settings_page.section({})


@pytest.mark.parametrize("hours", ["24", "x", "", "1,2,3,4,5", "9,,17", "-1", "9.5"])
def test_list_hours_outside_one_to_four_whole_hours_are_refused_and_nothing_is_written(
    world: Any, hours: str
) -> None:
    assert refused({"action": "list", "list_hours": hours, "list_days": "weekdays"}) == (
        "List hours are one to four whole hours from 0 to 23, separated by commas; nothing was changed"
    )
    assert settings_file(world) == {}


def test_unknown_list_days_or_another_request_are_refused_and_nothing_is_written(world: Any) -> None:
    assert refused({"action": "list", "list_hours": "9", "list_days": "sometimes"}) == (
        "List days must be weekdays or every day; nothing was changed"
    )
    assert refused({"action": "list", "list_days": "weekdays"}) == "Unknown request; nothing was changed"
    assert refused({"action": "resolve", "key": "om_m"}) == "Unknown request; nothing was changed"
    assert refused({}) == "Unknown request; nothing was changed"
    assert settings_file(world) == {}
