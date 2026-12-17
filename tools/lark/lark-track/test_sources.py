from __future__ import annotations

import importlib
from typing import Any

from shed.registry import load_tool_module

fakes = importlib.import_module(f"{load_tool_module('lark-track').__package__}.fakes")
NOW, MINUTE, HOUR, DAY, OPS_LINK = fakes.NOW, fakes.MINUTE, fakes.HOUR, fakes.DAY, fakes.OPS_LINK
alerted, begun, records = fakes.alerted, fakes.begun, fakes.records
REPLY = {"thread_id": "omt_1", "root_id": "om_root", "message_position": "-3"}
"""A reply in thread omt_1 as Lark returns it (seen 2026-12-15): placed in the chat by its first message."""


def items() -> dict[str, Any]:
    return records.load().items


def test_an_alerted_mention_becomes_one_ongoing_mention_with_where_who_when_its_link_and_its_alert(
    world: Any,
) -> None:
    begun(world)
    alerted("om_a", found_at=world.now, position="42", alert_id="om_sent_9")
    result, shown = world.run(work=True)
    assert items()["om_a"].model_dump() == {
        "kind": "mention",
        "state": "ongoing",
        "tracked_at": NOW + MINUTE,
        "resolved_at": 0,
        "resolved_by": "",
        "chat_id": "oc_ops",
        "group": "Ops",
        "who": "Colleague",
        "at": NOW,
        "link": OPS_LINK + "&position=42",
        "note": "",
        "label": "mentioned you",
        "forwarded": 0,
        "bot_message": "om_sent_9",
        "bot_at": NOW + MINUTE,
        "request": "",
    }
    assert result.tracked == ["om_a"]
    assert shown.splitlines()[:3] == [
        "1 ongoing (1 mention, 0 private, 0 threads, 0 added), 0 resolved in 30 days",
        "This run tracked 1 and resolved 0; posted no daily list (not a list day)",
        "2025-12-06 13:46  mention  Ops  Colleague  mentioned you  " + OPS_LINK + "&position=42",
    ]
    world.now += MINUTE
    again, _ = world.run(work=True)
    assert (again.tracked, list(items())) == ([], ["om_a"])


PRIVATE = {"chat_id": "oc_dm", "group": "Private chat", "direct": True}
DM_LINK = "https://applink.larksuite.com/client/chat/open?openChatId=oc_dm"


def test_an_alerted_run_of_private_messages_is_tracked_as_private_with_its_alert(world: Any) -> None:
    begun(world)
    alerted("om_dm", found_at=world.now, alert_id="om_sent_4", **PRIVATE)
    result, shown = world.run(work=True)
    tracked = items()["oc_dm"]
    assert (tracked.kind, tracked.group, tracked.who, tracked.label, tracked.bot_message) == (
        "direct",
        "Private chat",
        "Colleague",
        "messaged you",
        "om_sent_4",
    )
    assert (result.tracked, result.direct, result.mentions) == (["oc_dm"], 1, 0)
    assert (
        shown.splitlines()[0]
        == "1 ongoing (0 mentions, 1 private, 0 threads, 0 added), 0 resolved in 30 days"
    )


def test_a_persons_later_alert_moves_their_one_item_and_a_combined_alert_keeps_its_done_message(
    world: Any,
) -> None:
    begun(world)
    alerted("om_dm1", found_at=world.now, alert_id="om_sent_4", **PRIVATE)
    world.run(work=True)
    world.now += HOUR
    alerted("om_dm2", found_at=world.now, alert_id="om_sent_9", position="7", sender="Colleague B", **PRIVATE)
    result, _ = world.run(work=True)
    assert result.tracked == []
    assert [
        (key, one.state, one.at, one.who, one.link, one.bot_message, one.bot_at, one.tracked_at)
        for key, one in items().items()
    ] == [
        (
            "oc_dm",
            "ongoing",
            world.now - MINUTE,
            "Colleague B",
            DM_LINK + "&position=7",
            "om_sent_9",
            world.now,
            NOW + MINUTE,
        ),
    ]
    world.now += HOUR
    alerted("om_dm3", found_at=world.now, **PRIVATE)
    world.run(work=True)
    assert (items()["oc_dm"].at, items()["oc_dm"].bot_message) == (world.now - MINUTE, "om_sent_9")


def test_a_resolved_person_who_messages_again_is_reopened_and_the_old_done_does_not_resolve_it_again(
    world: Any,
) -> None:
    begun(world)
    alerted("om_dm1", found_at=world.now, alert_id="om_sent_4", **PRIVATE)
    world.lark.reactions = {"om_sent_4": [("DONE", "ou_owner")]}
    world.run(work=True)
    assert items()["oc_dm"].state == "resolved"
    world.now += HOUR
    alerted("om_dm2", found_at=world.now, alert_id="om_sent_9", **PRIVATE)
    result, shown = world.run(work=True)
    reopened = items()["oc_dm"]
    assert (result.tracked, result.resolved, list(items())) == (["oc_dm"], [], ["oc_dm"])
    assert (reopened.state, reopened.resolved_at, reopened.resolved_by) == ("ongoing", 0, "")
    assert (reopened.at, reopened.bot_message, reopened.tracked_at) == (
        world.now - MINUTE,
        "om_sent_9",
        world.now,
    )
    assert shown.splitlines()[1].startswith("This run tracked 1 and resolved 0")
    world.lark.reactions["om_sent_9"] = [("DONE", "ou_owner")]
    world.now += MINUTE
    result, _ = world.run(work=True)
    assert (result.resolved, items()["oc_dm"].state) == (["oc_dm"], "resolved")


def test_the_owner_mentioning_themself_in_the_default_chat_is_tracked_and_others_there_are_not(
    world: Any,
) -> None:
    begun(world)
    alerted("om_self", found_at=world.now, chat_id="oc_private", group="Owner and bot", sender="Owner")
    alerted("om_other", found_at=world.now, state="listed", chat_id="oc_private", group="Owner and bot")
    world.run(work=True)
    assert [(key, one.who, one.group) for key, one in items().items()] == [
        ("om_self", "Owner", "Owner and bot")
    ]


def test_mentions_that_were_not_announced_or_were_found_before_tracking_began_are_not_tracked(
    world: Any,
) -> None:
    alerted("om_early", found_at=NOW - MINUTE)
    begun(world)
    for state in ("listed", "left-out", "refused", "unreadable", "before", "summarising"):
        alerted(f"om_{state}", found_at=world.now, state=state)
    result, _ = world.run(work=True)
    assert (result.tracked, items()) == ([], {})


def test_a_mention_from_a_combined_alert_is_tracked_with_no_bot_message_and_no_reaction_is_read(
    world: Any,
) -> None:
    begun(world)
    alerted("om_a", found_at=world.now)
    world.run(work=True)
    assert (items()["om_a"].bot_message, items()["om_a"].bot_at) == ("", 0)
    assert [path for _, path, _ in world.lark.calls if "reactions" in path] == []


def test_a_mention_in_a_thread_is_kept_by_its_thread_and_one_in_a_tracked_thread_adds_nothing(
    world: Any,
) -> None:
    begun(world)
    world.lark.add(
        fakes.inbox.mention("om_t1", thread_id="omt_1"), fakes.inbox.mention("om_t2", thread_id="omt_1")
    )
    alerted("om_t1", found_at=world.now, in_thread=True)
    world.run(work=True)
    saved = records.load()
    saved.items["omt_1"].state, saved.items["omt_1"].resolved_at = "resolved", world.now
    records.save(saved)
    world.now += MINUTE
    alerted("om_t2", found_at=world.now, in_thread=True)
    result, _ = world.run(work=True)
    assert result.tracked == []
    assert [(key, one.state) for key, one in items().items()] == [("omt_1", "resolved")]


def test_a_mention_that_later_starts_a_thread_and_a_mention_in_that_thread_are_one_item_kept_by_the_thread(
    world: Any,
) -> None:
    begun(world)
    first_at = world.now - MINUTE
    alerted("om_root", found_at=world.now, position="32141", alert_id="om_sent_1")
    world.run(work=True)
    world.now += HOUR
    world.lark.add(fakes.inbox.mention("om_t2", thread_id="omt_1", root_id="om_root"))
    alerted("om_t2", found_at=world.now, in_thread=True, alert_id="om_sent_2")
    result, _ = world.run(work=True)
    assert result.tracked == []
    assert [(key, one.state, one.at, one.link, one.bot_message) for key, one in items().items()] == [
        ("omt_1", "ongoing", first_at, OPS_LINK + "&position=32141", "om_sent_1"),
    ]


def test_when_a_threads_first_message_and_the_thread_are_both_tracked_the_ongoing_one_is_kept(
    world: Any,
) -> None:
    begun(world)
    saved = records.load()
    saved.items["om_root"] = fakes.item(link="first", now=world.now)
    saved.items["omt_1"] = fakes.item(state="resolved", resolved_at=world.now, link="thread", now=world.now)
    records.save(saved)
    world.lark.add(fakes.inbox.mention("om_t2", thread_id="omt_1", root_id="om_root"))
    alerted("om_t2", found_at=world.now, in_thread=True)
    world.run(work=True)
    assert [(key, one.state, one.link) for key, one in items().items()] == [("omt_1", "ongoing", "first")]


def test_a_thread_on_a_tracked_mention_joins_its_item_rather_than_adding_another(world: Any) -> None:
    begun(world)
    alerted("om_root", found_at=world.now, position="4149", alert_id="om_sent_1")
    world.lark.add(
        fakes.said(
            "om_root",
            at=world.now - MINUTE,
            sender="ou_colleague",
            thread_id="omt_1",
            message_position="4149",
        ),
        fakes.said("om_mine", at=world.now - 30, **REPLY),
    )
    world.run(work=True)
    world.now += 15 * MINUTE
    world.lark.add(fakes.said("om_theirs", at=world.now - 60, sender="ou_colleague", **REPLY))
    result, _ = world.run(work=True)
    assert result.tracked == []
    assert [(key, one.kind, one.bot_message) for key, one in items().items()] == [
        ("omt_1", "mention", "om_sent_1"),
    ]


def test_a_mention_whose_thread_lark_will_not_show_is_kept_by_its_own_id(world: Any) -> None:
    begun(world)
    world.lark.messages["om_t"] = fakes.inbox.refusal(230110, "message deleted")
    alerted("om_t", found_at=world.now, in_thread=True)
    result, _ = world.run(work=True)
    assert result.tracked == ["om_t"]


def test_a_thread_where_someone_else_posted_after_the_owner_becomes_a_thread_naming_the_last_sender(
    world: Any,
) -> None:
    begun(world)
    world.lark.add(
        fakes.said(
            "om_root", at=world.now - DAY, sender="ou_colleague", thread_id="omt_1", message_position="4149"
        ),
        fakes.said("om_mine", at=world.now - 30, **REPLY),
    )
    world.run(work=True)
    assert items() == {}
    world.now += 15 * MINUTE
    world.lark.add(fakes.said("om_theirs", at=world.now - 60, sender="ou_colleague", **REPLY))
    result, _ = world.run(work=True)
    assert result.tracked == ["omt_1"]
    assert items()["omt_1"].model_dump() == {
        "kind": "thread",
        "state": "ongoing",
        "tracked_at": world.now,
        "resolved_at": 0,
        "resolved_by": "",
        "chat_id": "oc_ops",
        "group": "Ops",
        "who": "Colleague",
        "at": world.now - 60,
        "link": OPS_LINK + "&position=4149",
        "note": "",
        "label": "posted after you",
        "forwarded": 0,
        "bot_message": "",
        "bot_at": 0,
        "request": "",
    }


def test_a_thread_whose_first_message_lark_will_not_show_opens_its_group(world: Any) -> None:
    begun(world)
    world.lark.messages["om_root"] = fakes.inbox.refusal(230110, "message deleted")
    world.lark.add(fakes.said("om_mine", at=world.now - 30, **REPLY))
    world.run(work=True)
    world.now += 15 * MINUTE
    world.lark.add(fakes.said("om_theirs", at=world.now - 60, sender="ou_colleague", **REPLY))
    world.run(work=True)
    assert items()["omt_1"].link == OPS_LINK


def test_a_bot_posting_after_the_owner_counts_too(world: Any) -> None:
    begun(world)
    world.lark.add(fakes.said("om_mine", at=world.now - 30, thread_id="omt_1"))
    world.lark.add(fakes.said("om_bot", at=world.now - 10, thread_id="omt_1", sender="cli_other"))
    world.run(work=True)
    assert items()["omt_1"].who == "a bot"


def test_a_thread_with_only_the_owners_posts_is_not_tracked_and_leaves_seven_days_after_the_last(
    world: Any,
) -> None:
    begun(world)
    world.lark.add(fakes.said("om_1", at=world.now - 30, thread_id="omt_1"))
    world.run(work=True)
    world.now += fakes.DAY
    world.lark.add(fakes.said("om_2", at=world.now - 30, thread_id="omt_1"))
    world.run(work=True)
    assert (items(), list(records.load().candidates)) == ({}, ["omt_1"])
    world.now += 7 * fakes.DAY
    world.run(work=True)
    assert records.load().candidates == {}


def test_a_thread_is_read_at_most_once_in_fifteen_minutes_and_thirty_at_most_in_one_run(world: Any) -> None:
    begun(world)
    world.lark.add(
        *(fakes.said(f"om_{n:02}", at=world.now - 60 + n, thread_id=f"omt_{n:02}") for n in range(35))
    )
    world.run(work=True)
    assert len(fakes.threads_read(world)) == 30
    world.now += 5 * MINUTE
    world.run(work=True)
    assert len(fakes.threads_read(world)) == 35
    world.now += 5 * MINUTE
    world.run(work=True)
    assert len(fakes.threads_read(world)) == 35
    world.now += 5 * MINUTE
    world.run(work=True)
    assert len(fakes.threads_read(world)) == 65


def test_an_owner_message_outside_a_thread_or_from_before_tracking_began_adds_no_candidate(
    world: Any,
) -> None:
    world.lark.add(fakes.said("om_early", at=NOW - 10, thread_id="omt_early"))
    begun(world)
    world.lark.add(fakes.said("om_plain", at=world.now - 10))
    world.run(work=True)
    assert (records.load().candidates, fakes.threads_read(world)) == ({}, [])


def test_each_of_the_owners_messages_is_read_once_though_searches_overlap(world: Any) -> None:
    begun(world)
    world.lark.add(fakes.said("om_mine", at=world.now - 30))
    for _ in range(3):
        world.run(work=True)
        world.now += 5 * MINUTE
    assert fakes.inbox.reads(world).count("/im/v1/messages/om_mine") == 1


def test_a_refused_search_for_the_owners_messages_leaves_a_note_and_mentions_are_still_tracked(
    world: Any,
) -> None:
    begun(world)
    world.lark.search = fakes.inbox.refusal(
        99991672, "Access denied. One of the scopes is required: [search:message]"
    )
    alerted("om_a", found_at=world.now)
    result, shown = world.run(work=True)
    assert result.tracked == ["om_a"]
    assert result.notes == [
        "Lark refused the search for your own messages (Access denied. One of the scopes is required: "
        "[search:message]); `shed lark-app-access --user` shows what the sign-in can read"
    ]
    assert shown.splitlines()[-1] == "Note: " + result.notes[0]


def test_a_newer_post_of_the_owners_that_the_search_has_not_reached_is_not_taken_for_someone_elses(
    world: Any,
) -> None:
    begun(world)
    world.lark.add(fakes.said("om_mine", at=world.now - 30, thread_id="omt_1"))
    world.lark.history["omt_1"] = [fakes.said("om_mine_later", at=world.now - 5, thread_id="omt_1")]
    world.run(work=True)
    assert (items(), records.load().candidates["omt_1"].owner_at) == ({}, world.now - 5)


def test_the_owners_done_reaction_on_the_bots_message_resolves_it_and_anyone_elses_does_not(
    world: Any,
) -> None:
    begun(world)
    alerted("om_a", found_at=world.now, alert_id="om_alert_a")
    alerted("om_b", found_at=world.now, alert_id="om_alert_b")
    world.run(work=True)
    world.lark.reactions = {
        "om_alert_a": [("DONE", "ou_owner")],
        "om_alert_b": [("DONE", "ou_colleague"), ("THUMBSUP", "ou_owner")],
    }
    world.now += 5 * MINUTE
    result, shown = world.run(work=True)
    assert result.resolved == ["om_a"]
    assert [(key, one.state, one.resolved_at, one.resolved_by) for key, one in items().items()] == [
        ("om_a", "resolved", world.now, "reaction"),
        ("om_b", "ongoing", 0, ""),
    ]
    assert shown.splitlines()[1] == "This run tracked 0 and resolved 1; posted no daily list (not a list day)"
    asked = [params for _, path, params in world.lark.calls if path.endswith("/reactions")][-1]
    assert asked == {"reaction_type": "DONE", "user_id_type": "open_id", "page_size": 50}


def test_a_resolved_one_stays_resolved_and_its_reactions_are_not_read_again(world: Any) -> None:
    begun(world)
    alerted("om_a", found_at=world.now, alert_id="om_alert_a")
    world.lark.reactions = {"om_alert_a": [("DONE", "ou_owner")]}
    world.run(work=True)
    world.lark.reactions = {}
    world.now += 5 * MINUTE
    world.run(work=True)
    assert (items()["om_a"].state, fakes.reactions_read(world)) == ("resolved", ["om_alert_a"])


def test_reactions_are_read_on_the_fifty_newest_bot_messages_only(world: Any) -> None:
    fakes.plant(
        **{
            f"om_{n:02}": fakes.item(bot_message=f"om_alert_{n:02}", bot_at=NOW - n * MINUTE)
            for n in range(60)
        }
    )
    world.run(work=True)
    assert fakes.reactions_read(world) == [f"om_alert_{n:02}" for n in range(50)]


def test_a_bot_message_over_seven_days_old_is_not_read_for_reactions(world: Any) -> None:
    week = 7 * fakes.DAY
    fakes.plant(
        om_old=fakes.item(bot_message="om_alert_old", bot_at=NOW - week - 1),
        om_week=fakes.item(bot_message="om_alert_week", bot_at=NOW - week),
    )
    world.run(work=True)
    assert fakes.reactions_read(world) == ["om_alert_week"]


def test_a_refused_reaction_read_leaves_one_note_and_the_others_are_still_read(world: Any) -> None:
    fakes.plant(
        om_a=fakes.item(bot_message="om_alert_a", bot_at=NOW - MINUTE),
        om_b=fakes.item(bot_message="om_alert_b", bot_at=NOW - 2 * MINUTE),
        om_c=fakes.item(bot_message="om_alert_c", bot_at=NOW - 3 * MINUTE),
    )
    gone = fakes.inbox.refusal(230110, "Action unavailable as the message has been deleted")
    world.lark.reactions = {"om_alert_a": gone, "om_alert_b": gone, "om_alert_c": [("DONE", "ou_owner")]}
    result, _ = world.run(work=True)
    assert result.resolved == ["om_c"]
    assert result.notes == [
        "Lark would not show the reactions on 2 of the personal bot's messages "
        "(Action unavailable as the message has been deleted)"
    ]
