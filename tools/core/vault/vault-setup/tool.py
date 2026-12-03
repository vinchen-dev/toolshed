"""Set up the vault side of this machine: the vault folder, Graphify and its skill, the global directives and
the Obsidian app, each only when it is missing. `shed update` runs it on every update (ON_UPDATE)."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field

from shed import Tool, ToolContext
from shed.registry import load_tool_module

from . import directives, pieces
from .pieces import Piece

VAULT_HELP = load_tool_module(
    "vault-recall"
).VAULT_HELP  # one wording of the vault rule for all the vault tools
ON_UPDATE = True


class Input(BaseModel):
    dry_run: bool = Field(False, description="Say what would be done without installing or writing anything")
    vault: str | None = Field(None, description=VAULT_HELP)


@dataclass
class SetupResult:
    pieces: list[Piece]
    """One per piece, in order: name, state (already, done, would, skipped, failed) and detail."""
    dry_run: bool


def run(params: Input, ctx: ToolContext) -> SetupResult:
    vault = load_tool_module("vault-recall")  # the vault library lives in that tool's folder
    root = vault.model.vault_path(params.vault, ctx.cwd)
    found = [
        pieces.vault_folder(vault, root, params.dry_run),
        pieces.graphify_command(vault, params.dry_run),
        *pieces.graphify_skills(vault, params.dry_run),
        *directives.directive_pieces(vault, pieces.agents_present(vault), params.dry_run),
        pieces.obsidian_app(params.dry_run),
    ]
    return SetupResult(pieces=found, dry_run=params.dry_run)


def render(result: SetupResult) -> str:
    return "\n".join(f"{p.name}: {p.state} — {p.detail}" for p in result.pieces)


TOOL = Tool(
    name="vault-setup",
    description=(
        "Set up the vault side of this machine, each piece only when it is missing: the vault folder, "
        "Graphify and its /graphify skill, the Knowledge Graph and Vault Recall directives in the agents' "
        "global instruction files, and the Obsidian app. `shed update` runs it; run it by hand to see what "
        "is missing (--dry-run changes nothing)."
    ),
    input=Input,
    run=run,
    render=render,
    examples=("shed vault-setup --dry-run", "shed vault-setup"),
    version="0.1.0",
)
