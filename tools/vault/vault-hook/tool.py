"""Make a repo's graphify post-commit hook re-export the graph into its project folder in the vault."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext
from shed.registry import load_tool_module

VAULT_HELP = load_tool_module("vault-recall").VAULT_HELP  # one wording of the vault rule for every vault tool

VERBS = {"installed": "added the vault export to", "retargeted": "re-pointed the export in"}


class Input(BaseModel):
    repo: str | None = Field(
        None,
        description="The project's code folder, read against the current folder (default: the hub's repo)",
    )
    dry_run: bool = Field(False, description="Show what would change without editing the hook")
    project: str | None = Field(
        None, description="Project in the vault (default: the one the current folder maps to)"
    )
    vault: str | None = Field(None, description=VAULT_HELP)


def run(params: Input, ctx: ToolContext) -> Any:
    vault = load_tool_module("vault-recall")  # the vault library lives in that tool's folder
    root = vault.model.find_root(params.vault, ctx.cwd)
    project = vault.model.resolve_project(root, params.project, ctx.cwd)
    repo = ctx.cwd / Path(params.repo).expanduser() if params.repo else None
    return vault.hook.hook_install(root, project, repo, params.dry_run)


def render(result: Any) -> str:
    prefix = "(dry run) " if result.dry_run else ""
    verb = VERBS.get(result.action, "export already wired in")
    return f"{prefix}{verb} {result.file}\nexports to {result.export_dir}"


TOOL = Tool(
    name="vault-hook",
    description=(
        "Add the Obsidian export to a repo's graphify post-commit hook, or re-point it when the vault moved, "
        "so every commit refreshes the project's graphify-auto/ folder in the vault. Run it after "
        "`graphify hook install`, and when vault-status says the hook does not export to the vault."
    ),
    input=Input,
    run=run,
    render=render,
    examples=("shed vault-hook", "shed vault-hook --repo . --dry-run"),
    version="0.1.0",
)
