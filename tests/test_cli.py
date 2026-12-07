from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from shed import cli
from shed.registry import SHED_ROOT


@dataclass(frozen=True, slots=True)
class Run:
    code: int
    stdout: str
    stderr: str


def shed(*args: str, env: dict[str, str] | None = None) -> Run:
    proc = subprocess.run(
        [sys.executable, "-m", "shed.cli", *args],
        capture_output=True,
        text=True,
        cwd=SHED_ROOT,
        check=False,
        env={**os.environ, **env} if env else None,
    )
    return Run(proc.returncode, proc.stdout, proc.stderr)


def test_lists_tools_as_json_with_schemas() -> None:
    run = shed("list", "--json")
    assert run.code == 0
    tools = json.loads(run.stdout)
    names = [t["name"] for t in tools]
    assert {"api-call", "git-context", "log-watch"} <= set(names)  # git and dev are in the starter set
    assert not any(name.startswith("_") for name in names)
    git_context = next(t for t in tools if t["name"] == "git-context")
    assert "commits" in git_context["input"]["properties"] and git_context["group"] == "git"


def test_shows_help_for_a_tool() -> None:
    run = shed("help", "git-context")
    assert run.code == 0
    assert "--commits <int>" in run.stdout
    assert "default: 10" in run.stdout


def test_runs_a_tool_and_emits_compact_json() -> None:
    run = shed("git-context", "--commits", "1", "--json")
    assert run.code == 0, run.stderr
    assert len(run.stdout.strip().splitlines()) == 1
    assert "branch" in json.loads(run.stdout)


def test_exits_2_on_unknown_tool_and_bad_flags() -> None:
    assert shed("nope").code == 2
    bad = shed("git-context", "--commits", "many")
    assert bad.code == 2
    assert "invalid int value" in bad.stderr


def test_tool_failure_exits_1(tmp_path: str) -> None:
    run = shed("git-context", "--path", str(tmp_path))
    assert run.code == 1
    assert "not inside a git repository" in run.stderr


def test_version_flag_prints_the_shed_version() -> None:
    run = shed("--version")
    assert run.code == 0 and run.stdout.startswith("shed ") and len(run.stdout.split()) == 2


def test_list_and_help_show_each_tools_version() -> None:
    listing = shed("list")
    line = next(line for line in listing.stdout.splitlines() if line.startswith("git-context"))
    assert line.split()[:3] == ["git-context", "git", "0.1.0"]
    tools = json.loads(shed("list", "--json").stdout)
    assert next(t for t in tools if t["name"] == "git-context")["version"] == "0.1.0"
    assert shed("help", "git-context").stdout.startswith("shed git-context  (v0.1.0)")


class FakeDashboard:
    """The launchd agent and its dashboard as `shed start` sees them: /health answers and install_agent."""

    def __init__(self, up: bool, busy_polls: int = 0, permanent: bool = True) -> None:
        self.pid: int | None = 100 if up else None
        self.busy_polls, self.permanent, self.installs = busy_polls, permanent, 0
        self.job_running = False

    def health(self) -> dict[str, Any] | None:
        if self.pid is None:
            return None
        running = ["bdo-session"] if self.busy_polls > 0 else []
        self.busy_polls -= 1
        self.job_running = bool(running)
        return {"ok": True, "pid": self.pid, "running": running, "version": "0.2.0"}

    def install(self, port: int) -> tuple[Path, bool]:
        assert not self.job_running, "a running job was cut off"
        self.installs += 1
        self.pid = 200 + self.installs
        return Path("/x/com.tool-shed.cron.plist"), self.permanent


@pytest.fixture
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)


def use(monkeypatch: pytest.MonkeyPatch, fake: FakeDashboard, tunnels: list[str] | None = None) -> None:
    monkeypatch.setattr(cli, "_health", fake.health)
    monkeypatch.setattr(cli, "install_agent", fake.install)
    monkeypatch.setattr(cli, "_open_tunnels", lambda: tunnels or [])


def test_start_starts_the_agent_and_waits_for_the_dashboard(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], no_sleep: None
) -> None:
    fake = FakeDashboard(up=False)
    use(monkeypatch, fake)
    assert cli.main(["start"]) == 0
    out = capsys.readouterr()
    assert out.out == "Started the dashboard and scheduler (shed 0.2.0): http://127.0.0.1:8765\n"
    assert fake.installs == 1 and out.err == ""


def test_start_restarts_after_running_jobs_finish_and_names_the_tunnels_that_kept_running(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], no_sleep: None
) -> None:
    fake = FakeDashboard(up=True, busy_polls=3, permanent=False)
    use(monkeypatch, fake, tunnels=["finance"])
    assert cli.main(["start"]) == 0
    out = capsys.readouterr()
    assert out.out.splitlines() == [
        "Restarted the dashboard and scheduler (shed 0.2.0): http://127.0.0.1:8765",
        "Tunnels kept running through the restart: finance.",
    ]
    assert "waiting for bdo-session to finish" in out.err and "&& shed start" in out.err


def test_start_says_which_tunnels_did_not_come_back_and_which_are_on_after_a_cold_start(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], no_sleep: None
) -> None:
    use(monkeypatch, FakeDashboard(up=True))
    open_now = iter([["finance", "web"], ["finance"]])  # before the restart, then after it
    monkeypatch.setattr(cli, "_open_tunnels", lambda: next(open_now))
    assert cli.main(["start"]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [
        "Tunnels kept running through the restart: finance.",
        "Tunnels that did not come back: web. Start them again at http://127.0.0.1:8765/tunnels; "
        "each gets a new public URL.",
    ]

    use(monkeypatch, FakeDashboard(up=False), tunnels=["finance"])  # after a reboot: nothing was running
    assert cli.main(["start"]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [
        "Tunnels on: finance. Their public URLs are at http://127.0.0.1:8765/tunnels."
    ]


def test_uninstalling_the_agent_stops_the_tunnels_it_left_running(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "uninstall_agent", lambda: True)
    monkeypatch.setattr(cli, "_stop_tunnels", lambda: ["finance"])
    assert cli.main(["cron", "uninstall"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Removed the launchd agent.",
        "Stopped the tunnels it left running: finance.",
    ]


def test_start_fails_when_the_dashboard_never_answers_and_rejects_arguments(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], no_sleep: None
) -> None:
    fake = FakeDashboard(up=False)
    use(monkeypatch, fake)
    # Registered, but the dashboard never answers.
    monkeypatch.setattr(cli, "install_agent", lambda port: (Path("/x.plist"), True))
    monkeypatch.setattr(cli, "DASHBOARD_START_S", 0.01)
    assert cli.main(["start"]) == 1
    assert "did not answer" in capsys.readouterr().err
    use(monkeypatch, fake)
    assert cli.main(["start", "--now"]) == 2


def test_features_lists_every_feature_with_its_state_and_says_when_the_starter_set_applies(
    tmp_path: Path,
) -> None:
    run = shed("features", env={"HOME": str(tmp_path)})
    assert run.code == 0, run.stderr
    lines = run.stdout.splitlines()
    assert lines[0] == "No choice saved yet: the starter set is on."
    rows = {line.split()[0]: line for line in lines[1:] if line}
    assert sorted(rows) == [
        "agents",
        "autorunner",
        "database",
        "dev",
        "git",
        "lark",
        "meegle",
        "research",
        "sls",
        "vault",
    ]
    assert rows["git"].split()[1:4] == ["on", "3", "tools"]
    assert rows["git"].endswith("History and branch diffs for the repo you are in, and version bumps")
    assert rows["lark"].split()[1:4] == ["off", "10", "tools"]


def test_features_on_and_off_change_this_machines_list_and_say_what_is_on(
    features_list: Path, tmp_path: Path
) -> None:
    home = {"HOME": str(tmp_path)}
    on = shed("features", "on", "lark", env=home)
    assert on.code == 0, on.stderr
    assert "On: agents, database, dev, git, lark, research, sls, vault" in on.stdout.splitlines()
    assert "Off: autorunner, meegle" in on.stdout.splitlines()
    assert (
        'on = ["agents", "database", "dev", "git", "lark", "research", "vault"]' in features_list.read_text()
    )
    assert "on, needed by lark" in next(
        line for line in shed("features", env=home).stdout.splitlines() if line.startswith("sls ")
    )
    off = shed("features", "off", "lark", env=home)
    assert off.code == 0 and "sls is off too: nothing else needs it." in off.stdout.splitlines()


def test_features_refuses_an_unknown_feature_and_a_list_it_cannot_read(
    features_list: Path, tmp_path: Path
) -> None:
    home = {"HOME": str(tmp_path)}
    unknown = shed("features", "on", "nope", env=home)
    assert unknown.code == 2 and 'Unknown feature "nope" (features: agents, autorunner, ' in unknown.stderr
    assert (
        shed("features", "on", env=home).code == 2 and shed("features", "sideways", "git", env=home).code == 2
    )
    features_list.write_text("on = [", encoding="utf-8")
    broken = shed("features", "off", "git", env=home)
    assert (
        broken.code == 1
        and f"Can't read the features list {features_list}: it is not valid TOML" in broken.stderr
    )
    listed = shed("features", env=home)
    assert listed.code == 0 and "the starter set is on until it is fixed" in listed.stdout


def test_a_switched_off_features_tools_leave_the_list_and_refuse_to_run(features_list: Path) -> None:
    features_list.write_text('on = ["git"]\n', encoding="utf-8")
    listed = json.loads(shed("list", "--json").stdout)
    assert {tool["group"] for tool in listed} == {"git"}
    assert "api-call" not in shed("list").stdout
    message = (
        "api-call is in the dev feature, which is off on this machine. "
        "Switch it on with `shed features on dev`."
    )
    refused = shed("api-call", "--url", "http://localhost")
    assert refused.code == 2 and refused.stderr.strip() == f"error: {message}"
    helped = shed("help", "api-call")
    assert helped.code == 2 and helped.stderr.strip() == f"error: {message}"


AGENT = """#!/bin/sh
echo "$(basename "$0") $*" >> "$CALLS"
if [ -n "$FAIL_ON" ]; then
  case "$*" in *"$FAIL_ON"*) echo "config is read-only" >&2; exit 1;; esac
fi
"""


def fake_agents(tmp_path: Path, **servers: str) -> dict[str, str]:
    """A home whose Claude Code config registers `servers` (name=group), and recording agent CLIs."""
    bin_dir, home = tmp_path / "bin", tmp_path / "home"
    bin_dir.mkdir()
    home.mkdir(exist_ok=True)
    for agent in ("claude", "codex"):
        (bin_dir / agent).write_text(AGENT)
        (bin_dir / agent).chmod(0o755)
    line = {
        name.replace("_", "-"): {"command": "shed", "args": ["mcp", "--group", g]}
        for name, g in servers.items()
    }
    (home / ".claude.json").write_text(json.dumps({"mcpServers": line}))
    return {
        "HOME": str(home),
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "CALLS": str(tmp_path / "calls"),
    }


def test_features_on_says_what_still_needs_registering_and_off_says_what_stays_installed(
    tmp_path: Path,
) -> None:
    on = shed("features", "on", "lark", env=fake_agents(tmp_path))
    assert (
        "Run `shed update` so Claude Code and Codex pick this up, then `shed start`."
        in on.stdout.splitlines()
    )
    (tmp_path / "bin").rename(tmp_path / "bin-old")
    env = fake_agents(tmp_path, tool_shed_lark="lark")
    off = shed("features", "off", "lark", env=env)
    assert "lark is still installed (MCP server). `shed features uninstall lark` removes it." in off.stdout
    listed = shed("features", env=env).stdout.splitlines()
    assert next(line for line in listed if line.startswith("lark ")).split()[1:4] == [
        "off,",
        "still",
        "installed",
    ]


def test_features_uninstall_removes_what_a_feature_set_up_and_exits_1_when_a_piece_fails(
    tmp_path: Path,
) -> None:
    env = fake_agents(tmp_path, tool_shed_lark="lark")
    run = shed("features", "uninstall", "lark", env=env)
    assert run.code == 0, run.stderr
    assert "lark: MCP server tool-shed-lark (Claude Code): removed" in run.stdout.splitlines()
    assert "lark: skills: not there" in run.stdout.splitlines()
    assert (tmp_path / "calls").read_text().splitlines() == ["claude mcp remove --scope user tool-shed-lark"]
    failing = shed("features", "uninstall", "lark", env={**env, "FAIL_ON": "tool-shed-lark"})
    assert (
        failing.code == 1
        and "lark: MCP server tool-shed-lark (Claude Code): failed: config is read-only" in failing.stdout
    )
    bad = shed("features", "uninstall", "lark", "--remove", "notes", env=env)
    assert bad.code == 2 and 'Unknown piece "notes" (pieces: mcp, skills, hooks, jobs)' in bad.stderr
    assert shed("features", "uninstall", env=env).code == 2


def test_features_off_removes_a_listed_name_that_is_not_a_feature(
    tmp_path: Path, features_list: Path
) -> None:
    features_list.write_text('on = ["git", "gone"]\n')
    run = shed("features", "off", "gone", env={"HOME": str(tmp_path)})
    assert run.code == 0, run.stderr
    assert "gone" not in features_list.read_text()


def test_features_off_says_what_stays_installed_for_a_feature_that_went_off_with_another(
    tmp_path: Path,
) -> None:
    env = fake_agents(tmp_path, tool_shed_sls="sls")
    shed("features", "on", "lark", env=env)
    off = shed("features", "off", "lark", env=env)
    assert "sls is off too: nothing else needs it." in off.stdout.splitlines()
    assert "sls is still installed (MCP server). `shed features uninstall sls` removes it." in off.stdout


def test_features_does_not_say_no_list_is_saved_when_the_list_cannot_be_read(
    tmp_path: Path, features_list: Path
) -> None:
    features_list.write_text("on = [")
    lines = shed("features", env={"HOME": str(tmp_path)}).stdout.splitlines()
    assert lines[0] != "No choice saved yet: the starter set is on."
    assert any("can't be read" in line for line in lines)


def test_features_off_says_what_stays_installed_for_a_named_feature_that_was_already_off(
    tmp_path: Path, features_list: Path
) -> None:
    features_list.write_text('on = ["git"]\n')
    off = shed("features", "off", "meegle", env=fake_agents(tmp_path, tool_shed_meegle="meegle"))
    assert off.code == 0, off.stderr
    assert (
        "meegle is still installed (MCP server). `shed features uninstall meegle` removes it." in off.stdout
    )
