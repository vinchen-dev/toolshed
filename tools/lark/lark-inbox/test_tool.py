from __future__ import annotations

import importlib
from typing import Any

import httpx
import pytest

from shed.registry import load_tool, load_tool_module

module = load_tool_module("lark-inbox")
fakes = importlib.import_module(f"{module.__package__}.fakes")
login = fakes.login
TOOL = load_tool("lark-inbox")
NOW, MINUTE, HOUR, DAY = fakes.NOW, fakes.MINUTE, fakes.HOUR, fakes.DAY
OPS_LINK = fakes.OPS_LINK
SEARCH = fakes.SEARCH
lark = fakes.lark
mention = fakes.mention
private = fakes.private
reads = fakes.reads
begun = fakes.begun
refusal = fakes.refusal
failed = fakes.failed
searched = fakes.searched


def test_the_registry_loads_the_tool_and_every_input_is_described() -> None:
    assert TOOL.name == "lark-inbox"
    assert all(field.description for field in TOOL.input.model_fields.values())


def test_a_mention_is_listed_with_who_where_and_when_and_nothing_is_posted(world: Any) -> None:
    world.lark.add(mention("om_1"))
    result, text = world.run()
    assert [found.model_dump() for found in result.mentions] == [
        {
            "message_id": "om_1",
            "group": "Ops",
            "sender": "Colleague",
            "time": "2025-12-06 13:45",
            "in_thread": False,
            "link": OPS_LINK,
            "announced": False,
        }
    ]
    assert text.splitlines()[0] == "1 mention in 7 days, 1 new, 0 announced, 1 not yet announced"
    assert world.bot.posts == []


def test_the_first_run_with_notify_posts_nothing_about_mentions_already_there(world: Any) -> None:
    world.lark.add(mention("om_old_1", at=NOW - 2 * DAY), mention("om_old_2", at=NOW - HOUR))
    result, text = world.run(notify=True)
    assert world.bot.posts == []
    assert (result.already_there, result.posted) == (2, 0)
    assert text.splitlines()[:2] == [
        "0 mentions in 7 days, 0 new, 0 announced, 0 not yet announced",
        "Nothing posted: first run, 2 mentions were already there and are not announced",
    ]
    assert reads(world) == []
    world.now += MINUTE
    result, _ = world.run(notify=True)
    assert (world.bot.posts, result.already_there, reads(world)) == ([], 2, [])


NOT_MENTIONS = {
    "a message that tags everyone": mention("om_x", "@_all standup in five", mentions=[]),
    "the owner's own message": mention("om_x", sender="ou_owner"),
    "a recalled message": mention("om_x", deleted=True),
    "a message recalled before it was read": refusal(
        230110, "Action unavailable as the message has been deleted."
    ),
}


@pytest.mark.parametrize("message", NOT_MENTIONS.values(), ids=NOT_MENTIONS.keys())
def test_a_message_that_does_not_mention_the_owner_is_not_announced_or_read_twice(
    world: Any, message: Any
) -> None:
    begun(world)
    world.lark.messages["om_x"] = message
    result, _ = world.run(notify=True)
    assert (world.bot.posts, result.new, result.mentions) == ([], 0, [])
    world.now += MINUTE
    world.lark.calls.clear()
    world.run(notify=True)
    assert (world.bot.posts, reads(world)) == ([], [])


def test_a_mention_in_the_default_chat_is_listed_and_not_announced(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_1", chat="oc_private"))
    result, _ = world.run(notify=True)
    assert world.bot.posts == []
    assert [(m.message_id, m.group, m.announced) for m in result.mentions] == [
        ("om_1", "Owner and bot", False)
    ]
    assert (result.new, result.not_announced) == (1, 0)


def test_the_owners_own_mention_of_themself_counts_as_a_test_in_the_default_chat_and_nowhere_else(
    world: Any,
) -> None:
    begun(world)
    world.lark.add(
        mention("om_test", "@_user_1 check the logs", at=NOW + 30, chat="oc_private", sender="ou_owner"),
        mention("om_note", "@_user_1 a note to myself", at=NOW + 40, chat="oc_ops", sender="ou_owner"),
    )
    result, _ = world.run(notify=True)
    assert [(chat, title) for chat, title, _ in world.bot.sent()] == [
        ("oc_private", "Owner mentioned you in Owner and bot")
    ]
    assert [(m.message_id, m.announced) for m in result.mentions] == [("om_test", True)]
    world.now += MINUTE
    world.run(notify=True)
    assert len(world.bot.posts) == 1


def state_files(world: Any) -> dict[str, bytes]:
    """Every file under the state folder with its bytes, so a test can tell whether a run wrote anything."""
    files = [file for file in (world.folder / "state").rglob("*") if file.is_file()]
    return {str(file.relative_to(world.folder)): file.read_bytes() for file in files}


def test_a_record_that_cannot_be_read_says_how_to_begin_afresh(world: Any) -> None:
    begun(world)
    [record] = (world.folder / "state").rglob("*.json")
    for garbage in (b"\xff\xfe", b"{not a record"):
        record.write_bytes(garbage)
        said = failed(world, notify=True)
        assert said.startswith(f"Cannot read the mention record in {record} (")
        assert said.endswith(
            "remove the file and alerts begin afresh, announcing nothing that is already there"
        )
    assert world.bot.posts == []


def test_a_run_without_notify_posts_nothing_and_leaves_the_record_as_it_was(world: Any) -> None:
    world.lark.add(mention("om_old"))
    _, text = world.run()
    assert text.splitlines()[1] == "Nothing posted: run without --notify"
    assert state_files(world) == {}
    result, _ = world.run(notify=True)
    assert (world.bot.posts, result.already_there) == ([], 1)
    world.now += MINUTE
    world.lark.add(mention("om_1", at=NOW + 30))
    kept = state_files(world)
    result, _ = world.run()
    assert (world.bot.posts, result.not_announced) == ([], 1)
    assert state_files(world) == kept
    assert [(m.message_id, m.announced) for m in result.mentions] == [("om_1", False)]
    result, _ = world.run(notify=True)
    assert (len(world.bot.posts), result.announced) == (1, 1)


@pytest.mark.parametrize(
    ("failure", "why"),
    [
        (httpx.ConnectError("down"), "ConnectError"),
        (
            lark.LarkError("POST /search: HTTP 502 with a non-JSON body"),
            "POST /search: HTTP 502 with a non-JSON body",
        ),
    ],
)
def test_lark_unreachable_during_the_search_fails_the_run_and_loses_nothing(
    world: Any, failure: Exception, why: str
) -> None:
    begun(world)
    world.lark.add(mention("om_1", at=NOW + 30))
    world.lark.search = failure
    assert (
        failed(world, notify=True) == f"Cannot reach Lark to read mentions ({why}); the next run tries again"
    )
    assert world.bot.posts == []
    world.lark.search = None
    world.now += MINUTE
    world.run(notify=True)
    assert len(world.bot.posts) == 1


def test_a_message_that_could_not_be_reached_is_read_again_by_the_next_run(world: Any) -> None:
    begun(world)
    world.lark.messages["om_1"] = httpx.ReadTimeout("slow")
    assert failed(world, notify=True) == (
        "Cannot reach Lark to read mentions (ReadTimeout); the next run tries again"
    )
    assert world.bot.posts == []
    world.lark.add(mention("om_1", at=NOW + 30))
    world.now += MINUTE
    world.run(notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["Colleague mentioned you in Ops"]


def test_a_refused_search_says_how_to_see_what_the_sign_in_can_read(world: Any) -> None:
    world.lark.search = refusal(99991679, "Unauthorized")
    assert failed(world, notify=True) == (
        "Lark refused the mention search (Unauthorized); "
        "`shed lark-app-access --user` shows what the sign-in can read"
    )
    assert world.bot.posts == []


def test_the_link_opens_the_group_at_the_message_when_lark_gives_its_position(world: Any) -> None:
    begun(world)
    world.lark.add(
        mention("om_1", at=NOW + 30, message_position="83"),
        mention("om_2", at=NOW + 40),
        mention("om_3", at=NOW + 50, message_position="8;3"),
    )
    result, _ = world.run(notify=True)
    at_the_message = OPS_LINK + "&position=83"
    assert [text.splitlines()[-1] for _, _, text in world.bot.sent()] == [at_the_message, OPS_LINK, OPS_LINK]
    assert [m.link for m in result.mentions] == [OPS_LINK, OPS_LINK, at_the_message]
    world.now += MINUTE
    result, _ = world.run()
    assert [m.link for m in result.mentions] == [OPS_LINK, OPS_LINK, at_the_message]


def test_a_mention_in_a_thread_opens_the_group_at_the_threads_first_message(world: Any) -> None:
    begun(world)
    reply = {"thread_id": "omt_1", "root_id": "om_root", "message_position": "-3"}
    root = mention("om_root", "the payout job failed", at=NOW - DAY, mentions=[], message_position="83")
    world.lark.add(root, mention("om_1", at=NOW + 30, **reply))
    result, _ = world.run(notify=True)
    at_the_thread = OPS_LINK + "&position=83"
    assert [text.splitlines()[-1] for _, _, text in world.bot.sent()] == [at_the_thread]
    assert [m.link for m in result.mentions] == [at_the_thread]
    world.now += MINUTE
    result, _ = world.run()
    assert [m.link for m in result.mentions] == [at_the_thread]


def test_a_mention_leaves_the_inbox_seven_days_on(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_1", at=NOW + 30))
    world.run(notify=True)
    world.now += 6 * DAY
    result, _ = world.run(notify=True)
    assert ([m.message_id for m in result.mentions], result.known) == (["om_1"], 1)
    world.now += 2 * DAY
    result, _ = world.run(notify=True)
    assert (result.mentions, result.known, len(world.bot.posts)) == ([], 0, 1)
    kept = [file.read_text() for file in (world.folder / "state").rglob("*") if file.is_file()]
    assert not any("om_1" in text for text in kept)


def test_what_was_there_before_alerts_began_is_forgotten_seven_days_on(world: Any) -> None:
    world.lark.add(mention("om_old", at=NOW - HOUR))
    result, text = world.run(notify=True)
    assert result.already_there == 1
    assert "1 earlier mention was there before alerts began, and not listed" in text.splitlines()
    world.now += 8 * DAY
    result, _ = world.run(notify=True)
    assert (result.already_there, world.bot.posts) == (0, [])


def test_a_message_older_than_seven_days_is_not_announced_even_when_the_search_returns_it(
    world: Any,
) -> None:
    begun(world)
    world.lark.honours_window = False
    world.lark.add(mention("om_old", at=NOW - 8 * DAY))
    result, _ = world.run(notify=True)
    assert (world.bot.posts, result.new, result.mentions) == ([], 0, [])


def test_a_run_with_nothing_new_makes_two_calls_to_lark_one_for_mentions_one_for_private_messages(
    world: Any,
) -> None:
    begun(world)
    asked = {"query": "", "at_chatter_ids": ["ou_owner"], "chat_type": "group_chat"}
    p2p = {"query": "", "chat_type": "p2p_chat"}
    window = {"start_time": str(NOW - 7 * DAY), "end_time": str(NOW + HOUR)}
    assert searched(world) == [(SEARCH, {**asked, **window}), (SEARCH, {**p2p, **window})]
    world.lark.add(mention("om_1", at=NOW + 30))
    world.run(notify=True)
    world.now += MINUTE
    world.lark.calls.clear()
    world.run(notify=True)
    window = {"start_time": str(NOW + MINUTE - HOUR), "end_time": str(NOW + 2 * MINUTE + HOUR)}
    assert world.lark.calls == [
        ("POST", SEARCH, {**asked, **window}),
        ("POST", SEARCH, {**p2p, **window}),
    ]
    assert len(world.bot.posts) == 1


def test_a_run_without_notify_does_not_search_private_messages(world: Any) -> None:
    world.lark.add_private(private("om_dm"))
    world.run()
    assert [body["chat_type"] for _, body in searched(world)] == ["group_chat"]


def test_every_page_of_the_search_is_followed_up_to_a_bound(world: Any) -> None:
    world.lark.add(*(mention(f"om_{n:04}", at=NOW - n) for n in range(150)))
    result, _ = world.run(notify=True)
    assert result.already_there == 150
    assert [path for path, body in searched(world) if body["chat_type"] == "group_chat"] == [
        SEARCH,
        SEARCH + "&page_token=50",
        SEARCH + "&page_token=100",
    ]
    world.lark.calls.clear()
    world.lark.add(*(mention(f"om_more_{n:04}", at=NOW - n) for n in range(2100)))
    world.now += MINUTE
    result, _ = world.run()
    assert len(searched(world)) == 20
    assert "The search stopped at 1000 messages; any beyond them are not reached" in result.notes


def test_the_list_is_cut_to_the_limit_newest_first(world: Any) -> None:
    world.lark.add(*(mention(f"om_{n}", at=NOW - n * MINUTE) for n in range(1, 4)))
    result, text = world.run(limit=2)
    assert [m.message_id for m in result.mentions] == ["om_1", "om_2"]
    assert result.known == 3
    assert text.splitlines()[2:4] == [
        "2025-12-06 13:45  Ops  Colleague  not announced",
        "2025-12-06 13:44  Ops  Colleague  not announced",
    ]


def test_no_message_text_reaches_the_result_the_output_the_log_or_the_state_folder(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_1", "@_user_1 PRIVATE-WORDS", at=NOW + 30))
    result, text = world.run(notify=True)
    assert "PRIVATE-WORDS" in world.bot.sent()[0][2]
    kept = [file for file in (world.folder / "state").rglob("*") if file.is_file()]
    assert kept and all(file.stat().st_mode & 0o077 == 0 for file in kept)
    places = [result.model_dump_json(), text, "\n".join(world.logs), *(file.read_text() for file in kept)]
    assert not any("PRIVATE-WORDS" in place for place in places)
    assert text.splitlines()[0] == "1 mention in 7 days, 1 new, 1 announced, 0 not yet announced"


def test_an_explicit_env_file_is_used_for_reading_and_for_sending(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    begun(world)
    monkeypatch.setattr(login, "ENV_FILE", world.folder / "absent.env")
    assert failed(world, notify=True).startswith("Missing LARK_APP_ID or LARK_APP_SECRET in ")
    world.lark.add(mention("om_1", at=NOW + 30))
    world.run(notify=True, env_file="lark-personal.env")
    assert len(world.bot.posts) == 1


def test_a_plain_run_lists_mentions_with_nothing_on_the_send_list(world: Any) -> None:
    (world.folder / "lark.toml").write_text("", encoding="utf-8")
    world.lark.add(mention("om_1"))
    result, _ = world.run()
    assert [(m.message_id, m.announced) for m in result.mentions] == [("om_1", False)]
