from __future__ import annotations

import importlib
from typing import Any

import httpx

from shed.registry import load_tool_module

module = load_tool_module("lark-inbox")
fakes = importlib.import_module(f"{module.__package__}.fakes")
session = fakes.session
NOW, MINUTE = fakes.NOW, fakes.MINUTE
mention = fakes.mention
sign_in = fakes.sign_in
begun = fakes.begun
failed = fakes.failed


def test_stopped_alerts_are_said_again_once_lark_was_read_even_if_that_run_failed(world: Any) -> None:
    begun(world)
    session.session_path().unlink()
    failed(world, notify=True)
    sign_in()
    world.lark.add(mention("om_1", at=NOW + 30))
    world.bot.failure = httpx.ConnectError("down")
    failed(world, notify=True)
    world.bot.failure = None
    session.session_path().unlink()
    failed(world, notify=True)
    assert [title for _, title, _ in world.bot.sent()] == ["Mention alerts have stopped"] * 2


def test_a_missing_or_ended_sign_in_is_said_once_until_a_run_reads_lark_again(world: Any) -> None:
    begun(world)
    session.session_path().unlink()
    for _ in range(2):
        assert failed(world, notify=True) == "No Lark sign-in yet; run `shed lark-login`"
        world.now += MINUTE
    assert world.bot.sent() == [
        ("oc_private", "Mention alerts have stopped", "No Lark sign-in yet; run `shed lark-login`")
    ]
    sign_in()
    world.run(notify=True)
    sign_in(access_expires_at=1000, refresh_expires_at=2000)
    assert failed(world, notify=True) == "Lark sign-in ended; run `shed lark-login`"
    assert [text for _, _, text in world.bot.sent()][1:] == ["Lark sign-in ended; run `shed lark-login`"]


def test_a_sign_in_that_lark_ends_during_the_run_is_said_too(world: Any) -> None:
    begun(world)
    world.lark.search = session.SignInNeeded(session.ENDED)
    assert failed(world, notify=True) == "Lark sign-in ended; run `shed lark-login`"
    assert [title for _, title, _ in world.bot.sent()] == ["Mention alerts have stopped"]


def test_without_notify_a_missing_sign_in_posts_nothing(world: Any) -> None:
    session.session_path().unlink()
    assert failed(world) == "No Lark sign-in yet; run `shed lark-login`"
    assert world.bot.posts == []
