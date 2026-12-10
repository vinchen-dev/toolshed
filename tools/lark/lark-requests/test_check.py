from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

import pytest

from shed import ToolContext, ToolError, UsageError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("lark-requests")
fakes = importlib.import_module(f"{module.__package__}.fakes")
TOOL = load_tool("lark-requests")
failed = fakes.failed
real_served_groups = module.served_groups  # the `world` fixture swaps it for fakes.GROUPS

READ_ONLY = [
    "bdo-incidents",
    "mongo-query",
    "redis-get",
    "branch-diff",
    "git-context",
    "meegle-item",
    "meegle-search",
    "deployed-version",
    "error-trace",
    "proposal-logs",
    "sls-logs",
    "graph-query",
    "vault-open",
    "vault-projects",
    "vault-recall",
]
SEEN = [f"mcp__shed__{name}" for name in READ_ONLY]


def test_the_registry_loads_the_tool_and_every_input_is_described() -> None:
    assert TOOL.name == "lark-requests"
    assert all(field.description for field in TOOL.input.model_fields.values())


def test_the_check_reports_a_session_that_answers_and_sees_the_read_only_tools(world: Any) -> None:
    world.runner.answers = "\n".join(SEEN)
    result, text = world.run(check=True)
    assert (result.check.tools, result.check.missing, result.check.cost) == (15, [], 0.42)
    assert text == (
        "A session started from here answered, and it sees all 15 of the shed's read-only tools\n"
        f"Project folder: {world.project}\n"
    )
    assert (world.bot.posts, world.lark.calls) == ([], [])


def test_the_check_names_the_read_only_tools_a_session_cannot_see(world: Any) -> None:
    world.runner.answers = "\n".join(name for name in SEEN if "bdo" not in name and "graph" not in name)
    result, text = world.run(check=True)
    assert result.check.missing == ["bdo-incidents", "graph-query"]
    assert text.splitlines()[0] == (
        "A session started from here answered, but it cannot see 2 of the shed's 15 read-only tools: "
        "bdo-incidents, graph-query"
    )


def test_a_session_is_given_only_the_switched_on_features_and_the_check_expects_only_their_tools(
    world: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "features.toml").write_text('on = ["lark"]\n', encoding="utf-8")  # sls is on as lark needs it
    monkeypatch.setenv("SHED_FEATURES_FILE", str(tmp_path / "features.toml"))
    monkeypatch.setattr(module, "served_groups", real_served_groups)
    sls = ["deployed-version", "error-trace", "proposal-logs", "sls-logs"]
    world.runner.answers = "\n".join(f"mcp__shed__{name}" for name in sls)
    result, text = world.run(check=True)
    assert (result.check.tools, result.check.missing) == (4, [])
    assert (
        text.splitlines()[0]
        == "A session started from here answered, and it sees all 4 of the shed's read-only tools"
    )
    [started] = world.runner.started
    assert started.flag("--allowedTools") == [f"mcp__shed__{name}" for name in sls]
    served = json.loads(Path(started.flag("--mcp-config")[0]).read_text())["mcpServers"]["shed"]
    assert [served["args"][at + 1] for at, arg in enumerate(served["args"]) if arg == "--group"] == ["sls"]


def test_the_check_fails_when_no_session_can_start_or_none_answers_in_time(world: Any) -> None:
    world.runner.claude = None
    assert failed(world, check=True) == (
        "Claude Code was not found on the path or in its usual install places, so no session can start"
    )
    world.runner.claude = "/fake/bin/claude"
    world.runner.refuses = PermissionError(13, "Permission denied")
    assert failed(world, check=True) == "Claude Code could not be started (Permission denied)"
    world.runner.refuses = None
    assert failed(world, check=True) == "A session started from here did not answer within 3 minutes"
    assert world.runner.stopped == [world.runner.started[-1].pid]
    assert (world.bot.posts, world.lark.calls) == ([], [])


@pytest.mark.parametrize("how", ["why", "said"])
def test_the_check_passes_on_what_claude_code_said_when_a_session_ends_in_error(
    world: Any, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    runner = world.runner

    def start_and_fail(args: list[str], cwd: Path, home: Any) -> int:
        pid = fakes.FakeRunner.start(runner, args, cwd, home)
        runner.fail(**{how: "Invalid API key · Please run /login"})
        return pid

    monkeypatch.setattr(runner, "start", start_and_fail)
    assert failed(world, check=True) == (
        "A session started from here did not answer (Invalid API key · Please run /login)"
    )


def test_a_session_is_started_in_the_project_folder_with_read_only_tools_and_no_asking(world: Any) -> None:
    world.runner.answers = "\n".join(SEEN)
    world.run(check=True, budget=4, model="sonnet")
    [started] = world.runner.started
    assert started.args[:2] == ["/fake/bin/claude", "-p"]
    assert started.cwd == world.project
    assert "--restricted" in started.args
    assert started.flag("--tools") == ["Read,Grep,Glob"]
    assert started.flag("--permission-mode") == ["dontAsk"]
    assert started.flag("--allowedTools") == SEEN
    assert started.flag("--disallowedTools") == [
        "mcp__shed__mongo-index-diff",
        "mcp__shed__sls-csv",
        "mcp__shed__sls-login",
        "mcp__shed__vault-add",
    ]
    assert "--strict-mcp-config" in started.args
    served = json.loads(Path(started.flag("--mcp-config")[0]).read_text())["mcpServers"]["shed"]
    groups = [served["args"][at + 1] for at, arg in enumerate(served["args"]) if arg == "--group"]
    assert groups == ["autorunner", "database", "git", "meegle", "sls", "vault"]
    assert "Nobody can answer a question" in started.flag("--append-system-prompt")[0]
    assert (started.flag("--max-budget-usd"), started.flag("--model")) == (["4"], ["sonnet"])


@pytest.mark.parametrize(
    "folder", [Path.home(), Path.home().parent, Path("/")], ids=["home", "parent", "disk"]
)
@pytest.mark.parametrize("flags", [{"check": True}, {"work": True}], ids=["check", "work"])
def test_the_home_folder_and_any_folder_that_holds_it_are_refused_as_a_project_folder(
    world: Any, folder: Path, flags: dict[str, bool]
) -> None:
    with pytest.raises(ToolError) as caught:
        TOOL.run(TOOL.input(**flags), ToolContext(cwd=folder, log=world.logs.append))
    assert str(caught.value) == (
        f"{folder} is the home folder or holds it, and a session may not be given that: "
        "set `cwd` on the job in the cron file to a project folder"
    )
    assert (world.runner.started, world.lark.calls, world.bot.posts) == ([], [], [])


def test_check_and_work_together_are_refused_as_bad_usage(world: Any) -> None:
    with pytest.raises(UsageError) as caught:
        world.run(check=True, work=True)
    assert str(caught.value) == "--check and --work cannot be combined: pass one of them"
    assert (world.runner.started, world.lark.calls) == ([], [])
