from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from shed import ShResult, ToolError, update
from shed.registry import MANIFEST
from shed.scaffold import scaffold_tool

FeatureTree = Callable[..., Path]
AgentConfigs = Callable[[Path, dict[str, str]], None]
PlanLines = Callable[..., list[str]]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def features_list(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Points this machine's features list at a temp file, absent until a test writes it."""
    path = tmp_path / "features.toml"
    monkeypatch.setenv("SHED_FEATURES_FILE", str(path))
    return path


def add_feature(
    tools_dir: Path, name: str, *tools: str, starter: bool = True, needs: Sequence[str] = ()
) -> Path:
    """tools/<name>/ with its feature.toml, plus each named tool scaffolded from the template inside it."""
    folder = tools_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    listed = ", ".join(f'"{need}"' for need in needs)
    (folder / MANIFEST).write_text(
        f'title = "{name}"\ndescription = "The {name} feature, for tests"\n'
        f"starter = {str(starter).lower()}\nneeds = [{listed}]\n",
        encoding="utf-8",
    )
    for tool in tools:
        scaffold_tool(f"{name}/{tool}", tools_dir=tools_dir)
    return folder


@pytest.fixture
def feature_tree() -> FeatureTree:
    """Adds a feature, and tools scaffolded inside it, to a tools/ folder: feature_tree(tools, "kit", "x")."""
    return add_feature


# --- `shed update`, shared by its test files ------------------------------------------------------


class Recorder:
    """Stands in for `sh` in `shed update`: records each command and answers it with success."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[str, ...], dict[str, Any]]] = []

    def __call__(self, cmd: str, args: Any = (), **kwargs: Any) -> ShResult:
        self.calls.append((cmd, tuple(args), kwargs))
        return ShResult(stdout="", stderr="", code=0)

    def lines(self) -> list[str]:
        return [" ".join([cmd, *args]) for cmd, args, _ in self.calls]


def _no_global_shed() -> Path:
    raise ToolError("the global `shed` is not on PATH")


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Recorder:
    """Record every command instead of running it, with no global shed and away from the real config files."""
    rec = Recorder()
    monkeypatch.setattr(update, "sh", rec)
    monkeypatch.setattr(update, "which", lambda name: f"/usr/local/bin/{name}")
    monkeypatch.setattr(update, "shed_executable", _no_global_shed)
    monkeypatch.setattr(
        update, "CRON_FILE", tmp_path / "absent-cron.toml"
    )  # no real jobs or settings touched
    monkeypatch.setattr(update, "CLAUDE_SETTINGS", tmp_path / "absent-settings.json")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # the agents' configs are read from here
    return rec


@pytest.fixture
def tools_tree(feature_tree: FeatureTree) -> FeatureTree:
    """Builds a tools/ folder with one tool per feature, enough to find the groups."""

    def build(root: Path, *groups: str) -> Path:
        tools = root / "tools"
        for n, group in enumerate(groups):
            folder = feature_tree(tools, group) / f"tool{n}"
            folder.mkdir()
            (folder / "tool.py").write_text("TOOL = None\n")
        return tools

    return build


def _agent_configs(home: Path, servers: dict[str, str]) -> None:
    """Both agents' user configs holding shed registrations: server name -> the group it serves."""
    (home / ".codex").mkdir(parents=True, exist_ok=True)
    line = {
        name: {"type": "stdio", "command": "shed", "args": ["mcp", "--group", g]}
        for name, g in servers.items()
    }
    (home / ".claude.json").write_text(json.dumps({"mcpServers": line}))
    (home / ".codex" / "config.toml").write_text(
        "".join(
            f'[mcp_servers.{n}]\ncommand = "shed"\nargs = ["mcp", "--group", "{g}"]\n\n'
            for n, g in servers.items()
        )
    )


@pytest.fixture
def agent_configs() -> AgentConfigs:
    """Writes both agents' user configs holding shed registrations: agent_configs(home, {name: group})."""
    return _agent_configs


def _plan_lines(tmp_path: Path, tools: Path, *, dry_run: bool = True, **kwargs: Any) -> list[str]:
    """`shed update` on a tools tree in a temp folder, with a fake home; gives back what it said."""
    said: list[str] = []
    update.run_update(
        tools_dir=tools,
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "claude-skills",
        browser=False,
        cloudflared=False,
        home=tmp_path / "home",
        dry_run=dry_run,
        out=said.append,
        **kwargs,
    )
    return said


@pytest.fixture
def plan_lines() -> PlanLines:
    """Runs `shed update` on a tools tree with a fake home: plan_lines(tmp_path, tools, dry_run=True)."""
    return _plan_lines
