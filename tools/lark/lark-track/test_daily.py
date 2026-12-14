"""The daily list: a card in the default chat at each list hour on a list day, when something is ongoing."""

from __future__ import annotations

import importlib
from typing import Any

import httpx

from shed.registry import load_tool_module

fakes = importlib.import_module(f"{load_tool_module('lark-track').__package__}.fakes")
at, item, plant, MINUTE, HOUR, DAY = fakes.at, fakes.item, fakes.plant, fakes.MINUTE, fakes.HOUR, fakes.DAY
OPS_LINK, CHAT_LINK = fakes.OPS_LINK, fakes.CHAT_LINK
BODY = (
    "Oldest first. Resolve one with a Done reaction on the personal bot's message about it, or on the "
    "Tracked tab of the dashboard's Lark messages page."
)
MONDAY_9 = at("09:00")


def ongoing() -> None:
    """Three tracked messages as of Monday 09:00: an added one, a mention and a thread."""
    plant(
        om_m=item(
            "mention",
            now=MONDAY_9,
            age=3 * DAY,
            group="Ops",
            who="Colleague",
            label="mentioned you",
            link=OPS_LINK,
        ),
        omt_t=item(
            "thread",
            now=MONDAY_9,
            age=5 * HOUR,
            group="Team Alpha",
            who="a bot",
            label="posted after you",
            link=OPS_LINK,
        ),
        om_f=item(
            "added",
            now=MONDAY_9,
            age=12 * DAY,
            note="settlement report",
            forwarded=3,
            label="3 forwarded messages",
            link=CHAT_LINK + "&position=20",
        ),
        om_done=item("mention", now=MONDAY_9, age=DAY, state="resolved", resolved_at=MONDAY_9 - HOUR),
    )


def test_the_list_is_posted_at_the_hour_on_a_weekday_oldest_first_and_not_again_that_hour(world: Any) -> None:
    ongoing()
    world.now = at("09:05")
    result, shown = world.run(work=True)
    assert world.bot.sent() == [("oc_private", "3 ongoing on your tracked list", BODY)]
    assert fakes.card_rows(world) == [
        ["12 days", "Added", "", "", "settlement report", f"[3 forwarded]({CHAT_LINK}&position=20)"],
        ["3 days", "Mention", "Ops", "Colleague", "mentioned you", f"[mention]({OPS_LINK})"],
        ["5 hours", "Thread", "Team Alpha", "a bot", "posted after you", f"[thread]({OPS_LINK})"],
    ]
    assert (result.listed, result.why_not) == (True, "")
    assert shown.splitlines()[1] == "This run tracked 0 and resolved 0; posted the daily list"
    world.now = at("09:20")
    again, _ = world.run(work=True)
    assert (len(world.bot.posts), again.why_not) == (1, "no list is due")
    world.now = at("17:00")
    world.run(work=True)
    assert len(world.bot.posts) == 2


def test_a_list_missed_while_the_machine_slept_is_posted_by_the_first_run_after_its_hour(world: Any) -> None:
    ongoing()
    world.now = at("08:55")
    world.run(work=True)
    world.now = at("10:30")
    result, _ = world.run(work=True)
    assert (len(world.bot.posts), result.listed) == (1, True)


def test_there_is_no_list_on_a_weekend_unless_the_days_are_every_day(world: Any) -> None:
    ongoing()
    world.now = at("09:05", "2025-12-13")
    result, _ = world.run(work=True)
    assert (world.bot.posts, result.why_not) == ([], "not a list day")
    (world.folder / "lark-track.toml").write_text('list_days = "every day"\n', encoding="utf-8")
    world.now = at("09:10", "2025-12-13")
    world.run(work=True)
    assert len(world.bot.posts) == 1


def test_with_nothing_ongoing_the_hour_is_marked_and_nothing_is_posted(world: Any) -> None:
    plant(om_done=item(now=MONDAY_9, state="resolved", resolved_at=MONDAY_9 - HOUR))
    world.now = at("09:05")
    result, _ = world.run(work=True)
    assert (world.bot.posts, result.why_not) == ([], "nothing ongoing")
    saved = fakes.records.load()
    saved.items["om_new"] = item(now=at("09:10"))
    fakes.records.save(saved)
    world.now = at("09:20")
    world.run(work=True)
    assert world.bot.posts == []


def test_fifty_rows_at_most_and_a_line_for_the_rest_with_the_dashboard_page(world: Any) -> None:
    plant(
        **{f"om_{n:02}": item(now=MONDAY_9, age=(60 - n) * MINUTE, label="mentioned you") for n in range(52)}
    )
    world.now = at("09:05")
    world.run(work=True)
    assert len(fakes.card_rows(world)) == 50
    [(_, title, text)] = world.bot.sent()
    assert title == "52 ongoing on your tracked list"
    assert text.splitlines()[-1] == (
        "and 2 more on the Tracked tab of the dashboard's Lark messages page: "
        "http://127.0.0.1:8765/page/lark-track"
    )


def test_a_failed_post_fails_the_run_and_the_next_run_posts_the_list(world: Any) -> None:
    ongoing()
    world.now = at("09:05")
    world.bot.failure = httpx.ConnectError("down")
    fakes.failed(world, work=True)
    world.bot.failure = None
    world.now = at("09:10")
    world.run(work=True)
    assert [title for _, title, _ in world.bot.sent()] == ["3 ongoing on your tracked list"]


def test_a_settings_file_with_unknown_days_fails_the_run_naming_it_and_is_left_as_it_was(world: Any) -> None:
    ongoing()
    path = world.folder / "lark-track.toml"
    path.write_text('list_days = "sometimes"\n', encoding="utf-8")
    world.now = at("09:05")
    said = fakes.failed(world, work=True)
    assert said.startswith(f"Cannot read the daily list settings in {path} (list_days: ")
    assert said.endswith("); fix the file or remove it")
    assert (path.read_text(encoding="utf-8"), world.bot.posts) == ('list_days = "sometimes"\n', [])
