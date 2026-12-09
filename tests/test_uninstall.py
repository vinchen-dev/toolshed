"""What a feature set up on this machine, and `shed features uninstall` taking it away again."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from shed import ToolError, UsageError, update
from shed.features import Feature, choice
from shed.setup_report import Machine
from shed.uninstall import installed, uninstall

Tree = Callable[..., Path]
AGENT = """#!/bin/sh
echo "$(basename "$0") $*" >> "$CALLS"
if [ -n "$FAIL_ON" ]; then
  case "$*" in *"$FAIL_ON"*) echo "config is read-only" >&2; exit 1;; esac
fi
exit 0
"""
CRON = """# my jobs
[jobs.keep]
tool = "echo-x"  # stays
every = "1h"

[jobs.late-job]
tool = "late-x"
every = "5m"
[jobs.late-job.args]
text = "hi"

# about the next one
[jobs.later]
tool = "echo-x"
every = "2h"
"""


def hook(tool: str) -> dict[str, object]:
    return {
        "hooks": [{"type": "http", "url": f"{update.EVENT_BASE}{tool}", "timeout": update.EVENT_TIMEOUT_S}]
    }


@pytest.fixture
def machine(tmp_path: Path, feature_tree: Tree, monkeypatch: pytest.MonkeyPatch) -> Machine:
    """kit (on, echo-x) and late (off, late-x), each with a skill, an MCP server in both agents, event hooks
    and scheduled jobs, plus things of the user's own beside them."""
    tools, skills, home, bin_dir = (tmp_path / name for name in ("tools", "skills", "home", "bin"))
    feature_tree(tools, "kit", "echo-x")
    feature_tree(tools, "late", "late-x", starter=False)
    feature_tree(tools, "fresh", "fresh-x", starter=False)
    for group, skill in (("kit", "kit-skill"), ("late", "late-skill")):
        (skills / group / skill).mkdir(parents=True)
        (skills / group / skill / "SKILL.md").write_text(f"---\nname: {skill}\ndescription: x\n---\n")
    claude_skills = home / ".claude" / "skills"
    claude_skills.mkdir(parents=True)
    for group, skill in (("kit", "kit-skill"), ("late", "late-skill")):
        (claude_skills / skill).symlink_to(skills / group / skill, target_is_directory=True)
    (claude_skills / "own-skill").mkdir()
    (home / "Obsidian").mkdir()
    (home / "Obsidian" / "note.md").write_text("mine")
    server = {"command": "shed", "args": ["mcp", "--group", "late"]}
    kit = {"command": "shed", "args": ["mcp", "--group", "kit"]}
    (home / ".claude.json").write_text(
        json.dumps({"mcpServers": {"tool-shed-late": server, "tool-shed-kit": kit}})
    )
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text(
        '[mcp_servers.tool-shed-late]\ncommand = "shed"\nargs = ["mcp", "--group", "late"]\n'
    )
    own = {"hooks": [{"type": "command", "command": "echo hi"}]}
    settings = {"hooks": {"Stop": [own, hook("late-x"), hook("echo-x")], "SessionStart": [hook("late-x")]}}
    (home / ".claude" / "settings.json").write_text(json.dumps(settings, indent=2))
    (tmp_path / "cron.toml").write_text(CRON)
    bin_dir.mkdir()
    for agent in ("claude", "codex"):
        (bin_dir / agent).write_text(AGENT)
        (bin_dir / agent).chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("CALLS", str(tmp_path / "calls"))
    monkeypatch.delenv("FAIL_ON", raising=False)
    return Machine(
        home=home,
        path=str(bin_dir),
        shed_root=tmp_path,
        tools_dir=tools,
        skills_dir=skills,
        state_dir=tmp_path / "state",
        cron_file=tmp_path / "cron.toml",
        platform=sys.platform,
        env={},
    )


def feature(machine: Machine, name: str) -> Feature:
    return choice(machine.tools_dir).states[name].feature


def calls(machine: Machine) -> list[str]:
    path = machine.shed_root / "calls"
    return path.read_text().splitlines() if path.exists() else []


def test_installed_finds_each_piece_a_feature_set_up_and_nothing_for_a_clean_one(machine: Machine) -> None:
    pieces = installed(feature(machine, "late"), machine)
    assert [(p.kind, p.name) for p in pieces] == [
        ("mcp", "tool-shed-late"),
        ("skills", "late-skill"),
        ("hooks", "event hooks"),
        ("jobs", "late-job"),
    ]
    assert (
        pieces[0].agents == ("claude", "codex")
        and pieces[0].detail == "its registration in Claude Code and Codex"
    )
    assert pieces[2].detail == "2 hooks in `~/.claude/settings.json` that post to the dashboard"
    (machine.home / ".claude" / "skills" / "late-skill").unlink()
    (machine.home / ".claude" / "skills" / "late-skill").mkdir()  # not the shed's link any more
    assert [p.kind for p in installed(feature(machine, "late"), machine)] == ["mcp", "hooks", "jobs"]
    assert installed(feature(machine, "fresh"), machine) == []


def test_uninstall_removes_the_registration_the_shed_links_and_hooks_and_leaves_the_rest(
    machine: Machine,
) -> None:
    said: list[str] = []
    assert uninstall(["late"], (), machine, out=said.append) is True
    assert calls(machine) == [
        "claude mcp remove --scope user tool-shed-late",
        "codex mcp remove tool-shed-late",
    ]
    skills = machine.home / ".claude" / "skills"
    assert (
        not (skills / "late-skill").exists()
        and (skills / "kit-skill").is_symlink()
        and (skills / "own-skill").is_dir()
    )
    after = json.loads((machine.home / ".claude" / "settings.json").read_text())
    urls = [h["url"] for groups in after["hooks"].values() for g in groups for h in g["hooks"] if "url" in h]
    assert urls == [f"{update.EVENT_BASE}echo-x"] and after["hooks"]["Stop"][0] == {
        "hooks": [{"type": "command", "command": "echo hi"}]
    }
    assert (machine.home / ".claude" / "settings.json.bak").is_file()
    assert machine.cron_file.read_text() == CRON
    assert said == [
        "late: MCP server tool-shed-late (Claude Code): removed",
        "late: MCP server tool-shed-late (Codex): removed",
        "late: skill late-skill: removed",
        "late: event hooks: removed",
    ]


def test_uninstalling_jobs_takes_out_only_that_jobs_tables_and_keeps_the_rest_of_the_file(
    machine: Machine,
) -> None:
    said: list[str] = []
    assert uninstall(["late"], ["jobs"], machine, out=said.append) is True
    assert machine.cron_file.read_text() == CRON.replace(
        '[jobs.late-job]\ntool = "late-x"\nevery = "5m"\n[jobs.late-job.args]\ntext = "hi"\n\n', ""
    )
    assert said == ["late: job late-job: removed"] and calls(machine) == []


def test_a_job_written_in_a_form_the_edit_cannot_take_out_safely_is_left_and_reported(
    machine: Machine,
) -> None:
    inline = '[jobs]\nlate-job = { tool = "late-x", every = "5m" }\n'
    machine.cron_file.write_text(inline)
    said: list[str] = []
    assert uninstall(["late"], ["jobs"], machine, out=said.append) is False
    assert machine.cron_file.read_text() == inline
    assert said == [
        f"late: job late-job: failed: could not remove job late-job from {machine.cron_file} safely; "
        "remove its [jobs.late-job] table by hand"
    ]


def test_uninstalling_a_switched_on_feature_switches_it_off_first_and_a_needed_one_is_refused(
    machine: Machine, feature_tree: Tree
) -> None:
    assert uninstall(["kit"], ["skills"], machine, out=lambda _: None) is True
    assert choice(machine.tools_dir).states["kit"].on is False
    assert not (machine.home / ".claude" / "skills" / "kit-skill").exists()
    feature_tree(machine.tools_dir, "sls", "sls-x", starter=False)
    feature_tree(machine.tools_dir, "lark", "lark-x", starter=False, needs=["sls"])
    from shed.features import switch_on

    switch_on(["lark"], machine.tools_dir)
    with pytest.raises(UsageError, match="sls is needed by lark, which is on"):
        uninstall(["sls"], (), machine, out=lambda _: None)
    assert calls(machine) == []


def test_a_missing_agent_cli_is_skipped_and_a_failed_removal_fails_the_run_while_the_rest_still_goes(
    machine: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    (Path(machine.path) / "codex").unlink()
    monkeypatch.setenv("FAIL_ON", "--scope user tool-shed-late")
    said: list[str] = []
    assert uninstall(["late"], (), machine, out=said.append) is False
    assert said[:3] == [
        "late: MCP server tool-shed-late (Claude Code): failed: config is read-only",
        "late: MCP server tool-shed-late (Codex): skipped: codex is not on PATH",
        "late: skill late-skill: removed",
    ]
    assert not (machine.home / ".claude" / "skills" / "late-skill").exists()


def test_uninstall_refuses_an_unknown_piece_or_feature_and_never_touches_the_users_own_files(
    machine: Machine, features_list: Path
) -> None:
    with pytest.raises(UsageError) as piece:
        uninstall(["late"], ["notes"], machine, out=lambda _: None)
    assert str(piece.value) == 'Unknown piece "notes" (pieces: mcp, skills, hooks, jobs)'
    with pytest.raises(UsageError, match='Unknown feature "nope"'):
        uninstall(["nope"], (), machine, out=lambda _: None)
    features_list.write_text("on = [")
    with pytest.raises(ToolError, match="Can't read the features list"):
        uninstall(["late"], (), machine, out=lambda _: None)
    features_list.unlink()
    uninstall(["late"], ["mcp", "skills", "hooks", "jobs"], machine, out=lambda _: None)
    assert (machine.home / "Obsidian" / "note.md").read_text() == "mine"
    assert (machine.home / ".claude" / "skills" / "own-skill").is_dir()


def test_uninstalling_a_job_leaves_its_run_history_where_it_was(machine: Machine) -> None:
    latest = machine.state_dir / "runs" / "late-job" / "latest.json"
    latest.parent.mkdir(parents=True)
    latest.write_text('{"ok": true}')
    assert uninstall(["late"], ["jobs"], machine, out=lambda _: None) is True
    assert latest.read_text() == '{"ok": true}'


def test_a_job_written_with_dotted_keys_is_left_and_reported(machine: Machine) -> None:
    dotted = '[jobs]\nlate-job.tool = "late-x"\nlate-job.every = "5m"\n'
    machine.cron_file.write_text(dotted)
    said: list[str] = []
    assert uninstall(["late"], ["jobs"], machine, out=said.append) is False
    assert machine.cron_file.read_text() == dotted
    assert said == [
        f"late: job late-job: failed: could not remove job late-job from {machine.cron_file} safely; "
        "remove its [jobs.late-job] table by hand"
    ]


def test_uninstalling_the_only_job_in_the_cron_file_leaves_a_file_with_no_jobs(machine: Machine) -> None:
    machine.cron_file.write_text('# just one\n[jobs.late-job]\ntool = "late-x"\nevery = "5m"\n')
    said: list[str] = []
    assert uninstall(["late"], ["jobs"], machine, out=said.append) is True
    assert machine.cron_file.read_text() == "# just one\n" and said == ["late: job late-job: removed"]


def test_a_file_uninstall_cannot_read_is_a_failure_not_nothing_to_remove(machine: Machine) -> None:
    (machine.home / ".claude" / "settings.json").write_text("{ not json")
    machine.cron_file.write_text("[jobs\n")
    (machine.home / ".codex" / "config.toml").write_text("not = [toml")
    said: list[str] = []
    assert uninstall(["late"], ["mcp", "hooks", "jobs"], machine, out=said.append) is False
    assert "late: MCP server tool-shed-late (Claude Code): removed" in said
    assert any(line.startswith("late: mcp: failed: can't read `~/.codex/config.toml`") for line in said)
    assert any(line.startswith("late: hooks: failed: can't read `~/.claude/settings.json`") for line in said)
    assert any(line.startswith(f"late: jobs: failed: can't read `{machine.cron_file}`") for line in said)


def test_an_agent_removal_that_times_out_fails_that_piece_and_the_rest_still_go(
    machine: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = update.sh

    def hanging(cmd: str, args: Any = (), **kwargs: Any) -> Any:
        if cmd == "claude":
            raise ToolError("claude timed out after 60s")
        return real(cmd, args, **kwargs)  # the fake codex still runs and records its call

    monkeypatch.setattr(update, "sh", hanging)
    said: list[str] = []
    assert uninstall(["late"], (), machine, out=said.append) is False
    assert said[:3] == [
        "late: MCP server tool-shed-late (Claude Code): failed: claude timed out after 60s",
        "late: MCP server tool-shed-late (Codex): removed",
        "late: skill late-skill: removed",
    ]
