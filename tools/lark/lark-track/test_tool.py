from __future__ import annotations

import importlib
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from shed import ToolError
from shed.registry import load_tool, load_tool_module

fakes = importlib.import_module(f"{load_tool_module('lark-track').__package__}.fakes")
TOOL = load_tool("lark-track")


def test_the_registry_loads_the_tool_with_a_description_on_every_input() -> None:
    assert TOOL.name == "lark-track"
    assert all(field.description for field in TOOL.input.model_fields.values())


def test_nothing_is_listed_before_anything_is_tracked_and_lark_is_not_asked(world: Any) -> None:
    result, shown = world.run()
    assert (
        shown.splitlines()[0]
        == "0 ongoing (0 mentions, 0 private, 0 threads, 0 added), 0 resolved in 30 days"
    )
    assert result.items == []
    assert world.lark.calls == []
    assert world.bot.posts == []


def test_ongoing_ones_are_listed_oldest_first_then_the_resolved_ones_newest_first(world: Any) -> None:
    item, now = fakes.item, fakes.NOW
    fakes.plant(
        om_new=item("mention", age=fakes.MINUTE, group="Ops", who="Colleague", label="mentioned you"),
        omt_thread=item("thread", age=fakes.DAY, group="Team Alpha", who="Peer", label="posted after you"),
        om_link=item("added", age=2 * fakes.DAY, note="refund rule", link="https://applink.larksuite.com/x"),
        om_done=item("mention", age=3 * fakes.DAY, state="resolved", resolved_at=now - fakes.HOUR),
        om_older=item(
            "added", age=4 * fakes.DAY, state="resolved", resolved_at=now - fakes.DAY, note="old one"
        ),
    )
    result, shown = world.run()
    assert [one.key for one in result.items] == ["om_link", "omt_thread", "om_new", "om_done", "om_older"]
    assert (
        shown.splitlines()[0] == "3 ongoing (1 mention, 0 private, 1 thread, 1 added), 2 resolved in 30 days"
    )
    assert shown.splitlines()[1] == "2025-12-04 13:46  added  refund rule  https://applink.larksuite.com/x"
    assert shown.splitlines()[2] == "2025-12-05 13:46  thread  Team Alpha  Peer  posted after you"


def test_the_list_stops_at_the_limit_and_the_counts_still_cover_everything(world: Any) -> None:
    fakes.plant(**{f"om_{n}": fakes.item(age=n * fakes.MINUTE + 1) for n in range(5)})
    result, shown = world.run(limit=2)
    assert [one.key for one in result.items] == ["om_4", "om_3"]
    assert shown.splitlines()[0].startswith("5 ongoing (5 mentions, ")


def test_a_note_names_how_many_messages_were_forwarded_with_it(world: Any) -> None:
    fakes.plant(om_fwd=fakes.item("added", note="callback timeouts", forwarded=3))
    result, _ = world.run()
    assert result.items[0].about == "callback timeouts · 3 forwarded messages"


def test_an_ongoing_one_never_ages_out_and_a_resolved_one_leaves_30_days_after_it_was_resolved(
    world: Any,
) -> None:
    now, day = fakes.NOW, fakes.DAY
    fakes.plant(
        om_ancient=fakes.item(age=400 * day),
        om_kept=fakes.item(age=40 * day, state="resolved", resolved_at=now - 30 * day),
        om_gone=fakes.item(age=40 * day, state="resolved", resolved_at=now - 30 * day - 1),
    )
    result, _ = world.run()
    assert [one.key for one in result.items] == ["om_ancient", "om_kept"]


def test_a_limit_outside_1_to_500_is_refused_as_bad_usage() -> None:
    for wrong in (0, 501):
        with pytest.raises(ValidationError):
            TOOL.input(limit=wrong)


def test_a_record_holding_an_unknown_kind_fails_the_run_and_is_left_as_it_was(world: Any) -> None:
    fakes.plant(om_one=fakes.item())
    path = fakes.records.path()
    planted = path.read_text(encoding="utf-8").replace('"kind":"mention"', '"kind":"rumour"')
    path.write_text(planted, encoding="utf-8")
    with pytest.raises(ToolError) as caught:
        world.run()
    assert str(caught.value) == (
        f"Cannot read the tracked list in {path} (it is not a tracked list); remove the file and tracking "
        "begins afresh, with an empty list"
    )
    assert path.read_text(encoding="utf-8") == planted


def test_a_plain_run_changes_nothing_in_the_record(world: Any) -> None:
    gone = fakes.item(state="resolved", resolved_at=fakes.NOW - 40 * fakes.DAY)
    fakes.plant(om_one=fakes.item(), om_two=gone)
    before = fakes.records.path().read_bytes()
    world.run()
    assert fakes.records.path().read_bytes() == before


def test_the_first_work_run_takes_stock_tracks_no_mention_already_there_and_sets_when_it_began(
    world: Any,
) -> None:
    fakes.alerted("om_old", found_at=fakes.NOW - fakes.HOUR)
    result, shown = world.run(work=True)
    assert (result.tracked, result.why_not, fakes.records.load().began) == ([], "tracking began", fakes.NOW)
    assert shown.splitlines()[1] == "This run tracked 0 and resolved 0; posted no daily list (tracking began)"
    assert world.lark.calls == world.bot.posts == []
    world.now += fakes.MINUTE
    again, _ = world.run(work=True)
    assert (again.tracked, fakes.records.load().items) == ([], {})


def test_a_missing_or_ended_sign_in_is_said_once_until_a_run_reads_lark_again(world: Any) -> None:
    session = fakes.session
    fakes.begun(world)
    session.session_path().unlink()
    for _ in range(2):
        assert fakes.failed(world, work=True) == "No Lark sign-in yet; run `shed lark-login`"
        world.now += fakes.MINUTE
    assert world.bot.sent() == [
        ("oc_private", "Tracking has stopped", "No Lark sign-in yet; run `shed lark-login`")
    ]
    fakes.sign_in()
    world.run(work=True)
    fakes.sign_in(access_expires_at=1000, refresh_expires_at=2000)
    assert fakes.failed(world, work=True) == "Lark sign-in ended; run `shed lark-login`"
    assert [text for _, _, text in world.bot.sent()][1:] == ["Lark sign-in ended; run `shed lark-login`"]


def test_without_work_a_missing_sign_in_is_not_needed_and_nothing_is_posted(world: Any) -> None:
    fakes.session.session_path().unlink()
    result, _ = world.run()
    assert (result.worked, world.bot.posts) == (False, [])


def test_lark_unreachable_fails_the_run_posts_nothing_and_leaves_the_record_as_last_saved(world: Any) -> None:
    fakes.begun(world)
    world.lark.messages["om_t"] = httpx.ConnectError("down")
    fakes.alerted("om_t", found_at=world.now, in_thread=True)
    before = fakes.records.path().read_bytes()
    assert fakes.failed(world, work=True) == (
        "Cannot reach Lark to read a mention's thread (ConnectError); the next run tries again"
    )
    assert (world.bot.posts, fakes.records.path().read_bytes()) == ([], before)
    del world.lark.messages["om_t"]
    world.lark.add(fakes.inbox.mention("om_t"))
    world.now += fakes.MINUTE
    result, _ = world.run(work=True)
    assert result.tracked == ["om_t"]
