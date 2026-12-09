"""`shed update` removing the registrations of groups that no longer exist, and the one removal step it shares
with `shed features uninstall`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from shed import ShResult, ToolError, update

if TYPE_CHECKING:
    from conftest import AgentConfigs, PlanLines, Recorder

Tree = Callable[..., Path]


def test_update_removes_registrations_of_groups_that_no_longer_exist_and_keeps_switched_off_ones(
    recorder: Recorder,
    tmp_path: Path,
    tools_tree: Tree,
    features_list: Path,
    agent_configs: AgentConfigs,
    plan_lines: PlanLines,
) -> None:
    tools = tools_tree(tmp_path, "git", "lark", "meegle")
    features_list.write_text('on = ["git"]\n')
    old = {
        "tool-shed": "core",
        "tool-shed-sn": "SN",
        "tool-shed-lark": "SN/lark",
        "tool-shed-git": "core/git",
    }
    agent_configs(tmp_path / "home", {**old, "tool-shed-meegle": "meegle", "other": "x"})
    removes = [line for line in plan_lines(tmp_path, tools) if " mcp remove " in line]
    for name in ("tool-shed", "tool-shed-sn", "tool-shed-lark"):
        assert f"would run: claude mcp remove --scope user {name}" in removes
        assert f"would run: codex mcp remove {name}" in removes
    assert not any(line.endswith(("tool-shed-meegle", " other")) for line in removes)
    assert sum(line.endswith(" tool-shed-git") for line in removes) == 2  # re-registered once per agent
    said = plan_lines(tmp_path, tools, dry_run=False)
    assert "claude mcp remove --scope user tool-shed-sn" in recorder.lines()
    retire = next(c for c in recorder.calls if c[1] == ("mcp", "remove", "--scope", "user", "tool-shed-sn"))
    assert retire[2]["timeout"] == update.AGENT_TIMEOUT_S
    assert "claude: unregistered tool-shed-sn: its group SN no longer exists" in said


def test_a_retired_registration_is_removed_once_per_agent(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree, agent_configs: AgentConfigs, plan_lines: PlanLines
) -> None:
    tools = tools_tree(tmp_path, "git")
    agent_configs(
        tmp_path / "home", {"tool-shed": "core", "tool-shed-agent": "agent", "tool-shed-git": "git"}
    )
    removes = [line for line in plan_lines(tmp_path, tools) if " mcp remove " in line]
    for name in ("tool-shed", "tool-shed-agent"):
        assert [line for line in removes if line.endswith(f" {name}")] == [
            f"would run: claude mcp remove --scope user {name}",
            f"would run: codex mcp remove {name}",
        ]


def test_a_retired_registration_whose_removal_times_out_is_reported_and_the_update_goes_on(
    recorder: Recorder,
    tmp_path: Path,
    tools_tree: Tree,
    features_list: Path,
    monkeypatch: pytest.MonkeyPatch,
    agent_configs: AgentConfigs,
) -> None:
    tools = tools_tree(tmp_path, "git")
    features_list.write_text('on = ["git"]\n')
    agent_configs(tmp_path / "home", {"tool-shed-sn": "SN"})

    def hanging(cmd: str, args: Any = (), **kwargs: Any) -> ShResult:
        recorder.calls.append((cmd, tuple(args), kwargs))
        if cmd == "claude" and tuple(args) == ("mcp", "remove", "--scope", "user", "tool-shed-sn"):
            raise ToolError("claude timed out after 60s")
        return ShResult(stdout="", stderr="", code=0)

    monkeypatch.setattr(update, "sh", hanging)
    said: list[str] = []
    code = update.run_update(
        tools_dir=tools,
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "claude-skills",
        browser=False,
        cloudflared=False,
        home=tmp_path / "home",
        out=said.append,
    )
    assert code == 1
    assert "claude: failed to unregister tool-shed-sn: claude timed out after 60s" in said
    assert "claude mcp add --scope user tool-shed-git -- shed mcp --group git" in recorder.lines()
    assert said[-1] == "Next: run `shed start` so the dashboard and scheduler load the new code."


def test_a_retired_registration_whose_removal_exits_nonzero_without_output_is_still_a_failure(
    recorder: Recorder,
    tmp_path: Path,
    tools_tree: Tree,
    features_list: Path,
    monkeypatch: pytest.MonkeyPatch,
    agent_configs: AgentConfigs,
) -> None:
    tools = tools_tree(tmp_path, "git")
    features_list.write_text('on = ["git"]\n')
    agent_configs(tmp_path / "home", {"tool-shed-sn": "SN"})

    def silent_failure(cmd: str, args: Any = (), **kwargs: Any) -> ShResult:
        recorder.calls.append((cmd, tuple(args), kwargs))
        code = 1 if tuple(args) == ("mcp", "remove", "--scope", "user", "tool-shed-sn") else 0
        return ShResult(stdout="", stderr="", code=code)

    monkeypatch.setattr(update, "sh", silent_failure)
    said: list[str] = []
    code = update.run_update(
        tools_dir=tools,
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "claude-skills",
        browser=False,
        cloudflared=False,
        home=tmp_path / "home",
        out=said.append,
    )
    assert code == 1
    assert "claude: failed to unregister tool-shed-sn: exit 1" in said
    assert not any(line.startswith("claude: unregistered tool-shed-sn") for line in said)
    assert any(line.startswith("codex: unregistered tool-shed-sn") for line in said)  # its removal did work


def test_removing_a_registration_gives_back_why_it_failed_or_none(monkeypatch: pytest.MonkeyPatch) -> None:
    step = update.REMOVE_STEPS["claude"]("tool-shed-sn")
    answers: list[ShResult | ToolError] = [
        ShResult(stdout="", stderr="", code=0),
        ShResult(stdout="", stderr="config is read-only\n", code=1),
        ShResult(stdout="", stderr="", code=1),
        ToolError("claude timed out after 60s"),
    ]
    seen: list[dict[str, Any]] = []

    def answer(cmd: str, args: Any = (), **kwargs: Any) -> ShResult:
        seen.append(kwargs)
        found = answers.pop(0)
        if isinstance(found, ToolError):
            raise found
        return found

    monkeypatch.setattr(update, "sh", answer)
    reasons = [update.remove_registration(step) for _ in range(4)]
    assert reasons == [None, "config is read-only", "exit 1", "claude timed out after 60s"]
    assert all(kwargs["timeout"] == update.AGENT_TIMEOUT_S for kwargs in seen)
