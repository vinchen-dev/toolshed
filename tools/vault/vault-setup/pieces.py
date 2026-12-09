"""The machine-level vault setup, one piece at a time; each checks first and acts only when it is missing."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from shutil import which
from types import ModuleType
from typing import Literal

from shed import ShResult, ToolError, sh

State = Literal["already", "done", "would", "skipped", "failed"]
OBSIDIAN_APP = Path("/Applications/Obsidian.app")
GRAPHIFY_SKILL = {"claude": ".claude/skills/graphify/SKILL.md", "codex": ".codex/skills/graphify/SKILL.md"}
OBSIDIAN_SITE = "install it from https://obsidian.md"
INSTALL_TIMEOUT_S = 300
SKILL_TIMEOUT_S = 120
APP_TIMEOUT_S = 600


@dataclass
class Piece:
    name: str
    state: State
    detail: str


def on_macos() -> bool:
    """Whether this machine is a Mac. Patched in tests."""
    return sys.platform == "darwin"


def _run(cmd: str, args: list[str], timeout: int) -> ShResult | str:
    """The finished command, or why it could not start (missing, timed out)."""
    try:
        return sh(cmd, args, allow_failure=True, timeout=timeout)
    except ToolError as exc:
        return str(exc)


def _outcome(name: str, done: str, result: ShResult | str) -> Piece:
    if isinstance(result, str):
        return Piece(name, "failed", result)
    if result.code == 0:
        return Piece(name, "done", done)
    lines = (result.stderr.strip() or result.stdout.strip()).splitlines()
    return Piece(name, "failed", lines[-1] if lines else f"exited with {result.code}")


def agents_present(vault: ModuleType) -> list[str]:
    """The agents whose home folder exists on this machine, in the order the library lists them."""
    return list(vault.doctor.skill_folders())


def uv_tool_bin(home: Path) -> Path:
    """Where `uv tool install` puts commands, in uv's order of lookup.

    $UV_TOOL_BIN_DIR, $XDG_BIN_HOME, $XDG_DATA_HOME/../bin, else ~/.local/bin; read, not asked of uv.
    """
    for name, below in (("UV_TOOL_BIN_DIR", ""), ("XDG_BIN_HOME", ""), ("XDG_DATA_HOME", "../bin")):
        value = os.environ.get(name, "").strip()
        if value:
            return (Path(value) / below).resolve() if below else Path(value)
    return home / ".local" / "bin"


def vault_folder(vault: ModuleType, root: Path, dry_run: bool) -> Piece:
    if vault.model.is_vault(root):
        return Piece("vault", "already", str(root))
    vault.project.create_vault(root, dry_run)
    if dry_run:
        return Piece("vault", "would", f"would create {root} (Projects/, Home.md)")
    return Piece("vault", "done", f"created {root} (Projects/, Home.md)")


def graphify_path(home: Path) -> str | None:
    """The graphify command: on PATH, else in uv's tool folder (a fresh install is often not on PATH)."""
    found = which("graphify")
    if found:
        return found
    candidate = uv_tool_bin(home) / "graphify"
    return str(candidate) if candidate.is_file() else None


def graphify_command(vault: ModuleType, dry_run: bool) -> Piece:
    if which("graphify"):
        return Piece("graphify", "already", "graphify is on PATH")
    found = graphify_path(vault.doctor.home())
    if found:
        return Piece("graphify", "already", f"installed at {found}, not on PATH (run `uv tool update-shell`)")
    if dry_run:
        return Piece("graphify", "would", "uv tool install graphifyy")
    return _outcome(
        "graphify",
        "uv tool install graphifyy",
        _run("uv", ["tool", "install", "graphifyy"], INSTALL_TIMEOUT_S),
    )


def graphify_skills(vault: ModuleType, dry_run: bool) -> list[Piece]:
    home = vault.doctor.home()
    graphify = graphify_path(home)  # looked up after the graphify piece, which may just have installed it
    found: list[Piece] = []
    for agent in agents_present(vault):
        name = f"graphify skill ({agent})"
        skill = home / GRAPHIFY_SKILL[agent]
        args = ["install", "--platform", agent]
        if skill.is_file():
            found.append(Piece(name, "already", f"~/{GRAPHIFY_SKILL[agent]}"))
        elif dry_run:
            found.append(Piece(name, "would", "graphify " + " ".join(args)))
        elif graphify is None:
            found.append(Piece(name, "skipped", "graphify is not installed"))
        else:
            found.append(_outcome(name, "graphify " + " ".join(args), _run(graphify, args, SKILL_TIMEOUT_S)))
    return found


def obsidian_app(dry_run: bool) -> Piece:
    name = "obsidian app"
    if not on_macos():
        return Piece(name, "skipped", OBSIDIAN_SITE)
    if OBSIDIAN_APP.exists():
        return Piece(name, "already", str(OBSIDIAN_APP))
    if which("brew") is None:
        return Piece(name, "skipped", f"no Homebrew; {OBSIDIAN_SITE}")
    if dry_run:
        return Piece(name, "would", "brew install --cask obsidian")
    return _outcome(
        name, "brew install --cask obsidian", _run("brew", ["install", "--cask", "obsidian"], APP_TIMEOUT_S)
    )
