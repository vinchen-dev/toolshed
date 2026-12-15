"""Track requests: '@personal bot track …' in the default chat hands a message over to lark-track's list
instead of starting an investigation, and the personal bot confirms what became of it."""

from __future__ import annotations

import importlib
from typing import Any

import httpx
import pytest

from shed.registry import load_tool_module

module = load_tool_module("lark-requests")
fakes = importlib.import_module(f"{module.__package__}.fakes")
requests_record = importlib.import_module(f"{module.__package__}.record")
track = importlib.import_module(f"{load_tool_module('lark-track').__package__}.record")
ask, message, begun, failed = fakes.ask, fakes.message, fakes.begun, fakes.failed
NOW, MINUTE, DAY, COLLEAGUE = fakes.NOW, fakes.MINUTE, fakes.DAY, fakes.COLLEAGUE
APP = {"id": "cli_app", "id_type": "app_id", "sender_type": "app"}
LINK = "https://applink.larksuite.com/client/message/link/open?token=AbCdEf123%3D"
CHAT_LINK = "https://applink.larksuite.com/client/chat/open?openChatId=oc_private"
TRACKING = (
    "It stays on your tracked list until you resolve it. Give this message a Done reaction (✅) when it is "
    "resolved, or press Resolve on the Tracked tab of the dashboard's "
    "Lark messages page."
)
NOTHING = (
    "oc_private",
    "Nothing to track",
    "Mention me with track and a message link, reply to a message with it, or forward the messages here "
    "first and then send it.",
)


@pytest.fixture
def tracking(world: Any) -> Any:
    """lark-track has run on this machine since a day ago, and work on requests began a minute ago."""
    track.save(track.Record(began=NOW - DAY))
    begun(world)
    return world


def items() -> dict[str, Any]:
    return track.load().items


def test_track_with_a_link_and_words_adds_the_link_with_the_words_as_its_note_and_confirms_it(
    tracking: Any,
) -> None:
    world, sent_at = tracking, tracking.now + 10
    world.lark.add(ask("om_ask", f"track {LINK} refund rule for GCash", at=sent_at))
    result, text = world.work()
    assert world.runner.started == []
    assert world.bot.sent() == [("oc_private", "Tracking: refund rule for GCash", TRACKING)]
    assert [(one.message_id, one.state, one.material) for one in result.requests] == [
        ("om_ask", "tracked", 0)
    ]
    assert text.splitlines()[2] == "2025-12-06 13:47  tracked  0 messages of material"
    assert items()["om_ask"].model_dump() == {
        "kind": "added",
        "state": "ongoing",
        "tracked_at": world.now,
        "resolved_at": 0,
        "resolved_by": "",
        "chat_id": "",
        "group": "",
        "who": "",
        "at": sent_at,
        "link": LINK,
        "note": "refund rule for GCash",
        "label": "message link",
        "forwarded": 0,
        "bot_message": "om_sent_1",
        "bot_at": world.now,
        "request": "om_ask",
    }
    world.work()
    assert len(world.bot.posts) == 1


def test_track_in_a_reply_tracks_the_replied_message_linked_at_its_place(tracking: Any) -> None:
    world, sent_at = tracking, tracking.now + 5
    asked = message("om_c", "can you check this", at=sent_at, sender=COLLEAGUE, message_position="12")
    world.lark.add(asked, ask("om_ask", "track", at=sent_at + 15, parent_id="om_c"))
    world.work()
    assert world.bot.sent() == [("oc_private", "Tracking: replied message", TRACKING)]
    item = items()["om_c"]
    assert (item.kind, item.at, item.link, item.label, item.who, item.note, item.request) == (
        "added",
        sent_at,
        CHAT_LINK + "&position=12",
        "replied message",
        "Colleague",
        "",
        "om_ask",
    )


def test_track_in_a_reply_to_a_message_inside_a_thread_links_to_the_threads_first_message(
    tracking: Any,
) -> None:
    world, sent_at = tracking, tracking.now + 5
    reply = {"thread_id": "omt_9", "root_id": "om_root", "message_position": "-3"}
    root = message("om_root", "the question", at=sent_at - DAY, sender=COLLEAGUE, message_position="40")
    asked = message("om_c", "can you check this", at=sent_at, sender=COLLEAGUE, **reply)
    world.lark.add(root, asked, ask("om_ask", "track", at=sent_at + 15, parent_id="om_c"))
    world.work()
    assert items()["om_c"].link == CHAT_LINK + "&position=40"


def test_forwards_then_track_add_one_item_by_the_first_forward_named_by_how_many_there_were(
    tracking: Any,
) -> None:
    world, sent_at = tracking, tracking.now
    world.lark.add(
        message("om_f1", "first forward", at=sent_at + 5, message_position="20"),
        message("om_f2", "second forward", at=sent_at + 6),
        message("om_f3", "third forward", at=sent_at + 7),
        ask("om_ask", "track", at=sent_at + 10),
    )
    world.work()
    assert world.bot.sent()[0][1] == "Tracking: 3 forwarded messages"
    item = items()["om_f1"]
    assert (item.label, item.forwarded, item.link, item.at) == (
        "3 forwarded messages",
        3,
        CHAT_LINK + "&position=20",
        sent_at + 5,
    )
    world.lark.add(
        message("om_g1", "one", at=world.now + 5),
        message("om_g2", "two", at=world.now + 6),
        ask("om_ask_2", "track callback timeouts", at=world.now + 10),
    )
    world.work()
    assert world.bot.sent()[1][1] == "Tracking: callback timeouts · 2 forwarded messages"
    world.lark.add(message("om_h", "one", at=world.now + 5), ask("om_ask_3", "track", at=world.now + 10))
    world.work()
    assert world.bot.sent()[2][1] == "Tracking: forwarded message"
    assert list(items()) == ["om_f1", "om_g1", "om_h"]


def test_track_with_nothing_to_point_at_tracks_nothing_and_says_how(tracking: Any) -> None:
    world = tracking
    world.lark.add(ask("om_ask", "track", at=world.now + 10))
    result, _ = world.work()
    assert world.bot.sent() == [NOTHING]
    assert ([one.state for one in result.requests], items()) == (["untracked"], {})
    world.work()
    assert len(world.bot.posts) == 1


def test_track_in_any_case_is_a_track_request_and_tracking_as_a_word_is_an_investigation(
    tracking: Any,
) -> None:
    world = tracking
    world.lark.add(ask("om_up", f"TRACK {LINK}", at=world.now + 10))
    world.lark.add(message("om_fwd", "the error", at=world.now + 15))
    world.lark.add(ask("om_word", "tracking down a bug", at=world.now + 20))
    result, _ = world.work()
    assert {one.message_id: one.state for one in result.requests} == {
        "om_up": "tracked",
        "om_word": "investigating",
    }
    assert list(items()) == ["om_up"]


def test_without_track_a_request_still_investigates_and_a_lone_link_still_gets_the_link_answer(
    tracking: Any,
) -> None:
    world = tracking
    world.lark.add(ask("om_link", f"{LINK} investigate", at=world.now + 10))
    world.lark.add(message("om_fwd", "the error", at=world.now + 15))
    world.lark.add(ask("om_ask", "why is this failing?", at=world.now + 20))
    world.work()
    assert [title for _, title, _ in world.bot.sent()] == [
        "I cannot open a message link",
        "Investigating your 13:48 request",
    ]
    assert items() == {}


def test_a_track_request_before_lark_track_has_run_is_refused_as_not_running(world: Any) -> None:
    begun(world)
    world.lark.add(ask("om_ask", f"track {LINK}", at=world.now + 10))
    result, _ = world.work()
    assert world.bot.sent() == [
        (
            "oc_private",
            "Tracking is not running",
            "The lark-track job has not run on this machine yet, so nothing was tracked. Send it again once "
            "the job has run.",
        )
    ]
    assert ([one.state for one in result.requests], track.load().items) == (["untracked"], {})


def test_a_message_already_tracked_adds_nothing_and_does_not_reopen_it(tracking: Any) -> None:
    world = tracking
    world.lark.add(
        message("om_a", "the payout failed", at=world.now + 5),
        ask("om_ask_1", "track payouts", at=world.now + 10, parent_id="om_a"),
    )
    world.work()
    world.lark.add(ask("om_ask_2", "track again", at=world.now + 10, parent_id="om_a"))
    world.work()
    saved = track.load()
    saved.items["om_a"].state, saved.items["om_a"].resolved_at = "resolved", world.now
    track.save(saved)
    world.lark.add(ask("om_ask_3", "track", at=world.now + 10, parent_id="om_a"))
    world.work()
    assert world.bot.sent()[1:] == [
        (
            "oc_private",
            "Already tracked: payouts",
            "It is ongoing on the Tracked tab of the dashboard's Lark messages page; nothing new was added.",
        ),
        (
            "oc_private",
            "Already tracked: payouts",
            "It is resolved on the Tracked tab of the dashboard's Lark messages page; nothing new was added.",
        ),
    ]
    assert [(key, one.state, one.request) for key, one in items().items()] == [
        ("om_a", "resolved", "om_ask_1")
    ]


def test_a_request_handed_over_twice_gives_one_item_and_one_confirmation(
    tracking: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = tracking
    world.lark.add(ask("om_ask", f"track {LINK} refunds", at=world.now + 10))
    real_save = requests_record.save

    def save_fails_once(record: Any) -> None:
        monkeypatch.setattr(requests_record, "save", real_save)
        raise fakes.shared.ToolError("Could not save the request record")

    monkeypatch.setattr(requests_record, "save", save_fails_once)
    failed(world, work=True)
    world.work()
    assert [title for _, title, _ in world.bot.sent()] == ["Tracking: refunds"]
    assert [(key, one.bot_message) for key, one in items().items()] == [("om_ask", "om_sent_1")]


def test_a_failed_confirmation_leaves_the_message_tracked_and_the_next_run_posts_it(tracking: Any) -> None:
    world = tracking
    world.lark.add(ask("om_ask", f"track {LINK} refunds", at=world.now + 10))
    world.bot.failure = httpx.ConnectError("down")
    failed(world, work=True)
    assert [(key, one.bot_message) for key, one in items().items()] == [("om_ask", "")]
    world.bot.failure = None
    world.work()
    assert [title for _, title, _ in world.bot.sent()] == ["Tracking: refunds"]
    assert (items()["om_ask"].bot_message, items()["om_ask"].bot_at) == ("om_sent_1", world.now)


def test_a_track_request_from_anyone_but_the_owner_is_ignored(tracking: Any) -> None:
    world = tracking
    world.lark.add(ask("om_theirs", f"track {LINK}", at=world.now + 10, sender=COLLEAGUE))
    result, _ = world.work()
    assert (result.known, world.bot.posts, items()) == (0, [], {})


def test_track_in_a_reply_to_a_mention_alert_whose_mention_is_tracked_adds_nothing(tracking: Any) -> None:
    world = tracking
    saved = track.load()
    saved.items["om_mention"] = track.Item(
        kind="mention", tracked_at=NOW, at=NOW - 60, label="mentioned you", bot_message="om_alert", bot_at=NOW
    )
    track.save(saved)
    world.lark.add(
        message("om_alert", "Colleague mentioned you in Ops", at=world.now + 5, sender=APP),
        ask("om_ask", "track", at=world.now + 10, parent_id="om_alert"),
    )
    world.work()
    assert world.bot.sent() == [
        (
            "oc_private",
            "Already tracked: mentioned you",
            "It is ongoing on the Tracked tab of the dashboard's Lark messages page; nothing new was added.",
        )
    ]
    assert list(items()) == ["om_mention"]


def test_a_merged_forward_is_read_back_for_the_group_sender_and_time_of_its_first_message(
    tracking: Any,
) -> None:
    world, sent_at = tracking, tracking.now
    merged = message(
        "om_m", "Merged and Forwarded Message", at=sent_at + 5, kind="merge_forward", message_position="30"
    )
    parts = [
        message("om_p1", "QA: nine of ten failed", at=sent_at - 500, sender=COLLEAGUE, chat_id="oc_ops"),
        message("om_p2", "Dev: that is by design", at=sent_at - 400, sender=COLLEAGUE, chat_id="oc_ops"),
    ]
    world.lark.add(merged, ask("om_ask", "track", at=sent_at + 10))
    world.lark.by_id["om_m"] = [merged, *parts]
    world.work()
    item = items()["om_m"]
    assert (item.at, item.group, item.who, item.label, item.link) == (
        sent_at - 500,
        "Ops",
        "Colleague",
        "forwarded message",
        CHAT_LINK + "&position=30",
    )


def test_a_name_lark_refuses_for_a_track_request_is_said_in_the_log(tracking: Any) -> None:
    world = tracking
    world.lark.members = fakes.refusal(99991672, "Access denied. One of the scopes is required: [im:chat]")
    world.lark.add(
        message("om_c", "can you check this", at=world.now + 5, sender=COLLEAGUE),
        ask("om_ask", "track", at=world.now + 10, parent_id="om_c"),
    )
    world.work()
    assert items()["om_c"].who == "someone"
    assert any(line.startswith("# Sender names could not be read (Access denied.") for line in world.logs)


def test_track_in_a_reply_to_a_mention_alert_not_yet_tracked_adds_nothing_and_says_mentions_track_themselves(
    tracking: Any,
) -> None:
    world = tracking
    world.lark.add(
        message("om_alert", "Colleague mentioned you in Ops", at=world.now + 5, sender=APP),
        ask("om_ask", "track this one please", at=world.now + 10, parent_id="om_alert"),
    )
    world.lark.by_id["om_alert"] = [
        message("om_alert", "Colleague mentioned you in Ops", at=world.now + 5, sender=APP)
    ]
    world.work()
    assert world.bot.sent() == [
        (
            "oc_private",
            "Nothing new to track",
            "That is one of my own messages. The mentions I alert you to are tracked by themselves, within "
            "five minutes; to track another message, reply to that message itself.",
        )
    ]
    assert items() == {}


def test_track_in_a_reply_to_another_bots_message_tracks_that_message(tracking: Any) -> None:
    world = tracking
    other = {"id": "cli_other", "id_type": "app_id", "sender_type": "app"}
    world.lark.add(
        message("om_monitor", "Disk at 91% on pms-qat", at=world.now + 5, sender=other),
        ask("om_ask", "track", at=world.now + 10, parent_id="om_monitor"),
    )
    world.work()
    assert world.bot.sent() == [("oc_private", "Tracking: replied message", TRACKING)]
    item = items()["om_monitor"]
    assert (item.kind, item.label, item.who) == ("added", "replied message", "a bot")
