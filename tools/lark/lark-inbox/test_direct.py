from __future__ import annotations

import importlib
import json
from typing import Any

from shed.registry import load_tool_module

module = load_tool_module("lark-inbox")
fakes = importlib.import_module(f"{module.__package__}.fakes")
records = importlib.import_module(f"{module.__package__}.record")
direct = importlib.import_module(f"{module.__package__}.direct")
NOW, MINUTE = fakes.NOW, fakes.MINUTE
private, mention, begun, refusal, reads = (
    fakes.private,
    fakes.mention,
    fakes.begun,
    fakes.refusal,
    fakes.reads,
)
DM_LINK = "https://applink.larksuite.com/client/chat/open?openChatId=oc_dm"


def states() -> dict[str, tuple[str, str]]:
    """Each recorded message's state and why."""
    return {key: (entry.state, entry.why) for key, entry in records.load().entries.items()}


def card(world: Any, index: int = 0) -> dict[str, Any]:
    posted = [json.loads(body["content"]) for body in world.bot.posts if body["msg_type"] == "interactive"]
    one = posted[index]
    return {"title": one["header"]["title"]["content"], "parts": one["body"]["elements"]}


def test_a_run_of_private_messages_from_one_person_is_one_alert_that_shows_each_of_them(world: Any) -> None:
    begun(world)
    world.lark.add_private(
        private("om_d1", "hi Vince", at=NOW + 10),
        private("om_d2", "can you check proposal 123?", at=NOW + 20),
    )
    result, _ = world.run(notify=True, card=True)
    shown = card(world)
    assert shown["title"] == "Message from Colleague"
    assert shown["parts"][:3] == [
        {"tag": "markdown", "content": "**Colleague**  2025-12-06 13:46"},
        {"tag": "div", "text": {"tag": "plain_text", "content": "hi Vince\ncan you check proposal 123?"}},
        {"tag": "hr"},
    ]
    assert shown["parts"][-1]["behaviors"][0]["default_url"] == DM_LINK
    assert (len(world.bot.posts), result.new, result.announced) == (1, 1, 1)
    assert states() == {"om_d1": ("announced", ""), "om_d2": ("left-out", "in the alert of om_d1")}
    assert records.load().entries["om_d1"].direct
    assert [(one.group, one.sender) for one in result.mentions] == [("Private chat", "Colleague")]


def test_a_plain_alert_says_who_messaged_you(world: Any) -> None:
    begun(world)
    world.lark.add_private(private("om_d1", "are you free?", at=NOW + 10))
    world.run(notify=True)
    assert world.bot.sent() == [
        ("oc_private", "Colleague messaged you", f"2025-12-06 13:46\nare you free?\n{DM_LINK}")
    ]


def test_nothing_is_posted_for_private_messages_the_owner_already_answered(world: Any) -> None:
    begun(world)
    world.lark.add_private(
        private("om_d1", "are you free?", at=NOW + 10),
        private("om_me", "yes, call me", at=NOW + 20, sender="ou_owner"),
    )
    world.run(notify=True)
    assert world.bot.posts == []
    assert states() == {
        "om_d1": ("left-out", direct.ANSWERED),
        "om_me": ("left-out", "the owner's own message"),
    }


def test_more_messages_join_an_alert_that_waits_and_after_the_owners_answer_a_new_run_alerts_again(
    world: Any,
) -> None:
    begun(world)
    world.lark.add_private(private("om_d1", "are you free?", at=NOW + 10))
    world.run(notify=True)
    world.now += MINUTE
    world.lark.add_private(private("om_d2", "it is urgent", at=NOW + 70))
    world.run(notify=True)
    assert len(world.bot.posts) == 1
    assert states()["om_d2"] == ("left-out", direct.WAITING)
    world.now += MINUTE
    world.lark.add_private(
        private("om_me", "what is it?", at=NOW + 130, sender="ou_owner"),
        private("om_d3", "the payout job failed", at=NOW + 150),
    )
    world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["Colleague messaged you"] * 2
    assert world.bot.sent()[1][2].splitlines()[1] == "the payout job failed"
    assert states()["om_d3"] == ("announced", "")


def test_private_messages_from_bots_are_left_out(world: Any) -> None:
    begun(world)
    world.lark.add_private(private("om_bot", "Your approval is pending", at=NOW + 10, sender_type="app"))
    world.run(notify=True)
    assert world.bot.posts == []
    assert states() == {"om_bot": ("left-out", "a bot's message")}


def test_without_the_permission_private_messages_are_noted_and_never_read_again_and_mentions_still_go_out(
    world: Any,
) -> None:
    begun(world)
    denied = refusal(230027, "Lack of necessary permissions, ext=need scope: im:message.p2p_msg:get_as_user")
    world.lark.private.update({"om_d1": denied, "om_d2": denied})
    world.lark.add(mention("om_1", at=NOW + 10))
    result, _ = world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["Colleague mentioned you in Ops"]
    assert direct.NO_PERMISSION in result.notes
    assert {key: states()[key] for key in ("om_d1", "om_d2")} == {
        "om_d1": ("left-out", direct.UNREADABLE),
        "om_d2": ("left-out", direct.UNREADABLE),
    }
    assert reads(world).count("/im/v1/messages/om_d2") == 0
    world.lark.calls.clear()
    world.now += MINUTE
    world.run(notify=True)
    assert not any(path.startswith("/im/v1/messages/om_d") for path in reads(world))


def test_a_private_message_lark_will_not_show_is_read_once_more_then_left_out_with_a_note(world: Any) -> None:
    begun(world)
    world.lark.private["om_d1"] = refusal(230099, "system busy")
    world.run(notify=True)
    assert states()["om_d1"] == ("refused", "system busy")
    world.now += MINUTE
    result, _ = world.run(notify=True)
    assert states()["om_d1"] == ("left-out", "system busy")
    assert "Lark would not show the private message om_d1 (system busy)" in result.notes
    assert world.bot.posts == []


def test_a_bursts_summary_reads_every_message_of_it_and_what_came_before(world: Any) -> None:
    begun(world)
    world.lark.history["oc_dm"] = [
        private("om_h1", "about the payout job", at=NOW - 5 * MINUTE),
        private("om_h2", "looking at it", at=NOW - 3 * MINUTE, sender="ou_owner"),
    ]
    world.lark.add_private(
        private("om_d1", "hi Vince", at=NOW + 10),
        private("om_d2", "it failed again", at=NOW + 20),
    )
    world.run(notify=True, summary=True)
    started = world.runner.started[-1]
    lines = (started.cwd / "request.md").read_text().splitlines()
    assert lines[: lines.index("# What to write")] == [
        "# The messages sent to the owner in a private chat",
        "",
        "Colleague, 2025-12-06 13:46:",
        "hi Vince",
        "Colleague, 2025-12-06 13:47:",
        "it failed again",
        "",
        "# What was said before it, oldest first",
        "",
        "2025-12-06 13:41 Colleague: about the payout job",
        "2025-12-06 13:43 Owner: looking at it",
        "",
    ]


def test_a_burst_that_needs_looking_into_is_handed_over_as_private_messages(world: Any) -> None:
    requests = importlib.import_module(f"{load_tool_module('lark-requests').__package__}.record")
    requests.save(requests.Record(began=NOW))
    asked = "Why the payout job failed twice on 2025-12-06."
    world.runner.answers = (
        f"SUMMARY: Colleague asks about **the payout job**.\nASKED: investigate\nINVESTIGATE: {asked}"
    )
    begun(world)
    world.lark.add_private(private("om_d1", "why did the payout job fail?", at=NOW + 10))
    world.run(notify=True, summary=True, investigate=True)
    entry = requests.load().entries["om_d1"]
    assert (entry.state, entry.mention, entry.direct) == ("waiting", True, True)
    queued = world.folder / "state" / "lark-requests" / "requests" / "om_d1" / "request.md"
    lines = queued.read_text().splitlines()
    assert lines[2] == (
        "The owner was sent private Lark messages. This is a reading of what they ask of the owner, not the "
        f"owner's own words: {asked}"
    )
    assert "# The material: the private messages and what was said before them" in lines
    assert "# The messages sent to the owner in a private chat" in lines


def test_an_unanswered_message_from_before_alerts_began_is_shown_in_the_next_alert_from_that_chat(
    world: Any,
) -> None:
    world.lark.add_private(private("om_old", "are you there?", at=NOW - 2 * MINUTE))
    world.run(notify=True)
    assert (world.bot.posts, states()) == ([], {"om_old": ("before", "")})
    world.now += MINUTE
    world.lark.add_private(private("om_new", "it is urgent", at=NOW + 30))
    world.run(notify=True)
    [(_, title, text)] = world.bot.sent()
    assert (title, text.splitlines()[1:3]) == ("Colleague messaged you", ["are you there?", "it is urgent"])
    assert states() == {
        "om_old": ("announced", ""),
        "om_new": ("left-out", "in the alert of om_old"),
    }
    world.now += MINUTE
    world.run(notify=True)
    assert len(world.bot.posts) == 1


SUMMED = "SUMMARY: Colleague asks whether you are **free**."


def test_a_summarised_private_alert_stays_private_so_the_chat_waits_for_the_owners_answer(world: Any) -> None:
    world.runner.answers = SUMMED
    begun(world)
    world.lark.add_private(private("om_d1", "are you free?", at=NOW + 10))
    result, _ = world.run(notify=True, summary=True, buzz=True)
    assert records.load().entries["om_d1"].direct
    assert [(one.group, one.sender) for one in result.mentions] == [("Private chat", "Colleague")]
    world.now += MINUTE
    world.lark.add_private(private("om_d2", "it is urgent", at=NOW + 70))
    world.run(notify=True, summary=True, buzz=True)
    assert states()["om_d2"] == ("left-out", direct.WAITING)
    assert (len(world.bot.posts), len(world.bot.buzzes), len(world.runner.started)) == (1, 1, 1)
    world.now += MINUTE
    world.lark.add_private(
        private("om_me", "what is it?", at=NOW + 130, sender="ou_owner"),
        private("om_d3", "the payout job failed", at=NOW + 150),
    )
    world.run(notify=True, summary=True)
    assert [title for _, title, _ in world.bot.sent()] == ["Colleague messaged you"] * 2
    assert (len(world.runner.started), states()["om_d3"]) == (2, ("announced", ""))


def test_private_messages_that_ask_nothing_get_no_suggested_reply(world: Any) -> None:
    world.runner.answers = f"{SUMMED}\nASKED: none\nREPLY: Thanks!"
    begun(world)
    world.lark.add_private(private("om_d1", "the deploy is done", at=NOW + 10))
    world.run(notify=True, summary=True, reply=True)
    [(_, _, text)] = world.bot.sent()
    assert text.splitlines()[1:3] == ["Summary: Colleague asks whether you are free.", "the deploy is done"]


def test_a_summarised_private_alert_is_a_card_titled_message_from_that_person(world: Any) -> None:
    world.runner.answers = SUMMED
    begun(world)
    world.lark.add_private(private("om_d1", "are you free?", at=NOW + 10))
    world.run(notify=True, summary=True, card=True)
    assert card(world)["title"] == "Message from Colleague"


def saved_without_the_flag() -> None:
    """A record as runs before the fix saved it: a private alert, and a group mention, both not private."""
    records.save(records.Record(began=NOW - 20 * MINUTE))
    said = {
        "found_at": NOW - 10 * MINUTE,
        "state": "announced",
        "at": NOW - 10 * MINUTE,
        "sender": "Colleague",
    }
    raw = json.loads(records.path().read_text())
    raw["entries"] = {
        "om_old": {**said, "chat_id": "oc_dm", "group": "Private chat", "direct": False},
        "om_ops": {**said, "chat_id": "oc_ops", "group": "Ops", "direct": False},
    }
    records.path().write_text(json.dumps(raw))


def test_a_private_alert_saved_without_the_flag_reads_as_private_and_is_saved_so(world: Any) -> None:
    saved_without_the_flag()
    loaded = records.load().entries
    assert (loaded["om_old"].direct, loaded["om_ops"].direct) == (True, False)
    world.run(notify=True)
    raw = json.loads(records.path().read_text())["entries"]
    assert (raw["om_old"]["direct"], raw["om_ops"]["direct"]) == (True, False)


def test_while_a_repaired_private_alert_waits_a_new_message_in_that_chat_gets_none(world: Any) -> None:
    saved_without_the_flag()
    world.lark.add_private(private("om_d1", "hello again", at=NOW + 10))
    world.run(notify=True, summary=True, buzz=True)
    assert states()["om_d1"] == ("left-out", direct.WAITING)
    assert (world.bot.posts, world.bot.buzzes, world.runner.started) == ([], [], [])
