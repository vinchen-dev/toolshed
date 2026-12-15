"""lark-track's dashboard page through its page() and submit(): the tracked list, the daily list's settings
and how to track a message from Lark."""

from __future__ import annotations

import html
import importlib
import re
import tomllib
from typing import Any

import pytest

from shed import ToolError
from shed.registry import TOOLS_DIR, load_tool_module
from shed.ui import tab_groups, tool_page

module = load_tool_module("lark-track")
fakes = importlib.import_module(f"{module.__package__}.fakes")
page = importlib.import_module(f"{module.__package__}.page")
records, item, at = fakes.records, fakes.item, fakes.at
MINUTE, HOUR, DAY, OPS_LINK, CHAT_LINK = fakes.MINUTE, fakes.HOUR, fakes.DAY, fakes.OPS_LINK, fakes.CHAT_LINK
MONDAY_10 = at("10:00")


@pytest.fixture
def view(world: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The world behind the tool, at 10:00 on a Monday, with the page's clock on it."""
    world.now = MONDAY_10
    monkeypatch.setattr(page, "now", lambda: world.now)
    return world


def tracked() -> None:
    """Two ongoing and two resolved, as the job left them at 09:55."""
    records.save(
        records.Record(
            began=MONDAY_10 - 30 * DAY,
            worked_at=at("09:55"),
            items={
                "om_m": item(
                    "mention",
                    now=MONDAY_10,
                    age=3 * DAY,
                    group="Ops",
                    who="Colleague",
                    label="mentioned you",
                    link=OPS_LINK,
                ),
                "om_f": item(
                    "added",
                    now=MONDAY_10,
                    age=12 * DAY,
                    note="settlement report",
                    forwarded=3,
                    label="3 forwarded messages",
                    link=CHAT_LINK,
                ),
                "omt_r": item(
                    "thread",
                    now=MONDAY_10,
                    age=2 * DAY,
                    state="resolved",
                    group="Team Alpha",
                    who="a bot",
                    label="posted after you",
                    resolved_at=at("08:41"),
                    resolved_by="reaction",
                    link=OPS_LINK,
                ),
                "om_r": item(
                    "added",
                    now=MONDAY_10,
                    age=9 * DAY,
                    state="resolved",
                    note="refund rule",
                    label="message link",
                    resolved_at=at("17:20", "2025-12-07"),
                    resolved_by="dashboard",
                    link=OPS_LINK,
                ),
            },
        )
    )


def table(shown: str, heading: str) -> list[str]:
    """The rows of the table under a heading, each as its cells' text joined by " | "."""
    section = shown.split(f"<h2>{heading}", 1)[1].split("<h2>", 1)[0]
    rows = re.findall(r"<tr>(.*?)</tr>", section, re.S)
    cells = [re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S) for row in rows]
    return [" | ".join(html.unescape(re.sub(r"<[^>]+>", "", one)).strip() for one in row) for row in cells]


def refused(form: dict[str, str]) -> str:
    with pytest.raises(ToolError) as caught:
        page.submit(form)
    return str(caught.value)


def settings_file(world: Any) -> dict[str, Any]:
    path = world.folder / "lark-track.toml"
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def test_before_any_run_the_page_says_so_and_gives_the_cron_lines(view: Any) -> None:
    shown = page.page({})
    assert "The job hasn't run yet" in html.unescape(shown)
    assert '[jobs.lark-track]\ntool = "lark-track"\nevery = "5m"\nargs = { work = true }' in html.unescape(
        shown
    )


def test_the_page_lists_ongoing_oldest_first_and_resolved_newest_first_with_a_button_each(view: Any) -> None:
    tracked()
    shown = page.page({})
    assert table(shown, "Ongoing") == [
        "Since | Kind | Group | Who | About | Link | ",
        "12 days | Added |  |  | settlement report · 3 forwarded messages | Open in Lark | Resolve",
        "3 days | Mention | Ops | Colleague | mentioned you | Open in Lark | Resolve",
    ]
    assert table(shown, "Resolved in the last 30 days") == [
        "Resolved | Kind | Group | Who | About | How | Link | ",
        "today 08:41 | Thread | Team Alpha | a bot | posted after you | Done reaction | Open in Lark "
        "| Reopen",
        "yesterday 17:20 | Added |  |  | refund rule | Dashboard | Open in Lark | Reopen",
    ]
    new_tab = 'target="_blank" rel="noopener"'
    assert f'<a class="button" href="{html.escape(CHAT_LINK)}" {new_tab}>Open in Lark</a>' in shown
    assert '<input type="hidden" name="key" value="om_f">' in shown


def test_the_tracker_is_the_first_tab_of_lark_messages_and_counts_what_is_ongoing(view: Any) -> None:
    found = {tool: tool_page(tool, TOOLS_DIR) for tool in ("lark-send", "lark-track")}
    pages = {tool: one for tool, one in found.items() if one is not None}
    assert tab_groups(pages) == {"lark-send": ["lark-track", "lark-send"]}
    assert [pages["lark-track"].label, pages["lark-send"].label] == ["Tracked", "Send list"]
    assert pages["lark-send"].title == "Lark messages"
    assert pages["lark-send"].subtitle == "what the personal bot posts, and what you are tracking"
    assert page.badge() == ""
    tracked()
    assert page.badge() == "2"
    assert "<h1" not in page.page({})  # the dashboard writes the h1 of a page with tabs


def test_the_head_counts_by_kind_and_shows_the_last_run_the_next_list_and_the_sign_in(view: Any) -> None:
    tracked()
    shown = re.sub(r"<[^>]+>", " ", page.page({}))
    words = " ".join(html.unescape(shown).split())
    assert "Ongoing 2 (1 mention, 0 private, 0 threads, 1 added)" in words
    assert "Resolved in 30 days 2" in words
    assert "Last run 09:55" in words
    assert "Next list 17:00" in words
    assert "Lark sign-in live" in words


def test_with_no_list_left_this_week_no_next_list_is_shown(view: Any) -> None:
    tracked()
    view.now = at("18:00", "2025-12-12")
    assert "Next list" not in page.page({})


def test_a_missing_sign_in_is_shown_with_what_to_run(view: Any) -> None:
    tracked()
    fakes.session.session_path().unlink()
    assert '<span class="pill fail">No Lark sign-in yet; run `shed lark-login`</span>' in page.page({})


def test_an_empty_list_says_so_in_each_table(view: Any) -> None:
    records.save(records.Record(began=MONDAY_10 - DAY, worked_at=MONDAY_10 - MINUTE))
    shown = page.page({})
    assert "Nothing is ongoing." in shown
    assert "Nothing was resolved in the last 30 days." in shown


def test_resolve_and_reopen_flip_the_state_and_say_so(view: Any) -> None:
    tracked()
    assert page.submit({"action": "resolve", "key": "om_m"}) == "Resolved: mentioned you"
    one = records.load().items["om_m"]
    assert (one.state, one.resolved_at, one.resolved_by) == ("resolved", MONDAY_10, "dashboard")
    assert page.submit({"action": "resolve", "key": "om_m"}) == "Nothing changed"
    assert page.submit({"action": "reopen", "key": "om_m"}) == "Reopened: mentioned you"
    one = records.load().items["om_m"]
    assert (one.state, one.resolved_at, one.resolved_by) == ("ongoing", 0, "")
    assert page.submit({"action": "reopen", "key": "om_f"}) == "Nothing changed"


def test_an_unknown_item_or_request_is_refused_and_nothing_is_written(view: Any) -> None:
    tracked()
    before = records.path().read_bytes()
    assert refused({"action": "resolve", "key": "om_nobody"}) == (
        "That item is not on the tracked list; nothing was changed"
    )
    assert refused({"action": "reopen"}) == "That item is not on the tracked list; nothing was changed"
    assert refused({"action": "delete", "key": "om_m"}) == "Unknown request; nothing was changed"
    assert refused({}) == "Unknown request; nothing was changed"
    assert records.path().read_bytes() == before


def test_the_list_hours_and_days_are_saved_and_shown(view: Any) -> None:
    assert (
        page.submit({"action": "list", "list_hours": "9, 17", "list_days": "weekdays"}) == "Nothing changed"
    )
    assert settings_file(view) == {}
    said = page.submit({"action": "list", "list_hours": "17,8, 12", "list_days": "every day"})
    assert said == "Saved: the list at 08:00, 12:00 and 17:00 on every day"
    assert settings_file(view) == {"list_hours": [8, 12, 17], "list_days": "every day"}
    assert page.submit({"action": "list", "list_hours": " 9 ", "list_days": "weekdays"}) == (
        "Saved: the list at 09:00 on weekdays"
    )
    assert 'name="list_hours" value="9"' in page.page({})


@pytest.mark.parametrize("hours", ["24", "x", "", "1,2,3,4,5", "9,,17", "-1", "9.5"])
def test_list_hours_outside_one_to_four_whole_hours_are_refused_and_nothing_is_written(
    view: Any, hours: str
) -> None:
    assert refused({"action": "list", "list_hours": hours, "list_days": "weekdays"}) == (
        "List hours are one to four whole hours from 0 to 23, separated by commas; nothing was changed"
    )
    assert settings_file(view) == {}


def test_unknown_list_days_are_refused_and_nothing_is_written(view: Any) -> None:
    assert refused({"action": "list", "list_hours": "9", "list_days": "sometimes"}) == (
        "List days must be weekdays or every day; nothing was changed"
    )
    assert refused({"action": "list", "list_days": "weekdays"}) == "Unknown request; nothing was changed"
    assert settings_file(view) == {}


def test_the_page_says_how_to_track_from_lark(view: Any) -> None:
    words = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page.page({}))).split())
    assert (
        "In your default chat, mention the personal bot with track and a message link and a few words, reply "
        "to a message with it, or forward the messages first and then send it."
    ) in words
    assert (
        "To resolve one from your phone, give the bot's Tracking message, or a single mention alert, a Done "
        "reaction. Mentions, private messages and threads are added by themselves."
    ) in words
