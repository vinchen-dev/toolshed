from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

import pytest

from shed.registry import load_tool_module

module = load_tool_module("lark-requests")
fakes = importlib.import_module(f"{module.__package__}.fakes")
ask, message, begun = fakes.ask, fakes.message, fakes.begun
MINUTE, BOT, COLLEAGUE = fakes.MINUTE, fakes.BOT, fakes.COLLEAGUE
APP = {"id": "cli_app", "id_type": "app_id", "sender_type": "app"}
NAMED = {"key": "@_user_1", "id": "ou_colleague", "id_type": "open_id", "name": "Colleague"}
NOTHING = (
    "oc_private",
    "Nothing to investigate",
    "Forward the message to this chat first, then mention me, with or without your own words.",
)

REPLACED = "\n\nThis card is replaced by the findings when the investigation ends."


def request_file(world: Any) -> list[str]:
    """The lines of the file the newest session was told to read."""
    home = Path(world.runner.started[-1].flag("--add-dir")[0])
    return (home / "request.md").read_text().splitlines()


def material(world: Any) -> list[str]:
    """The text lines of the material in the newest session's file, without the labels around them."""
    lines = request_file(world)
    return [line for line in lines[lines.index("") + 6 :] if line and not line.startswith("--- ")]


NOT_REQUESTS = {
    "a mention of the personal bot by someone else": ask("om_x", "do this", at=0, sender=COLLEAGUE),
    "a post of the personal bot": message("om_x", "Findings", at=0, sender=APP, mentions=[BOT]),
    "a message of the owner without the mention": message("om_x", "a note to myself", at=0),
    "a message of the owner that mentions a colleague": message(
        "om_x", "@_user_1 hi", at=0, mentions=[NAMED]
    ),
}


@pytest.mark.parametrize("other", NOT_REQUESTS.values(), ids=NOT_REQUESTS.keys())
def test_a_message_that_is_not_the_owners_mention_of_the_personal_bot_starts_nothing(
    world: Any, other: dict[str, Any]
) -> None:
    begun(world)
    world.lark.add({**other, "create_time": str((world.now + 10) * 1000)})
    result, _ = world.work()
    assert (world.runner.started, world.bot.posts, result.known) == ([], [], 0)


def test_only_the_owner_can_make_a_request_even_once_the_personal_bots_id_is_known(world: Any) -> None:
    begun(world)
    world.lark.add(ask("om_mine", "first", at=world.now + 10))
    world.work()
    world.runner.finish("done")
    world.work()
    by_app_id = {"key": "@_user_1", "id": "cli_app", "id_type": "app_id", "name": "Personal bot"}
    world.lark.add(
        ask("om_theirs", "do this for me", at=world.now + 10, sender=COLLEAGUE),
        message(
            "om_theirs_2", "@_user_1 and this", at=world.now + 20, sender=COLLEAGUE, mentions=[by_app_id]
        ),
    )
    result, _ = world.work()
    assert (len(world.runner.started), result.known, len(world.bot.posts)) == (1, 1, 2)


def test_a_mention_that_carries_the_bots_app_id_is_a_request_too(world: Any) -> None:
    begun(world)
    by_app_id = {"key": "@_user_1", "id": "cli_app", "id_type": "app_id", "name": "Personal bot"}
    world.lark.add(message("om_ask", "@_user_1 look at the logs", at=world.now + 10, mentions=[by_app_id]))
    world.work()
    assert request_file(world)[2] == "look at the logs"


def test_a_request_that_replies_to_a_message_takes_that_message_alone(world: Any) -> None:
    begun(world)
    world.lark.add(
        message("om_a", "the first forward", at=world.now + 5),
        message("om_b", "the second forward", at=world.now + 10),
        ask("om_ask", "explain this one", at=world.now + 20, parent_id="om_a"),
    )
    world.work()
    assert material(world) == ["the first forward"]
    assert (
        world.bot.sent()[0][2]
        == "Taking your words and 1 message. Working in pms, for at most 20 minutes." + REPLACED
    )


def test_a_request_takes_what_the_owner_sent_since_the_request_before_within_thirty_minutes(
    world: Any,
) -> None:
    begun(world)
    world.lark.add(
        message("om_old", "sent forty minutes before", at=world.now - 40 * MINUTE),
        message("om_theirs", "a colleague wrote this here", at=world.now + 2, sender=COLLEAGUE),
        message("om_one", "about the first request", at=world.now + 5),
        ask("om_ask_1", "first", at=world.now + 10),
        message("om_two", "about the second request", at=world.now + 15),
        ask("om_ask_2", "second", at=world.now + 20),
    )
    world.work()
    assert material(world) == ["about the first request"]
    world.runner.finish("done")
    world.work()
    assert material(world) == ["about the second request"]


def test_no_more_than_twenty_messages_are_taken_the_newest_of_them(world: Any) -> None:
    begun(world)
    world.lark.add(*(message(f"om_{n:02}", f"note {n:02}", at=world.now + n) for n in range(1, 26)))
    world.lark.add(ask("om_ask", at=world.now + 30))
    result, _ = world.work()
    assert material(world) == [f"note {n:02}" for n in range(6, 26)]
    assert result.requests[0].material == 20


def test_a_merged_forward_reaches_the_session_as_the_messages_inside_it(world: Any) -> None:
    begun(world)
    merged = message("om_m", "Merged and Forwarded Message", at=world.now + 5, kind="merge_forward")
    parts = [
        message("om_p1", "QA: nine of ten failed", at=world.now - 500, sender=COLLEAGUE),
        message("om_p2", "Dev: that is by design", at=world.now - 400, sender=COLLEAGUE),
    ]
    world.lark.add(merged, ask("om_ask", at=world.now + 10))
    world.lark.by_id["om_m"] = [merged, *parts]
    world.work()
    assert request_file(world)[2] == (
        "(No words: the owner mentioned the personal bot after sending the material below.)"
    )
    assert material(world) == ["QA: nine of ten failed", "Dev: that is by design"]
    assert world.bot.sent()[0][2] == "Taking 2 messages. Working in pms, for at most 20 minutes." + REPLACED
    world.runner.finish("It is by design.")
    world.work()
    assert world.bot.sent()[1][1] == "Findings: forwarded message"


def test_a_message_lark_will_not_show_is_named_in_the_file_and_not_counted_as_material(world: Any) -> None:
    begun(world)
    world.lark.add(
        message("om_m", "Merged and Forwarded Message", at=world.now + 5, kind="merge_forward"),
        ask("om_ask", "what happened here?", at=world.now + 10),
    )
    world.lark.by_id["om_m"] = fakes.refusal(230002, "The bot can not be outside the group.")
    world.work()
    assert material(world) == ["[a message Lark would not show: The bot can not be outside the group.]"]
    assert world.bot.sent()[0][2] == "Taking your words. Working in pms, for at most 20 minutes." + REPLACED


def test_a_request_without_words_about_a_message_lark_will_not_show_has_nothing_to_investigate(
    world: Any,
) -> None:
    begun(world)
    world.lark.add(ask("om_ask", at=world.now + 10, parent_id="om_gone"))
    world.lark.by_id["om_gone"] = fakes.refusal(230110, "Action unavailable as the message has been deleted.")
    world.work()
    assert (world.runner.started, world.bot.sent()) == ([], [NOTHING])


def test_a_request_of_words_alone_says_that_it_has_no_material(world: Any) -> None:
    begun(world)
    world.lark.add(ask("om_ask", "is the payout job running on prod?", at=world.now + 10))
    world.work()
    assert request_file(world) == [
        "# What the owner asked",
        "",
        "is the payout job running on prod?",
        "",
        "# The material",
        "",
        "(None: the owner sent only the words above.)",
    ]
    assert world.bot.sent()[0][2] == "Taking your words. Working in pms, for at most 20 minutes." + REPLACED


def test_rich_text_is_flattened_and_an_image_or_a_file_is_a_marker(world: Any) -> None:
    begun(world)
    post = {"title": "Deploy notes", "content": [[{"tag": "text", "text": "step one"}], [{"tag": "img"}]]}
    world.lark.add(
        message("om_post", json.dumps(post), at=world.now + 1, kind="post"),
        message("om_img", json.dumps({"image_key": "img_1"}), at=world.now + 2, kind="image"),
        message("om_file", json.dumps({"file_name": "trace.log"}), at=world.now + 3, kind="file"),
        ask("om_ask", "see these", at=world.now + 10),
    )
    world.work()
    assert material(world) == ["Deploy notes", "step one", "[image]", "[image]", "[file: trace.log]"]


def test_a_long_message_is_cut_and_material_past_the_bound_is_left_out_and_not_counted(world: Any) -> None:
    begun(world)
    world.lark.add(*(message(f"om_{n}", f"{n}" * 4500, at=world.now + n) for n in range(1, 8)))
    world.lark.add(ask("om_ask", at=world.now + 10))
    result, _ = world.work()
    lines = request_file(world)
    assert lines[4] == "# The material: 4 messages the owner forwarded or wrote before asking"
    assert lines[10] == "[cut: 500 more characters]"
    # Each cut message is 4,027 characters, and the whole is held to 20,000: four fit, three do not.
    assert lines[-1] == "(3 more left out: the material was too long.)"
    assert sum(1 for line in lines if line.startswith("--- message ")) == 4
    assert result.requests[0].material == 4
    assert world.bot.sent()[0][2] == "Taking 4 messages. Working in pms, for at most 20 minutes." + REPLACED


def test_a_mention_with_nothing_to_investigate_is_answered_once_and_starts_nothing(world: Any) -> None:
    begun(world)
    world.lark.add(ask("om_ask", at=world.now + 10))
    result, _ = world.work()
    assert (world.runner.started, world.bot.sent()) == ([], [NOTHING])
    assert [(r.state, r.material) for r in result.requests] == [("empty", 0)]
    world.work()
    assert world.bot.sent() == [NOTHING]


LINK = "https://applink.larksuite.com/client/message/link/open?token=AbCdEf123%3D"


def test_a_request_that_holds_a_message_link_and_nothing_forwarded_is_answered_at_once(world: Any) -> None:
    begun(world)
    world.lark.add(ask("om_ask", f"\n{LINK} investigate", at=world.now + 10))
    result, text = world.work()
    assert world.runner.started == []
    assert world.bot.sent() == [
        (
            "oc_private",
            "I cannot open a message link",
            "Only the Lark app can open a message link, so there is nothing for me to read. "
            "Forward the message to this chat instead, then mention me.",
        )
    ]
    assert [(r.state, r.material) for r in result.requests] == [("link-only", 0)]
    assert text.splitlines()[2] == "2025-12-06 13:47  link-only  0 messages of material"
    world.work()
    assert (world.runner.started, len(world.bot.posts)) == ([], 1)


def test_a_message_link_beside_forwarded_material_neither_stops_the_request_nor_titles_its_findings(
    world: Any,
) -> None:
    begun(world)
    world.lark.add(
        message("om_fwd", "the forwarded text", at=world.now + 5),
        ask("om_ask", f"{LINK} investigate", at=world.now + 10),
    )
    world.work()
    assert material(world) == ["the forwarded text"]
    world.runner.finish("found it")
    world.work()
    assert world.bot.sent()[1][1] == "Findings: investigate"


def test_the_personal_bot_is_asked_who_it_is_once_and_only_when_a_mention_needs_it(world: Any) -> None:
    begun(world)
    world.lark.add(message("om_note", "a note to myself", at=world.now + 5))
    world.work()
    assert world.bot.asked == 0
    world.lark.add(ask("om_one", "first", at=world.now + 10))
    world.work()
    world.runner.finish("done")
    world.lark.add(ask("om_two", "second", at=world.now + 10))
    world.work()
    assert (world.bot.asked, len(world.runner.started)) == (1, 2)
