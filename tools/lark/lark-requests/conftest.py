"""Shared by the lark-requests tests: a signed-in owner, a send list and the fakes behind the tool."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import pytest

from shed.registry import load_tool_module


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """A signed-in owner, a send list whose default chat is the private group, a project and empty state."""
    module = load_tool_module("lark-requests")
    fakes = importlib.import_module(f"{module.__package__}.fakes")
    monkeypatch.setenv("SHED_LARK_SETTINGS", str(tmp_path / "lark.toml"))
    (tmp_path / "lark.toml").write_text(fakes.SEND_LIST, encoding="utf-8")
    monkeypatch.setenv("SHED_LARK_SESSION", str(tmp_path / "lark-session.json"))
    monkeypatch.setenv("SHED_STATE_DIR", str(tmp_path / "state"))
    env_file = tmp_path / "lark-personal.env"
    env_file.write_text("LARK_APP_ID=cli_app\nLARK_APP_SECRET=APP-SECRET\n")
    monkeypatch.setattr(fakes.login, "ENV_FILE", env_file)
    fakes.sign_in()
    made = fakes.World(tmp_path)
    monkeypatch.setattr(module, "make_user_client", lambda *_: made.lark)
    monkeypatch.setattr(load_tool_module("lark-send"), "make_client", made.bot.make_client)
    monkeypatch.setattr(module, "make_runner", lambda: made.runner)
    monkeypatch.setattr(module, "served_groups", lambda: fakes.GROUPS)
    monkeypatch.setattr(module, "now", lambda: made.now)
    return made
