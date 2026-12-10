"""Stamp project hubs (and, when asked, their notes) with the versions the registry holds now."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext
from shed.registry import load_tool_module

VAULT_HELP = load_tool_module("vault-recall").VAULT_HELP  # one wording of the vault rule for every vault tool


class Input(BaseModel):
    all: bool = Field(False, description="Stamp every project")
    notes: bool = Field(False, description="Also stamp each note's format_version, not only the hubs")
    dry_run: bool = Field(False, description="Show what would be set without writing it")
    project: str | None = Field(
        None,
        description="Project in the vault (default: the one the current folder maps to, else every project)",
    )
    vault: str | None = Field(None, description=VAULT_HELP)


@dataclass
class Bumped:
    changes: list[Any]
    """One per field that was behind: path, field, old, new."""
    dry_run: bool


def run(params: Input, ctx: ToolContext) -> Bumped:
    vault = load_tool_module("vault-recall")  # the vault library lives in that tool's folder
    root = vault.model.find_root(params.vault, ctx.cwd)
    projects = vault.model.scope(root, params.project, params.all, ctx.cwd)
    changes = vault.project.bump(root, projects, notes=params.notes, dry_run=params.dry_run)
    return Bumped(changes=changes, dry_run=params.dry_run)


def render(bumped: Bumped) -> str:
    verb = "would set" if bumped.dry_run else "set"
    lines = [f"{verb} {c.field} {c.old} -> {c.new}  {c.path}" for c in bumped.changes]
    return "\n".join(lines) if lines else "every hub already carries the registry's versions"


TOOL = Tool(
    name="vault-bump",
    description=(
        "Stamp project hubs in the Obsidian vault with the format and setup versions the registry holds "
        "(docs/vault/VERSIONS.md), and with --notes each note's format_version too. Use it after a project "
        "was migrated to a new version, or after the registry moved without a structural change."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        "shed vault-bump --dry-run",
        "shed vault-bump --all",
        "shed vault-bump --project PMS2.0_PH --notes",
    ),
    version="0.1.0",
)
