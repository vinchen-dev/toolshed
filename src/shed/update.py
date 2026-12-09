"""`shed update`: one command that brings this machine up to date after a pull or a `uv add`.

Syncs the venv, reinstalls the global `shed` (so it sees new dependencies), installs Playwright's Chromium
for the venv and for the global `shed` when it is a dependency, registers each switched-on feature (plus the
job tools) as its own MCP server in Claude Code and Codex, removes registrations of groups that no longer
exist, links the switched-on features' skills, sets the Claude Code event hooks that let an agent-event tool's
dashboard page follow a session live, then runs every switched-on tool that declares `ON_UPDATE`. A
switched-off feature's registrations, links and hooks are left for `shed features uninstall`."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from shutil import which
from typing import Any

from shed.agent_configs import MCP_CONFIGS, registered
from shed.cron import CRON_FILE, load_jobs, shed_executable
from shed.define import ToolContext
from shed.features import choice, off_tools, readable_choice
from shed.job_tools import JOBS_GROUP
from shed.lib.errors import EXIT_FAILURE, EXIT_OK, ShedError, ToolError
from shed.lib.shell import sh
from shed.registry import (
    SHED_ROOT,
    TOOLS_DIR,
    feature_names,
    list_groups,
    load_tool,
    load_tool_module,
    tool_dirs,
)
from shed.skills import CLAUDE_SKILLS_DIR, SKILLS_DIR, link_skills, list_skills
from shed.ui import DEFAULT_HOST, DEFAULT_PORT
from shed.version import current as shed_version

SERVER_PREFIX = "tool-shed"
CLAUDE_SETTINGS = Path.home() / ".claude" / "settings.json"
EVENT_BASE = (
    f"http://{DEFAULT_HOST}:{DEFAULT_PORT}/events/"  # how the shed's agent-event hooks are recognised
)
ON_UPDATE_LINE = re.compile(r"^ON_UPDATE\b", re.M)  # a cheap first cut; the loaded module decides
EVENT_TIMEOUT_S = 2  # a hook that cannot reach a stopped dashboard fails at once; a hung one costs this much
AGENT_TIMEOUT_S = 60  # an agent CLI removing a registration


@dataclass(frozen=True, slots=True)
class Step:
    label: str
    cmd: str
    args: tuple[str, ...]
    allow_failure: bool = False

    def text(self) -> str:
        return " ".join([self.cmd, *self.args])


def server_names(groups: Sequence[str]) -> dict[str, str]:
    """MCP server name per group (a feature, or jobs): `tool-shed-<group>`."""
    return {group: f"{SERVER_PREFIX}-{group}" for group in groups}


def groups_to_register(tools_dir: Path = TOOLS_DIR) -> list[str]:
    """Each switched-on feature that has tools, then the job tools."""
    on = set(choice(tools_dir).on())
    return [*(group for group in list_groups(tools_dir) if group in on), JOBS_GROUP]


@dataclass(frozen=True, slots=True)
class Registration:
    """One MCP server to (re)create in one agent CLI."""

    agent: str
    name: str
    group: str
    remove: Step
    add: Step


def server_line(group: str) -> tuple[str, ...]:
    """The command a registered MCP server runs to serve one group's tools."""
    return ("shed", "mcp", "--group", group)


REMOVE_STEPS: dict[str, Callable[[str], Step]] = {
    "claude": lambda name: Step(
        f"unregister {name}", "claude", ("mcp", "remove", "--scope", "user", name), True
    ),
    "codex": lambda name: Step(f"unregister {name}", "codex", ("mcp", "remove", name), True),
}
"""How each agent CLI removes an MCP server registration."""

AGENTS: dict[str, Callable[[str, str], tuple[Step, Step]]] = {
    "claude": lambda name, group: (
        REMOVE_STEPS["claude"](name),
        Step(
            f"register {name} ({group})",
            "claude",
            ("mcp", "add", "--scope", "user", name, "--", *server_line(group)),
        ),
    ),
    "codex": lambda name, group: (
        REMOVE_STEPS["codex"](name),
        Step(f"register {name} ({group})", "codex", ("mcp", "add", name, "--", *server_line(group))),
    ),
}
"""Agent CLIs that can hold an MCP server registration, and how each adds and removes one."""


def wants_browser(browser: bool | None) -> bool:
    """Whether to install Chromium: as asked, or by default whenever Playwright is a dependency."""
    return importlib.util.find_spec("playwright") is not None if browser is None else browser


def global_browser_step() -> Step | None:
    """Chromium for the global `shed`, or None when that install has no Playwright.

    The global install resolves its own Playwright, which can want a newer Chromium build than the venv's."""
    try:
        playwright = shed_executable().resolve().parent / "playwright"
    except ToolError:
        return None
    if not playwright.is_file():
        return None
    return Step("install Chromium for the global shed", str(playwright), ("install", "chromium"), True)


def plan(
    tools_dir: Path = TOOLS_DIR, *, browser: bool | None = None, cloudflared: bool | None = None
) -> list[Step]:
    """The plain commands `shed update` runs, in order. `browser` defaults to Playwright being installed,
    `cloudflared` to it being missing while Homebrew is present (the dashboard's Tunnels page needs it)."""
    browser = wants_browser(browser)
    if cloudflared is None:
        cloudflared = which("cloudflared") is None and which("brew") is not None
    steps = [
        Step("sync the project venv", "uv", ("sync",)),
        Step(
            "reinstall the global shed",
            "uv",
            ("tool", "install", "--editable", str(SHED_ROOT), "--reinstall"),
        ),
    ]
    if browser:
        steps.append(
            Step("install Playwright's Chromium", "uv", ("run", "playwright", "install", "chromium"))
        )
    if cloudflared:
        steps.append(
            Step("install cloudflared for the Tunnels page", "brew", ("install", "cloudflared"), True)
        )
    return steps


def registrations(tools_dir: Path = TOOLS_DIR, agents: Sequence[str] = tuple(AGENTS)) -> list[Registration]:
    """Every switched-on feature (plus jobs) as one MCP server per agent CLI, in registration order."""
    names = server_names(groups_to_register(tools_dir))
    out: list[Registration] = []
    for agent in agents:
        for group, name in names.items():
            remove, add = AGENTS[agent](name, group)
            out.append(Registration(agent, name, group, remove, add))
    return out


def served_group(command: object, args: object) -> str | None:
    """The group a registration serves when it runs `shed mcp --group <group>`, as `server_line` writes it."""
    runs_shed = isinstance(command, str) and Path(command).name == "shed"
    if runs_shed and isinstance(args, list) and len(args) == 3 and args[:2] == ["mcp", "--group"]:
        return str(args[2])
    return None


def is_shed_server(name: str) -> bool:
    return re.fullmatch(rf"{SERVER_PREFIX}(-.+)?", name) is not None


def retired_registrations(
    found: Mapping[str, tuple[object, object]], groups: Collection[str]
) -> list[tuple[str, str]]:
    """(name, group) for each shed registration serving a group that no longer exists, in name order."""
    retired: list[tuple[str, str]] = []
    for name, (command, args) in sorted(found.items()):
        group = served_group(command, args)
        if is_shed_server(name) and group is not None and group not in groups:
            retired.append((name, group))
    return retired


def remove_registration(step: Step) -> str | None:
    """Run one agent CLI's remove step: None when it worked, else why not (a hang past the timeout too)."""
    try:
        result = sh(step.cmd, step.args, cwd=SHED_ROOT, allow_failure=True, timeout=AGENT_TIMEOUT_S)
    except ToolError as exc:  # the step fails, not the run that asked for it
        return str(exc)
    if result.code == 0:
        return None
    return result.stderr.strip() or result.stdout.strip() or f"exit {result.code}"


@dataclass(frozen=True, slots=True)
class Retirement:
    """One registration to remove because the group it serves no longer exists."""

    agent: str
    name: str
    group: str
    remove: Step


def retirements(
    home: Path, agents: Sequence[str], tools_dir: Path, keep: Collection[str], out: Callable[[str], None]
) -> list[Retirement]:
    """Each agent's shed registrations of retired groups, other than those about to be re-added."""
    groups = {*feature_names(tools_dir), JOBS_GROUP}
    found: list[Retirement] = []
    for agent in agents:
        config = MCP_CONFIGS[agent]
        try:
            servers = registered(home, config)
        except (OSError, ValueError) as exc:
            out(
                f"{agent}: could not read ~/{config.file} ({exc}); "
                "registrations of retired groups were not checked"
            )
            continue
        for name, group in retired_registrations(servers, groups):
            if name not in keep:
                found.append(Retirement(agent, name, group, REMOVE_STEPS[agent](name)))
    return found


def shed_hook_urls(settings: Mapping[str, Any]) -> Iterator[tuple[str, str]]:
    """(event, url) for each hook the shed wrote in Claude Code's settings."""
    hooks = settings.get("hooks")
    for event, groups in hooks.items() if isinstance(hooks, dict) else ():
        for group in groups if isinstance(groups, list) else ():
            if _is_shed_group(group):
                for hook in group["hooks"]:
                    url = str(hook.get("url", "")) if isinstance(hook, dict) else ""
                    if url.startswith(EVENT_BASE):
                        yield str(event), url


def wanted_event_hooks(
    cron_file: Path, tools_dir: Path, settings: Mapping[str, Any] | None = None
) -> dict[str, list[str]]:
    """Event name -> dashboard URLs to post to: one per Claude Code event an enabled, scheduled tool declares.

    The event names live on the tool (its `EVENT_HOOKS`), read through the registry; this host code only owns
    the hook mechanics. A tool with no scheduled job, or none that declares events, contributes nothing. A
    switched-off feature's tools add none, and the hooks `settings` already holds for them are kept."""
    off = off_tools(tools_dir)
    wanted: dict[str, list[str]] = {}
    for event, url in shed_hook_urls(settings or {}):
        if url.removeprefix(EVENT_BASE) in off and url not in wanted.setdefault(event, []):
            wanted[event].append(url)
    for job in load_jobs(cron_file):
        if not job.enabled or job.tool in off:
            continue
        try:
            events = getattr(load_tool_module(job.tool, tools_dir), "EVENT_HOOKS", ())
        except (ShedError, ToolError):
            continue  # a job for a tool this machine no longer has: nothing to hook
        url = f"{EVENT_BASE}{job.tool}"
        for event in events:
            urls = wanted.setdefault(event, [])
            if url not in urls:
                urls.append(url)
    return wanted


def _is_shed_group(group: Any) -> bool:
    """Whether a hook group is one the shed wrote: an HTTP hook posting to the dashboard events path."""
    hooks = group.get("hooks") if isinstance(group, dict) else None
    return isinstance(hooks, list) and any(
        isinstance(h, dict) and h.get("type") == "http" and str(h.get("url", "")).startswith(EVENT_BASE)
        for h in hooks
    )


def _event_group(url: str) -> dict[str, Any]:
    return {"hooks": [{"type": "http", "url": url, "timeout": EVENT_TIMEOUT_S}]}


def merge_event_hooks(settings: dict[str, Any], wanted: dict[str, list[str]]) -> dict[str, Any]:
    """Return `settings` with the shed's event hooks set to exactly `wanted`, every other hook and key kept.

    Groups the shed wrote are stripped first, then the wanted ones added, so it is idempotent/reversible."""
    result = copy.deepcopy(settings)
    raw = result.get("hooks")
    hooks: dict[str, Any] = dict(raw) if isinstance(raw, dict) else {}
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            continue  # a value the shed never writes; leave it untouched
        kept = [g for g in groups if not _is_shed_group(g)]
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    for event, urls in wanted.items():
        groups = hooks.get(event)
        base = groups if isinstance(groups, list) else []
        hooks[event] = base + [_event_group(u) for u in urls]
    if hooks or "hooks" in result:
        result["hooks"] = hooks
    return result


def write_with_backup(path: Path, text: str, previous: str | None) -> None:
    """Write the file in one step, keeping its previous content beside it as a one-deep backup."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if previous is not None:
        (path.parent / f"{path.name}.bak").write_text(previous, encoding="utf-8")
    tmp = path.parent / f"{path.name}.tmp"
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def write_settings(path: Path, data: dict[str, Any], previous: str | None) -> None:
    """Write Claude Code's settings in one step, keeping the previous content as a backup."""
    write_with_backup(path, json.dumps(data, indent=2) + "\n", previous)


@dataclass(frozen=True, slots=True)
class Settings:
    """Claude Code's settings file as read."""

    text: str | None
    """The file's text, or None when it is absent or unreadable."""

    data: dict[str, Any]
    problem: str | None = None
    """Why the settings cannot be used, or None."""


def load_settings(path: Path) -> Settings:
    if not path.is_file():
        return Settings(None, {})
    try:
        text = path.read_text(encoding="utf-8")
        data = json.loads(text) if text.strip() else {}
    except (OSError, ValueError) as exc:
        return Settings(None, {}, f"it is not valid JSON ({exc})")
    if not isinstance(data, dict):
        return Settings(text, {}, "it is not a JSON object")
    if "hooks" in data and not isinstance(data["hooks"], dict):
        return Settings(text, {}, "its 'hooks' is not an object")
    return Settings(text, data)


def apply_event_hooks(
    cron_file: Path, tools_dir: Path, settings: Path, *, dry_run: bool, out: Callable[[str], None]
) -> None:
    """Install (or remove) the shed's agent-event hooks in the Claude Code settings file, leaving the rest.

    Idempotent: writes only when the merge changes the file, and never touches a file it cannot parse."""
    loaded = load_settings(settings)
    if loaded.problem:
        return out(f"event hooks: left {settings} unchanged, {loaded.problem}")
    wanted = wanted_event_hooks(cron_file, tools_dir, loaded.data)
    merged = merge_event_hooks(loaded.data, wanted)
    events = ", ".join(sorted(wanted)) or "none"
    if merged == loaded.data:
        return out(f"event hooks: already current in {settings} ({events})")
    if dry_run:
        return out(f"would set {len(wanted)} event hook(s) in {settings}: {events}")
    write_settings(settings, merged, loaded.text)
    out(f"event hooks: updated {settings} ({events})")


def update_tools(tools_dir: Path = TOOLS_DIR) -> list[str]:
    """Names of the tools whose tool.py has a line starting `ON_UPDATE`, in name order.

    Only these are imported, and `run_update_tools` reads the attribute from the loaded module through the
    registry, so one that fails to load is reported instead of dropping out unnoticed."""
    found: list[str] = []
    off = off_tools(tools_dir)
    for name, folder in sorted(tool_dirs(tools_dir).items()):
        if name in off:
            continue  # a switched-off feature is not set up
        try:
            source = (folder / "tool.py").read_text(encoding="utf-8")
        except OSError:
            continue  # tool_dirs saw the file a moment ago; a file that vanished declares nothing
        if ON_UPDATE_LINE.search(source):
            found.append(name)
    return found


def run_update_tools(tools_dir: Path, *, dry_run: bool, out: Callable[[str], None]) -> bool:
    """Run each ON_UPDATE tool with `dry_run` and its other inputs at defaults; False when one raised."""
    ok = True
    for name in update_tools(tools_dir):
        try:
            if getattr(load_tool_module(name, tools_dir), "ON_UPDATE", False) is not True:
                continue  # the line only looked like the flag (a docstring, ON_UPDATE = False)
            tool = load_tool(name, tools_dir)  # validated only once the tool has opted in
            if "dry_run" not in tool.input.model_fields:
                raise ShedError("it declares ON_UPDATE but its Input has no dry_run field; add one")
            result = tool.run(tool.input(dry_run=dry_run), ToolContext(cwd=SHED_ROOT, log=out))
            text = tool.render(result) if tool.render else str(result)
        except Exception as exc:  # isolation boundary: one tool's failure must not stop the update
            ok = False
            out(f"{name}: failed: {exc}")
            continue
        for line in text.splitlines():
            out(f"{name}: {line}")
    return ok


def run_update(
    *,
    cron_file: Path | None = None,
    claude_settings: Path | None = None,
    tools_dir: Path = TOOLS_DIR,
    skills_dir: Path = SKILLS_DIR,
    skills_target: Path = CLAUDE_SKILLS_DIR,
    browser: bool | None = None,
    cloudflared: bool | None = None,
    home: Path | None = None,
    dry_run: bool = False,
    out: Callable[[str], None] = print,
) -> int:
    cron_file = CRON_FILE if cron_file is None else cron_file  # resolved here so tests can point them away
    claude_settings = CLAUDE_SETTINGS if claude_settings is None else claude_settings
    home = Path.home() if home is None else home
    on = set(readable_choice(tools_dir).on())  # a list that can't be read stops the update before any step
    skill_groups = sorted(on & {skill.group for skill in list_skills(skills_dir)})
    out(f"shed {shed_version()} at {SHED_ROOT}")
    present = [agent for agent in AGENTS if which(agent) is not None]
    for agent in AGENTS:
        if agent not in present:
            out(f"{agent} CLI not found on PATH: its MCP registration is skipped (install it, then rerun)")
    steps = plan(tools_dir, browser=browser, cloudflared=cloudflared)
    wanted = registrations(tools_dir, present)
    retired = retirements(home, present, tools_dir, {reg.name for reg in wanted}, out)
    if dry_run:
        for step in steps:
            out(f"would run: {step.text()}")
        if wants_browser(browser):
            out("would install Chromium for the global shed with its own Playwright")
        for old in retired:
            out(f"would run: {old.remove.text()}")
        for reg in wanted:
            out(f"would run: {reg.remove.text()}")
            out(f"would run: {reg.add.text()}")
        out(f"would link skills from {skills_dir} into {skills_target}")
        apply_event_hooks(cron_file, tools_dir, claude_settings, dry_run=True, out=out)
        return EXIT_OK if run_update_tools(tools_dir, dry_run=True, out=out) else EXIT_FAILURE
    failed = False
    for step in steps:
        result = sh(step.cmd, step.args, cwd=SHED_ROOT, allow_failure=step.allow_failure)
        out(f"{step.label}: {'ok' if result.code == 0 else 'failed'}")
    if wants_browser(browser):
        # Looked up only now: the reinstall step above is what creates the global shed on a new machine.
        step = global_browser_step()
        if step is None:
            out("install Chromium for the global shed: skipped (no global `shed` with Playwright on PATH)")
        else:
            result = sh(step.cmd, step.args, cwd=SHED_ROOT, allow_failure=step.allow_failure)
            out(f"{step.label}: {'ok' if result.code == 0 else 'failed'}")
    for old in retired:
        why = remove_registration(old.remove)
        if why is None:
            out(f"{old.agent}: unregistered {old.name}: its group {old.group} no longer exists")
        else:
            failed = True
            out(f"{old.agent}: failed to unregister {old.name}: {why}")
    for reg in wanted:
        sh(reg.remove.cmd, reg.remove.args, cwd=SHED_ROOT, allow_failure=True)
        added = sh(reg.add.cmd, reg.add.args, cwd=SHED_ROOT, allow_failure=True)
        if added.code == 0:
            out(f"{reg.agent}: registered {reg.name}: shed mcp --group {reg.group}")
        else:
            failed = True
            out(f"{reg.agent}: failed to register {reg.name}: {added.stderr.strip() or added.stdout.strip()}")
    linked = link_skills(skills_dir, skills_target, groups=skill_groups)
    for item in linked:
        out(f"skill {item.name}: {item.status}")
    out(f"{len(linked)} skills linked into {skills_target}")
    apply_event_hooks(cron_file, tools_dir, claude_settings, dry_run=False, out=out)
    if not run_update_tools(tools_dir, dry_run=False, out=out):
        failed = True
    out("Next: run `shed start` so the dashboard and scheduler load the new code.")
    return EXIT_FAILURE if failed else EXIT_OK
