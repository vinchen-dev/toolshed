from __future__ import annotations

import importlib
import json
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx
import pytest

from shed import ToolError
from shed.registry import load_tool_module

module = load_tool_module("lark-login")
session = importlib.import_module(f"{module.__package__}.session")
NOW = 4_000_000_000  # the fixed clock set in conftest.py
Saved = Callable[..., Any]
GRANT = {
    "code": "0",
    "access_token": "NEW-ACCESS",
    "expires_in": 7200,
    "refresh_token": "NEW-REFRESH",
    "refresh_token_expires_in": 604800,
    "scope": "offline_access im:chat:read search:message",
    "token_type": "Bearer",
}
ENDED = "Lark sign-in ended; run `shed lark-login`"


class FakeExchange:
    """Stands in for Lark's token endpoint: records each grant and answers or raises."""

    def __init__(self, answer: Any = None) -> None:
        self.calls: list[dict[str, str]] = []
        self.answer = GRANT if answer is None else answer

    def __call__(self, payload: dict[str, str]) -> Any:
        self.calls.append(payload)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def exchange(monkeypatch: pytest.MonkeyPatch) -> FakeExchange:
    fake = FakeExchange()
    monkeypatch.setattr(session, "exchange", fake)
    return fake


def token() -> str:
    return session.token("cli_app", "APP-SECRET")


def test_a_token_with_time_left_is_returned_without_asking_lark(saved: Saved, exchange: FakeExchange) -> None:
    saved()
    assert token() == "ACCESS-SECRET"
    assert exchange.calls == []


@pytest.mark.parametrize("expires_at", [NOW - 10, NOW + 200])
def test_an_expiring_token_is_renewed_once_and_the_new_pair_saved(
    saved: Saved, exchange: FakeExchange, session_file: Path, expires_at: int
) -> None:
    saved(access_expires_at=expires_at)
    assert token() == "NEW-ACCESS"
    assert exchange.calls == [
        {
            "grant_type": "refresh_token",
            "client_id": "cli_app",
            "client_secret": "APP-SECRET",
            "refresh_token": "REFRESH-SECRET",
        }
    ]
    renewed = session.load()
    assert (renewed.access_token, renewed.refresh_token) == ("NEW-ACCESS", "NEW-REFRESH")
    assert (renewed.access_expires_at, renewed.refresh_expires_at) == (NOW + 7200, NOW + 604800)
    assert (renewed.open_id, renewed.name) == ("ou_owner", "Owner")
    assert renewed.scopes == ["offline_access", "im:chat:read", "search:message"]
    assert session_file.stat().st_mode & 0o777 == 0o600


def test_two_renewals_at_once_make_one_exchange(saved: Saved, monkeypatch: pytest.MonkeyPatch) -> None:
    saved(access_expires_at=NOW - 10)
    entered, release = threading.Event(), threading.Event()
    calls: list[dict[str, str]] = []

    def slow(payload: dict[str, str]) -> Any:
        calls.append(payload)
        entered.set()
        assert release.wait(5)
        return GRANT

    monkeypatch.setattr(session, "exchange", slow)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(token)
        assert entered.wait(5)
        second = pool.submit(token)
        release.set()
        assert (first.result(5), second.result(5)) == ("NEW-ACCESS", "NEW-ACCESS")
    assert len(calls) == 1


def test_a_renewal_lark_refuses_ends_the_sign_in_and_keeps_the_file(
    saved: Saved, exchange: FakeExchange, session_file: Path
) -> None:
    saved(access_expires_at=NOW - 10)
    before = session_file.read_bytes()
    exchange.answer = session.Refused("20037", "The refresh token has expired.")
    with pytest.raises(session.SignInNeeded) as caught:
        token()
    assert str(caught.value) == ENDED
    assert session_file.read_bytes() == before


@pytest.mark.parametrize(
    "changes",
    [{"refresh_token": "", "refresh_expires_at": 0}, {"refresh_expires_at": NOW - 5}],
)
def test_a_sign_in_that_cannot_renew_ends_without_asking_lark(
    saved: Saved, exchange: FakeExchange, changes: dict[str, Any]
) -> None:
    saved(access_expires_at=NOW - 10, **changes)
    with pytest.raises(ToolError) as caught:
        token()
    assert str(caught.value) == ENDED
    assert exchange.calls == []


def test_an_unreachable_lark_keeps_the_sign_in_for_the_next_run(
    saved: Saved, exchange: FakeExchange, session_file: Path
) -> None:
    saved(access_expires_at=NOW - 10)
    before = session_file.read_bytes()
    exchange.answer = session.Unreachable("ConnectTimeout")
    with pytest.raises(ToolError) as caught:
        token()
    assert str(caught.value) == (
        "Cannot reach Lark to renew the sign-in (ConnectTimeout); "
        "the saved sign-in is kept and the next run tries again"
    )
    assert session_file.read_bytes() == before


def test_a_renewed_pair_that_cannot_be_saved_leaves_no_half_written_file(
    saved: Saved, exchange: FakeExchange, session_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    saved(access_expires_at=NOW - 10)
    before = session_file.read_bytes()

    def full_disk(*_: Any) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(session.os, "replace", full_disk)
    with pytest.raises(ToolError) as caught:
        token()
    assert str(caught.value) == (
        f"Could not save the Lark sign-in to {session_file} (No space left on device); "
        "run `shed lark-login` again"
    )
    assert session_file.read_bytes() == before
    assert sorted(path.name for path in session_file.parent.iterdir()) == [
        "lark-session.json",
        "lark-session.json.lock",
    ]


def test_a_folder_that_cannot_be_written_is_reported_not_raised_raw(
    saved: Saved, exchange: FakeExchange, session_file: Path
) -> None:
    saved(access_expires_at=NOW - 10)
    session_file.parent.chmod(0o500)
    try:
        with pytest.raises(ToolError) as caught:
            token()
    finally:
        session_file.parent.chmod(0o700)
    assert str(caught.value) == (
        f"Could not save the Lark sign-in to {session_file} (Permission denied); run `shed lark-login` again"
    )
    assert exchange.calls == []


def answering(status: int, body: Any, seen: list[httpx.Request] | None = None) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if isinstance(body, Exception):
            raise body
        if isinstance(body, str):
            return httpx.Response(status, text=body)
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handler)


def test_exchange_posts_the_grant_to_larks_token_endpoint_and_returns_its_answer() -> None:
    seen: list[httpx.Request] = []
    payload = {"grant_type": "refresh_token", "refresh_token": "REFRESH-SECRET"}
    assert session.exchange(payload, transport=answering(200, GRANT, seen)) == GRANT
    assert [(r.method, str(r.url)) for r in seen] == [
        ("POST", "https://open.larksuite.com/open-apis/authen/v2/oauth/token")
    ]
    assert json.loads(seen[0].content) == payload


@pytest.mark.parametrize("code", ["20037", 20037])
def test_exchange_reports_another_code_as_a_refusal_with_larks_words(code: Any) -> None:
    body = {"code": code, "error": "invalid_grant", "error_description": "The refresh token has expired."}
    with pytest.raises(session.Refused) as caught:
        session.exchange({}, transport=answering(400, body))
    assert (caught.value.code, caught.value.description) == ("20037", "The refresh token has expired.")


def test_exchange_refuses_an_answer_without_an_access_token() -> None:
    with pytest.raises(session.Refused) as caught:
        session.exchange({}, transport=answering(200, {"code": "0"}))
    assert str(caught.value) == "0: no access token in the answer"


@pytest.mark.parametrize(
    ("status", "body", "why"),
    [
        (200, httpx.ConnectTimeout("no route"), "ConnectTimeout"),
        (500, {"code": "0"}, "HTTP 500"),
        (400, {"code": "20050", "error": "server_error"}, "Lark error 20050"),
        (200, "<html>proxy</html>", "HTTP 200 with a non-JSON body"),
        (429, {"code": "99991400", "error": "too many requests"}, "HTTP 429"),
        (403, {"message": "blocked by the office proxy"}, "HTTP 403 without Lark's code"),
    ],
)
def test_exchange_calls_lark_unreachable_when_it_cannot_answer(status: int, body: Any, why: str) -> None:
    with pytest.raises(session.Unreachable) as caught:
        session.exchange({"client_secret": "APP-SECRET"}, transport=answering(status, body))
    assert str(caught.value) == why


@pytest.mark.parametrize(
    "lifetimes",
    [{"expires_in": "soon"}, {"expires_in": None}, {"refresh_token_expires_in": "later"}, {"expires_in": -5}],
)
def test_exchange_refuses_an_answer_whose_token_lifetime_is_not_a_number(lifetimes: dict[str, Any]) -> None:
    with pytest.raises(session.Refused) as caught:
        session.exchange({}, transport=answering(200, {**GRANT, **lifetimes}))
    assert str(caught.value) == "0: no usable token lifetime in the answer"


def test_a_renewal_whose_answer_has_no_usable_lifetime_ends_the_sign_in_cleanly(
    saved: Saved, monkeypatch: pytest.MonkeyPatch
) -> None:
    saved(access_expires_at=NOW - 10)
    bad = answering(200, {**GRANT, "expires_in": "soon"})
    real = session.exchange
    monkeypatch.setattr(session, "exchange", lambda payload: real(payload, transport=bad))
    with pytest.raises(ToolError) as caught:
        token()
    assert str(caught.value) == ENDED


def client_calls(seen: list[str], **options: Any) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["authorization"])
        if request.url.path.endswith("/resources/img_1"):
            return httpx.Response(200, content=b"png", headers={"content-type": "image/png"})
        return httpx.Response(200, json={"code": 0, "data": {}})

    client = session.user_client(
        "cli_app", "APP-SECRET", transport=httpx.MockTransport(handler), min_gap_s=0, **options
    )
    try:
        client.get("/im/v1/chats", {"page_size": 100})
        client.post("/search/v2/message", {"query": ""})
        client.download("/im/v1/messages/om_1/resources/img_1")
    finally:
        client.close()


def test_the_user_client_carries_the_saved_owners_token_on_every_call(saved: Saved) -> None:
    saved()
    seen: list[str] = []
    client_calls(seen)
    assert seen == ["Bearer ACCESS-SECRET"] * 3


def test_the_user_client_uses_a_token_it_is_handed_before_any_session_exists() -> None:
    seen: list[str] = []
    client_calls(seen, token="JUST-GRANTED")
    assert seen == ["Bearer JUST-GRANTED"] * 3


def test_a_missing_or_unreadable_sign_in_names_the_command(session_file: Path) -> None:
    with pytest.raises(session.SignInNeeded) as missing:
        token()
    assert str(missing.value) == "No Lark sign-in yet; run `shed lark-login`"
    session_file.parent.mkdir(parents=True)
    session_file.write_text("[]")
    with pytest.raises(ToolError) as unreadable:
        token()
    assert str(unreadable.value) == f"Cannot read the Lark sign-in in {session_file}; run `shed lark-login`"
