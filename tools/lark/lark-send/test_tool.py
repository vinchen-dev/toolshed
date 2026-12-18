from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
from typing import Any

import httpx
import pytest

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("lark-send")
login = load_tool_module("lark-login")
sessions = importlib.import_module(f"{login.__package__}.session")
lark = importlib.import_module(f"{load_tool_module('lark-approval').__package__}.lark_client")
TOOL = load_tool("lark-send")

TWO_CHATS = (
    '[send]\ndefault = "Owner and bot"\n\n'
    '[[send.chats]]\nname = "Owner and bot"\nchat_id = "oc_private"\n\n'
    '[[send.chats]]\nname = "Team Alpha"\nchat_id = "oc_team"\n'
)
LIST_ONLY = "The send list has: Owner and bot, Team Alpha"


class FakeBot:
    """Stands in for the personal bot's client: records each post and answers or raises."""

    def __init__(self) -> None:
        self.posts: list[tuple[str, dict[str, Any]]] = []
        self.patched: list[tuple[str, dict[str, Any]]] = []
        self.answer: Any = {"code": 0, "data": {"message_id": "om_sent"}}
        self.buzz_answer: Any = {"code": 0, "msg": "success", "data": {"invalid_user_id_list": []}}
        """What Lark answers a buzz with, or the exception it raises."""
        self.built: list[tuple[str, str]] = []

    def make_client(self, app_id: str, app_secret: str) -> FakeBot:
        self.built.append((app_id, app_secret))
        return self

    def post(self, path: str, json: dict[str, Any] | None = None) -> Any:
        self.posts.append((path, json or {}))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def patch(self, path: str, json: dict[str, Any] | None = None) -> Any:
        self.patched.append((path, json or {}))
        answer = self.buzz_answer if "/urgent_app" in path else self.answer
        if isinstance(answer, Exception):
            raise answer
        return answer if "/urgent_app" in path else {"code": 0, "msg": "success"}

    def close(self) -> None:
        pass


@pytest.fixture
def bot(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeBot:
    """A send list file to fill, the personal bot's env file, and another app in the process environment."""
    fake = FakeBot()
    monkeypatch.setenv("SHED_LARK_SETTINGS", str(tmp_path / "lark.toml"))
    monkeypatch.setenv("SHED_LARK_SESSION", str(tmp_path / "lark-session.json"))
    env_file = tmp_path / "lark-personal.env"
    env_file.write_text("LARK_APP_ID=cli_app\nLARK_APP_SECRET=APP-SECRET\n")
    monkeypatch.setattr(login, "ENV_FILE", env_file)
    monkeypatch.setenv("LARK_APP_ID", "cli_other_app")
    monkeypatch.setenv("LARK_APP_SECRET", "OTHER-SECRET")
    monkeypatch.setattr(module, "make_client", fake.make_client)
    return fake


def configure(tmp_path: Path, text: str = TWO_CHATS) -> None:
    (tmp_path / "lark.toml").write_text(text, encoding="utf-8")


def send(**flags: Any) -> tuple[Any, str, list[str]]:
    logs: list[str] = []
    result = TOOL.run(TOOL.input(**flags), ToolContext(cwd=Path.cwd(), log=logs.append))
    assert TOOL.render is not None
    return result, TOOL.render(result), logs


def refused(**flags: Any) -> str:
    with pytest.raises(ToolError) as caught:
        send(**flags)
    return str(caught.value)


@pytest.mark.parametrize("text", [None, '[inbox]\nkeywords = ["bdo"]\n', "[send]\nchats = []\n"])
def test_with_nothing_on_the_send_list_nothing_is_sent(
    bot: FakeBot, tmp_path: Path, text: str | None
) -> None:
    if text is not None:
        configure(tmp_path, text)
    assert refused(text="hello") == (
        "Nothing is configured to send to, so Lark is read-only. "
        'Allow a chat on the dashboard\'s "Settings › Lark" tab'
    )
    assert (bot.built, bot.posts) == ([], [])


@pytest.mark.parametrize("to", ["Nowhere", "oc_team", "oc_other", "someone@example.com", "ou_3c38owner"])
def test_a_destination_that_is_not_a_name_on_the_send_list_is_refused(
    bot: FakeBot, tmp_path: Path, to: str
) -> None:
    configure(tmp_path)
    assert refused(text="hello", to=to) == f'"{to}" is not on the send list, so nothing was sent. {LIST_ONLY}'
    assert (bot.built, bot.posts) == ([], [])


def test_without_a_default_the_destination_must_be_named(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path, TWO_CHATS.replace('default = "Owner and bot"\n', ""))
    assert refused(text="hello") == (
        "No default send chat is set. Pass --to with one of: Owner and bot, Team Alpha, "
        'or pick a default on the dashboard\'s "Settings › Lark" tab'
    )
    assert bot.posts == []


@pytest.mark.parametrize("text", ["", "  \n\t "])
def test_an_empty_text_is_refused(bot: FakeBot, tmp_path: Path, text: str) -> None:
    configure(tmp_path)
    assert refused(text=text) == "Nothing to send: the text is empty"
    assert bot.posts == []


def test_a_dry_run_shows_the_destination_and_text_without_credentials_or_a_call(
    bot: FakeBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure(tmp_path)
    monkeypatch.setattr(login, "ENV_FILE", tmp_path / "absent.env")
    result, text, _ = send(text="  build finished  ", to="team alpha", dry_run=True)
    assert (result.sent, result.dry_run, result.to, result.chat_id) == (False, True, "Team Alpha", "oc_team")
    assert (result.text, result.characters, result.cut, result.message_id) == ("build finished", 14, 0, None)
    assert text == "Dry run, nothing sent. Would send 14 characters to Team Alpha:\nbuild finished\n"
    assert (bot.built, bot.posts) == ([], [])


def test_a_long_text_is_cut_and_says_how_much(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    result, text, _ = send(text="x" * 4500, dry_run=True)
    assert (result.characters, result.cut, result.to) == (4000, 500, "Owner and bot")
    assert result.text == "x" * 4000 + "\n[cut: 500 more characters]"
    assert text.startswith("Dry run, nothing sent. Would send 4000 characters to Owner and bot:\n")


def test_the_registry_loads_the_tool_with_a_description_on_every_input() -> None:
    assert TOOL.name == "lark-send"
    assert all(field.description for field in TOOL.input.model_fields.values())
    assert "the send list the owner keeps on the dashboard's Settings › Lark tab" in TOOL.description


SEND = "/im/v1/messages?receive_id_type=chat_id"
MENTION = 'ping <at user_id="all"></at> and <at user_id="ou_1">Tom</at>'


def posted(bot: FakeBot) -> tuple[str, str, dict[str, Any]]:
    """(chat id, message type, parsed content) of the one message the personal bot was asked to post."""
    assert [path for path, _ in bot.posts] == [SEND]
    body = bot.posts[0][1]
    assert set(body) == {"receive_id", "msg_type", "content"}
    return body["receive_id"], body["msg_type"], json.loads(body["content"])


def body_of(bot: FakeBot) -> str:
    """The text of the one card the personal bot was asked to post."""
    return str(posted(bot)[2]["body"]["elements"][0]["content"])


def test_a_message_goes_to_the_default_chat_as_a_card_with_the_text_as_its_body(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    result, text, logs = send(text="hello")
    assert posted(bot) == (
        "oc_private",
        "interactive",
        {
            "schema": "2.0",
            "config": {"update_multi": True},
            "body": {"elements": [{"tag": "markdown", "content": "hello"}]},
        },
    )
    assert result.card
    assert (result.sent, result.to, result.chat_id, result.message_id) == (
        True,
        "Owner and bot",
        "oc_private",
        "om_sent",
    )
    assert text == "Sent to Owner and bot: 5 characters.\n"
    assert logs == ["# sent to Owner and bot"]


def test_a_named_chat_on_the_send_list_is_found_whatever_the_letter_case(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    result, _, _ = send(text="deployed", to="team alpha")
    assert posted(bot)[0] == "oc_team"
    assert result.to == "Team Alpha"


def test_mention_markup_cannot_tag_anyone(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    send(text=MENTION)
    assert body_of(bot) == (
        'ping &#60;at user&#95;id="all"&#62;&#60;/at&#62; and '
        '&#60;at user&#95;id="ou&#95;1"&#62;Tom&#60;/at&#62;'
    )
    assert "<at" not in bot.posts[0][1]["content"]


def test_an_address_in_the_text_becomes_a_link_and_nothing_else_does(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    alone = "https://project.example.test/space/story/detail/6123?tab=(1)"
    inline = "https://docs.example.test/a/very/long/path/to/a/page/about/it"
    send(text=f"Fix the totals\n{alone}\nSee {inline}. [x](y)")
    assert body_of(bot) == (
        "Fix the totals\n"
        "[Open link](https://project.example.test/space/story/detail/6123?tab=%281%29)\n"
        "See [docs.example.test/a/very/long/path/to/a/pag…]"
        "(https://docs.example.test/a/very/long/path/to/a/page/about/it). &#91;x&#93;(y)"
    )


def test_a_title_is_sent_and_a_long_one_is_cut(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    send(text="body", title="  Build failed  ")
    assert posted(bot)[2]["header"]["title"] == {"tag": "plain_text", "content": "Build failed"}
    bot.posts.clear()
    send(text="body", title="t" * 130)
    assert posted(bot)[2]["header"]["title"]["content"] == "t" * 100


def test_a_cut_text_is_sent_with_its_cut_line(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    result, text, _ = send(text="y" * 4001)
    assert body_of(bot) == "y" * 4000 + "\n&#91;cut: 1 more characters&#93;"
    assert (result.sent, result.cut) == (True, 1)
    assert text == "Sent to Owner and bot: 4000 characters. 1 more were cut.\n"


def test_a_refusal_for_a_missing_permission_names_the_one_to_enable(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    bot.answer = lark.LarkError(f"POST {SEND} failed: code=99991672 msg=Access denied")
    assert refused(text="hello") == (
        f"Lark refused the message to Owner and bot (POST {SEND} failed: code=99991672 msg=Access denied)"
        "; enable im:message:send_as_bot on the personal bot and publish a version"
    )
    bot.answer = lark.LarkError(f"POST {SEND} failed: code=230002 msg=Bot is not in the chat")
    assert refused(text="hello") == (
        f"Lark refused the message to Owner and bot (POST {SEND} failed: code=230002 "
        "msg=Bot is not in the chat)"
    )


def test_an_unreachable_lark_says_the_message_may_or_may_not_have_arrived(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    bot.answer = httpx.ReadTimeout("slow")
    assert refused(text="hello") == (
        "Cannot reach Lark to send the message (ReadTimeout); it may or may not have been delivered"
    )


def test_the_personal_bots_credentials_are_read_from_its_file_only(
    bot: FakeBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure(tmp_path)
    send(text="hello")
    assert bot.built == [("cli_app", "APP-SECRET")]
    assert (os.environ["LARK_APP_ID"], os.environ["LARK_APP_SECRET"]) == ("cli_other_app", "OTHER-SECRET")
    other = tmp_path / "other.env"
    other.write_text("LARK_APP_ID=cli_given\nLARK_APP_SECRET=GIVEN-SECRET\n")
    send(text="hello", env_file=str(other))
    assert bot.built[-1] == ("cli_given", "GIVEN-SECRET")
    monkeypatch.setattr(login, "ENV_FILE", tmp_path / "absent.env")
    assert refused(text="hello").startswith("Missing LARK_APP_ID or LARK_APP_SECRET in ")
    assert len(bot.posts) == 2


def test_no_secret_reaches_the_result_the_text_the_log_or_an_error(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    result, text, logs = send(text="hello", title="note")
    shown = result.model_dump_json() + text + "\n".join(logs)
    bot.answer = lark.LarkError(f"POST {SEND} failed: code=99991672 msg=Access denied")
    shown += refused(text="hello")
    bot.answer = httpx.ConnectError("no route")
    shown += refused(text="hello")
    assert "APP-SECRET" not in shown and "OTHER-SECRET" not in shown


def test_mention_markup_in_a_title_stays_plain_characters_too(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    send(text="body", title=MENTION)
    assert posted(bot)[2]["header"]["title"] == {"tag": "plain_text", "content": MENTION}
    assert body_of(bot) == "body"


def test_a_dry_run_shows_the_title_that_would_be_sent(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    result, text, _ = send(text="body", title="  Build failed  ", dry_run=True)
    assert result.title == "Build failed"
    assert text == (
        "Dry run, nothing sent. Would send 4 characters to Owner and bot:\nTitle: Build failed\nbody\n"
    )
    assert bot.posts == []


def test_angle_brackets_and_ampersands_go_by_number_so_they_show_as_typed(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    result, text, _ = send(text="if a < b && c > d: <b>done</b>")
    assert body_of(bot) == "if a &#60; b &#38;&#38; c &#62; d: &#60;b&#62;done&#60;/b&#62;"
    assert (result.text, result.characters) == ("if a < b && c > d: <b>done</b>", 30)
    assert text == "Sent to Owner and bot: 30 characters.\n"


LINK = "https://applink.larksuite.com/client/chat/open?openChatId=oc_ops&position=83"
KINDS = (
    'A card part is "text: …", "plain: …", "quote: …", "block: …", "note: …", "rule", '
    '"button: words | https://…" or "table: {…}"'
)


def card_of(bot: FakeBot) -> dict[str, Any]:
    """The card of the last message sent."""
    _, body = bot.posts[-1]
    assert (body["msg_type"], body["receive_id"]) == ("interactive", "oc_private")
    card = json.loads(body["content"])
    assert card["schema"] == "2.0"
    return card


def parts_of(bot: FakeBot) -> list[dict[str, Any]]:
    return card_of(bot)["body"]["elements"]


def test_a_card_has_the_title_as_its_header_the_text_as_its_body_and_its_parts_in_order(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    result, text, _ = send(
        title="Mention in Ops",
        text="**Colleague**  2025-12-06 13:47",
        card=True,
        part=[
            "plain: @Owner please look",
            "rule",
            "text: Asks you to **check the payout job**.",
            "note: in a thread",
            f"button: View Details | {LINK}",
        ],
    )
    assert card_of(bot)["header"] == {
        "template": "blue",
        "title": {"tag": "plain_text", "content": "Mention in Ops"},
    }
    small = {"text_size": "notation", "text_color": "grey"}
    assert parts_of(bot) == [
        {"tag": "markdown", "content": "**Colleague**  2025-12-06 13:47"},
        {"tag": "div", "text": {"tag": "plain_text", "content": "@Owner please look"}},
        {"tag": "hr"},
        {"tag": "markdown", "content": "Asks you to **check the payout job**."},
        {"tag": "div", "text": {"tag": "plain_text", "content": "in a thread", **small}},
        {
            "tag": "button",
            "type": "default",
            "text": {"tag": "plain_text", "content": "View Details"},
            "behaviors": [{"type": "open_url", "default_url": LINK}],
        },
    ]
    assert (result.sent, result.card, text) == (True, True, "Sent to Owner and bot: 31 characters.\n")


def test_in_a_card_only_double_asterisks_and_addresses_are_markup(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    tricky = "<at id=all></at> see [this](http://evil.example) and **the key part**, `code` ~x~ and a * star"
    # A typed link is shown as typed: only its address is a link, and it reads as the address itself.
    harmless = (
        "&#60;at id=all&#62;&#60;/at&#62; see &#91;this&#93;([evil.example](http://evil.example)) and "
        "**the key part**, &#96;code&#96; &#126;x&#126; and a &#42; star"
    )
    send(text=tricky, card=True, part=[f"text: {tricky}"])
    assert "header" not in card_of(bot)
    assert parts_of(bot) == [{"tag": "markdown", "content": harmless}] * 2
    send(text="an **unfinished bold and a back\\slash", card=True)
    assert parts_of(bot)[0]["content"] == "an &#42;&#42;unfinished bold and a back&#92;slash"


def test_a_plain_part_and_a_note_are_sent_as_typed_and_long_ones_are_cut(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    typed = '<at id="all"></at> **not bold**: a colon, [x](https://example.com) '
    send(text="body", card=True, part=["plain: " + typed + "q" * 1600, "note: " + "n" * 300])
    plain, note = parts_of(bot)[1:]
    assert plain["text"]["tag"] == "plain_text" and plain["text"]["content"].startswith(typed + "qqq")
    assert (len(plain["text"]["content"]), plain["text"]["content"][-1]) == (1500, "…")
    assert (note["text"]["tag"], note["text"]["content"]) == ("plain_text", "n" * 199 + "…")


def test_a_quote_part_is_a_quoted_passage_whose_every_character_shows_as_typed(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    send(text="body", card=True, part=["quote: Got it, thanks.\n<at id=all></at> **stars** [x](y) & `tick`"])
    assert parts_of(bot)[1] == {
        "tag": "markdown",
        "content": "> Got it, thanks.\n"
        "> &#60;at id=all&#62;&#60;/at&#62; &#42;&#42;stars&#42;&#42; &#91;x&#93;(y) &#38; &#96;tick&#96;",
    }


def test_a_block_part_is_a_code_block_that_keeps_what_was_typed_and_cannot_be_closed_early(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    send(text="body", card=True, part=["block: Got it.\n<at id=all></at> **stars** and ``` three ticks"])
    assert parts_of(bot)[1] == {
        "tag": "markdown",
        "content": "```\nGot it.\n<at id=all></at> **stars** and ''' three ticks\n```",
    }


def test_a_block_part_holds_a_long_log_and_is_cut_past_twelve_thousand_characters(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    log = "line of a log\n" * 400
    send(text="body", card=True, part=[f"block: {log}", "block: " + "x" * 13000])
    whole, cut = parts_of(bot)[1:3]
    assert whole["content"] == f"```\n{log.strip()}\n```"
    assert (len(cut["content"]), cut["content"][-5:]) == (12008, "…\n```")


def test_parts_need_a_card_a_known_kind_and_a_button_with_words_and_an_https_link(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    for bad in ("shout: x", "plain:", "rule: extra", "text"):
        assert refused(text="body", card=True, part=[bad]) == f'{KINDS}, not "{bad}"'
    for bad in ("button: Open | http://example.com/x", f"button: {LINK}", f"button:  | {LINK}"):
        assert refused(text="body", card=True, part=[bad]) == (
            'A card button is "button: words | https://…": it needs words and an https link'
        )
    assert bot.posts == []


def test_update_replaces_a_card_the_bot_sent_and_posts_no_new_message(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    result, text, _ = send(text="**Done.**", title="Findings", card=True, update="om_x100b7e9")
    assert bot.posts == []
    [(path, body)] = bot.patched
    assert path == "/im/v1/messages/om_x100b7e9"
    card = json.loads(body["content"])
    assert (card["header"]["title"]["content"], card["body"]["elements"][0]["content"]) == (
        "Findings",
        "**Done.**",
    )
    assert list(body) == ["content"]
    assert (result.sent, result.updated, result.message_id, result.to) == (
        True,
        True,
        "om_x100b7e9",
        "Owner and bot",
    )
    assert text == "Replaced the card in Owner and bot: 9 characters.\n"


def test_update_needs_a_card_and_a_message_id_and_says_when_lark_refuses(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    assert refused(text="hello", card=True, update="oc_private") == (
        "--update takes the id of a message the personal bot sent (om_…), not 'oc_private'"
    )
    bot.answer = lark.LarkError("PATCH /im/v1/messages/om_x1: code 230001 not a card")
    assert refused(text="hello", card=True, update="om_x1").startswith(
        "Lark refused to replace the card in Owner and bot ("
    )
    assert bot.posts == []


def table(columns: list[dict[str, str]], rows: list[list[str]]) -> str:
    return "table: " + json.dumps({"columns": columns, "rows": rows})


def test_a_table_part_has_text_link_and_tag_columns_and_shows_ten_rows_a_page(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    columns = [
        {"title": "Work item", "kind": "link", "width": "58%"},
        {"title": "Step"},
        {"title": "Untouched", "kind": "tag", "width": "16%", "color": "orange"},
    ]
    rows = [[f"Item {n} | {LINK}", "Story · Planning", "2 days" if n == 1 else ""] for n in range(1, 13)]
    send(text="**Finance AI**", card=True, part=[table(columns, rows)])
    sent = parts_of(bot)[1]
    assert {key: sent[key] for key in ("tag", "page_size", "row_height", "header_style")} == {
        "tag": "table",
        "page_size": 10,
        "row_height": "auto",
        "header_style": {"background_style": "grey", "bold": True},
    }
    top = {"vertical_align": "top"}
    assert sent["columns"] == [
        {"name": "c0", "display_name": "Work item", "data_type": "markdown", "width": "58%", **top},
        {"name": "c1", "display_name": "Step", "data_type": "text", "width": "auto", **top},
        {"name": "c2", "display_name": "Untouched", "data_type": "options", "width": "16%", **top},
    ]
    assert sent["rows"][:2] == [
        {"c0": f"[Item 1]({LINK})", "c1": "Story · Planning", "c2": [{"text": "2 days", "color": "orange"}]},
        {"c0": f"[Item 2]({LINK})", "c1": "Story · Planning", "c2": []},
    ]
    assert len(sent["rows"]) == 12


def test_table_cells_show_as_typed_tag_nobody_and_long_ones_are_cut(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    columns = [{"title": "Name", "kind": "link"}, {"title": "Said"}, {"title": "Tag", "kind": "tag"}]
    tricky = "<at id=all></at> **x** [y](z)"
    rows = [
        [f"{tricky} | https://example.com/a_(b)", tricky, "t" * 50],
        ["no link | http://example.com", "s" * 300, " "],
    ]
    send(text="body", card=True, part=[table(columns, rows)])
    first, second = parts_of(bot)[1]["rows"]
    harmless = "&#60;at id=all&#62;&#60;/at&#62; &#42;&#42;x&#42;&#42; &#91;y&#93;(z)"
    assert first == {
        "c0": f"[{harmless}](https://example.com/a_%28b%29)",
        "c1": tricky,
        "c2": [{"text": "t" * 39 + "…", "color": "blue"}],
    }
    assert second == {"c0": "no link &#124; http://example.com", "c1": "s" * 199 + "…", "c2": []}


def test_a_table_needs_columns_rows_that_fit_them_and_a_card_holds_five(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    for bad in (
        "table: not json",
        "table: []",
        'table: {"columns": [], "rows": [["x"]]}',
        'table: {"columns": [{"title": "A"}], "rows": []}',
        'table: {"columns": [{"title": "A"}], "rows": [["x", "y"]]}',
        'table: {"columns": [{"title": "A"}], "rows": [[1]]}',
        'table: {"columns": ["A"], "rows": [["x"]]}',
        'table: {"columns": [{"title": "A", "kind": "date"}], "rows": [["x"]]}',
        'table: {"columns": [{"title": "A", "width": "40px"}], "rows": [["x"]]}',
        'table: {"columns": [{"title": "A", "kind": "tag", "color": "pink"}], "rows": [["x"]]}',
    ):
        assert refused(text="body", card=True, part=[bad]) == module.TABLE
    one = table([{"title": "A"}], [["x"]])
    assert refused(text="body", card=True, part=[one] * 6) == "A card holds at most 5 tables"
    assert bot.posts == []
    send(text="body", card=True, part=[one] * 5)
    assert [part["tag"] for part in parts_of(bot)] == ["markdown"] + ["table"] * 5


BUZZ = "/im/v1/messages/om_sent/urgent_app?user_id_type=open_id"
NO_BUZZ_SCOPE = (
    "PATCH /im/v1/messages/om_sent/urgent_app failed: code=99991672 msg=Access denied. "
    "One of the following scopes is required: [im:message.urgent, im:message.urgent:app_send]"
)


def signed_in() -> None:
    """The owner's saved sign-in, which is how the personal bot knows whom to buzz."""
    sessions.save(
        sessions.Session(
            access_token="ACCESS-SECRET",
            access_expires_at=4_000_000_000,
            open_id="ou_owner",
            name="Owner",
            saved_at=1_764_000_000,
        )
    )


def test_buzz_buzzes_the_owner_and_nobody_else_on_the_message_just_sent(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    signed_in()
    result, text, logs = send(text="Clock out", buzz=True)
    assert len(bot.posts) == 1
    assert bot.patched == [(BUZZ, {"user_id_list": ["ou_owner"]})]
    assert (result.sent, result.buzzed, result.note) == (True, True, "")
    assert text == "Sent to Owner and bot: 9 characters. Buzzed you on it.\n"
    assert logs == ["# sent to Owner and bot", "# buzzed the owner"]


def test_without_buzz_nobody_is_buzzed(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    signed_in()
    result, text, _ = send(text="hello")
    assert (bot.patched, result.buzzed, result.note) == ([], False, "")
    assert text == "Sent to Owner and bot: 5 characters.\n"


def test_a_buzz_refused_for_a_missing_permission_leaves_the_message_sent_and_names_the_one_to_enable(
    bot: FakeBot, tmp_path: Path
) -> None:
    configure(tmp_path)
    signed_in()
    bot.buzz_answer = lark.LarkError(NO_BUZZ_SCOPE)
    result, text, logs = send(text="Clock out", buzz=True)
    why = (
        f"Lark refused the buzz ({NO_BUZZ_SCOPE}); "
        "enable im:message.urgent on the personal bot and publish a version"
    )
    assert (result.sent, result.message_id, result.buzzed, result.note) == (True, "om_sent", False, why)
    assert text == f"Sent to Owner and bot: 9 characters. Not buzzed: {why}\n"
    assert logs == ["# sent to Owner and bot", f"# not buzzed: {why}"]


@pytest.mark.parametrize(
    ("answer", "why"),
    [
        (
            lark.LarkError("PATCH urgent_app failed: code=230023 msg=too many unread buzzes"),
            "Lark refused the buzz (PATCH urgent_app failed: code=230023 msg=too many unread buzzes)",
        ),
        (
            httpx.ConnectError("no route to open.larksuite.com"),
            "Cannot reach Lark to buzz (ConnectError); the message itself was sent",
        ),
        (
            {"code": 0, "data": {"invalid_user_id_list": ["ou_owner"]}},
            "Lark buzzed nobody: the owner is not in Owner and bot",
        ),
    ],
)
def test_a_buzz_that_did_not_happen_says_why_and_never_fails_the_send(
    bot: FakeBot, tmp_path: Path, answer: Any, why: str
) -> None:
    configure(tmp_path)
    signed_in()
    bot.buzz_answer = answer
    result, _, _ = send(text="Clock out", buzz=True)
    assert (result.sent, result.buzzed, result.note) == (True, False, why)


def test_without_a_readable_sign_in_there_is_nobody_to_buzz(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    result, _, _ = send(text="Clock out", buzz=True)
    assert (result.sent, result.buzzed, result.note) == (
        True,
        False,
        "No Lark sign-in is saved, so the bot does not know whom to buzz; run `shed lark-login`",
    )
    (tmp_path / "lark-session.json").write_text("not a sign-in")
    result, _, _ = send(text="Clock out", buzz=True)
    assert (result.sent, result.buzzed) == (True, False)
    assert result.note.startswith("Cannot read the Lark sign-in in ")
    assert bot.patched == []


def test_a_message_lark_gave_no_id_for_is_not_buzzed(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    signed_in()
    bot.answer = {"code": 0, "data": {}}
    result, _, _ = send(text="Clock out", buzz=True)
    assert (result.sent, result.buzzed, result.note) == (
        True,
        False,
        "Lark gave the message no id, so it could not be buzzed",
    )
    assert bot.patched == []


def test_buzz_with_update_buzzes_the_card_that_was_replaced(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    signed_in()
    result, text, _ = send(text="Done", update="om_earlier", buzz=True)
    assert [path for path, _ in bot.patched] == [
        "/im/v1/messages/om_earlier",
        "/im/v1/messages/om_earlier/urgent_app?user_id_type=open_id",
    ]
    assert (result.updated, result.buzzed) == (True, True)
    assert text == "Replaced the card in Owner and bot: 4 characters. Buzzed you on it.\n"


def test_a_dry_run_buzzes_nobody(bot: FakeBot, tmp_path: Path) -> None:
    configure(tmp_path)
    signed_in()
    result, _, _ = send(text="Clock out", buzz=True, dry_run=True)
    assert (bot.posts, bot.patched, result.buzzed, result.note) == ([], [], False, "")
