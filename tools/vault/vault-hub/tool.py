"""Set an existing project hub's summary paragraph, stack line and Key Paths table."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext
from shed.registry import load_tool_module

VAULT_HELP = load_tool_module("vault-recall").VAULT_HELP  # one wording of the vault rule for every vault tool


class Input(BaseModel):
    summary: str | None = Field(None, description="One paragraph saying what the project is and does")
    stack: str | None = Field(None, description="The stack line, e.g. 'Python 3.12 · uv · pydantic'")
    key_path: list[str] = Field(
        default_factory=list,
        description="A Key Paths row as 'path=purpose', repeatable; the rows given replace the whole table",
    )
    dry_run: bool = Field(False, description="Show which fields would change without writing the hub")
    project: str | None = Field(
        None, description="Project in the vault (default: the one the current folder maps to)"
    )
    vault: str | None = Field(None, description=VAULT_HELP)


def run(params: Input, ctx: ToolContext) -> Any:
    vault = load_tool_module("vault-recall")  # the vault library lives in that tool's folder
    root = vault.model.find_root(params.vault, ctx.cwd)
    project = vault.model.resolve_project(root, params.project, ctx.cwd)
    return vault.project.set_hub_fields(
        root,
        project,
        summary=params.summary,
        stack=params.stack,
        key_paths=params.key_path or None,
        dry_run=params.dry_run,
    )


def render(result: Any) -> str:
    if not result.changed:
        return f"nothing changed in {result.hub}"
    verb = "would set" if result.dry_run else "set"
    return f"{verb} {', '.join(result.changed)} in {result.hub}"


TOOL = Tool(
    name="vault-hub",
    description=(
        "Set an existing Obsidian project hub's summary paragraph, **Stack:** line and Key Paths table, "
        "leaving its Notes router untouched. Use it when a codebase scan fills or refreshes the hub, instead "
        "of editing the hub file by hand."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        "shed vault-hub --summary 'What the project does.' --stack 'Python · uv'",
        "shed vault-hub --key-path 'src/shed/cli.py=the shed command' --key-path 'tools/=a folder per tool'",
    ),
    version="0.1.0",
)
