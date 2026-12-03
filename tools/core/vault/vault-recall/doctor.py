"""Is the setup healthy: the standard docs against their registry, project wiring, skills, directives."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from shed import skills as shed_skills
from shed.lib.manila import format_manila

from . import frontmatter, kit, model
from .check import version_gap
from .hook import export_target, git, hook_file
from .model import GENERATED, TAGS, TYPES

AGENTS = {
    "claude": {"home": ".claude", "skills": ".claude/skills", "instructions": ".claude/CLAUDE.md"},
    "codex": {"home": ".codex", "skills": ".agents/skills", "instructions": ".codex/AGENTS.md"},
}
LINK_COMMAND = {"claude": "shed skills link", "codex": "shed skills link ~/.agents/skills"}
DIRECTIVES = ("Knowledge Graph", "Vault Recall")
SKILL_GROUP = "core/vault"
STALE_AFTER = 86400  # an export older than the repo's HEAD commit by more than a day is stale
_TOP_ENTRY = re.compile(r"^###\s+(\d+\.\d+\.\d+)\b", re.M)
_TYPE_ROW = re.compile(r"^\|\s*`(?P<folder>[a-z-]+)/`\s*\|[^|]*\|(?P<tags>[^|]*)\|", re.M)
RETIRED = re.compile(r"\bovault\b")


def home() -> Path:
    """The home folder whose agent folders are inspected. Patched in tests."""
    return Path.home()


def skills_dir() -> Path:
    """The shed's skills folder. Patched in tests."""
    return shed_skills.SKILLS_DIR


@dataclass
class Wiring:
    project: str
    repo: str | None
    hub_format: str | None
    hub_setup: str | None
    hook: str | None = None
    export_dir: str | None = None
    last_export: str | None = None
    head: str | None = None
    problems: list[str] = field(default_factory=list)


@dataclass
class SkillState:
    skill: str
    agent: str
    path: str
    state: str  # linked | missing | conflict


@dataclass
class Status:
    root: str
    registry: dict[str, str]
    docs: list[str] = field(default_factory=list)
    projects: list[Wiring] = field(default_factory=list)
    skills: list[SkillState] = field(default_factory=list)
    directives: list[str] = field(default_factory=list)


def _stamp(seconds: float | None) -> str | None:
    return None if seconds is None else format_manila(seconds)


def vault_skills() -> list[shed_skills.Skill]:
    return [skill for skill in shed_skills.list_skills(skills_dir()) if skill.group == SKILL_GROUP]


# ---------------------------------------------------------------- version docs


def _frontmatter(path: Path) -> frontmatter.Meta:
    return (frontmatter.meta_of(model.read(path))[0] or {}) if path.is_file() else {}


def docs_findings() -> list[str]:
    """Places where the standard docs disagree with the VERSIONS.md registry or with the tools."""
    found: list[str] = []
    registry = kit.registry()
    docs = kit.KIT_DIR

    def expect(label: str, have: str | None, want: str) -> None:
        if have != want:
            found.append(f"{label} is {have or 'missing'}; the registry says {want}")

    fmt, setup = registry["format"], registry["setup"]
    format_doc = docs / "FORMAT.md"
    expect("FORMAT.md format_version", _frontmatter(format_doc).get("format_version"), fmt)
    if format_doc.is_file():
        text = model.read(format_doc)
        title = re.search(r"^#\s+.*?v(\d+\.\d+\.\d+)\s*$", text, re.M)
        if title:
            expect("FORMAT.md title version", title.group(1), fmt)
        declared = {
            row.group("folder"): tuple(re.findall(r"`([a-z-]+)`", row.group("tags")))
            for row in _TYPE_ROW.finditer(text)
        }
        if declared and declared != {kind: TAGS[kind] for kind in TYPES}:
            found.append(
                "FORMAT.md's Note Types table and the vault tools' built-in types differ "
                f"(FORMAT: {declared}); update tools/core/vault/vault-recall/model.py"
            )
    runbook = _frontmatter(docs / kit.RUNBOOK)
    expect(f"{kit.RUNBOOK} doc_version", runbook.get("doc_version"), setup)
    expect(f"{kit.RUNBOOK} aligns_with_format", runbook.get("aligns_with_format"), fmt)
    expect(
        "How to Setup.md mirrors_setup", _frontmatter(docs / "How to Setup.md").get("mirrors_setup"), setup
    )
    for name, want in (("format", fmt), ("setup", setup)):
        log = docs / "versions" / f"{name}.md"
        if log.is_file():
            top = _TOP_ENTRY.search(model.read(log))
            expect(f"versions/{name}.md top entry", top.group(1) if top else None, want)
    for skill in vault_skills():
        named = _frontmatter(skill.path / "SKILL.md").get("name")
        if named != skill.name:
            found.append(f"skills/{SKILL_GROUP}/{skill.name}/SKILL.md has name `{named}`")
    return found


# ---------------------------------------------------------------- project wiring


def newest_export(folder: Path) -> float | None:
    if not folder.is_dir():
        return None
    newest: float | None = None
    with os.scandir(folder) as entries:
        for entry in entries:
            if entry.name.endswith(".md") and not model.is_junk(entry.name):
                mtime = entry.stat().st_mtime
                newest = mtime if newest is None or mtime > newest else newest
    return newest


def _repo_problems(state: Wiring, repo: Path, export_dir: Path, exported: float | None) -> None:
    head = git(repo, "log", "-1", "--format=%ct")
    head_time = float(head) if head and head.isdigit() else None
    state.head = _stamp(head_time)
    if not (repo / "graphify-out" / "graph.json").is_file():
        state.problems.append("no graphify-out/graph.json: the graph was never built (`/graphify`)")
    if not (repo / ".graphifyignore").is_file():
        state.problems.append(
            "no .graphifyignore (setup Step 3): "
            "only .gitignore keeps generated and vendored folders out of the graph"
        )
    hook = hook_file(repo)
    if hook is None:
        state.problems.append(
            "no graphify post-commit hook (`graphify hook install`, then `shed vault-hook`)"
        )
    else:
        state.hook = str(hook)
        target = export_target(model.read(hook))
        state.export_dir = target
        if target is None:
            state.problems.append("post-commit hook does not export to the vault (`shed vault-hook`)")
        elif Path(target).resolve() != export_dir.resolve():
            state.problems.append(f"hook exports to {target}, not this vault (`shed vault-hook`)")
    if exported is None:
        state.problems.append("graphify-auto/ is empty: the graph was never exported")
    elif head_time is not None and head_time - exported > STALE_AFTER:
        state.problems.append(
            f"graph export is stale: last export {state.last_export}, repo HEAD {state.head} "
            f"(`graphify export obsidian --dir {export_dir.as_posix()}/` from the repo)"
        )


def wiring(root: Path, project: str, registry: dict[str, str]) -> Wiring:
    meta = model.hub_meta(root, project)
    repo_raw = meta.get("repo")
    state = Wiring(project, repo_raw, meta.get("format_version"), meta.get("setup_version"))
    if not model.hub_path(root, project).is_file():
        state.problems.append("no hub")
        return state
    for key, name in (("format_version", "format"), ("setup_version", "setup")):
        if version_gap(meta.get(key), registry[name]) == "behind":  # a PATCH gap needs no migration
            state.problems.append(f"{key} {meta.get(key)} is behind {registry[name]} (`shed vault-bump`)")
    export_dir = model.project_dir(root, project) / GENERATED
    exported = newest_export(export_dir)
    state.last_export = _stamp(exported)
    if not repo_raw:
        state.problems.append("hub has no `repo:`")
        return state
    repo = Path(str(repo_raw)).expanduser()
    if not repo.is_dir():
        state.problems.append(
            f"repo {repo_raw} does not exist on this machine (moved? fix the hub's `repo:`)"
        )
    elif git(repo, "rev-parse", "--git-dir") is None:
        state.problems.append("repo is not a git repository")
    else:
        _repo_problems(state, repo, export_dir, exported)
    return state


# ---------------------------------------------------------------- skills and directives


def skill_folders() -> dict[str, Path]:
    """The skill folder of each agent whose home folder exists on this machine."""
    base = home()
    return {name: base / spec["skills"] for name, spec in AGENTS.items() if (base / spec["home"]).is_dir()}


def link_state(source: Path, target: Path) -> str:
    """linked: the shed's link is there. missing: nothing is. conflict: something else sits at that path."""
    if target.is_symlink():
        if not target.exists():
            return "missing"  # a dangling link; `shed skills link` replaces it
        return "linked" if target.resolve() == source.resolve() else "conflict"
    return "conflict" if target.exists() else "missing"


def skills_status() -> list[SkillState]:
    return [
        SkillState(skill.name, agent, str(folder / skill.name), link_state(skill.path, folder / skill.name))
        for agent, folder in skill_folders().items()
        for skill in vault_skills()
    ]


def section_span(text: str, heading: str) -> tuple[int, int, int] | None:
    """(start of the `# heading` line, end of that line, start of the next top-level heading or the end of the
    text); None when the heading is absent."""
    start = re.search(rf"^#\s+{re.escape(heading)}\b.*$", text, re.M)
    if start is None:
        return None
    following = re.search(r"^#\s+\S", text[start.end() :], re.M)
    return start.start(), start.end(), start.end() + following.start() if following else len(text)


def section(text: str, heading: str) -> str | None:
    """The text under a top-level `# heading`, up to the next one; None when the heading is absent."""
    span = section_span(text, heading)
    return None if span is None else text[span[1] : span[2]]


def directives() -> list[str]:
    """What is wrong with the two global directives, per agent present on this machine."""
    base = home()
    problems: list[str] = []
    for agent, spec in AGENTS.items():
        if not (base / spec["home"]).is_dir():
            continue
        path = base / spec["instructions"]
        text = model.read(path) if path.is_file() else ""
        for heading in DIRECTIVES:
            if section(text, heading) is None:
                problems.append(f"{agent}: `# {heading}` directive is missing from ~/{spec['instructions']}")
        recall = section(text, "Vault Recall")
        if recall is not None and RETIRED.search(recall):
            problems.append(
                f"{agent}: the # Vault Recall directive in ~/{spec['instructions']} still names ovault; "
                f"replace it with the text in docs/vault/{kit.RUNBOOK} (Step 2)"
            )
    return problems


# ---------------------------------------------------------------- status


def status(root: Path, projects: list[str]) -> Status:
    registry = kit.registry()
    return Status(
        str(root),
        registry,
        docs_findings(),
        [wiring(root, project, registry) for project in projects],
        skills_status(),
        directives(),
    )
