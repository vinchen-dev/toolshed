"""Print one note of the vault: the second step of recall, after vault-recall has listed the hooks."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext
from shed.registry import load_tool_module

VAULT_HELP = load_tool_module("vault-recall").VAULT_HELP  # one wording of the vault rule for every vault tool


class Input(BaseModel):
    slug: str = Field(
        description="The note to print: its slug, [[slug]], slug.md, or type/slug when two share it"
    )
    project: str | None = Field(
        None, description="Project in the vault (default: the one the current folder maps to)"
    )
    vault: str | None = Field(None, description=VAULT_HELP)


def run(params: Input, ctx: ToolContext) -> Any:
    vault = load_tool_module("vault-recall")  # the vault library lives in that tool's folder
    root = vault.model.find_root(params.vault, ctx.cwd)
    project = vault.model.resolve_project(root, params.project, ctx.cwd)
    return vault.recall.open_note(root, project, params.slug)


def render(opened: Any) -> str:
    return f"== {opened.type}/{opened.slug}  ({opened.path})\n\n{opened.content.rstrip()}"


TOOL = Tool(
    name="vault-open",
    description=(
        "Print one note from the Obsidian vault, path first. Use it after vault-recall has listed the hooks, "
        "on the one slug that answers the question; it reads only that note."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        "shed vault-open --slug gcash-proposal-stuck-split-error",
        "shed vault-open --project PMS2.0_PH --slug decisions/use-clickhouse-for-reports --json",
    ),
    version="0.1.0",
)
