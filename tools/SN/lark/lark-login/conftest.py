"""Shared by the lark-login tests: a temporary session file, a fixed clock and a session factory."""

from __future__ import annotations

import importlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from shed.registry import load_tool_module

NOW = 4_000_000_000  # epoch seconds, 2096-10-02 15:06:40 Manila time


def _session_module() -> Any:
    return importlib.import_module(f"{load_tool_module('lark-login').__package__}.session")


@pytest.fixture(autouse=True)
def session_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Keep every test away from the real session file and the real clock."""
    path = tmp_path / "config" / "lark-session.json"
    monkeypatch.setenv("SHED_LARK_SESSION", str(path))
    monkeypatch.setattr(_session_module(), "now", lambda: NOW)
    return path


@pytest.fixture
def saved() -> Callable[..., Any]:
    """Save a session with an hour of access left that can renew for a week; keywords change fields."""
    session = _session_module()

    def make(**changes: Any) -> Any:
        fields: dict[str, Any] = {
            "access_token": "ACCESS-SECRET",
            "refresh_token": "REFRESH-SECRET",
            "access_expires_at": NOW + 3600,
            "refresh_expires_at": NOW + 7 * 86400,
            "open_id": "ou_owner",
            "name": "Owner",
            "scopes": ["offline_access", "im:chat:read"],
            "saved_at": NOW - 3600,
        }
        made = session.Session(**{**fields, **changes})
        session.save(made)
        return made

    return make
