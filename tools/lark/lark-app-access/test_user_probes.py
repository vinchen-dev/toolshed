from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import httpx
import pytest

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("lark-app-access")
login = load_tool_module("lark-login")
session = importlib.import_module(f"{login.__package__}.session")
lark = importlib.import_module(f"{load_tool_module('lark-approval').__package__}.lark_client")
TOOL = load_tool("lark-app-access")

APP_INFO = "/application/v6/applications/cli_app"
MESSAGES = "/im/v1/messages"
SEARCH = "/search/v2/message?user_id_type=open_id&page_size=20"
IMAGE = "/im/v1/messages/om_img/resources/img_v2_1?type=image"
READ_HINT = "im:message:readonly + im:message.group_msg:get_as_user"


def refusal(path: str, code: int = 99991679) -> Exception:
    return lark.LarkError(f"GET {path} failed: code={code} msg=Unauthorized")


def text(message_id: str, words: str, **more: Any) -> dict[str, Any]:
    return {
        "message_id": message_id,
        "msg_type": "text",
        "body": {"content": f'{{"text":"{words}"}}'},
        **more,
    }


class FakeClient:
    """Answers `get`, `post` and `download` by path; an exception is raised, a function is asked."""

    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers = answers
        self.calls: list[tuple[str, str, Any]] = []
        self.closed = False

    def access_token(self) -> str:
        return "tok"

    def _answer(self, method: str, path: str, payload: Any) -> Any:
        self.calls.append((method, path, payload))
        answer = self.answers.get(path, lark.LarkError(f"{method} {path} failed: code=1770002 msg=not found"))
        if callable(answer):
            answer = answer(payload)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return self._answer("GET", path, params)

    def post(self, path: str, json: dict[str, Any] | None = None) -> Any:
        return self._answer("POST", path, json)

    def download(self, path: str) -> Any:
        return self._answer("GET", path, None)

    def close(self) -> None:
        self.closed = True


IMAGE_MESSAGE = {"message_id": "om_img", "msg_type": "image", "body": {"content": '{"image_key":"img_v2_1"}'}}
PRIVATE = {"data": {"items": [text("om_t", "hi"), IMAGE_MESSAGE]}}
ONE_MESSAGE = "/im/v1/messages/om_9"
MEMBERS = "/im/v1/chats/oc_team/members"
MENTION = text(
    "om_9",
    "PRIVATE-WORDS @_user_1 look",
    chat_id="oc_ops",
    create_time="1765000000000",
    sender={"id": "ou_colleague", "id_type": "open_id", "sender_type": "user"},
    mentions=[{"key": "@_user_1", "id": "ou_owner", "name": "Owner"}],
)


def as_owner(private: Any = PRIVATE, **changes: Any) -> FakeClient:
    """Lark as the owner sees it: three groups, a chat with a thread, two mentions, a private group.

    `private` is what listing the private group answers: a text and a forwarded screenshot by default.
    """
    chat = {"data": {"items": [text("om_1", "PRIVATE-WORDS one"), text("om_2", "two", thread_id="omt_1")]}}
    thread = {"data": {"items": [text("om_2", "two"), text("om_3", "three"), text("om_4", "four")]}}

    def messages(params: dict[str, Any]) -> Any:
        if params["container_id_type"] == "thread":
            return thread
        return private if params["container_id"] == "oc_private" else chat

    answers: dict[str, Any] = {
        "/im/v1/chats": {
            "data": {
                "items": [
                    {"chat_id": "oc_team", "name": "Team Alpha"},
                    {"chat_id": "oc_ops", "name": "Ops"},
                    {"chat_id": "oc_private", "name": "Owner and bot"},
                ],
                "has_more": False,
            }
        },
        MESSAGES: messages,
        SEARCH: {"data": {"items": ["om_9", "om_8"]}},
        ONE_MESSAGE: {"data": {"items": [MENTION]}},
        MEMBERS: {
            "data": {
                "items": [
                    {"member_id": "ou_colleague", "name": "PRIVATE-NAME Colleague"},
                    {"member_id": "ou_owner", "name": "Owner"},
                ],
                "has_more": False,
            }
        },
        "/im/v1/messages/om_1/reactions": {"data": {"items": [{"reaction_id": "r1"}]}},
    }
    return FakeClient({**answers, **changes})


def as_bot(**changes: Any) -> FakeClient:
    """Lark as the personal bot sees it: the private group holds a text and a forwarded screenshot."""
    answers: dict[str, Any] = {
        APP_INFO: {"data": {"app": {"app_name": "Personal bot", "status": 1}}},
        MESSAGES: PRIVATE,
        IMAGE: (b"\x89PNG-bytes", "image/png", ""),
    }
    return FakeClient({**answers, **changes})


@pytest.fixture
def signed_in(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The personal bot's env file and a saved sign-in, with another app in the process environment."""
    env_file = tmp_path / "lark-personal.env"
    env_file.write_text("LARK_APP_ID=cli_app\nLARK_APP_SECRET=APP-SECRET\n")
    monkeypatch.setattr(login, "ENV_FILE", env_file)
    monkeypatch.setenv("LARK_APP_ID", "cli_other_app")
    monkeypatch.setenv("LARK_APP_SECRET", "OTHER-SECRET")
    monkeypatch.delenv("LARK_APPROVAL_CODE", raising=False)
    monkeypatch.setenv("SHED_LARK_SESSION", str(tmp_path / "lark-session.json"))
    session.save(
        session.Session(
            access_token="ACCESS-SECRET",
            refresh_token="REFRESH-SECRET",
            access_expires_at=4_000_000_000,
            refresh_expires_at=4_000_600_000,
            open_id="ou_owner",
            name="Owner",
            scopes=["offline_access"],
            saved_at=3_999_999_000,
        )
    )


def probe(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, user: FakeClient, bot: FakeClient, **flags: Any
) -> tuple[Any, dict[str, Any]]:
    monkeypatch.setattr(module, "make_client", lambda *_: bot)
    monkeypatch.setattr(module, "make_user_client", lambda *_: user)
    flags = {"user": True, "private_group": "Owner and bot", **flags}
    report = TOOL.run(TOOL.input(**flags), ToolContext(cwd=tmp_path, log=lambda _: None))
    return report, {p.capability: p for p in report.probes}


def shown(probes: dict[str, Any], capability: str) -> tuple[str, str | None, str]:
    found = probes[capability]
    return found.status, found.target, found.detail


def test_every_probe_answers_and_no_message_text_is_kept(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    user, bot = as_owner(), as_bot()
    report, by = probe(monkeypatch, tmp_path, user, bot)
    assert shown(by, "user-groups") == ("ok", "Owner", "3 groups")
    assert shown(by, "user-read-group") == ("ok", "Team Alpha", "2 messages")
    assert shown(by, "user-search-mentions") == ("ok", "ou_owner", "2 message ids")
    assert shown(by, "user-reactions") == ("ok", "om_1", "1 reactions")
    assert shown(by, "user-thread") == ("ok", "omt_1", "3 messages in the thread")
    assert shown(by, "bot-file-download") == (
        "ok",
        "Owner and bot",
        "10 bytes (image), listed as the owner",
    )
    assert [path for _, path, _ in bot.calls] == [APP_INFO, IMAGE]
    assert report.summary == "8 ok, 0 scope missing, 0 errors, 5 not probed"
    assert "PRIVATE-WORDS" not in report.model_dump_json()
    assert (user.closed, bot.closed) == (True, True)
    rendered = module.render(report)
    assert "user-read-group      ok             Team Alpha  2 messages" in rendered
    assert "approval             not-probed     -  no target given" in rendered


def test_the_personal_bots_file_is_read_and_an_explicit_env_file_wins(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    report, _ = probe(monkeypatch, tmp_path, as_owner(), as_bot())
    assert report.app_id == "cli_app"
    other = tmp_path / "other.env"
    other.write_text("LARK_APP_ID=cli_given\nLARK_APP_SECRET=GIVEN-SECRET\n")
    given = "/application/v6/applications/cli_given"
    report, _ = probe(monkeypatch, tmp_path, as_owner(), as_bot(**{given: {"data": {}}}), env_file=str(other))
    assert report.app_id == "cli_given"


def test_the_search_asks_for_group_messages_that_mention_the_owner(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    user = as_owner()
    probe(monkeypatch, tmp_path, user, as_bot())
    body = {"query": "", "at_chatter_ids": ["ou_owner"], "chat_type": "group_chat"}
    assert ("POST", SEARCH, body) in user.calls


def test_a_message_the_mention_search_found_is_read_by_its_id_as_the_owner(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    user = as_owner()
    report, by = probe(monkeypatch, tmp_path, user, as_bot())
    assert shown(by, "user-read-message") == (
        "ok",
        "om_9",
        "1 message with chat_id, sender, create_time, mentions",
    )
    assert ("GET", ONE_MESSAGE, None) in user.calls
    assert "PRIVATE-WORDS" not in report.model_dump_json()


def test_the_members_of_the_group_that_was_read_are_listed_as_the_owner(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    user = as_owner()
    report, by = probe(monkeypatch, tmp_path, user, as_bot())
    assert shown(by, "user-members") == ("ok", "Team Alpha", "2 members")
    assert ("GET", MEMBERS, {"member_id_type": "open_id", "page_size": 20}) in user.calls
    assert "PRIVATE-NAME" not in report.model_dump_json()


@pytest.mark.parametrize(
    ("refused", "capability", "hint", "still_ok"),
    [
        (ONE_MESSAGE, "user-read-message", READ_HINT, "user-reactions"),
        (MEMBERS, "user-members", "im:chat.members:read", "user-thread"),
        ("/im/v1/chats", "user-groups", "im:chat:read", "user-search-mentions"),
        (SEARCH, "user-search-mentions", "search:message", "user-reactions"),
        ("/im/v1/messages/om_1/reactions", "user-reactions", "im:message.reactions:read", "user-thread"),
    ],
)
def test_a_refused_call_is_scope_missing_and_the_other_probes_still_run(
    signed_in: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    refused: str,
    capability: str,
    hint: str,
    still_ok: str,
) -> None:
    user = as_owner(**{refused: refusal(refused)})
    _, by = probe(monkeypatch, tmp_path, user, as_bot(), group="oc_team", private_group="oc_private")
    assert (by[capability].status, by[capability].scope_hint) == ("scope-missing", hint)
    assert "99991679" in by[capability].detail
    assert by[still_ok].status == "ok"
    assert by["user-read-group"].status == "ok"


def test_a_group_that_cannot_be_read_still_lets_the_reactions_probe_use_a_searched_message(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    user = as_owner(
        **{MESSAGES: refusal(MESSAGES), "/im/v1/messages/om_9/reactions": {"data": {"items": []}}}
    )
    _, by = probe(monkeypatch, tmp_path, user, as_bot())
    assert (by["user-read-group"].status, by["user-read-group"].scope_hint) == ("scope-missing", READ_HINT)
    assert shown(by, "user-thread") == ("not-probed", None, "no thread to open: reading the group failed")
    assert shown(by, "user-reactions") == ("ok", "om_9", "0 reactions")
    assert shown(by, "bot-file-download") == (
        "ok",
        "Owner and bot",
        "10 bytes (image), listed as the personal bot",
    )


def test_with_no_message_from_either_source_the_reactions_probe_says_so(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    user = as_owner(**{MESSAGES: refusal(MESSAGES), SEARCH: refusal(SEARCH)})
    _, by = probe(monkeypatch, tmp_path, user, as_bot())
    nothing = ("not-probed", None, "no message to use: reading the group and the search both failed")
    assert shown(by, "user-reactions") == nothing
    assert shown(by, "user-read-message") == nothing


def test_a_thread_refusal_and_a_missing_thread_are_told_apart(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    chat = {"data": {"items": [text("om_1", "one")]}}
    _, by = probe(monkeypatch, tmp_path, as_owner(**{MESSAGES: chat}), as_bot())
    assert shown(by, "user-thread") == (
        "not-probed",
        None,
        "no thread among the last 1 messages of Team Alpha; pass --group <one with a thread>",
    )
    both = {"data": {"items": [text("om_1", "one", thread_id="omt_1")]}}
    refuse_thread = as_owner(
        **{MESSAGES: lambda params: refusal(MESSAGES) if params["container_id_type"] == "thread" else both}
    )
    _, by = probe(monkeypatch, tmp_path, refuse_thread, as_bot())
    assert (by["user-thread"].status, by["user-thread"].target) == ("scope-missing", "omt_1")


def test_a_group_is_found_by_name_whatever_the_letter_case(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    user = as_owner()
    _, by = probe(monkeypatch, tmp_path, user, as_bot(), group="ops")
    assert shown(by, "user-read-group") == ("ok", "Ops", "2 messages")
    read = next(payload for _, path, payload in user.calls if path == MESSAGES)
    assert read == {
        "container_id_type": "chat",
        "container_id": "oc_ops",
        "sort_type": "ByCreateTimeDesc",
        "page_size": 20,
    }


def test_a_name_that_matches_no_group_or_several_is_not_probed(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, by = probe(monkeypatch, tmp_path, as_owner(), as_bot(), group="Nowhere")
    assert shown(by, "user-read-group") == ("not-probed", "Nowhere", "no group named 'Nowhere'")
    twins = {
        "data": {
            "items": [{"chat_id": "oc_a", "name": "Standup"}, {"chat_id": "oc_b", "name": "standup"}],
            "has_more": False,
        }
    }
    _, by = probe(monkeypatch, tmp_path, as_owner(**{"/im/v1/chats": twins}), as_bot(), group="Standup")
    assert shown(by, "user-read-group") == (
        "not-probed",
        "Standup",
        "'Standup' matches 2 groups (Standup oc_a, standup oc_b); pass the chat id",
    )


def test_a_chat_id_works_when_the_group_list_failed_and_nothing_else_does(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    no_list = {"/im/v1/chats": refusal("/im/v1/chats")}
    _, by = probe(monkeypatch, tmp_path, as_owner(**no_list), as_bot(), group="oc_team", private_group=None)
    assert shown(by, "user-read-group") == ("ok", "oc_team", "2 messages")
    _, by = probe(monkeypatch, tmp_path, as_owner(**no_list), as_bot(), private_group="Owner and bot")
    assert shown(by, "user-read-group") == (
        "not-probed",
        None,
        "no group to read: the group list failed, pass --group <chat id>",
    )
    assert by["user-members"].detail == "no group to read: the group list failed, pass --group <chat id>"
    assert by["bot-file-download"].detail == (
        "no group to read: the group list failed, pass --private-group <chat id>"
    )


def test_the_download_probe_needs_a_private_group_with_an_image(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, by = probe(monkeypatch, tmp_path, as_owner(), as_bot(), private_group=None)
    assert shown(by, "bot-file-download") == ("not-probed", None, "pass --private-group <name or chat id>")
    words_only = {"data": {"items": [text("om_t", "hi")]}}
    _, by = probe(monkeypatch, tmp_path, as_owner(private=words_only), as_bot())
    assert shown(by, "bot-file-download") == (
        "not-probed",
        "Owner and bot",
        "no image among the last 1 messages of the private group; forward a screenshot there and rerun",
    )


def test_a_private_group_nobody_can_list_and_a_refused_download_say_where_they_failed(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    no_listing = as_owner(private=refusal(MESSAGES))
    _, by = probe(monkeypatch, tmp_path, no_listing, as_bot(**{MESSAGES: refusal(MESSAGES, 99991672)}))
    assert by["bot-file-download"].status == "scope-missing"
    assert by["bot-file-download"].detail.startswith(
        "listing the private group as the personal bot: GET /im/v1/"
    )
    bot = as_bot(**{IMAGE: refusal(IMAGE, 234003)})
    _, by = probe(monkeypatch, tmp_path, as_owner(), bot)
    assert by["bot-file-download"].status == "error" and "234003" in by["bot-file-download"].detail
    assert by["bot-file-download"].scope_hint == (
        "im:message:readonly on the personal bot (im:message.group_msg if it cannot list the group)"
    )
    assert MESSAGES not in [path for _, path, _ in bot.calls]


def test_the_default_approval_code_comes_from_the_personal_bots_file_only(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("LARK_APPROVAL_CODE", "OTHER_APPS_CODE")
    _, by = probe(monkeypatch, tmp_path, as_owner(), as_bot())
    assert shown(by, "approval") == ("not-probed", None, "no target given")
    env_file = tmp_path / "with-code.env"
    env_file.write_text("LARK_APP_ID=cli_app\nLARK_APP_SECRET=APP-SECRET\nLARK_APPROVAL_CODE=PERSONAL_CODE\n")
    bot = as_bot(**{"/approval/v4/approvals/PERSONAL_CODE": {"data": {}}})
    _, by = probe(monkeypatch, tmp_path, as_owner(), bot, env_file=str(env_file))
    assert (by["approval"].status, by["approval"].target) == ("ok", "PERSONAL_CODE")


def test_user_probes_need_a_saved_sign_in(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    session.session_path().unlink()
    with pytest.raises(ToolError) as caught:
        probe(monkeypatch, tmp_path, as_owner(), as_bot())
    assert str(caught.value) == "No Lark sign-in yet; run `shed lark-login`"


def test_a_refused_tenant_token_leaves_all_thirteen_probes_unprobed(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    user, bot = as_owner(), as_bot()
    monkeypatch.setattr(
        bot, "access_token", lambda: (_ for _ in ()).throw(lark.LarkError("token failed: code=10003"))
    )
    report, _ = probe(monkeypatch, tmp_path, user, bot)
    assert report.token_ok is False
    assert [p.status for p in report.probes] == ["not-probed"] * 13
    assert user.calls == []


def test_a_long_group_list_stops_at_a_thousand_and_the_run_stays_bounded(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def page(params: dict[str, Any]) -> dict[str, Any]:
        start = int(params.get("page_token") or 0)
        items = [{"chat_id": f"oc_{n}", "name": f"Group {n}"} for n in range(start, start + 100)]
        return {"data": {"items": items, "has_more": True, "page_token": str(start + 100)}}

    user, bot = as_owner(**{"/im/v1/chats": page}), as_bot()
    _, by = probe(monkeypatch, tmp_path, user, bot, group="oc_team", private_group="oc_private")
    assert by["user-groups"].detail == "1000 groups, stopped at 1000"
    lark_calls = [call for call in user.calls + bot.calls if call[1] != APP_INFO]
    assert len(lark_calls) == 18


@pytest.mark.parametrize(
    ("failure", "detail"),
    [
        (httpx.ReadTimeout("slow"), "ReadTimeout"),
        (lark.LarkError("POST x: HTTP 500 with a non-JSON body"), "POST x: HTTP 500 with a non-JSON body"),
    ],
)
def test_a_probe_that_cannot_reach_lark_is_an_error_and_the_run_still_returns(
    signed_in: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failure: Exception, detail: str
) -> None:
    _, by = probe(monkeypatch, tmp_path, as_owner(**{SEARCH: failure}), as_bot())
    assert shown(by, "user-search-mentions") == ("error", "ou_owner", detail)
    assert by["user-reactions"].status == "ok" and by["bot-file-download"].status == "ok"
