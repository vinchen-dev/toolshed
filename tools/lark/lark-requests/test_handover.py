from __future__ import annotations

import importlib
import json
from typing import Any

from shed.registry import load_tool_module

module = load_tool_module("lark-requests")
fakes = importlib.import_module(f"{module.__package__}.fakes")
handover = importlib.import_module(f"{module.__package__}.handover")
begun = fakes.begun
ASKED = "# What to find out\n\nWhy did the payout job stop yesterday?\n"
TITLE = "Findings: why the payout job stopped"
AGAIN = "To try again, make the request again: forward the message here and mention me."


def titles(world: Any) -> list[str]:
    return [title for _, title, _ in world.bot.sent()]


def home(world: Any, message_id: str = "om_mention") -> Any:
    return world.folder / "state" / "lark-requests" / "requests" / message_id


def take(world: Any, message_id: str = "om_mention", asked: str = ASKED, **more: Any) -> str:
    return str(handover.take(message_id, world.now, asked, TITLE, world.now, **more))


FOUND = (
    "The job stopped at **02:10** when its sign-in ended.\n"
    "REPLY: It stopped at 02:10.\nIt needs a new sign-in.\n"
    "DETAILS:\nThe scheduler logged:\n```\n02:10:04 sign-in ended\n```\nNothing ran after that."
)


def test_a_mention_handed_over_is_investigated_in_its_turn_and_a_card_shows_it_then_its_findings(
    world: Any,
) -> None:
    begun(world)
    assert take(world, beside={"reply-rules.md": "One ask.\n"}) == ""
    result, _ = world.work()
    started = world.runner.started[-1]
    asked = home(world) / "request.md"
    assert started.args[2] == (
        f"The owner's request is in the file {asked}. Read it first, then investigate what it asks."
    )
    assert (asked.read_text(), (home(world) / "reply-rules.md").read_text()) == (ASKED, "One ask.\n")
    assert started.cwd == world.project and result.investigating == 1
    assert world.bot.sent() == [
        (
            "oc_private",
            "Investigating the 13:47 mention",
            "Taking the mention and what was said before it. Working in pms, for at most 20 minutes.\n\n"
            "This card is replaced by the findings when the investigation ends.",
        )
    ]
    assert world.bot.posts[0]["msg_type"] == "interactive"
    world.runner.finish(FOUND)
    world.work()
    replaced = world.bot.posts[1]
    assert (replaced["replaces"], replaced["receive_id"]) == ("om_sent_1", "oc_private")
    card = json.loads(replaced["content"])
    assert card["header"]["title"]["content"] == TITLE
    assert card["body"]["elements"] == [
        {"tag": "markdown", "content": "The job stopped at **02:10** when its sign-in ended."},
        {"tag": "hr"},
        {"tag": "markdown", "content": "**Suggested reply**"},
        {"tag": "markdown", "content": "> It stopped at 02:10.\n> It needs a new sign-in."},
        {"tag": "hr"},
        {"tag": "markdown", "content": "**Details**"},
        {"tag": "markdown", "content": "The scheduler logged:"},
        {"tag": "markdown", "content": "```\n02:10:04 sign-in ended\n```"},
        {"tag": "markdown", "content": "Nothing ran after that."},
        {"tag": "hr"},
        {
            "tag": "div",
            "text": {
                "tag": "plain_text",
                "content": f"Took 1 min. To continue: cd {world.project} && claude --resume "
                f"{started.flag('--session-id')[0]}",
            },
        },
    ]
    world.work()
    assert (len(world.bot.posts), len(world.runner.started)) == (2, 1)


def sls_button(link: str) -> dict[str, Any]:
    text = {"tag": "plain_text", "content": "Open the logs in SLS"}
    return {
        "tag": "button",
        "type": "default",
        "text": text,
        "behaviors": [{"type": "open_url", "default_url": link}],
    }


def findings_card(world: Any, answer: str, message_id: str) -> list[dict[str, Any]]:
    """The elements of the findings a handed-over mention's session answered with."""
    assert take(world, message_id) == ""
    world.work()
    world.runner.finish(answer)
    world.work()
    return json.loads(world.bot.posts[-1]["content"])["body"]["elements"]


def test_the_findings_end_with_a_button_to_the_sls_search_the_session_named_and_drop_any_other_link(
    world: Any,
) -> None:
    sls = load_tool_module("sls-logs")
    link = sls.console("platform-uat-aliyun-logs", "platform-pms-uat", '"1024763567"', 1796000000, 1796000600)
    begun(world)
    elements = findings_card(world, f"{FOUND}\n\nSLS: {link}\n", "om_one")
    assert elements[-5:-1] == [
        {"tag": "markdown", "content": "Nothing ran after that."},
        {"tag": "hr"},
        sls_button(link),
        {"tag": "hr"},
    ]
    assert not any("SLS:" in json.dumps(element) for element in elements)
    elements = findings_card(world, f"Found it.\nSLS: `{link}`", "om_two")
    assert elements[:4] == [
        {"tag": "markdown", "content": "Found it."},
        {"tag": "hr"},
        sls_button(link),
        {"tag": "hr"},
    ]
    elements = findings_card(world, f"Found it.\nSLS: https://example.com/\nSLS: {link}x y", "om_three")
    assert [element["tag"] for element in elements] == ["markdown", "div"]
    shown = elements[0]["content"]
    assert shown.startswith("Found it.\nSLS: ") and "example.com" not in shown


def test_a_failed_session_replaces_its_card_and_a_card_that_cannot_be_replaced_gets_a_new_message(
    world: Any,
) -> None:
    fakes.investigating(world)
    world.runner.fail("Reached maximum budget ($10)")
    world.work()
    assert [
        (body.get("replaces"), title)
        for body, (_, title, _) in zip(world.bot.posts, world.bot.sent(), strict=True)
    ] == [
        (None, "Investigating your 13:48 request"),
        ("om_sent_1", "Your 13:48 request failed"),
    ]
    world.lark.add(fakes.ask("om_ask2", "and this?", at=world.now + 10))
    world.work()
    lark = importlib.import_module(f"{load_tool_module('lark-approval').__package__}.lark_client")
    world.bot.no_replacing = lark.LarkError("PATCH /im/v1/messages/om_sent_3: code 230031 the card is gone")
    world.runner.finish("Found it.")
    world.work()
    last = world.bot.posts[-1]
    assert "replaces" not in last and world.bot.sent()[-1][1] == "Findings: and this?"
    assert any("the card could not be replaced" in line for line in world.logs)


def test_a_mention_is_not_taken_before_requests_have_ever_run_and_never_twice(world: Any) -> None:
    assert take(world) == "requests to the personal bot have never run on this machine"
    assert not home(world).exists()
    begun(world)
    assert take(world) == ""
    assert take(world, asked="# What to find out\n\nSomething else.\n") == ""
    assert (home(world) / "request.md").read_text() == ASKED
    world.work()
    assert len(world.runner.started) == 1


def test_a_mention_waits_behind_a_request_at_work_and_a_failed_one_is_named_as_a_mention(world: Any) -> None:
    fakes.investigating(world)
    assert take(world) == ""
    world.work()
    assert titles(world)[1:] == ["The 13:48 mention's investigation is waiting"]
    world.runner.finish("Found it.")
    world.work()
    world.runner.fail("Reached maximum budget ($10)")
    world.work()
    assert world.bot.sent()[-1] == (
        "oc_private",
        "The 13:48 mention's investigation failed",
        f"The session gave no findings: Reached maximum budget ($10). {AGAIN}",
    )


def test_private_messages_handed_over_are_named_as_messages_not_a_mention(world: Any) -> None:
    begun(world)
    assert take(world, "om_dm", direct=True) == ""
    world.work()
    assert world.bot.sent()[-1][1:] == (
        "Investigating the 13:47 message",
        "Taking the messages and what was said before them. Working in pms, for at most 20 minutes.\n\n"
        "This card is replaced by the findings when the investigation ends.",
    )
