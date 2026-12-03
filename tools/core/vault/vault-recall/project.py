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
