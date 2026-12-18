"""The setup report, built against a fake machine in a temp folder, and the This machine tab of Settings."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from shed import SetupRow, SetupSection, SetupState, setup_button, setup_report
from shed.lib.setup_rows import tilde
from shed.setup_report import Machine, setup_sections
from shed.ui import UIServer


def fake_machine(tmp_path: Path, **changes: object) -> Machine:
    """A machine with nothing installed: an empty home, an empty PATH folder, no tools."""
    for name in ("home", "bin", "repo", "tools", "skills", "state"):
        (tmp_path / name).mkdir(exist_ok=True)
    machine = Machine(
        home=tmp_path / "home",
        path=str(tmp_path / "bin"),
        shed_root=tmp_path / "repo",
        tools_dir=tmp_path / "tools",
        skills_dir=tmp_path / "skills",
        state_dir=tmp_path / "state",
        cron_file=tmp_path / "cron.toml",
        platform="darwin",
        env={},
    )
    return replace(machine, **changes)  # type: ignore[arg-type]


def section(sections: list[SetupSection], title: str) -> SetupSection:
    return next(s for s in sections if s.title == title)


def row(sections: list[SetupSection], title: str, name: str) -> SetupRow:
    return next(r for r in section(sections, title).rows if r.name == name)


def command(folder: Path, name: str) -> Path:
    """An executable file named like a command, in a folder on the fake PATH."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text("#!/bin/sh\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def test_the_global_shed_shows_installed_with_its_path_from_the_home_folder_as_tilde(tmp_path: Path) -> None:
    machine = fake_machine(tmp_path)
    local_bin = machine.home / ".local" / "bin"
    command(local_bin, "shed")
    found = row(setup_sections(replace(machine, path=str(local_bin))), "Shed", "Global shed")
    assert (found.state, found.label, found.fix) == ("ok", "installed", "")
    assert found.cells["detail"] == "`~/.local/bin/shed`"


def test_missing_uv_is_fixed_with_homebrew_when_it_is_there_else_with_the_install_script(
    tmp_path: Path,
) -> None:
    machine = fake_machine(tmp_path)
    no_brew = row(setup_sections(machine), "Shed", "uv")
    assert (no_brew.state, no_brew.fix) == ("missing", "curl -LsSf https://astral.sh/uv/install.sh | sh")
    command(tmp_path / "bin", "brew")
    with_brew = row(setup_sections(machine), "Shed", "uv")
    assert (with_brew.state, with_brew.fix) == ("missing", "brew install uv")
    command(tmp_path / "bin", "uv")
    installed = row(setup_sections(machine), "Shed", "uv")
    assert (installed.state, installed.label, installed.fix) == ("ok", "installed", "")


def test_missing_cloudflared_names_brew_or_cloudflares_page_and_installed_says_what_it_is_for(
    tmp_path: Path,
) -> None:
    machine = fake_machine(tmp_path)
    no_brew = row(setup_sections(machine), "Shed", "cloudflared")
    assert (no_brew.state, no_brew.fix) == ("missing", "")
    assert "https://developers.cloudflare.com/" in no_brew.cells["detail"]
    command(tmp_path / "bin", "brew")
    assert row(setup_sections(machine), "Shed", "cloudflared").fix == "brew install cloudflared"
    command(tmp_path / "bin", "cloudflared")
    installed = row(setup_sections(machine), "Shed", "cloudflared")
    assert (installed.state, installed.label) == ("ok", "installed")
    assert installed.cells["detail"].endswith("for the Tunnels page")


SECTION_SETUP = """
from shed import SetupRow, SetupSection

def sections():
    piece = SetupRow("Piece", "ok", "set up", {{"detail": "x"}})
    return [SetupSection("{title}", "a note", ("detail",), [piece])]
"""


Tree = Callable[..., Path]
WithSetup = Callable[[Path, str, str], None]
WithAgents = Callable[[Path, Mapping[str, object], str], Machine]


@pytest.fixture
def tool_with_setup(feature_tree: Tree) -> WithSetup:
    """Adds tools/<feature>/<tool> whose setup.py holds `setup`: tool_with_setup(tools, "kit/x", setup)."""

    def build(tools_dir: Path, folder: str, setup: str) -> None:
        feature, _, tool = folder.partition("/")
        path = feature_tree(tools_dir, feature) / tool
        path.mkdir()
        (path / "tool.py").write_text("", encoding="utf-8")
        (path / "setup.py").write_text(setup, encoding="utf-8")

    return build


def test_sections_tools_add_follow_shed_in_feature_order(tmp_path: Path, tool_with_setup: WithSetup) -> None:
    machine = fake_machine(tmp_path)
    tool_with_setup(machine.tools_dir, "zeta/zeta-kit", SECTION_SETUP.format(title="Zeta"))
    tool_with_setup(machine.tools_dir, "alpha/alpha-kit", SECTION_SETUP.format(title="Alpha"))
    sections = setup_sections(machine)
    assert [s.title for s in sections] == ["Shed", "Alpha", "Zeta"]
    assert row(sections, "Zeta", "Piece").label == "set up"


def test_a_setup_py_that_raises_or_cannot_import_is_one_failed_row_and_the_rest_still_show(
    tmp_path: Path, tool_with_setup: WithSetup
) -> None:
    machine = fake_machine(tmp_path)
    tool_with_setup(
        machine.tools_dir, "kit/broken-kit", "def sections():\n    raise RuntimeError('no vault')\n"
    )
    tool_with_setup(machine.tools_dir, "kit/typo-kit", "import not_a_module_anywhere\n")
    tool_with_setup(machine.tools_dir, "kit/good-kit", SECTION_SETUP.format(title="Good"))
    tool_with_setup(
        machine.tools_dir, "kit/odd-kit", SECTION_SETUP.format(title="Odd").replace('"ok"', '"great"')
    )
    sections = setup_sections(machine)
    assert [s.title for s in sections] == ["Shed", "broken-kit", "Good", "odd-kit", "typo-kit"]
    assert (
        row(sections, "odd-kit", "setup.py").cells["detail"].startswith("ValueError: sections() must return")
    )
    broken = row(sections, "broken-kit", "setup.py")
    assert (broken.state, broken.label, broken.cells["detail"]) == (
        "attention",
        "failed",
        "RuntimeError: no vault",
    )
    typo = row(sections, "typo-kit", "setup.py")
    assert (typo.state, typo.label) == ("attention", "failed")
    assert typo.cells["detail"].startswith("ModuleNotFoundError: No module named 'not_a_module_anywhere'")


CHOWN_FIX = "sudo chown $(whoami) ~/Library/LaunchAgents && shed start"


def test_the_dashboard_agent_is_set_up_only_when_launchd_loads_it_at_login(tmp_path: Path) -> None:
    machine = fake_machine(tmp_path)
    none = row(setup_sections(machine), "Shed", "Dashboard agent")
    assert (none.state, none.label, none.fix) == ("missing", "not installed", "shed start")

    fallback = machine.state_dir / "com.tool-shed.cron.plist"
    fallback.write_text("<plist/>", encoding="utf-8")
    temporary = row(setup_sections(machine), "Shed", "Dashboard agent")
    assert (temporary.state, temporary.label, temporary.fix) == ("attention", "not permanent", CHOWN_FIX)
    assert "will not start again after a reboot" in temporary.cells["detail"]

    fallback.unlink()
    permanent = machine.home / "Library" / "LaunchAgents" / "com.tool-shed.cron.plist"
    permanent.parent.mkdir(parents=True)
    permanent.write_text("<plist/>", encoding="utf-8")
    loaded = row(setup_sections(machine), "Shed", "Dashboard agent")
    assert (loaded.state, loaded.label, loaded.fix) == ("ok", "installed", "")
    assert loaded.cells["detail"] == "`~/Library/LaunchAgents/com.tool-shed.cron.plist`"

    elsewhere = row(setup_sections(replace(machine, platform="linux")), "Shed", "Dashboard agent")
    assert (elsewhere.state, elsewhere.label) == ("absent", "not here")


def test_building_the_report_starts_no_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the Setup report must not start a process")

    monkeypatch.setattr(subprocess, "Popen", refuse)
    machine = fake_machine(tmp_path)
    command(tmp_path / "bin", "brew")
    assert section(setup_sections(machine), "Shed").rows


def test_an_agent_without_its_home_folder_is_not_here_and_neither_are_its_mcp_skills_or_hooks(
    tmp_path: Path,
) -> None:
    machine = fake_machine(tmp_path)
    (machine.home / ".claude").mkdir()
    sections = setup_sections(machine)
    claude = row(sections, "Shed", "Claude Code")
    assert (claude.state, claude.label, claude.cells["detail"]) == ("ok", "found", "`~/.claude`")
    for name in ("Codex", "MCP servers in Codex"):
        assert (row(sections, "Shed", name).state, row(sections, "Shed", name).label) == (
            "absent",
            "not here",
        )
    bare = setup_sections(replace(machine, home=tmp_path / "bare"))
    for name in ("Claude Code", "MCP servers in Claude Code", "Skills in Claude Code", "Agent event hooks"):
        assert row(bare, "Shed", name).state == "absent", name


def server(group: str) -> dict[str, object]:
    return {"type": "stdio", "command": "shed", "args": ["mcp", "--group", group], "env": {}}


@pytest.fixture
def with_agents(feature_tree: Tree) -> WithAgents:
    """Builds a machine with one tool in a kit feature (the shed registers tool-shed-kit and tool-shed-jobs)
    and both agents holding the given configs: with_agents(tmp_path, claude_json, codex_toml)."""

    def build(tmp_path: Path, claude: Mapping[str, object], codex: str) -> Machine:
        machine = fake_machine(tmp_path)
        (feature_tree(machine.tools_dir, "kit") / "echo-kit").mkdir()
        (machine.tools_dir / "kit" / "echo-kit" / "tool.py").write_text("", encoding="utf-8")
        (machine.home / ".claude").mkdir()
        (machine.home / ".codex").mkdir()
        (machine.home / ".claude.json").write_text(json.dumps(claude), encoding="utf-8")
        (machine.home / ".codex" / "config.toml").write_text(codex, encoding="utf-8")
        return machine

    return build


CODEX_BOTH = """
[mcp_servers.tool-shed-kit]
command = "shed"
args = ["mcp", "--group", "kit"]

[mcp_servers.tool-shed-jobs]
command = "shed"
args = ["mcp", "--group", "jobs"]
"""


def test_mcp_servers_registered_as_shed_update_would_are_set_up_in_both_agents(
    tmp_path: Path, with_agents: WithAgents
) -> None:
    claude = {
        "mcpServers": {"tool-shed-kit": server("kit"), "tool-shed-jobs": server("jobs"), "other": server("x")}
    }
    sections = setup_sections(with_agents(tmp_path, claude, CODEX_BOTH))
    in_claude = row(sections, "Shed", "MCP servers in Claude Code")
    assert (in_claude.state, in_claude.label) == ("ok", "2 of 2")
    assert in_claude.cells["detail"] == "tool-shed-kit, tool-shed-jobs in `~/.claude.json`"
    assert row(sections, "Shed", "MCP servers in Codex").label == "2 of 2"


def test_a_missing_mcp_server_is_missing_and_one_running_something_else_needs_attention(
    tmp_path: Path, with_agents: WithAgents
) -> None:
    claude = {"mcpServers": {"tool-shed-kit": server("kit")}}
    codex = CODEX_BOTH.replace('"jobs"]', '"kit"]')
    sections = setup_sections(with_agents(tmp_path, claude, codex))
    in_claude = row(sections, "Shed", "MCP servers in Claude Code")
    assert (in_claude.state, in_claude.label, in_claude.fix) == ("missing", "1 of 2", "shed update")
    assert in_claude.cells["detail"] == "not registered: tool-shed-jobs"
    in_codex = row(sections, "Shed", "MCP servers in Codex")
    assert (in_codex.state, in_codex.label, in_codex.fix) == ("attention", "1 of 2", "shed update")
    assert in_codex.cells["detail"] == "runs something else: tool-shed-jobs"


def test_a_leftover_shed_server_needs_attention_and_its_fix_is_the_agents_remove_command(
    tmp_path: Path, with_agents: WithAgents
) -> None:
    claude = {
        "mcpServers": {"tool-shed-kit": server("kit"), "tool-shed-jobs": server("jobs"), "tool-shed-old": {}}
    }
    codex = CODEX_BOTH + '\n[mcp_servers.tool-shed-old]\ncommand = "shed"\n'
    sections = setup_sections(with_agents(tmp_path, claude, codex))
    in_claude = row(sections, "Shed", "MCP servers in Claude Code")
    assert (in_claude.state, in_claude.label) == ("attention", "2 of 2")
    assert in_claude.fix == "claude mcp remove --scope user tool-shed-old"
    assert in_claude.cells["detail"] == "left over: tool-shed-old"
    assert row(sections, "Shed", "MCP servers in Codex").fix == "codex mcp remove tool-shed-old"


def test_an_unreadable_agent_config_needs_attention_with_the_reason_and_the_other_rows_still_build(
    tmp_path: Path, with_agents: WithAgents
) -> None:
    machine = with_agents(tmp_path, {}, "this is = not [toml")
    (machine.home / ".claude.json").write_text("{not json", encoding="utf-8")
    (machine.home / ".claude" / "settings.json").write_text("[1, 2]", encoding="utf-8")
    sections = setup_sections(machine)
    for name in ("MCP servers in Claude Code", "MCP servers in Codex", "Agent event hooks"):
        found = row(sections, "Shed", name)
        assert (found.state, found.label) == ("attention", "could not tell"), name
    assert (
        row(sections, "Shed", "MCP servers in Claude Code").cells["detail"].startswith("`~/.claude.json`: ")
    )
    assert row(sections, "Shed", "Agent event hooks").cells["detail"].endswith("it is not a JSON object")
    assert row(sections, "Shed", "Dashboard agent").state == "missing"


def test_no_token_or_secret_from_the_agents_config_reaches_any_row(
    tmp_path: Path, with_agents: WithAgents
) -> None:
    secret = "sk-ant-oat01-do-not-show"
    claude = {
        "oauthAccount": {"accessToken": secret},
        "mcpServers": {
            "tool-shed-kit": {**server("kit"), "env": {"API_KEY": secret}},
            "tool-shed-jobs": server("jobs"),
        },
    }
    codex = CODEX_BOTH + f'\n[mcp_servers.tool-shed-kit.env]\nAPI_KEY = "{secret}"\n'
    shown = repr(setup_sections(with_agents(tmp_path, claude, codex)))
    assert secret not in shown


def skill(folder: Path) -> Path:
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(f"---\nname: {folder.name}\ndescription: Use when testing.\n---\n")
    return folder


def test_skills_not_linked_are_missing_and_something_else_in_the_way_needs_attention(
    tmp_path: Path, feature_tree: Tree
) -> None:
    machine = fake_machine(tmp_path)
    feature_tree(machine.tools_dir, "kit")
    feature_tree(machine.tools_dir, "box")
    alpha, beta = skill(machine.skills_dir / "kit" / "alpha"), skill(machine.skills_dir / "box" / "beta")
    linked = machine.home / ".claude" / "skills"
    linked.mkdir(parents=True)
    (linked / "alpha").symlink_to(alpha, target_is_directory=True)
    one = row(setup_sections(machine), "Shed", "Skills in Claude Code")
    assert (one.state, one.label, one.fix, one.cells["detail"]) == (
        "missing",
        "1 of 2",
        "shed update",
        "not linked: beta",
    )
    (linked / "beta").symlink_to(beta, target_is_directory=True)
    both = row(setup_sections(machine), "Shed", "Skills in Claude Code")
    assert (both.state, both.label, both.cells["detail"]) == ("ok", "2 of 2", "linked in `~/.claude/skills`")
    (linked / "alpha").unlink()
    (linked / "alpha").mkdir()
    blocked = row(setup_sections(machine), "Shed", "Skills in Claude Code")
    assert (blocked.state, blocked.label, blocked.fix) == ("attention", "1 of 2", "")
    assert blocked.cells["detail"] == "something else is at `~/.claude/skills/alpha`"


def test_event_hooks_are_current_only_when_settings_hold_what_shed_update_would_write(
    tmp_path: Path, feature_tree: Tree
) -> None:
    machine = fake_machine(tmp_path)
    settings = machine.home / ".claude" / "settings.json"
    settings.parent.mkdir()
    nothing_needed = row(setup_sections(machine), "Shed", "Agent event hooks")
    assert (nothing_needed.state, nothing_needed.label) == ("ok", "current")
    assert nothing_needed.cells["detail"].startswith("none needed")

    watcher = feature_tree(machine.tools_dir, "kit") / "watcher"
    watcher.mkdir()
    (watcher / "tool.py").write_text("TOOL = None\nEVENT_HOOKS = ('Stop',)\n", encoding="utf-8")
    machine.cron_file.write_text('[jobs.watch]\ntool = "watcher"\nevery = "5m"\n', encoding="utf-8")
    stale = row(setup_sections(machine), "Shed", "Agent event hooks")
    assert (stale.state, stale.label, stale.fix) == ("attention", "out of date", "shed update")

    hook = {"type": "http", "url": "http://127.0.0.1:8765/events/watcher", "timeout": 2}
    settings.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [hook]}]}}), encoding="utf-8")
    current = row(setup_sections(machine), "Shed", "Agent event hooks")
    assert (current.state, current.label) == ("ok", "current")
    assert current.cells["detail"] == "1 event posts to the dashboard, in `~/.claude/settings.json`"

    machine.cron_file.write_text("[jobs\n", encoding="utf-8")
    unreadable = row(setup_sections(machine), "Shed", "Agent event hooks")
    assert (unreadable.state, unreadable.label) == ("attention", "could not tell")


def playwright(env_root: Path, revisions: dict[str, int] | None = None, text: str | None = None) -> Path:
    """The browsers list a Playwright install in this environment ships; gives back its folder."""
    package = env_root / "lib" / "python3.12" / "site-packages" / "playwright" / "driver" / "package"
    package.mkdir(parents=True)
    browsers = [{"name": n, "revision": str(r)} for n, r in (revisions or {}).items()]
    (package / "browsers.json").write_text(text or json.dumps({"browsers": browsers}), encoding="utf-8")
    return package


def global_shed_env(machine: Machine) -> tuple[Machine, Path]:
    """A global shed the way uv installs it: ~/.local/bin/shed links into the tool's own environment."""
    env_root = machine.home / ".local" / "share" / "uv" / "tools" / "tool-shed"
    local_bin = machine.home / ".local" / "bin"
    local_bin.mkdir(parents=True)
    (local_bin / "shed").symlink_to(command(env_root / "bin", "shed"))
    return replace(machine, path=str(local_bin)), env_root


def browser(cache: Path, *folders: str) -> None:
    for folder in folders:
        (cache / folder).mkdir(parents=True)


def test_chromium_is_installed_when_each_playwrights_revision_and_its_headless_shell_are_in_the_cache(
    tmp_path: Path,
) -> None:
    machine, env_root = global_shed_env(fake_machine(tmp_path))
    playwright(env_root, {"chromium": 1255, "chromium-headless-shell": 1255, "firefox": 1500})
    playwright(machine.shed_root / ".venv", {"chromium": 1248, "chromium-headless-shell": 1248})
    cache = machine.home / "Library" / "Caches" / "ms-playwright"
    browser(cache, "chromium-1255", "chromium_headless_shell-1255", "chromium-1248")
    sections = setup_sections(machine)
    global_row = row(sections, "Shed", "Chromium, global shed")
    assert (global_row.state, global_row.label) == ("ok", "installed")
    assert global_row.cells["detail"].startswith("chromium-1255")
    venv = row(sections, "Shed", "Chromium, repo venv")
    assert (venv.state, venv.label, venv.fix) == ("missing", "missing", "shed update")
    assert venv.cells["detail"] == "chromium_headless_shell-1248 is not in `~/Library/Caches/ms-playwright`"


def test_chromium_follows_playwright_browsers_path_including_zero_for_the_package_folder(
    tmp_path: Path,
) -> None:
    machine = fake_machine(tmp_path)
    package = playwright(machine.shed_root / ".venv", {"chromium": 1248})
    elsewhere = tmp_path / "browsers"
    browser(elsewhere, "chromium-1248")
    moved = row(
        setup_sections(replace(machine, env={"PLAYWRIGHT_BROWSERS_PATH": str(elsewhere)})),
        "Shed",
        "Chromium, repo venv",
    )
    assert moved.state == "ok"
    browser(package / ".local-browsers", "chromium-1248")
    local = row(
        setup_sections(replace(machine, env={"PLAYWRIGHT_BROWSERS_PATH": "0"})), "Shed", "Chromium, repo venv"
    )
    assert local.state == "ok"
    linux = replace(machine, platform="linux", env={"XDG_CACHE_HOME": str(tmp_path / "xdg")})
    browser(tmp_path / "xdg" / "ms-playwright", "chromium-1248")
    assert row(setup_sections(linux), "Shed", "Chromium, repo venv").state == "ok"


def test_chromium_is_not_here_without_playwright_and_unknown_when_its_browsers_list_is_unreadable(
    tmp_path: Path,
) -> None:
    machine = fake_machine(tmp_path)
    sections = setup_sections(machine)
    for name in ("Chromium, global shed", "Chromium, repo venv"):
        assert (row(sections, "Shed", name).state, row(sections, "Shed", name).label) == (
            "absent",
            "not here",
        )
    playwright(machine.shed_root / ".venv", text="{not json")
    broken = row(setup_sections(machine), "Shed", "Chromium, repo venv")
    assert (broken.state, broken.label) == ("attention", "could not tell")


def test_a_fully_set_up_machine_shows_every_shed_row_set_up(tmp_path: Path, with_agents: WithAgents) -> None:
    claude = {"mcpServers": {"tool-shed-kit": server("kit"), "tool-shed-jobs": server("jobs")}}
    machine, env_root = global_shed_env(with_agents(tmp_path, claude, CODEX_BOTH))
    for name in ("uv", "cloudflared", "brew"):
        command(Path(machine.path), name)
    playwright(env_root, {"chromium": 1255})
    playwright(machine.shed_root / ".venv", {"chromium": 1248})
    browser(machine.home / "Library" / "Caches" / "ms-playwright", "chromium-1255", "chromium-1248")
    plist = machine.home / "Library" / "LaunchAgents" / "com.tool-shed.cron.plist"
    plist.parent.mkdir(parents=True)
    plist.write_text("<plist/>", encoding="utf-8")
    rows = section(setup_sections(machine), "Shed").rows
    assert [(r.name, r.state, r.label) for r in rows] == [
        ("Global shed", "ok", "installed"),
        ("uv", "ok", "installed"),
        ("Chromium, global shed", "ok", "installed"),
        ("Chromium, repo venv", "ok", "installed"),
        ("cloudflared", "ok", "installed"),
        ("Claude Code", "ok", "found"),
        ("Codex", "ok", "found"),
        ("MCP servers in Claude Code", "ok", "2 of 2"),
        ("MCP servers in Codex", "ok", "2 of 2"),
        ("Skills in Claude Code", "ok", "0 of 0"),
        ("Agent event hooks", "ok", "current"),
        ("Dashboard agent", "ok", "installed"),
    ]
    assert all(r.fix == "" for r in rows)


def test_a_machine_without_the_global_shed_shows_it_missing(
    tmp_path: Path,
) -> None:
    found = row(setup_sections(fake_machine(tmp_path)), "Shed", "Global shed")
    assert (found.state, found.label, found.fix) == ("missing", "missing", "uv run shed update")


# --- GET /settings/machine on a test dashboard -----------------------------------------------------------

FORWARDED = ("Forwarded", "X-Forwarded-For", "X-Forwarded-Host", "X-Real-Ip", "Cf-Connecting-Ip", "Cf-Ray")


@pytest.fixture
def dashboard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[UIServer]:
    """A dashboard whose This machine tab looks at a fake home and an empty PATH folder."""
    (tmp_path / "tools").mkdir()
    (tmp_path / "bin").mkdir()
    git = shutil.which("git")
    assert git, "the dashboard reads its version from git"
    (tmp_path / "git").mkdir()
    (tmp_path / "git" / "git").symlink_to(git)  # git alone, so no other real command leaks into the PATH
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path / "bin"), str(tmp_path / "git")]))
    srv = UIServer(
        ("127.0.0.1", 0),
        cron_file=tmp_path / "cron.toml",
        state_dir=tmp_path / "state",
        tools_dir=tmp_path / "tools",
        home=tmp_path / "home",
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.stop()


def fetch(url: str, *, method: str = "GET", **headers: str) -> tuple[int, dict[str, Any], dict[str, str]]:
    """A page's `/api/ui` answer, or an action posted there: (status, the answer as JSON, headers)."""
    parts = urllib.parse.urlsplit(url)
    query = f"?{parts.query}" if parts.query else ""
    req = urllib.request.Request(
        f"{parts.scheme}://{parts.netloc}/api/ui{parts.path}{query}",
        method=method,
        data=b"" if method == "POST" else None,
    )
    for name, value in headers.items():
        req.add_header(name.replace("_", "-"), value)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read()), dict(resp.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read()), dict(exc.headers)


def setup_rows(dashboard: UIServer) -> dict[str, dict[str, Any]]:
    """Every row of every section on the This machine tab, by name."""
    sections = fetch(f"{dashboard.url()}/settings/machine")[1]["data"]["sections"]
    return {row["name"]: row for section in sections for row in section["rows"]}


def given(monkeypatch: pytest.MonkeyPatch, *sections: SetupSection) -> None:
    """Make the This machine tab show these sections, to check how the page renders them."""
    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: list(sections))


def piece(name: str, state: SetupState, label: str, detail: str = "x", fix: str = "") -> SetupRow:
    return SetupRow(name, state, label, {"detail": detail}, fix)


def test_the_setup_tab_shows_each_section_with_pills_and_copyable_fixes_and_cannot_be_framed(
    dashboard: UIServer,
) -> None:
    status, answer, _ = fetch(f"{dashboard.url()}/settings/machine")
    assert status == 200 and answer["data"]["sections"][0]["title"] == "Shed"
    rows = setup_rows(dashboard)
    assert rows["Global shed"]["state"] == "missing"
    assert "shed update" in {row["fix"] for row in rows.values()}
    with urllib.request.urlopen(f"{dashboard.url()}/settings/machine", timeout=5) as resp:
        assert resp.headers["X-Frame-Options"] == "DENY"


@pytest.mark.parametrize(
    ("states", "strip"),
    [
        (["ok", "absent"], ("ok", "Everything is set up", ["2 of 2 checks pass"])),
        (["ok", "attention"], ("warn", "1 thing needs attention", ["1 of 2 checks pass"])),
        (
            ["missing", "missing", "attention", "ok"],
            ("fail", "2 things are missing", ["1 needs attention", "1 of 4 checks pass"]),
        ),
    ],
)
def test_the_strip_says_what_is_missing_or_needs_attention_before_how_many_checks_pass(
    dashboard: UIServer,
    monkeypatch: pytest.MonkeyPatch,
    states: list[SetupState],
    strip: tuple[str, str, list[str]],
) -> None:
    rows = [piece(f"piece {i}", state, state) for i, state in enumerate(states)]
    given(
        monkeypatch,
        SetupSection("Shed", "note", ("detail",), rows[:1]),
        SetupSection("Vault", "note", ("detail",), rows[1:]),
    )
    shown = fetch(f"{dashboard.url()}/settings/machine")[1]["strip"]
    assert (shown["state"], shown["headline"], shown["stats"][:-1]) == strip
    assert shown["stats"][-1].startswith("checked ")


@pytest.mark.parametrize("header", FORWARDED)
def test_the_setup_tab_through_a_tunnel_or_proxy_is_refused(dashboard: UIServer, header: str) -> None:
    status, answer, _ = fetch(f"{dashboard.url()}/settings/machine", **{header: "203.0.113.9"})
    port = dashboard.server_address[1]
    assert status == 403
    why = f"This page shows how this machine is set up, so it only answers this machine. Open it at http://localhost:{port}/settings/machine."
    assert answer["error"] == why


def test_the_setup_tab_addressed_to_another_host_is_refused_and_takes_no_post(dashboard: UIServer) -> None:
    assert fetch(f"{dashboard.url()}/settings/machine", Host="attacker.example")[0] == 403
    assert fetch(f"{dashboard.url()}/settings/machine", method="POST")[0] == 404


def test_text_a_tool_returns_reaches_the_page_as_it_was_written(
    dashboard: UIServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The app shows it as text, never as markup (tests/test_app_pages.py checks the page)."""
    hostile = piece(
        "<b>name</b>", "missing", "<i>label</i>", "<script>alert(1)</script> run `shed update`", "a && b"
    )
    given(monkeypatch, SetupSection("Tool <x>", "the `note`", ("detail",), [hostile]))
    section = fetch(f"{dashboard.url()}/settings/machine")[1]["data"]["sections"][0]
    assert (section["title"], section["note"]) == ("Tool <x>", "the `note`")
    assert section["rows"][0] == {
        "name": "<b>name</b>",
        "state": "missing",
        "label": "<i>label</i>",
        "cells": {"detail": "<script>alert(1)</script> run `shed update`"},
        "fix": "a && b",
    }


def test_a_section_without_rows_shows_its_empty_text(
    dashboard: UIServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    given(monkeypatch, SetupSection("Vault projects", "note", ("notes",), [], empty="No projects yet."))
    (section,) = fetch(f"{dashboard.url()}/settings/machine")[1]["data"]["sections"]
    assert section["rows"] == [] and section["empty"] == "No projects yet."


def test_a_fix_shows_on_the_next_load_because_nothing_is_cached(dashboard: UIServer, tmp_path: Path) -> None:
    before = setup_rows(dashboard)["cloudflared"]
    assert (before["state"], before["label"]) == ("missing", "missing")
    command(tmp_path / "bin", "cloudflared")
    after = setup_rows(dashboard)["cloudflared"]
    assert (after["state"], after["label"]) == ("ok", "installed")


# --- review fixes: no wrong or silent results ----------------------------------------------------------


def test_a_repo_venv_the_dashboard_cannot_read_needs_attention_instead_of_passing_as_not_here(
    tmp_path: Path,
) -> None:
    machine = fake_machine(tmp_path)
    playwright(machine.shed_root / ".venv", {"chromium": 1248})
    locked = machine.shed_root / ".venv" / "lib"
    locked.chmod(0o000)
    try:
        venv = row(setup_sections(machine), "Shed", "Chromium, repo venv")
    finally:
        locked.chmod(0o755)
    assert (venv.state, venv.label) == ("attention", "could not tell")
    assert "Permission denied" in venv.cells["detail"]


def test_error_text_shows_the_home_folder_as_tilde_and_leaves_a_longer_folder_name_alone(
    tmp_path: Path, with_agents: WithAgents
) -> None:
    machine = with_agents(tmp_path, {}, CODEX_BOTH)
    config = machine.home / ".claude.json"
    config.chmod(0o000)  # reading it fails with the full path in the error text
    try:
        detail = row(setup_sections(machine), "Shed", "MCP servers in Claude Code").cells["detail"]
    finally:
        config.chmod(0o644)
    assert str(machine.home) not in detail and "~/.claude.json" in detail
    assert tilde(f"{machine.home}2/x and {machine.home}/y", machine.home) == f"{machine.home}2/x and ~/y"


def test_a_missing_global_shed_is_fixed_from_the_tool_shed_folder_with_uv(tmp_path: Path) -> None:
    found = row(setup_sections(fake_machine(tmp_path)), "Shed", "Global shed")
    assert found.fix == "uv run shed update"
    assert found.cells["detail"] == f"no global `shed` on PATH; run the fix in `{tmp_path / 'repo'}`"


def test_the_skills_folder_is_read_when_the_page_is_built_not_when_the_shed_was_imported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SHED_SKILLS_DIR", str(tmp_path / "skills-here"))
    machine = Machine.here(tmp_path / "tools", tmp_path / "state", tmp_path / "cron.toml", home=tmp_path)
    assert machine.skills_dir == tmp_path / "skills-here"


def test_the_setup_tab_renders_a_section_a_tools_setup_py_adds(
    dashboard: UIServer, tool_with_setup: WithSetup
) -> None:
    tool_with_setup(dashboard.tools_dir, "kit/kit-x", SECTION_SETUP.format(title="Kit"))
    kit = next(
        s for s in fetch(f"{dashboard.url()}/settings/machine")[1]["data"]["sections"] if s["title"] == "Kit"
    )
    assert kit["note"] == "a note"
    assert kit["rows"] == [
        {"name": "Piece", "state": "ok", "label": "set up", "cells": {"detail": "x"}, "fix": ""}
    ]


# --- the one button -------------------------------------------------------------------------------


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """What the button opened in Terminal, on a Mac, without opening anything."""
    calls: list[Path] = []
    monkeypatch.setattr(setup_button, "open_in_terminal", calls.append)
    monkeypatch.setattr(sys, "platform", "darwin")
    return calls


def test_the_setup_button_opens_the_setup_in_terminal(dashboard: UIServer, opened: list[Path]) -> None:
    base = dashboard.url()
    status, answer, _ = fetch(f"{base}/setup/run", method="POST", Origin=base)
    assert status == 200
    assert opened == [dashboard.state_dir / "setup.command"]
    assert "Opened Terminal to set up this machine." in answer["notice"]


@pytest.mark.parametrize("headers", [{}, {"Origin": "http://evil.example"}, {"Cf-Ray": "8f00"}])
def test_the_setup_button_from_another_site_or_through_a_tunnel_is_refused_and_opens_nothing(
    dashboard: UIServer, opened: list[Path], headers: dict[str, str]
) -> None:
    base = dashboard.url()
    sent = {"Origin": base, **headers} if "Cf-Ray" in headers else headers
    status, answer, _ = fetch(f"{base}/setup/run", method="POST", **sent)
    assert status == 403
    assert "This button sets up this machine, so it only answers this machine." in answer["error"]
    assert opened == []
