"""The dashboard's Setup page as data: what this machine has installed and wired, and what fixes the rest.

Every check reads files or looks a command up on PATH; nothing is installed, written or started. The machine
is passed in, so tests describe a fake one and no check depends on the real home folder.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from shutil import which
from typing import Any, get_args

from shed.cron import AGENT_LABEL, agent_installed, shed_executable
from shed.define import SetupRow, SetupSection, SetupState
from shed.lib.errors import ToolError
from shed.lib.setup_rows import AGENT_NAMES, UV_SCRIPT, skill_links_row, tilde
from shed.registry import SHED_ROOT, group_order, list_groups, load_tool_part, tool_dirs
from shed.skills import link_state, list_skills, skills_dir
from shed.update import (
    REMOVE_STEPS,
    SERVER_PREFIX,
    groups_to_register,
    load_settings,
    merge_event_hooks,
    server_line,
    server_names,
    wanted_event_hooks,
)

SHED_NOTE = "what `shed update` and `shed start` set up"
NOT_HERE = "not here"
PLAYWRIGHT_PACKAGE = Path("site-packages") / "playwright" / "driver" / "package"
CHROMIUM_BUILDS = ("chromium", "chromium-headless-shell")  # `playwright install chromium` fetches both
MACHINE_ENV = ("PLAYWRIGHT_BROWSERS_PATH", "XDG_CACHE_HOME")  # the only environment the checks read
CHOWN_FIX = "sudo chown $(whoami) ~/Library/LaunchAgents && shed start"
CLOUDFLARED_PAGE = "https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/install-and-setup/installation/"


@dataclass(frozen=True, slots=True)
class McpConfig:
    """Where an agent keeps its user-scope MCP servers."""

    file: str
    """Under the home folder."""

    parse: Callable[[str], Any]
    table: str


MCP_CONFIGS = {
    "claude": McpConfig(".claude.json", json.loads, "mcpServers"),
    "codex": McpConfig(".codex/config.toml", tomllib.loads, "mcp_servers"),
}


@dataclass(frozen=True, slots=True)
class Machine:
    """Where the checks look. Built from the real environment per request, or by hand in tests."""

    home: Path
    path: str
    """The PATH commands are looked up on."""

    shed_root: Path
    tools_dir: Path
    skills_dir: Path
    state_dir: Path
    cron_file: Path
    platform: str
    """``sys.platform``: the dashboard agent is a launchd agent, so it exists only on darwin."""

    env: Mapping[str, str]
    """Environment overrides some checks honour, such as ``PLAYWRIGHT_BROWSERS_PATH``."""

    @classmethod
    def here(cls, tools_dir: Path, state_dir: Path, cron_file: Path, *, home: Path | None = None) -> Machine:
        """This machine as it is now; read on every call, never when a module is imported."""
        return cls(
            home=home or Path.home(),
            path=os.environ.get("PATH", ""),
            shed_root=SHED_ROOT,
            tools_dir=tools_dir,
            skills_dir=skills_dir(),
            state_dir=state_dir,
            cron_file=cron_file,
            platform=sys.platform,
            env={name: os.environ[name] for name in MACHINE_ENV if name in os.environ},
        )


def setup_sections(machine: Machine) -> list[SetupSection]:
    """The Shed section, then the sections each tool's setup.py adds, core tools first."""
    rows = [
        _global_shed(machine),
        _uv(machine),
        _chromium(
            machine, "global shed", _global_shed_env(machine), "for the research tools and sign-ins jobs run"
        ),
        _chromium(machine, "repo venv", machine.shed_root / ".venv", "for `uv run shed`"),
        _cloudflared(machine),
        *(_agent(machine, agent) for agent in AGENT_NAMES),
        *(_mcp_servers(machine, agent) for agent in AGENT_NAMES),
        _skills(machine),
        _event_hooks(machine),
        _dashboard_agent(machine),
    ]
    return [SetupSection("Shed", SHED_NOTE, ("detail",), rows), *_tool_sections(machine.tools_dir)]


def _tool_sections(tools_dir: Path) -> list[SetupSection]:
    folders, groups = tool_dirs(tools_dir), list_groups(tools_dir)
    found: list[SetupSection] = []
    for group in sorted(groups, key=group_order):
        for name in groups[group]:
            if (folders[name] / "setup.py").is_file():
                found += _sections_of(name, tools_dir)
    return found


def _sections_of(name: str, tools_dir: Path) -> list[SetupSection]:
    try:
        module = load_tool_part(name, "setup", tools_dir)
        sections = list(module.sections()) if module else []
        for found in sections:
            if not isinstance(found, SetupSection) or not all(_well_formed(r) for r in found.rows):
                raise ValueError("sections() must return SetupSection objects whose rows have a known state")
        return sections
    except Exception as exc:  # isolation boundary: one broken setup.py must not hide the rest of the page
        failed = SetupRow("setup.py", "attention", "failed", {"detail": f"{type(exc).__name__}: {exc}"})
        return [SetupSection(name, "its setup.py could not be read", ("detail",), [failed])]


def _well_formed(row: object) -> bool:
    return isinstance(row, SetupRow) and row.state in get_args(SetupState.__value__)


def _could_not_tell(name: str, why: object, machine: Machine) -> SetupRow:
    return SetupRow(name, "attention", "could not tell", {"detail": tilde(str(why), machine.home)})


def _on_path(machine: Machine, command: str) -> str | None:
    """Where a command is on the machine's PATH, or None."""
    return which(command, path=machine.path)


def _agent_here(machine: Machine, agent: str) -> bool:
    """An agent counts as here when its home folder exists; its command may be off the dashboard's PATH."""
    return (machine.home / f".{agent}").is_dir()


def _not_here(name: str, agent: str) -> SetupRow:
    return SetupRow(name, "absent", NOT_HERE, {"detail": f"{AGENT_NAMES[agent]} is not on this machine"})


def _global_shed(machine: Machine) -> SetupRow:
    try:
        found = shed_executable(machine.path)
    except ToolError:
        detail = f"no global `shed` on PATH; run the fix in `{tilde(machine.shed_root, machine.home)}`"
        return SetupRow("Global shed", "missing", "missing", {"detail": detail}, "uv run shed update")
    return SetupRow("Global shed", "ok", "installed", {"detail": f"`{tilde(found, machine.home)}`"})


def _uv(machine: Machine) -> SetupRow:
    found = _on_path(machine, "uv")
    if found:
        return SetupRow("uv", "ok", "installed", {"detail": f"`{tilde(found, machine.home)}`"})
    fix = "brew install uv" if _on_path(machine, "brew") else UV_SCRIPT
    return SetupRow("uv", "missing", "missing", {"detail": "no `uv` on PATH; every install needs it"}, fix)


def _global_shed_env(machine: Machine) -> Path | None:
    """The environment uv installed the global shed into, or None when there is no global shed."""
    try:
        return shed_executable(machine.path).resolve().parent.parent
    except ToolError:
        return None


def _playwright_package(env_root: Path | None) -> Path | None:
    """The folder holding Playwright's browsers.json in that environment, or None when it has no Playwright.

    A folder on the way that cannot be read raises OSError: an unreadable venv is not an absent one.
    """
    lib = env_root / "lib" if env_root else None
    if lib is None or not lib.is_dir():
        return None
    with os.scandir(lib) as entries:
        pythons = sorted(e.name for e in entries if e.name.startswith("python"))
    for python in pythons:
        package = lib / python / PLAYWRIGHT_PACKAGE
        if (package / "browsers.json").is_file():
            return package
    return None


def _browser_cache(machine: Machine, package: Path) -> Path:
    """Where that Playwright keeps its browsers: the rule in Playwright's own registry code."""
    configured = machine.env.get("PLAYWRIGHT_BROWSERS_PATH", "")
    if configured == "0":
        return package / ".local-browsers"
    if configured:
        return Path(configured).expanduser()
    if machine.platform == "darwin":
        return machine.home / "Library" / "Caches" / "ms-playwright"
    return Path(machine.env.get("XDG_CACHE_HOME") or machine.home / ".cache") / "ms-playwright"


def _chromium(machine: Machine, where: str, env_root: Path | None, use: str) -> SetupRow:
    name = f"Chromium, {where}"
    try:
        package = _playwright_package(env_root)
        if package is None:
            return SetupRow(name, "absent", NOT_HERE, {"detail": f"no Playwright in the {where}"})
        listed = json.loads((package / "browsers.json").read_text(encoding="utf-8"))["browsers"]
        revisions = {b["name"]: str(b["revision"]) for b in listed if b["name"] in CHROMIUM_BUILDS}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return _could_not_tell(name, f"cannot read Playwright's browsers list: {exc}", machine)
    if "chromium" not in revisions:
        return _could_not_tell(name, "Playwright's browsers list names no chromium", machine)
    cache = _browser_cache(machine, package)
    folders = [f"{build.replace('-', '_')}-{revision}" for build, revision in revisions.items()]
    absent = [folder for folder in folders if not (cache / folder).is_dir()]
    if absent:
        verb = "is" if len(absent) == 1 else "are"
        detail = f"{' and '.join(absent)} {verb} not in `{tilde(cache, machine.home)}`"
        return SetupRow(name, "missing", "missing", {"detail": detail}, "shed update")
    return SetupRow(name, "ok", "installed", {"detail": f"chromium-{revisions['chromium']} {use}"})


def _cloudflared(machine: Machine) -> SetupRow:
    found = _on_path(machine, "cloudflared")
    if found:
        detail = f"`{tilde(found, machine.home)}` for the Tunnels page"
        return SetupRow("cloudflared", "ok", "installed", {"detail": detail})
    if _on_path(machine, "brew"):
        detail = "no `cloudflared` on PATH; the Tunnels page needs it"
        return SetupRow("cloudflared", "missing", "missing", {"detail": detail}, "brew install cloudflared")
    detail = f"no `cloudflared` and no Homebrew; install it from {CLOUDFLARED_PAGE}"
    return SetupRow("cloudflared", "missing", "missing", {"detail": detail})


def _agent(machine: Machine, agent: str) -> SetupRow:
    name = AGENT_NAMES[agent]
    if not _agent_here(machine, agent):
        return SetupRow(name, "absent", NOT_HERE, {"detail": f"no `~/.{agent}` folder"})
    return SetupRow(name, "ok", "found", {"detail": f"`~/.{agent}`"})


def _registered(machine: Machine, config: McpConfig) -> dict[str, tuple[object, object]]:
    """Server name -> (command, args) from the agent's user config; nothing else in that file is read."""
    path = machine.home / config.file
    if not path.is_file():
        return {}
    data = config.parse(path.read_text(encoding="utf-8"))
    servers = data.get(config.table, {}) if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        raise ValueError("its MCP servers are not a table of servers")
    return {
        str(name): (entry.get("command"), entry.get("args")) if isinstance(entry, dict) else (None, None)
        for name, entry in servers.items()
    }


def _mcp_servers(machine: Machine, agent: str) -> SetupRow:
    name, config = f"MCP servers in {AGENT_NAMES[agent]}", MCP_CONFIGS[agent]
    if not _agent_here(machine, agent):
        return _not_here(name, agent)
    shown = f"`~/{config.file}`"
    try:
        registered = _registered(machine, config)
    except (OSError, ValueError) as exc:
        return _could_not_tell(name, f"{shown}: {exc}", machine)
    expected = server_names(groups_to_register(machine.tools_dir))
    runs = {group: (server_line(group)[0], list(server_line(group)[1:])) for group in expected}
    missing = [server for server in expected.values() if server not in registered]
    wrong = [s for group, s in expected.items() if s in registered and registered[s] != runs[group]]
    known = set(expected.values())
    leftover = sorted(s for s in registered if s not in known and re.fullmatch(rf"{SERVER_PREFIX}(-.+)?", s))
    label = f"{len(expected) - len(missing) - len(wrong)} of {len(expected)}"
    found = (("not registered", missing), ("runs something else", wrong), ("left over", leftover))
    detail = {"detail": "; ".join(f"{what}: {', '.join(servers)}" for what, servers in found if servers)}
    if missing or wrong:
        return SetupRow(name, "missing" if missing else "attention", label, detail, "shed update")
    if leftover:
        removes = " && ".join(REMOVE_STEPS[agent](server).text() for server in leftover)
        return SetupRow(name, "attention", label, detail, removes)
    return SetupRow(name, "ok", label, {"detail": f"{', '.join(expected.values())} in {shown}"})


def _skills(machine: Machine) -> SetupRow:
    name = "Skills in Claude Code"
    if not _agent_here(machine, "claude"):
        return _not_here(name, "claude")
    folder = machine.home / ".claude" / "skills"
    links = [(s.name, link_state(s.path, folder / s.name)) for s in list_skills(machine.skills_dir)]
    return skill_links_row(name, links, folder, machine.home, "shed skills link")


def _event_hooks(machine: Machine) -> SetupRow:
    name = "Agent event hooks"
    if not _agent_here(machine, "claude"):
        return _not_here(name, "claude")
    settings = machine.home / ".claude" / "settings.json"
    shown = f"`{tilde(settings, machine.home)}`"
    try:
        wanted = wanted_event_hooks(machine.cron_file, machine.tools_dir)
    except ToolError as exc:
        return _could_not_tell(name, exc, machine)
    loaded = load_settings(settings)
    if loaded.problem:
        return _could_not_tell(name, f"{shown}: {loaded.problem}", machine)
    if merge_event_hooks(loaded.data, wanted) != loaded.data:
        events = ", ".join(sorted(wanted)) or "none"
        detail = f"{shown} does not hold the hooks `shed update` writes ({events})"
        return SetupRow(name, "attention", "out of date", {"detail": detail}, "shed update")
    if not wanted:
        return SetupRow(
            name, "ok", "current", {"detail": "none needed: no scheduled tool follows agent events"}
        )
    events = f"{len(wanted)} events post" if len(wanted) != 1 else "1 event posts"
    return SetupRow(name, "ok", "current", {"detail": f"{events} to the dashboard, in {shown}"})


def _dashboard_agent(machine: Machine) -> SetupRow:
    name = "Dashboard agent"
    if machine.platform != "darwin":
        return SetupRow(name, "absent", NOT_HERE, {"detail": "the dashboard agent is a macOS launchd agent"})
    permanent = machine.home / "Library" / "LaunchAgents" / f"{AGENT_LABEL}.plist"
    found = agent_installed(permanent, machine.state_dir)
    if found is None:
        detail = "no launchd agent keeps the dashboard and the scheduled jobs running"
        return SetupRow(name, "missing", "not installed", {"detail": detail}, "shed start")
    where = tilde(found, machine.home)
    if found == permanent:
        return SetupRow(name, "ok", "installed", {"detail": f"`{where}`"})
    detail = (
        f"Running from `{where}`. ~/Library/LaunchAgents is not writable, so the dashboard and jobs "
        "will not start again after a reboot."
    )
    return SetupRow(name, "attention", "not permanent", {"detail": detail}, CHOWN_FIX)
