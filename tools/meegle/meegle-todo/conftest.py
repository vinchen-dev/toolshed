"""Shared by the meegle-todo tests: a send list, a fake Claude Code behind the connector, and the
fakes behind the tool."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import pytest

from shed.registry import load_tool_module


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """A send list whose default chat is the private group, Claude Code found, and empty state."""
    module = load_tool_module("meegle-todo")
    fakes = importlib.import_module(f"{module.__package__}.fakes")
    monkeypatch.setenv("SHED_LARK_SETTINGS", str(tmp_path / "lark.toml"))
    (tmp_path / "lark.toml").write_text(fakes.SEND_LIST, encoding="utf-8")
    monkeypatch.setenv("SHED_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("SHED_MEEGLE_SETTINGS", str(tmp_path / "meegle.toml"))
    bot_env = tmp_path / "lark-personal.env"
    bot_env.write_text("LARK_APP_ID=cli_app\nLARK_APP_SECRET=APP-SECRET\n")
    monkeypatch.setattr(load_tool_module("lark-login"), "ENV_FILE", bot_env)
    made = fakes.World(tmp_path)
    monkeypatch.setattr(fakes.connector, "find_claude", lambda: "/usr/local/bin/claude")
    monkeypatch.setattr(fakes.connector, "start", made.claude.start)
    monkeypatch.setattr(load_tool_module("lark-send"), "make_client", made.bot.make_client)
    monkeypatch.setattr(module, "now", lambda: made.now)
    return made
