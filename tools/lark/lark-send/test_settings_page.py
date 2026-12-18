from __future__ import annotations

import importlib
import re
import tomllib
from pathlib import Path
from typing import Any

import httpx
import pytest

from shed import ToolError
from shed.registry import TOOLS_DIR, load_tool_module
from shed.ui import tool_page
from shed.ui_settings import tool_settings

module = load_tool_module("lark-send")
settings_page = importlib.import_module(f"{module.__package__}.settings_page")
login = load_tool_module("lark-login")
lark = importlib.import_module(f"{load_tool_module('lark-approval').__package__}.lark_client")

NOW = 4_000_000_000  # epoch seconds, 2096-10-02 15:06:40 Manila time
PRIVATE = {"chat_id": "oc_private", "name": "Owner and bot"}
TEAM = {"chat_id": "oc_team", "name": "Team Alpha"}
ALLOW = '<button class="primary" type="submit">Allow sending</button>'
NOT_ASKED = "Not asked yet. Press Refresh to ask Lark which chats the personal bot is in."
CANNOT_ASK = "Could not ask Lark which chats the personal bot is in: "


class FakeBot:
    """Stands in for the personal bot's client: answers the chat listing page by page, or raises."""

    def __init__(self, *chats: dict[str, str]) -> None:
        self.chats = list(chats)
        self.failure: Exception | None = None
        self.listings = 0
        self.calls: list[dict[str, Any]] = []
        self.built: list[tuple[str, str]] = []

    def make_client(self, app_id: str, app_secret: str) -> FakeBot:
        self.built.append((app_id, app_secret))
        return self

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        assert path == "/im/v1/chats"
        params = params or {}
        self.calls.append(params)
        if self.failure is not None:
            raise self.failure
        start = int(params.get("page_token") or 0)
        if start == 0:
            self.listings += 1
        size = int(params["page_size"])
        more = start + size < len(self.chats)
        data: dict[str, Any] = {"items": self.chats[start : start + size], "has_more": more}
        if more:
            data["page_token"] = str(start + size)
        return {"code": 0, "data": data}

    def close(self) -> None:
        pass


@pytest.fixture
def bot(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeBot:
    """The personal bot in two chats, a settings file to fill, a fixed clock and nothing fetched yet."""
    fake = FakeBot(PRIVATE, TEAM)
    monkeypatch.setenv("SHED_LARK_SETTINGS", str(tmp_path / "lark.toml"))
    env_file = tmp_path / "lark-personal.env"
    env_file.write_text("LARK_APP_ID=cli_app\nLARK_APP_SECRET=APP-SECRET\n")
    monkeypatch.setattr(login, "ENV_FILE", env_file)
    monkeypatch.setattr(settings_page, "make_client", fake.make_client)
    monkeypatch.setattr(settings_page, "now", lambda: NOW)
    settings_page.forget_listing()
    return fake


def saved(tmp_path: Path) -> dict[str, Any]:
    path = tmp_path / "lark.toml"
    return tomllib.loads(path.read_text(encoding="utf-8")).get("send", {}) if path.exists() else {}


def refresh() -> str:
    return settings_page.submit({"action": "refresh"})


def act(action: str, chat_id: str) -> str:
    return settings_page.submit({"action": action, "chat_id": chat_id})


def refused(action: str, chat_id: str) -> str:
    with pytest.raises(ToolError) as caught:
        act(action, chat_id)
    return str(caught.value)


def test_the_section_asks_lark_only_when_refresh_is_pressed(bot: FakeBot) -> None:
    first = settings_page.section({})
    assert NOT_ASKED in first and '<button type="submit">Refresh</button>' in first
    assert ALLOW not in first and settings_page.section({}) == first
    assert bot.listings == 0
    assert refresh() == "Lark says the personal bot is in 2 chats"
    assert bot.listings == 1
    listed = settings_page.section({})
    assert NOT_ASKED not in listed and listed.count(ALLOW) == 2
    assert "Asked Lark at 2096-10-02 15:06:40 (Manila time)." in listed
    assert settings_page.section({}) == listed and bot.listings == 1


@pytest.mark.parametrize(
    ("chats", "said"),
    [([], "no chats"), ([PRIVATE], "1 chat"), ([PRIVATE, TEAM], "2 chats")],
)
def test_refresh_says_how_many_chats_lark_reported(
    bot: FakeBot, chats: list[dict[str, str]], said: str
) -> None:
    bot.chats = chats
    assert refresh() == f"Lark says the personal bot is in {said}"


def test_the_section_shows_the_send_list_and_offers_the_other_fetched_chats(bot: FakeBot) -> None:
    refresh()
    empty = settings_page.section({})
    assert (
        "The personal bot posts only to the chats on this list. With none listed, nothing is sent." in empty
    )
    assert "No chat is on the send list, so nothing can be sent." in empty
    assert empty.count(ALLOW) == 2
    act("allow", "oc_private")
    html = settings_page.section({})
    assert "No chat is on the send list" not in html
    assert html.count(ALLOW) == 1 and 'name="chat_id" value="oc_team"' in html
    assert ">default</span>" in html and "on the send list" in html
    assert "Make default" not in html and ">Remove</button>" in html
    assert "To allow another chat, add the personal bot to it in Lark, then press Refresh." in html
    assert "<h1" not in html and "<h2" not in html  # the dashboard titles the card


def test_the_refresh_form_is_never_inside_a_paragraph(bot: FakeBot) -> None:
    # A browser ends a paragraph where a form starts, which drops the row's styling.
    inside = re.compile(r"<p\b[^>]*>(?:(?!</p>).)*<form", re.DOTALL)
    assert not inside.search(settings_page.section({}))
    refresh()
    assert not inside.search(settings_page.section({}))


def test_names_from_lark_are_escaped(bot: FakeBot) -> None:
    bot.chats = [{"chat_id": "oc_x", "name": "<script>alert(1)</script>"}]
    refresh()
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in settings_page.section({})
    act("allow", "oc_x")
    html = settings_page.section({})
    assert "<script>" not in html and html.count("&lt;script&gt;alert(1)&lt;/script&gt;") == 2


@pytest.mark.parametrize(
    ("failure", "why"),
    [
        (
            lark.LarkError("GET /im/v1/chats failed: code=99991672 msg=Access denied"),
            "GET /im/v1/chats failed: code=99991672 msg=Access denied",
        ),
        (httpx.ConnectError("no route"), "ConnectError"),
    ],
)
def test_a_refresh_lark_cannot_answer_says_why_and_keeps_what_the_page_had(
    bot: FakeBot, failure: Exception, why: str
) -> None:
    refresh()
    act("allow", "oc_private")
    before = settings_page.section({})
    bot.failure = failure
    with pytest.raises(ToolError) as caught:
        refresh()
    assert str(caught.value) == CANNOT_ASK + why
    assert settings_page.section({}) == before and "Owner and bot" in before


def test_missing_credentials_show_only_when_lark_is_asked_and_the_page_keeps_what_it_had(
    bot: FakeBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    refresh()
    before = settings_page.section({})
    monkeypatch.setattr(login, "ENV_FILE", tmp_path / "absent.env")
    assert settings_page.section({}) == before and before.count(ALLOW) == 2
    with pytest.raises(ToolError) as caught:
        refresh()
    message = str(caught.value)
    assert message.startswith(CANNOT_ASK + "Missing LARK_APP_ID or LARK_APP_SECRET in ")
    assert "APP-SECRET" not in message
    assert settings_page.section({}) == before


def test_allowing_a_chat_saves_it_and_only_the_first_becomes_the_default(
    bot: FakeBot, tmp_path: Path
) -> None:
    assert act("allow", "oc_private") == '"Owner and bot" can now be sent to and is the default'
    assert saved(tmp_path) == {
        "default": "Owner and bot",
        "chats": [{"name": "Owner and bot", "chat_id": "oc_private"}],
    }
    assert act("allow", "oc_team") == '"Team Alpha" can now be sent to'
    assert saved(tmp_path)["default"] == "Owner and bot"
    assert [chat["chat_id"] for chat in saved(tmp_path)["chats"]] == ["oc_private", "oc_team"]
    assert act("allow", "oc_team") == '"Team Alpha" is already on the send list'


def test_a_chat_the_personal_bot_is_not_in_cannot_be_added_even_from_an_old_fetch(
    bot: FakeBot, tmp_path: Path
) -> None:
    refresh()
    assert settings_page.section({}).count(ALLOW) == 2
    bot.chats = [PRIVATE]
    assert refused("allow", "oc_team") == "That chat is not one the personal bot is in, so it was not added"
    assert refused("allow", "oc_forged") == "That chat is not one the personal bot is in, so it was not added"
    assert saved(tmp_path) == {}
    assert bot.listings == 3
    assert settings_page.section({}).count(ALLOW) == 1  # each check is a fresh fetch, and the page shows it


def test_a_second_chat_with_a_listed_name_is_refused(bot: FakeBot, tmp_path: Path) -> None:
    bot.chats = [PRIVATE, {"chat_id": "oc_twin", "name": "owner and BOT"}]
    act("allow", "oc_private")
    assert refused("allow", "oc_twin") == (
        'A chat named "owner and BOT" is already on the send list; rename one of them in Lark first'
    )
    assert len(saved(tmp_path)["chats"]) == 1


def test_removing_a_chat_and_what_happens_to_the_default(bot: FakeBot, tmp_path: Path) -> None:
    act("allow", "oc_private")
    act("allow", "oc_team")
    assert act("remove", "oc_team") == '"Team Alpha" was removed from the send list'
    assert saved(tmp_path)["default"] == "Owner and bot"
    act("allow", "oc_team")
    assert act("remove", "oc_private") == (
        '"Owner and bot" was removed from the send list. No default is set now, so lark-send needs --to'
    )
    assert saved(tmp_path) == {"chats": [{"name": "Team Alpha", "chat_id": "oc_team"}]}
    assert refused("remove", "oc_private") == "That chat is not on the send list; nothing was changed"
    assert "Make default" in settings_page.section({})


def test_choosing_the_default(bot: FakeBot, tmp_path: Path) -> None:
    act("allow", "oc_private")
    act("allow", "oc_team")
    assert act("default", "oc_team") == '"Team Alpha" is now the default'
    assert saved(tmp_path)["default"] == "Team Alpha"
    assert refused("default", "oc_other") == "That chat is not on the send list; nothing was changed"


@pytest.mark.parametrize(
    "form", [{"action": "drop", "chat_id": "oc_private"}, {"action": "allow"}, {"chat_id": "oc_private"}, {}]
)
def test_a_form_the_page_did_not_make_changes_nothing(
    bot: FakeBot, tmp_path: Path, form: dict[str, str]
) -> None:
    with pytest.raises(ToolError) as caught:
        settings_page.submit(form)
    assert str(caught.value) == "Unknown request; nothing was changed"
    assert saved(tmp_path) == {} and bot.listings == 0


def test_a_personal_bot_in_very_many_chats_is_listed_up_to_five_hundred(bot: FakeBot) -> None:
    bot.chats = [{"chat_id": f"oc_{n}", "name": f"Group {n}"} for n in range(620)]
    assert refresh() == "Lark says the personal bot is in 500 chats (only the first 500 were read)"
    html = settings_page.section({})
    assert "Showing the first 500 chats." in html
    assert html.count(ALLOW) == 500 and len(bot.calls) == 5
    assert bot.built == [("cli_app", "APP-SECRET")]


def test_a_chat_without_a_name_gets_a_label_that_is_not_its_id(bot: FakeBot, tmp_path: Path) -> None:
    bot.chats = [{"chat_id": "oc_abcdef123456", "name": ""}]
    assert act("allow", "oc_abcdef123456") == '"Unnamed chat 123456" can now be sent to and is the default'
    assert saved(tmp_path)["chats"] == [{"name": "Unnamed chat 123456", "chat_id": "oc_abcdef123456"}]


def test_the_send_list_is_the_lark_settings_card_and_no_page_of_its_own() -> None:
    found = tool_settings("lark-send", TOOLS_DIR)

    assert found is not None and found.title == "Send list"
    assert settings_page.ROUTE == "/settings/lark/lark-send"
    assert tool_page("lark-send", TOOLS_DIR) is None
