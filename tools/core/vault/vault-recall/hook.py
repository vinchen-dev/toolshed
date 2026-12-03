"""The repo side of a wired project: graphify's post-commit hook and the vault export inside it."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from shed import ToolError, sh

from . import model
from .model import GENERATED, VaultError

HOOK_MARKER = "graphify-hook-start"
EXPORT_TAG = "# graphify-obsidian-export (added by shed vault-hook)"
_EXPORT_LINE = re.compile(r"^(?P<indent>[ \t]*)_obsidian_dir[ \t]*=[ \t]*(?P<value>.+)$", re.M)
_QUOTED = re.compile(r"""(['"])(.+?)\1""")
_ANCHOR = re.compile(r"^(?P<indent>[ \t]*)_rebuild_code\(.*\)[ \t]*$", re.M)


@dataclass
class HookResult:
    project: str
    file: str
    action: str  # installed | retargeted | already
    export_dir: str
    dry_run: bool


def git(repo: Path, *args: str) -> str | None:
    """A git answer about `repo`, or None when git is missing, times out or says no."""
    try:
        done = sh("git", ["-C", str(repo), *args], allow_failure=True, timeout=20)
    except ToolError:
        return None
    return done.stdout.strip() if done.code == 0 else None


def hook_file(repo: Path) -> Path | None:
    """The post-commit hook that holds graphify's block (git's hooks path, .git/hooks, or .husky)."""
    candidates: list[Path] = []
    effective = git(repo, "rev-parse", "--git-path", "hooks/post-commit")
    if effective:
        path = Path(effective)
        candidates.append(path if path.is_absolute() else repo / path)
    candidates += [repo / ".git" / "hooks" / "post-commit", repo / ".husky" / "post-commit"]
    for candidate in candidates:
        if candidate.is_file() and HOOK_MARKER in model.read(candidate):
            return candidate
    return None


def export_target(hook_text: str) -> str | None:
    """Where the hook exports the graph to, read from its `_obsidian_dir = '...'` line."""
    for found in _EXPORT_LINE.finditer(hook_text):
        quoted = _QUOTED.search(found.group("value"))
        if quoted:
            return os.path.expanduser(quoted.group(2))
    return None


def _export_block(pad: str, export_dir: str) -> str:
    lines = [
        f"{pad}{EXPORT_TAG}",
        f"{pad}import subprocess as _sp",
        f"{pad}_obsidian_dir = '{export_dir}'",
        f"{pad}_r = _sp.run([sys.executable, '-m', 'graphify', 'export', 'obsidian', '--dir', _obsidian_dir],"
        " cwd=str(_root), capture_output=True, text=True)",
        f"{pad}print('[graphify hook] Obsidian vault updated -> ' + _obsidian_dir) if _r.returncode == 0 "
        "else print('[graphify hook] Obsidian export warning: ' + _r.stderr.strip())",
    ]
    return "\n".join(lines)


def hook_install(root: Path, project: str, repo: Path | None = None, dry_run: bool = False) -> HookResult:
    """Make the repo's graphify post-commit hook re-export the graph into this project's graphify-auto/."""
    repo_path = repo.resolve() if repo else model.repo_of(root, project)
    if repo_path is None or not repo_path.is_dir():
        raise VaultError(f"no repo for {project}: pass --repo <path> or fix the hub's `repo:` ({repo_path})")
    hook = hook_file(repo_path)
    if hook is None:
        raise VaultError(
            f"{repo_path} has no graphify post-commit hook; run `graphify hook install` there first"
        )
    export_dir = (model.project_dir(root, project) / GENERATED).resolve().as_posix() + "/"
    if any(char in export_dir for char in "'\"$`\\"):
        raise VaultError(
            f"cannot embed {export_dir} in a shell hook safely; patch the hook by hand (runbook Step 6)"
        )
    text = model.read(hook)
    current = export_target(text)
    line = _EXPORT_LINE.search(text)
    if current is not None and Path(current).resolve() == Path(export_dir).resolve():
        return HookResult(project, str(hook), "already", export_dir, dry_run)
    if current is not None and line is not None:
        patched = (
            text[: line.start()]
            + f"{line.group('indent')}_obsidian_dir = '{export_dir}'"
            + text[line.end() :]
        )
        action = "retargeted"
    else:
        anchor = _ANCHOR.search(text)
        if anchor is None:
            raise VaultError(
                f"{hook} has no `_rebuild_code(...)` call to hook into (graphify changed its hook); "
                "patch it by hand (runbook Step 6)"
            )
        patched = (
            text[: anchor.end()]
            + "\n"
            + _export_block(anchor.group("indent"), export_dir)
            + text[anchor.end() :]
        )
        action = "installed"
    if not dry_run:
        with open(
            hook, "w", encoding="utf-8", newline=""
        ) as handle:  # in place, so the hook stays executable
            handle.write(patched)
    return HookResult(project, str(hook), action, export_dir, dry_run)
