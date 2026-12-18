from __future__ import annotations

import importlib
import json
import threading
from typing import Any

import httpx

from shed.registry import load_tool_module

module = load_tool_module("lark-inbox")
fakes = importlib.import_module(f"{module.__package__}.fakes")
send = load_tool_module("lark-send")
NOW, MINUTE, HOUR, DAY = fakes.NOW, fakes.MINUTE, fakes.HOUR, fakes.DAY
OPS_LINK = fakes.OPS_LINK
SEND_LIST = fakes.SEND_LIST
mention = fakes.mention
reads = fakes.reads
begun = fakes.begun
refusal = fakes.refusal
failed = fakes.failed
snippets = fakes.snippets


def test_a_new_mention_becomes_one_alert_in_the_default_chat_and_is_announced_once(world: Any) -> None:
    world.run(notify=True)
    world.now += MINUTE
    world.lark.add(mention("om_1", "@_user_1 please look at the QAT deploy", at=NOW + 30))
    result, text = world.run(notify=True)
    assert world.bot.sent() == [
        (
            "oc_private",
            "Colleague mentioned you in Ops",
            "2025-12-06 13:47\n@Owner please look at the QAT deploy\n" + OPS_LINK,
        )
    ]
    assert (result.new, result.announced, result.not_announced, result.posted) == (1, 1, 0, 1)
    assert text.splitlines()[:2] == [
        "1 mention in 7 days, 1 new, 1 announced, 0 not yet announced",
        "Posted 1 message to the default chat",
    ]
    world.now += MINUTE
    result, _ = world.run(notify=True)
    assert len(world.bot.posts) == 1
    assert (result.known, result.new, result.announced) == (1, 0, 0)
    assert [(found.message_id, found.announced) for found in result.mentions] == [("om_1", True)]


def test_up_to_three_new_mentions_are_announced_one_message_each_oldest_first(world: Any) -> None:
    begun(world)
    world.lark.add(
        mention("om_b", "@_user_1 second", at=NOW + 40), mention("om_a", "@_user_1 first", at=NOW + 10)
    )
    result, _ = world.run(notify=True)
    assert [text.splitlines()[1] for _, _, text in world.bot.sent()] == ["@Owner first", "@Owner second"]
    assert (result.announced, result.posted) == (2, 2)


def test_more_than_three_new_mentions_arrive_as_one_combined_alert(world: Any) -> None:
    begun(world)
    world.lark.add(*(mention(f"om_{n}", f"@_user_1 number {n}", at=NOW + n) for n in range(1, 5)))
    result, text = world.run(notify=True)
    [(chat, title, body)] = world.bot.sent()
    assert (chat, title) == ("oc_private", "4 new mentions")
    entries = body.split("\n\n")
    assert entries[0] == "2025-12-06 13:46 · Ops · Colleague\n@Owner number 1\n" + OPS_LINK
    assert [entry.splitlines()[1] for entry in entries] == [f"@Owner number {n}" for n in range(1, 5)]
    assert (result.announced, result.posted) == (4, 1)
    assert text.splitlines()[1] == "Posted 1 message to the default chat"


def test_a_long_backlog_is_announced_thirty_a_run_ten_to_a_message(world: Any) -> None:
    begun(world)
    world.lark.add(*(mention(f"om_{n:02}", f"@_user_1 number {n}", at=NOW + n) for n in range(1, 36)))
    result, text = world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["10 new mentions"] * 3
    assert (result.announced, result.posted) == (30, 3)
    assert len([path for path in reads(world) if path.startswith("/im/v1/messages/")]) == 30
    assert text.splitlines()[1] == "Posted 3 messages to the default chat"
    world.now += MINUTE
    result, _ = world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()][3:] == ["5 new mentions"]
    assert (result.announced, result.known, result.not_announced) == (5, 35, 0)


def test_a_post_that_fails_leaves_the_mention_for_the_next_run(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_1", at=NOW + 30))
    world.bot.failure = httpx.ConnectError("down")
    assert failed(world, notify=True) == (
        "Cannot reach Lark to send the message (ConnectError); it may or may not have been delivered"
    )
    world.bot.failure = None
    world.now += MINUTE
    result, _ = world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["Colleague mentioned you in Ops"]
    assert result.announced == 1


def test_with_an_empty_send_list_nothing_is_posted_until_a_default_chat_exists(world: Any) -> None:
    begun(world)
    settings = world.folder / "lark.toml"
    settings.write_text("", encoding="utf-8")
    world.lark.add(mention("om_1", at=NOW + 30))
    assert failed(world, notify=True) == (
        "Nothing is configured to send to, so Lark is read-only. "
        'Allow a chat on the dashboard\'s "Settings › Lark" tab'
    )
    settings.write_text(SEND_LIST, encoding="utf-8")
    world.now += MINUTE
    result, _ = world.run(notify=True)
    assert (len(world.bot.posts), result.announced) == (1, 1)


def test_the_snippet_names_who_is_mentioned_and_is_cut_at_200_characters(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_1", "@_user_1   please\nlook " + "x" * 300, at=NOW + 30))
    world.run(notify=True)
    assert snippets(world) == ["@Owner please look " + "x" * 180 + "…"]
    assert len(snippets(world)[0]) == 200


def test_an_image_a_file_and_a_rich_text_message_are_shown_as_words(world: Any) -> None:
    begun(world)
    rich = {
        "title": "Deploy",
        "content": [
            [
                {"tag": "at", "user_id": "@_user_1", "user_name": "Owner"},
                {"tag": "text", "text": " can you check "},
                {"tag": "a", "text": "this run", "href": "https://example.com/run"},
            ],
            [{"tag": "img", "image_key": "img_2"}],
        ],
    }
    world.lark.add(
        mention("om_image", at=NOW + 10, msg_type="image", body={"content": '{"image_key":"img_1"}'}),
        mention("om_file", at=NOW + 20, msg_type="file", body={"content": '{"file_name":"report.pdf"}'}),
        mention("om_rich", at=NOW + 30, msg_type="post", body={"content": json.dumps(rich)}),
    )
    world.run(notify=True)
    assert snippets(world) == [
        "[image]",
        "[file: report.pdf]",
        "Deploy @Owner can you check this run [image]",
    ]


def test_mention_markup_inside_a_snippet_reaches_the_personal_bot_escaped(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_1", '@_user_1 <at user_id="all"></at> hi', at=NOW + 30))
    world.run(notify=True)
    sent = world.bot.posts[0]["content"]
    assert '&#60;at user&#95;id=\\"all\\"&#62;&#60;/at&#62; hi' in sent and "<at" not in sent


def test_a_snippet_is_cut_where_it_starts_to_mention_credentials(world: Any) -> None:
    begun(world)
    world.lark.add(
        mention("om_1", "@_user_1 the staging login is admin and the password is hunter2", at=NOW + 30)
    )
    world.run(notify=True)
    assert snippets(world) == [
        "@Owner the staging login is admin and the …(rest withheld: it mentions credentials)"
    ]


def test_a_mention_in_a_thread_says_so(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_1", at=NOW + 30, thread_id="omt_1"))
    result, _ = world.run(notify=True)
    assert world.bot.sent()[0][2].splitlines()[0] == "2025-12-06 13:47, in a thread"
    assert result.mentions[0].in_thread is True


def test_a_refused_member_list_still_gives_an_alert_with_the_sender_unknown(world: Any) -> None:
    begun(world)
    world.lark.members = refusal(99991679, "Unauthorized. required one of: [im:chat.members:read]")
    world.lark.add(mention("om_1", at=NOW + 30), mention("om_2", at=NOW + 40, chat="oc_team"))
    result, text = world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == [
        "Someone mentioned you in Ops",
        "Someone mentioned you in Team Alpha",
    ]
    note = (
        "Sender names could not be read (Unauthorized. required one of: [im:chat.members:read]); "
        "enable im:chat.members:read on the personal bot, then run `shed lark-login`"
    )
    assert result.notes == [note]
    assert f"note: {note}" in text.splitlines()
    assert [path for path in reads(world) if path.endswith("/members")] == ["/im/v1/chats/oc_ops/members"]


def test_a_bot_that_mentions_the_owner_is_shown_as_a_bot(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_1", at=NOW + 30, sender="cli_ci", sender_type="app"))
    result, _ = world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["A bot mentioned you in Ops"]
    assert result.mentions[0].sender == "a bot"
    assert not any(path.endswith("/members") for path in reads(world))


def test_a_message_lark_refuses_on_two_runs_is_announced_once_as_one_that_could_not_be_read(
    world: Any,
) -> None:
    begun(world)
    world.lark.messages["om_x"] = refusal(230050, "The message is invisible to the operator.")
    result, _ = world.run(notify=True)
    assert world.bot.posts == []
    said = "The message is invisible to the operator."
    assert result.notes == [f"Lark would not show om_x ({said}); the next run reads it once more"]
    world.now += MINUTE
    result, _ = world.run(notify=True)
    assert world.bot.sent() == [
        (
            "oc_private",
            "You were mentioned in a message that could not be read",
            "Lark would not show it: The message is invisible to the operator.",
        )
    ]
    assert result.notes == ["Lark would not show om_x (The message is invisible to the operator.)"]
    assert (result.known, result.new, result.announced, result.mentions) == (1, 1, 1, [])
    world.now += MINUTE
    world.run(notify=True)
    assert len(world.bot.posts) == 1


def test_a_read_lark_refuses_once_is_tried_again_and_the_mention_is_announced(world: Any) -> None:
    begun(world)
    world.now += 3 * HOUR
    world.lark.messages["om_1"] = refusal(99991400, "request trigger frequency limit")
    result, _ = world.run(notify=True)
    assert (world.bot.posts, result.new) == ([], 0)
    world.lark.add(mention("om_1", at=NOW + HOUR))
    world.now += MINUTE
    world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["Colleague mentioned you in Ops"]


def test_a_message_lark_answers_with_nothing_does_not_hold_up_the_other_mentions(world: Any) -> None:
    begun(world)
    world.lark.messages["om_gone"] = None
    world.lark.add(mention("om_1", at=NOW + 30))
    world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["Colleague mentioned you in Ops"]
    world.now += MINUTE
    world.run(notify=True)
    assert [text for _, _, text in world.bot.sent()][1:] == [
        "Lark would not show it: Lark returned no message"
    ]


def test_a_backlog_from_hours_ago_is_finished_by_the_next_run(world: Any) -> None:
    begun(world)
    world.now += 3 * HOUR
    world.lark.add(*(mention(f"om_{n:02}", at=NOW + HOUR + n) for n in range(1, 36)))
    result, text = world.run(notify=True)
    assert result.announced == 30
    assert result.notes == ["The next run reads 5 more of the messages the search found"]
    assert "note: The next run reads 5 more of the messages the search found" in text.splitlines()
    world.now += MINUTE
    result, _ = world.run(notify=True)
    assert (result.announced, result.notes) == (5, [])


def test_a_snippet_stays_within_200_characters_when_credentials_come_late(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_1", "@_user_1 " + "x" * 170 + " password is hunter2", at=NOW + 30))
    world.run(notify=True)
    [snippet] = snippets(world)
    assert len(snippet) == 200
    assert snippet.endswith("…(rest withheld: it mentions credentials)") and "hunter2" not in snippet


def test_two_runs_at_once_announce_a_mention_once(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_1", at=NOW + 30))
    entered, release = threading.Event(), threading.Event()
    post = world.bot.post

    def slow_post(path: str, json: dict[str, Any] | None = None) -> Any:
        entered.set()
        release.wait(5)
        return post(path, json)

    world.bot.post = slow_post
    first = threading.Thread(target=lambda: world.run(notify=True))
    second = threading.Thread(target=lambda: world.run(notify=True))
    first.start()
    assert entered.wait(5)
    second.start()
    second.join(0.2)
    assert second.is_alive()
    release.set()
    first.join(5)
    second.join(5)
    assert len(world.bot.posts) == 1


def test_a_run_that_stops_midway_never_announces_the_same_mention_again(world: Any) -> None:
    begun(world)
    world.lark.add(
        mention("om_a", "@_user_1 first", at=NOW + 10), mention("om_b", "@_user_1 second", at=NOW + 20)
    )
    post = world.bot.post

    def second_post_fails(path: str, json: dict[str, Any] | None = None) -> Any:
        if world.bot.posts:
            raise httpx.ConnectError("down")
        return post(path, json)

    world.bot.post = second_post_fails
    failed(world, notify=True)
    assert snippets(world) == ["@Owner first"]
    world.bot.post = post
    world.now += MINUTE
    world.run(notify=True)
    assert snippets(world) == ["@Owner first", "@Owner second"]


def test_a_combined_alert_never_passes_the_text_cap_of_lark_send(world: Any) -> None:
    begun(world)
    chat = "oc_" + "c" * 32
    world.lark.groups = {chat: "G" * 60}
    world.lark.members = {"ou_colleague": "S" * 40}
    world.lark.add(
        *(mention(f"om_{n}", "y" * 300, at=NOW + n, chat=chat, thread_id="omt_1") for n in range(1, 11))
    )
    result, _ = world.run(notify=True)
    sent = world.bot.sent()
    assert [title for _, title, _ in sent] == ["9 new mentions", "1 new mention"]
    assert all(len(text) <= send.TEXT_CAP and "[cut:" not in text for _, _, text in sent)
    assert result.announced == 10


def test_long_names_are_cut_so_the_title_fits(world: Any) -> None:
    begun(world)
    world.lark.groups = {"oc_ops": "G" * 60}
    world.lark.members = {"ou_colleague": "S" * 40}
    world.lark.add(mention("om_1", at=NOW + 30))
    world.run(notify=True)
    title = world.bot.sent()[0][1]
    assert title == "S" * 29 + "… mentioned you in " + "G" * 49 + "…"
    assert len(title) <= send.TITLE_CAP


def test_at_most_three_messages_are_posted_in_one_run(world: Any) -> None:
    begun(world)
    chat = "oc_" + "c" * 32
    world.lark.groups = {chat: "G" * 60}
    world.lark.members = {"ou_colleague": "S" * 40}
    world.lark.add(
        *(mention(f"om_{n:02}", "y" * 300, at=NOW + n, chat=chat, thread_id="omt_1") for n in range(1, 31))
    )
    result, _ = world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["9 new mentions"] * 3
    assert (result.posted, result.announced, result.not_announced) == (3, 27, 3)
    world.now += MINUTE
    result, _ = world.run(notify=True)
    assert (len(world.bot.posts), result.announced, result.not_announced) == (6, 3, 0)


NO_BUZZ = (
    "PATCH /im/v1/messages/om_sent_1/urgent_app failed: code=99991672 msg=Access denied. "
    "One of the following scopes is required: [im:message.urgent, im:message.urgent:app_send]"
)


def test_with_buzz_each_mention_alert_buzzes_the_owner_on_it(world: Any) -> None:
    begun(world)
    world.lark.add(
        mention("om_a", "@_user_1 first", at=NOW + 10), mention("om_b", "@_user_1 second", at=NOW + 40)
    )
    result, _ = world.run(notify=True, buzz=True)
    assert world.bot.buzzes == [("om_sent_1", ["ou_owner"]), ("om_sent_2", ["ou_owner"])]
    assert (result.announced, result.posted, result.notes) == (2, 2, [])


def test_a_card_alert_is_buzzed_too(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_a", at=NOW + 10))
    world.run(notify=True, card=True, buzz=True)
    assert json.loads(world.bot.posts[0]["content"])["schema"] == "2.0"
    assert world.bot.buzzes == [("om_sent_1", ["ou_owner"])]


def test_a_combined_alert_is_buzzed_once(world: Any) -> None:
    begun(world)
    world.lark.add(*(mention(f"om_{n}", f"@_user_1 number {n}", at=NOW + n) for n in range(1, 5)))
    world.run(notify=True, card=True, buzz=True)
    assert [title for _, title, _ in world.bot.sent()] == ["4 new mentions"]
    assert world.bot.buzzes == [("om_sent_1", ["ou_owner"])]


def test_a_mention_that_could_not_be_read_is_buzzed_like_any_other(world: Any) -> None:
    begun(world)
    world.lark.messages["om_x"] = refusal(230050, "The message is invisible to the operator.")
    world.run(notify=True, buzz=True)
    world.now += MINUTE
    world.run(notify=True, buzz=True)
    assert [title for _, title, _ in world.bot.sent()] == [
        "You were mentioned in a message that could not be read"
    ]
    assert world.bot.buzzes == [("om_sent_1", ["ou_owner"])]


def test_without_buzz_nobody_is_buzzed(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_a", at=NOW + 10))
    world.run(notify=True, card=True)
    assert (len(world.bot.posts), world.bot.buzzes) == (1, [])


def test_a_refused_buzz_leaves_the_alerts_announced_and_says_once_what_to_enable(world: Any) -> None:
    begun(world)
    world.bot.no_buzzing = fakes.lark.LarkError(NO_BUZZ)
    world.lark.add(mention("om_a", at=NOW + 10), mention("om_b", at=NOW + 40))
    result, text = world.run(notify=True, buzz=True)
    why = (
        f"A mention alert was posted without a buzz: Lark refused the buzz ({NO_BUZZ}); "
        "enable im:message.urgent on the personal bot and publish a version"
    )
    assert (result.announced, result.posted, result.notes) == (2, 2, [why])
    assert text.splitlines()[-1] == f"note: {why}"
    world.now += MINUTE
    result, _ = world.run(notify=True, buzz=True)
    assert (len(world.bot.posts), result.announced, result.notes) == (2, 0, [])
