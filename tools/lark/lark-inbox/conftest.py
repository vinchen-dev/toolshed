"""Shared by the lark-inbox tests: a signed-in owner, a send list and the fakes behind the tool."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import pytest

from shed.registry import load_tool_module


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """A signed-in owner, a send list whose default chat is the private group, and empty state."""
    module = load_tool_module("lark-inbox")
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
    monkeypatch.setattr(module, "now", lambda: made.now)
    # lark-requests owns the stand-in for Claude Code; it is loaded here, after this tool's own fakes.
    sessions = importlib.import_module(f"{load_tool_module('lark-requests').__package__}.fakes")
    made.runner = sessions.FakeRunner()
    monkeypatch.setattr(module, "make_runner", lambda: made.runner)
    # No test reads the real home folder: by default the dev-reply skill is nowhere to be found.
    summaries = importlib.import_module(f"{module.__package__}.summaries")
    monkeypatch.setattr(summaries, "SKILL_PLACES", ())
    # Nor the shed's own skills or the tools this machine has switched on.
    monkeypatch.setenv("SHED_SKILLS_DIR", str(tmp_path / "skills"))
    monkeypatch.delenv("SLS_CONSOLE", raising=False)
    monkeypatch.delenv("SLS_ENDPOINT", raising=False)
    monkeypatch.setattr(load_tool_module("lark-requests"), "served_groups", lambda: dict(sessions.GROUPS))
    return made
