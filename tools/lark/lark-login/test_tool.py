from __future__ import annotations

import base64
import hashlib
import importlib
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import pytest

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("lark-login")
session = importlib.import_module(f"{module.__package__}.session")
lark = importlib.import_module(f"{load_tool_module('lark-approval').__package__}.lark_client")
TOOL = load_tool("lark-login")
CTX = ToolContext(cwd=Path.cwd(), log=lambda _: None)
NOW = 4_000_000_000  # the fixed clock set in conftest.py: 2096-10-02 15:06:40 Manila time
Saved = Callable[..., Any]


def status() -> tuple[Any, str]:
    result = TOOL.run(TOOL.input(status=True), CTX)
    assert TOOL.render is not None
    return result, TOOL.render(result)


def test_status_says_there_is_no_sign_in_yet() -> None:
    result, text = status()
    assert result.state == "none"
    assert text == "No Lark sign-in yet; run `shed lark-login`\n"


def test_status_reports_a_live_sign_in_without_its_tokens(saved: Saved) -> None:
    saved()
    result, text = status()
    assert (result.state, result.name, result.open_id) == ("live", "Owner", "ou_owner")
    assert (result.access_until, result.renewable_until) == ("2096-10-02 16:06:40", "2096-10-09 15:06:40")
    assert (result.scopes, result.renews) == (["offline_access", "im:chat:read"], True)
    assert text == (
        "Lark sign-in: Owner, live. Access until 2096-10-02 16:06:40; renewable until 2096-10-09 15:06:40 "
        "(Manila time). Permissions: offline_access im:chat:read\n"
    )
    assert "SECRET" not in result.model_dump_json() + text


def test_status_calls_an_expired_sign_in_renewable_while_its_refresh_token_lasts(saved: Saved) -> None:
    saved(access_expires_at=NOW - 10)
    result, text = status()
    assert (result.state, result.access_until) == ("renewable", "2096-10-02 15:06:30")
    assert text.startswith(
        "Lark sign-in: Owner, renewable. Access until 2096-10-02 15:06:30; renewable until"
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"access_expires_at": NOW - 10, "refresh_expires_at": NOW - 5},
        {"access_expires_at": NOW - 10, "refresh_token": "", "refresh_expires_at": 0},
    ],
)
def test_status_says_the_sign_in_ended_when_nothing_can_renew_it(
    saved: Saved, changes: dict[str, Any]
) -> None:
    saved(**changes)
    result, text = status()
    assert (result.state, result.renews) == ("ended", False)
    assert text == "Lark sign-in ended; run `shed lark-login`\n"


def test_status_of_a_live_sign_in_without_a_refresh_token_drops_the_renewal_clause(saved: Saved) -> None:
    saved(refresh_token="", refresh_expires_at=0)
    result, text = status()
    assert (result.state, result.renewable_until, result.renews) == ("live", None, False)
    assert text == (
        "Lark sign-in: Owner, live. Access until 2096-10-02 16:06:40 (Manila time). "
        "Permissions: offline_access im:chat:read\n"
    )


def test_status_refuses_a_file_that_is_not_a_session(session_file: Path) -> None:
    session_file.parent.mkdir(parents=True)
    session_file.write_text("{not a session")
    with pytest.raises(ToolError) as caught:
        status()
    assert str(caught.value) == f"Cannot read the Lark sign-in in {session_file}; run `shed lark-login`"


def test_saving_writes_an_owner_only_file_and_replaces_it_whole(saved: Saved, session_file: Path) -> None:
    saved()
    saved(name="Second")
    assert session_file.stat().st_mode & 0o777 == 0o600
    assert session.load().name == "Second"
    assert [path.name for path in session_file.parent.iterdir()] == ["lark-session.json"]


def test_the_registry_loads_the_tool_with_a_description_on_every_input() -> None:
    assert TOOL.name == "lark-login"
    assert all(field.description for field in TOOL.input.model_fields.values())


GRANT = {
    "code": "0",
    "access_token": "NEW-ACCESS",
    "expires_in": 7200,
    "refresh_token": "NEW-REFRESH",
    "refresh_token_expires_in": 604800,
    "scope": "offline_access im:chat:read search:message",
    "token_type": "Bearer",
}
AUTHORIZE = "https://accounts.larksuite.com/open-apis/authen/v1/authorize"
DEFAULT_SCOPES = (
    "offline_access im:chat:read im:message:readonly im:message.group_msg:get_as_user "
    "im:message.p2p_msg:get_as_user im:message.reactions:read search:message im:chat.members:read"
)


class FakeLark:
    """Stands in for the browser, Lark's redirect, its token endpoint and its user-info call."""

    def __init__(self) -> None:
        self.opened: list[str] = []
        self.listened: list[tuple[int, float]] = []
        self.answer: dict[str, str] | None = {}  # extra redirect parameters; None is no answer in time
        self.dropped: tuple[str, ...] = ()
        self.grant: Any = dict(GRANT)
        self.grants: list[dict[str, str]] = []
        self.who: Any = {"code": 0, "data": {"open_id": "ou_owner", "name": "Owner"}}
        self.asked_as: list[str | None] = []
        self.paths: list[str] = []

    def open_browser(self, url: str) -> None:
        self.opened.append(url)

    def receive(self, port: int, timeout_s: float, ready: Callable[[int], None]) -> dict[str, str] | None:
        self.listened.append((port, timeout_s))
        ready(port)
        if self.answer is None:
            return None
        sent = dict(parse_qsl(urlsplit(self.opened[-1]).query))
        answer = {"code": "CODE-1", "state": sent["state"], **self.answer}
        return {key: value for key, value in answer.items() if key not in self.dropped}

    def exchange(self, payload: dict[str, str]) -> Any:
        self.grants.append(payload)
        if isinstance(self.grant, Exception):
            raise self.grant
        return self.grant

    def make_user_client(self, app_id: str, app_secret: str, token: str | None = None) -> FakeLark:
        self.asked_as.append(token)
        return self

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        self.paths.append(path)
        if isinstance(self.who, Exception):
            raise self.who
        return self.who

    def close(self) -> None:
        pass


@pytest.fixture
def lark_side(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeLark:
    """The personal bot's env file, with another app already in the process environment."""
    fake = FakeLark()
    env_file = tmp_path / "lark-personal.env"
    env_file.write_text("LARK_APP_ID=cli_app\nLARK_APP_SECRET=APP-SECRET\n")
    monkeypatch.setattr(module, "ENV_FILE", env_file)
    monkeypatch.setenv("LARK_APP_ID", "cli_other_app")
    monkeypatch.setenv("LARK_APP_SECRET", "OTHER-SECRET")
    monkeypatch.delenv("SHED_LARK_LOGIN_PORT", raising=False)
    monkeypatch.setattr(module, "open_browser", fake.open_browser)
    monkeypatch.setattr(module, "receive", fake.receive)
    monkeypatch.setattr(module, "make_user_client", fake.make_user_client)
    monkeypatch.setattr(session, "exchange", fake.exchange)
    return fake


def sign_in(**flags: Any) -> tuple[Any, str, list[str]]:
    logs: list[str] = []
    result = TOOL.run(TOOL.input(**flags), ToolContext(cwd=Path.cwd(), log=logs.append))
    assert TOOL.render is not None
    return result, TOOL.render(result), logs


def refused(**flags: Any) -> str:
    with pytest.raises(ToolError) as caught:
        sign_in(**flags)
    return str(caught.value)


def test_a_sign_in_saves_an_owner_only_session_and_says_who_signed_in(
    lark_side: FakeLark, session_file: Path
) -> None:
    result, text, _ = sign_in()
    made = session.load()
    assert (made.access_token, made.refresh_token) == ("NEW-ACCESS", "NEW-REFRESH")
    assert (made.access_expires_at, made.refresh_expires_at) == (NOW + 7200, NOW + 604800)
    assert (made.open_id, made.name) == ("ou_owner", "Owner")
    assert made.scopes == ["offline_access", "im:chat:read", "search:message"]
    assert session_file.stat().st_mode & 0o777 == 0o600
    assert (result.state, result.name, result.renews, result.note) == ("live", "Owner", True, "")
    assert text == (
        "Signed in to Lark as Owner. Access until 2096-10-02 17:06:40; "
        "renews itself until 2096-10-09 15:06:40 (Manila time).\n"
    )
    assert (lark_side.asked_as, lark_side.paths) == (["NEW-ACCESS"], ["/authen/v1/user_info"])


def test_the_browser_is_sent_to_larks_sign_in_with_a_pkce_challenge(lark_side: FakeLark) -> None:
    sign_in()
    address = urlsplit(lark_side.opened[0])
    query = dict(parse_qsl(address.query))
    assert f"{address.scheme}://{address.netloc}{address.path}" == AUTHORIZE
    assert (query["client_id"], query["redirect_uri"]) == ("cli_app", "http://localhost:8766/callback")
    assert (query["scope"], query["code_challenge_method"]) == (DEFAULT_SCOPES, "S256")
    grant = lark_side.grants[0]
    verifier = grant.pop("code_verifier")
    assert grant == {
        "grant_type": "authorization_code",
        "client_id": "cli_app",
        "client_secret": "APP-SECRET",
        "code": "CODE-1",
        "redirect_uri": "http://localhost:8766/callback",
    }
    assert 43 <= len(verifier) <= 128
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert query["code_challenge"] == challenge
    assert lark_side.listened == [(8766, 300)]
    assert (os.environ["LARK_APP_ID"], os.environ["LARK_APP_SECRET"]) == ("cli_other_app", "OTHER-SECRET")


def test_the_permissions_and_the_port_can_be_changed(
    lark_side: FakeLark, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SHED_LARK_LOGIN_PORT", "9000")
    sign_in(scopes=["offline_access", "search:message"], timeout=60)
    query = dict(parse_qsl(urlsplit(lark_side.opened[0]).query))
    assert query["scope"] == "offline_access search:message"
    assert query["redirect_uri"] == "http://localhost:9000/callback"
    assert lark_side.grants[0]["redirect_uri"] == "http://localhost:9000/callback"
    assert lark_side.listened == [(9000, 60)]


@pytest.mark.parametrize(
    "forged",
    [{"answer": {"state": "someone-elses"}}, {"answer": {"state": "é-not-ascii"}}, {"dropped": ("state",)}],
)
def test_an_answer_from_another_run_is_refused_before_any_exchange(
    lark_side: FakeLark, session_file: Path, forged: dict[str, Any]
) -> None:
    for name, value in forged.items():
        setattr(lark_side, name, value)
    assert refused() == (
        "The Lark sign-in answer did not belong to this run (state mismatch) and nothing was saved; "
        "run `shed lark-login` again"
    )
    assert lark_side.grants == []
    assert not session_file.exists()


def test_a_sign_in_lark_did_not_grant_writes_nothing(lark_side: FakeLark, session_file: Path) -> None:
    lark_side.answer = {"error": "access_denied"}
    assert refused() == "Lark did not grant the sign-in (access_denied); run `shed lark-login` again"
    lark_side.answer, lark_side.dropped = {}, ("code",)
    assert refused() == "Lark did not grant the sign-in (no code in the answer); run `shed lark-login` again"
    assert lark_side.grants == []
    assert not session_file.exists()


def test_no_answer_in_time_names_the_likely_causes_and_the_command(lark_side: FakeLark) -> None:
    lark_side.answer = None
    assert refused(timeout=45) == (
        "No Lark sign-in arrived within 45s. If Lark showed error 20029, add "
        "http://localhost:8766/callback to the personal bot's redirect URLs; if 20027, enable the "
        "permission it names or pass --scopes. Then run `shed lark-login` again"
    )


def test_a_code_lark_refuses_writes_nothing_and_leaks_no_secret(
    lark_side: FakeLark, session_file: Path
) -> None:
    lark_side.grant = session.Refused("20003", "The authorization code is invalid.")
    message = refused()
    assert message == (
        "Lark refused the sign-in code (20003: The authorization code is invalid.); "
        "run `shed lark-login` again"
    )
    assert not session_file.exists()


def test_an_unreachable_lark_at_the_exchange_asks_for_another_try(
    lark_side: FakeLark, session_file: Path
) -> None:
    lark_side.grant = session.Unreachable("ConnectTimeout")
    assert refused() == (
        "Cannot reach Lark to finish the sign-in (ConnectTimeout); run `shed lark-login` again"
    )
    assert not session_file.exists()


@pytest.mark.parametrize(
    ("who", "why"),
    [
        (
            lark.LarkError("GET /authen/v1/user_info failed: code=99991668 msg=invalid token"),
            "GET /authen/v1/user_info failed: code=99991668 msg=invalid token",
        ),
        ({"code": 0, "data": {"name": "Owner"}}, "no open_id in the answer"),
    ],
)
def test_a_sign_in_without_the_owners_identity_is_not_saved(
    lark_side: FakeLark, session_file: Path, who: Any, why: str
) -> None:
    lark_side.who = who
    assert refused() == (
        f"Lark signed you in but did not say who you are ({why}); nothing was saved, "
        "run `shed lark-login` again"
    )
    assert not session_file.exists()


def test_an_answer_without_a_refresh_token_is_saved_and_flagged(lark_side: FakeLark) -> None:
    lark_side.grant = {key: value for key, value in GRANT.items() if not key.startswith("refresh_token")}
    result, text, _ = sign_in()
    note = (
        "Lark returned no refresh token, so this sign-in ends at 2096-10-02 17:06:40: enable offline_access "
        "and the token refresh switch on the personal bot, then run `shed lark-login` again"
    )
    assert (result.state, result.renews, result.renewable_until, result.note) == ("live", False, None, note)
    assert text == f"Signed in to Lark as Owner. Access until 2096-10-02 17:06:40 (Manila time).\n{note}\n"
    assert session.load().refresh_token == ""


def test_a_bad_port_override_and_a_missing_credential_are_named(
    lark_side: FakeLark, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("SHED_LARK_LOGIN_PORT", "abc")
    assert refused() == "SHED_LARK_LOGIN_PORT must be a port number, got 'abc'"
    monkeypatch.delenv("SHED_LARK_LOGIN_PORT")
    empty = tmp_path / "empty.env"
    empty.write_text("LARK_APP_ID=cli_app\n")
    assert refused(env_file=str(empty)) == (
        f"Missing LARK_APP_ID or LARK_APP_SECRET in {empty}; put the personal bot's app id and secret there"
    )
    assert lark_side.opened == []


def test_a_failed_sign_in_leaves_the_earlier_session_as_it_was(
    lark_side: FakeLark, saved: Saved, session_file: Path
) -> None:
    saved()
    before = session_file.read_bytes()
    lark_side.grant = session.Refused("20003", "The authorization code is invalid.")
    refused()
    lark_side.grant, lark_side.who = dict(GRANT), {"code": 0, "data": {}}
    refused()
    assert session_file.read_bytes() == before


def test_no_token_or_secret_reaches_the_result_the_text_the_log_or_an_error(lark_side: FakeLark) -> None:
    result, text, logs = sign_in()
    shown = result.model_dump_json() + text + "\n".join(logs)
    lark_side.grant = session.Refused("20002", "The client secret is invalid.")
    shown += refused()
    lark_side.grant = session.Unreachable("ReadTimeout")
    shown += refused()
    for secret in ("NEW-ACCESS", "NEW-REFRESH", "APP-SECRET"):
        assert secret not in shown
    assert logs and "accounts.larksuite.com" in logs[0]


def test_status_never_opens_the_browser_or_calls_lark(lark_side: FakeLark, saved: Saved) -> None:
    saved(access_expires_at=NOW - 10)
    result, _ = status()
    assert result.state == "renewable"
    assert (lark_side.opened, lark_side.listened, lark_side.grants, lark_side.asked_as) == ([], [], [], [])


def test_a_missing_env_file_names_the_file(lark_side: FakeLark, tmp_path: Path) -> None:
    gone = tmp_path / "nope.env"
    assert refused(env_file=str(gone)) == (
        f"Missing LARK_APP_ID or LARK_APP_SECRET in {gone}; put the personal bot's app id and secret there"
    )


def test_the_default_env_file_is_the_personal_bots() -> None:
    expected = Path.home() / ".config" / "lark-personal.env"
    assert expected == module.ENV_FILE
