"""Flip the status of a plan or an investigation and fix the marker on its hub line."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from shed import Tool, ToolContext
from shed.registry import load_tool_module

VAULT_HELP = load_tool_module("vault-recall").VAULT_HELP  # one wording of the vault rule for every vault tool


class Input(BaseModel):
    slug: str = Field(description="The plan or investigation note: its slug, [[slug]] or type/slug")
    state: Literal["done", "active", "resolved", "open"] = Field(
        description="New status: done or active for a plan, resolved or open for an investigation"
    )
    date: str | None = Field(None, description="Date it was done or resolved, YYYY-MM-DD (default: today)")
    dry_run: bool = Field(False, description="Show what would change without writing it")
    project: str | None = Field(
        None, description="Project in the vault (default: the one the current folder maps to)"
    )
    vault: str | None = Field(None, description=VAULT_HELP)


def run(params: Input, ctx: ToolContext) -> Any:
    vault = load_tool_module("vault-recall")  # the vault library lives in that tool's folder
    root = vault.model.find_root(params.vault, ctx.cwd)
    project = vault.model.resolve_project(root, params.project, ctx.cwd)
    return vault.write.mark(root, project, params.slug, params.state, params.date, params.dry_run)


def render(marked: Any) -> str:
    verb = "would mark" if marked.dry_run else "marked"
    lines = [f"{verb} {marked.path} as {marked.state}"]
    if marked.hub_entry:
        lines.append(f"hub entry: {marked.hub_entry}")
    lines += [f"note: {n}" for n in marked.notes]
    return "\n".join(lines)


TOOL = Tool(
    name="vault-mark",
    description=(
        "Set a plan's status (active, done) or an investigation's (open, resolved) in the Obsidian vault, "
        "stamp the date, and fix the (done) or (open) marker on its hub line. Use it when a plan is finished "
        "or an investigation is settled."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        "shed vault-mark --slug stale-grid-requery --state done",
        "shed vault-mark --slug investigations/late-deposit --state resolved --date 2026-12-02",
    ),
    version="0.1.0",
)
