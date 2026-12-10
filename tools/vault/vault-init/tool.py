"""Scaffold a project in the vault: its seven type folders and its hub. Can also start the vault itself."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext
from shed.registry import load_tool_module

VAULT_HELP = load_tool_module("vault-recall").VAULT_HELP  # one wording of the vault rule for every vault tool


class Input(BaseModel):
    project: str = Field(description="Name of the project folder to create under the vault's Projects/")
    repo: str = Field(
        description="The project's code folder, read against the current folder; kept in the hub"
    )
    summary: str | None = Field(
        None, description="One-paragraph summary for the hub (default: a placeholder)"
    )
    stack: str | None = Field(
        None, description="Stack line for the hub, e.g. 'Python · uv' (default: a placeholder)"
    )
    create_vault: bool = Field(
        False,
        description="When the vault folder has no Projects/ yet, create it with a starting Home.md first; "
        "without this a missing vault is refused",
    )
    dry_run: bool = Field(False, description="Show what would be created without writing it")
    vault: str | None = Field(None, description=VAULT_HELP)


def run(params: Input, ctx: ToolContext) -> Any:
    vault = load_tool_module("vault-recall")  # the vault library lives in that tool's folder
    repo = str(ctx.cwd / Path(params.repo).expanduser())
    started: list[str] = []
    if params.create_vault:
        root = vault.model.vault_path(params.vault, ctx.cwd)
        # A dry pass first: a bad project name or repo is refused before any folder exists.
        vault.project.init_project(root, params.project, repo, params.summary, params.stack, dry_run=True)
        started = vault.project.create_vault(root, params.dry_run)
    else:
        root = vault.model.find_root(params.vault, ctx.cwd)
    inited = vault.project.init_project(
        root, params.project, repo, params.summary, params.stack, params.dry_run
    )
    inited.created = [*started, *inited.created]
    return inited


def render(inited: Any) -> str:
    verb = "would create" if inited.dry_run else "created"
    return "\n".join(f"{verb} {path}" for path in inited.created)


TOOL = Tool(
    name="vault-init",
    description=(
        "Create a project in the Obsidian vault: its seven type folders and a hub stamped with the current "
        "format and setup versions. It never overwrites a hub. With --create-vault it first makes the vault "
        "folder itself (Projects/ and a starting Home.md) on a machine that has none."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        "shed vault-init --project tool-shed --repo .",
        "shed vault-init --project tool-shed --repo . --create-vault --dry-run",
    ),
    version="0.1.0",
)
