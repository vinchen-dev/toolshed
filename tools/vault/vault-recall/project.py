"""A project in the vault: scaffold its folders and hub, stamp versions, and start a vault that has none."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from . import frontmatter, kit, model
from .model import GENERATED, NONE_YET, TYPES, VaultError
from .write import one_line


@dataclass
class Inited:
    project: str
    hub: str
    created: list[str]
    dry_run: bool


@dataclass
class Change:
    path: str
    field: str
    old: str | None
    new: str


@dataclass
class HubSet:
    project: str
    hub: str
    changed: list[str]  # the fields whose text changed: summary, stack, key paths
    dry_run: bool


def create_vault(root: Path, dry_run: bool = False) -> list[str]:
    """Make `root` a vault: Projects/, and a starting Home.md from the shed's docs. Returns what was missing.

    Nothing that exists is overwritten, so a second run completes a first one that was interrupted.
    """
    projects, home = root / "Projects", root / "Home.md"
    created = [str(path) for path in (projects, home) if not path.exists()]
    if not dry_run:
        projects.mkdir(parents=True, exist_ok=True)
        if not home.exists():
            shutil.copyfile(kit.KIT_DIR / "Home.md", home)
    return created


def build_hub(
    project: str, repo: str, versions: dict[str, str], summary: str | None, stack: str | None
) -> str:
    return "\n".join(
        [
            "---",
            "tags:",
            "  - project",
            f"project: {project}",
            "status: active",
            f"repo: {repo}",
            f'format_version: "{versions["format"]}"',
            f'setup_version: "{versions["setup"]}"',
            "---",
            "",
            f"# {project}",
            "",
            one_line(summary) if summary else "<One-paragraph summary.>",
            "",
            f"**Stack:** {one_line(stack) if stack else '<tech · tech · tech>'}",
            "",
            "## Notes",
            "",
            "### Preferences (`preferences/`)",
            NONE_YET,
            "",
            f"### Graph (`{GENERATED}/`)",
            "<!-- @generated — rebuilt by graphify post-commit hook -->",
            'Auto-generated code graph. Query via `graphify query "<question>"` '
            "rather than reading individual nodes.",
            "<!-- /@generated -->",
            "",
            "## Key Paths",
            "",
            "| Path | Purpose |",
            "|------|---------|",
            "",
        ]
    )


def init_project(
    root: Path,
    project: str,
    repo: str,
    summary: str | None = None,
    stack: str | None = None,
    dry_run: bool = False,
) -> Inited:
    if not project or project.startswith(".") or any(sep in project for sep in "/\\"):
        raise VaultError(f"{project!r} is not a usable project folder name")
    base = model.project_dir(root, project)
    hub_file = model.hub_path(root, project)
    if hub_file.exists():
        raise VaultError(f"{project} already has a hub at {hub_file}; init never overwrites one")
    repo_path = Path(repo).expanduser().resolve()
    if not repo_path.is_dir():
        raise VaultError(f"repo {repo_path} is not a folder")
    created = [str(base / kind) for kind in TYPES if not (base / kind).is_dir()]
    hub_text = build_hub(project, str(repo_path), kit.registry(), summary, stack)
    if not dry_run:
        for kind in TYPES:
            (base / kind).mkdir(parents=True, exist_ok=True)
        model.write(hub_file, hub_text)
    return Inited(project, str(hub_file), [*created, str(hub_file)], dry_run)


# ---------------------------------------------------------------- hub fields

STACK = "**Stack:**"
CELL_PIPE = chr(92) + "|"  # a pipe escaped so it stays inside its table cell


def _track(old: list[str], new: list[str], name: str, changed: list[str]) -> list[str]:
    if new != old:
        changed.append(name)
    return new


def _title(lines: list[str], start: int) -> int:
    at = next((i for i in range(start, len(lines)) if lines[i].startswith("# ")), None)
    if at is None:
        raise VaultError("the hub has no `# <project>` title line to place the summary under")
    return at


def _section_after(lines: list[str], start: int) -> int:
    return next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))


def _with_summary(lines: list[str], body: int, summary: str) -> list[str]:
    title = _title(lines, body)
    limit = _section_after(lines, title + 1)
    stack = next((i for i in range(title + 1, limit) if lines[i].startswith(STACK)), limit)
    return [*lines[: title + 1], "", summary, "", *lines[stack:]]


def _with_stack(lines: list[str], body: int, stack: str) -> list[str]:
    title = _title(lines, body)
    limit = _section_after(lines, title + 1)
    line = f"{STACK} {stack}"
    at = next((i for i in range(title + 1, limit) if lines[i].startswith(STACK)), None)
    if at is not None:
        return [*lines[:at], line, *lines[at + 1 :]]
    end = limit
    while end > title + 1 and not lines[end - 1].strip():
        end -= 1
    return [*lines[:end], "", line, "", *lines[limit:]]


def _with_key_paths(lines: list[str], rows: list[tuple[str, str]]) -> list[str]:
    table = [
        "| Path | Purpose |",
        "|------|---------|",
        *(f"| `{path}` | {purpose.replace('|', CELL_PIPE)} |" for path, purpose in rows),
    ]
    at = next((i for i, line in enumerate(lines) if line.strip().lower() == "## key paths"), None)
    if at is None:
        end = len(lines)
        while end and not lines[end - 1].strip():
            end -= 1
        return [*lines[:end], "", "## Key Paths", "", *table]
    end = _section_after(lines, at + 1)
    return [*lines[: at + 1], "", *table, "", *lines[end:]]


def key_path(raw: str) -> tuple[str, str]:
    """`path=purpose` as (path, purpose); VaultError when either side is empty."""
    path, sep, purpose = raw.partition("=")
    path, purpose = path.strip().strip("`"), one_line(purpose)
    if not sep or not path or not purpose:
        raise VaultError(f"--key-path {raw!r} is not `path=purpose`")
    return path, purpose


def set_hub_fields(
    root: Path,
    project: str,
    summary: str | None = None,
    stack: str | None = None,
    key_paths: list[str] | None = None,
    dry_run: bool = False,
) -> HubSet:
    """Set an existing hub's summary paragraph, stack line and Key Paths table; the router is untouched."""
    if summary is None and stack is None and not key_paths:
        raise VaultError("pass --summary, --stack or --key-path; there is nothing to set")
    hub_file = model.hub_path(root, project)
    if not hub_file.is_file():
        raise VaultError(
            f"{project} has no hub; create it with `shed vault-init --project {project} --repo <path>`"
        )
    summary = None if summary is None else one_line(summary)
    stack = None if stack is None else one_line(stack)
    for name, value in (("summary", summary), ("stack", stack)):
        if value == "":
            raise VaultError(f"--{name} is empty")
    rows = [key_path(raw) for raw in key_paths or []]
    original = model.read(hub_file)
    fm_lines, _ = frontmatter.split_frontmatter(original)
    body = len(fm_lines) + 2 if fm_lines is not None else 0
    lines = original.splitlines()
    changed: list[str] = []
    if summary is not None:
        lines = _track(lines, _with_summary(lines, body, summary), "summary", changed)
    if stack is not None:
        lines = _track(lines, _with_stack(lines, body, stack), "stack", changed)
    if rows:
        lines = _track(lines, _with_key_paths(lines, rows), "key paths", changed)
    if changed and not dry_run:
        while lines and not lines[-1].strip():
            lines.pop()
        model.write(hub_file, "\n".join(lines) + "\n")
    return HubSet(project, str(hub_file), changed, dry_run)


# ---------------------------------------------------------------- bump


def bump(root: Path, projects: list[str], notes: bool = False, dry_run: bool = False) -> list[Change]:
    """Stamp hubs with the registry's versions; with notes=True also every note's format_version."""
    versions = kit.registry()
    changes: list[Change] = []

    def stamp(path: Path, wanted: dict[str, str]) -> None:
        text = model.read(path)
        meta, _ = frontmatter.meta_of(text)
        if meta is None:
            return
        updates = {key: f'"{value}"' for key, value in wanted.items() if meta.get(key) != value}
        if not updates:
            return
        for key in updates:
            changes.append(Change(str(path), key, meta.get(key), wanted[key]))
        if not dry_run:
            model.write(path, frontmatter.set_frontmatter(text, updates))

    for project in projects:
        hub_file = model.hub_path(root, project)
        if hub_file.is_file():
            stamp(hub_file, {"format_version": versions["format"], "setup_version": versions["setup"]})
        if notes:
            for note in model.note_files(root, project):
                stamp(note.path, {"format_version": versions["format"]})
    return changes
