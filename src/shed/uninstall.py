"""What the shed set up for a feature on this machine, and `shed features uninstall`, which takes it away.

Only the shed's own pieces go: the feature's MCP registration, its skill links, its event hooks and, when
asked, its scheduled jobs. A feature's own data (notes, sign-ins, settings, run history) is never touched.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from shutil import which
from typing import TYPE_CHECKING, Literal

from shed.agent_configs import MCP_CONFIGS, registered
from shed.cron import load_jobs
from shed.features import Feature, readable_choice, switch_off, unknown_feature
from shed.lib.errors import ToolError, UsageError
from shed.lib.setup_rows import AGENT_NAMES, counted, tilde
from shed.skills import link_state, list_skills
from shed.update import (
    EVENT_BASE,
    REMOVE_STEPS,
    load_settings,
    merge_event_hooks,
    remove_registration,
    server_names,
    shed_hook_urls,
    write_settings,
    write_with_backup,
)

if TYPE_CHECKING:
    from shed.setup_report import Machine

type PieceKind = Literal["mcp", "skills", "hooks", "jobs"]
PIECES: tuple[PieceKind, ...] = ("mcp", "skills", "hooks", "jobs")
DEFAULT_REMOVE: tuple[PieceKind, ...] = ("mcp", "skills", "hooks")
_HEADER = re.compile(r"^\s*\[\[?\s*(.*?)\s*\]\]?\s*(?:#.*)?$")


@dataclass(frozen=True, slots=True)
class Piece:
    """One thing the shed set up for a feature on this machine."""

    kind: PieceKind
    name: str
    label: str
    detail: str
    agents: tuple[str, ...] = ()
    """For an MCP server, the agents that hold its registration."""


def _claude_skills(machine: Machine) -> Path:
    return machine.home / ".claude" / "skills"


def _settings(machine: Machine) -> Path:
    return machine.home / ".claude" / "settings.json"


type Found = tuple[list[Piece], str | None]
"""The pieces of one kind, and why a file that would hold more could not be read (or None)."""


def _mcp(feature: Feature, machine: Machine) -> Found:
    name = server_names([feature.name])[feature.name]
    agents: list[str] = []
    unread: list[str] = []
    for agent, config in MCP_CONFIGS.items():
        try:
            if name in registered(machine.home, config):
                agents.append(agent)
        except (OSError, ValueError) as exc:
            unread.append(f"can't read `~/{config.file}` ({exc})")
    holders = " and ".join(AGENT_NAMES[agent] for agent in agents)
    pieces = [Piece("mcp", name, f"MCP server {name}", f"its registration in {holders}", tuple(agents))]
    return (pieces if agents else []), "; ".join(unread) or None


def _skills(feature: Feature, machine: Machine) -> Found:
    folder = _claude_skills(machine)
    return [
        Piece("skills", skill.name, f"Skill {skill.name}", "its link in `~/.claude/skills`")
        for skill in list_skills(machine.skills_dir)
        if skill.group == feature.name and link_state(skill.path, folder / skill.name) == "linked"
    ], None


def _feature_hooks(feature: Feature, settings: dict[str, object]) -> list[tuple[str, str]]:
    return [
        (event, url)
        for event, url in shed_hook_urls(settings)
        if url.removeprefix(EVENT_BASE) in feature.tools
    ]


def _hooks(feature: Feature, machine: Machine) -> Found:
    shown = tilde(_settings(machine), machine.home)
    loaded = load_settings(_settings(machine))
    if loaded.problem:
        return [], f"can't read `{shown}` ({loaded.problem})"
    found = _feature_hooks(feature, loaded.data)
    hooks = counted(len(found), "hook", "hooks")
    piece = Piece("hooks", "event hooks", "Event hooks", f"{hooks} in `{shown}` that post to the dashboard")
    return ([piece] if found else []), None


def _jobs(feature: Feature, machine: Machine) -> Found:
    shown = tilde(machine.cron_file, machine.home)
    try:
        jobs = load_jobs(machine.cron_file)
    except ToolError as exc:
        return [], f"can't read `{shown}` ({exc})"
    return [
        Piece("jobs", job.name, f"Scheduled job {job.name}", f"its entry in `{shown}`; its run history stays")
        for job in jobs
        if job.tool in feature.tools
    ], None


def _inventory(feature: Feature, machine: Machine) -> tuple[list[Piece], dict[PieceKind, str]]:
    """The feature's pieces, and for each kind, why a file that might hold more of them could not be read."""
    pieces: list[Piece] = []
    unread: dict[PieceKind, str] = {}
    finders: tuple[tuple[PieceKind, Callable[[Feature, Machine], Found]], ...] = (
        ("mcp", _mcp),
        ("skills", _skills),
        ("hooks", _hooks),
        ("jobs", _jobs),
    )
    for kind, find in finders:
        found, problem = find(feature, machine)
        pieces += found
        if problem:
            unread[kind] = problem
    return pieces, unread


def installed(feature: Feature, machine: Machine) -> list[Piece]:
    """Each piece the shed set up for the feature on this machine; empty when nothing is installed.

    An unreadable file adds nothing here: the Features tab reports it in its own row, uninstall as a
    failure."""
    return _inventory(feature, machine)[0]


def unregistered(pieces: Sequence[Piece], agents: Sequence[str]) -> bool:
    """Whether any of these agents lacks the feature's MCP server among its installed pieces."""
    held = next((piece.agents for piece in pieces if piece.kind == "mcp"), ())
    return any(agent not in held for agent in agents)


def summary(pieces: Sequence[Piece]) -> str:
    """A short list of installed pieces, such as "MCP server, 1 skill, 1 job"."""
    kinds = [piece.kind for piece in pieces]
    parts = ["MCP server"] if "mcp" in kinds else []
    if kinds.count("skills"):
        parts.append(counted(kinds.count("skills"), "skill", "skills"))
    if "hooks" in kinds:
        parts.append("event hooks")
    if kinds.count("jobs"):
        parts.append(counted(kinds.count("jobs"), "job", "jobs"))
    return ", ".join(parts)


def _header_key(line: str) -> str | None:
    """The dotted key of a TOML table header line, spaces around the dots removed; None for any other line."""
    found = _HEADER.match(line)
    return re.sub(r"\s*\.\s*", ".", found.group(1)) if found else None


def _lead_in(block: Sequence[str]) -> list[str]:
    """The comment lines ending a removed table, which introduce the table after it, so they stay."""
    last = max(
        (i for i, line in enumerate(block) if line.strip() and not line.lstrip().startswith("#")), default=-1
    )
    tail = list(block[last + 1 :])
    first = next((i for i, line in enumerate(tail) if line.lstrip().startswith("#")), len(tail))
    return tail[first:]


def without_job(text: str, name: str) -> str:
    """The cron file's text without the [jobs.<name>] table and its sub-tables; every other line is kept."""
    keys = (f"jobs.{name}", f'jobs."{name}"')
    out: list[str] = []
    block: list[str] | None = None
    for line in text.splitlines(keepends=True):
        key = _header_key(line)
        if key is not None:
            ours = any(key == own or key.startswith(f"{own}.") for own in keys)
            if ours:
                block = [*(block or []), line]
                continue
            if block is not None:
                out += _lead_in(block)
                block = None
        if block is not None:
            block.append(line)
        else:
            out.append(line)
    return "".join(out)


def _remove_server(piece: Piece, agent: str, machine: Machine) -> tuple[str, bool]:
    label = f"MCP server {piece.name} ({AGENT_NAMES[agent]})"
    if which(agent, path=machine.path) is None:
        return f"{label}: skipped: {agent} is not on PATH", True
    why = remove_registration(REMOVE_STEPS[agent](piece.name))
    return (f"{label}: removed", True) if why is None else (f"{label}: failed: {why}", False)


def _unlink_skill(piece: Piece, machine: Machine) -> tuple[str, bool]:
    try:
        (_claude_skills(machine) / piece.name).unlink()
    except OSError as exc:
        return f"skill {piece.name}: failed: {exc.strerror or exc}", False
    return f"skill {piece.name}: removed", True


def _drop_hooks(feature: Feature, machine: Machine) -> tuple[str, bool]:
    path = _settings(machine)
    loaded = load_settings(path)
    if loaded.problem:
        return f"event hooks: failed: {path}: {loaded.problem}", False
    ours = set(_feature_hooks(feature, loaded.data))
    wanted: dict[str, list[str]] = {}
    for event, url in shed_hook_urls(loaded.data):
        if (event, url) not in ours and url not in wanted.setdefault(event, []):
            wanted[event].append(url)
    try:
        write_settings(
            path, merge_event_hooks(loaded.data, {e: u for e, u in wanted.items() if u}), loaded.text
        )
    except OSError as exc:
        return f"event hooks: failed: {exc.strerror or exc}", False
    return "event hooks: removed", True


def _drop_job(piece: Piece, machine: Machine) -> tuple[str, bool]:
    path = machine.cron_file
    unsafe = (
        f"could not remove job {piece.name} from {path} safely; remove its [jobs.{piece.name}] table by hand"
    )
    try:
        text = path.read_text(encoding="utf-8")
        before, after = tomllib.loads(text), tomllib.loads(edited := without_job(text, piece.name))
    except (OSError, tomllib.TOMLDecodeError):
        return f"job {piece.name}: failed: {unsafe}", False
    kept = {name: table for name, table in before.get("jobs", {}).items() if name != piece.name}
    rest = {key: value for key, value in before.items() if key != "jobs"}
    if after.get("jobs", {}) != kept or {k: v for k, v in after.items() if k != "jobs"} != rest:
        return f"job {piece.name}: failed: {unsafe}", False  # written in a form the line edit cannot take out
    try:
        write_with_backup(path, edited, text)
    except OSError as exc:
        return f"job {piece.name}: failed: {exc.strerror or exc}", False
    return f"job {piece.name}: removed", True


def _remove(piece: Piece, feature: Feature, machine: Machine) -> list[tuple[str, bool]]:
    match piece.kind:
        case "mcp":
            return [_remove_server(piece, agent, machine) for agent in piece.agents]
        case "skills":
            return [_unlink_skill(piece, machine)]
        case "hooks":
            return [_drop_hooks(feature, machine)]
        case "jobs":
            return [_drop_job(piece, machine)]


def check_pieces(kinds: Sequence[str]) -> None:
    """Refuse a kind of piece uninstall does not know."""
    for kind in kinds:
        if kind not in PIECES:
            raise UsageError(f'Unknown piece "{kind}" (pieces: {", ".join(PIECES)})')


def uninstall(
    names: Sequence[str],
    remove: Sequence[str],
    machine: Machine,
    *,
    path: Path | None = None,
    out: Callable[[str], None],
) -> bool:
    """Switch the features off (when on) and remove the kinds of piece named (mcp, skills, hooks by default).

    Every piece is tried; False when any failed. Nothing is removed when a feature that stays on needs one."""
    check_pieces(remove)
    kinds = [kind for kind in PIECES if kind in remove] if remove else list(DEFAULT_REMOVE)
    now = readable_choice(machine.tools_dir, path)
    for name in names:
        if name not in now.states:
            raise unknown_feature(name, now)
    if on := [name for name in names if now.states[name].on]:
        switch_off(on, machine.tools_dir, path)
    ok = True
    for name in names:
        feature = now.states[name].feature
        found, unread = _inventory(feature, machine)
        pieces = [piece for piece in found if piece.kind in kinds]
        for piece in pieces:
            for line, done in _remove(piece, feature, machine):
                out(f"{name}: {line}")
                ok = ok and done
        for kind in kinds:
            if kind in unread:
                out(f"{name}: {kind}: failed: {unread[kind]}")
                ok = False
            elif not any(piece.kind == kind for piece in pieces):
                out(f"{name}: {kind}: not there")
    return ok
