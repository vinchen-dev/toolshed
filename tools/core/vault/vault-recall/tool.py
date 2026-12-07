"""Rank a project's note hooks against a question, the way the vault's recall protocol says.

The project hub (Projects/<project>/<project>.md) routes every note with a one-line hook; this tool reads the
hub and the index notes it routes, never the notes themselves, and `vault-open` then opens exactly one.

This folder also holds the vault library the other vault tools call: they load this module through the
registry and use the modules imported below.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from shed import Tool, ToolContext

from . import check, doctor, frontmatter, hook, inventory, kit, model, project, recall, scan, scan_doc, write
from .recall import Recall

__all__ = [
    "TOOL",
    "check",
    "doctor",
    "frontmatter",
    "hook",
    "inventory",
    "kit",
    "model",
    "project",
    "recall",
    "scan",
    "scan_doc",
    "write",
]

NoteType = Literal["specs", "decisions", "knowledge", "reference", "plans", "investigations", "preferences"]
DEFAULT_LIMIT = 8
VAULT_HELP = (
    "Vault folder (default: $SHED_VAULT_DIR, also read from ~/.config/shed/vault.env, else ~/Obsidian/Claude)"
)
OPEN_HINT = "Open exactly one: shed vault-open --slug <slug>"
NO_PROJECTS = "no projects yet (create one with shed vault-init)"


class Input(BaseModel):
    query: str | None = Field(None, description="Keywords to rank each note's slug and hook against")
    type: NoteType | None = Field(None, description="Keep only notes of this type")
    limit: int | None = Field(
        None,
        ge=0,
        description="Matches to list per project (default: 8 with a query, every note without; 0: all)",
    )
    project: str | None = Field(
        None,
        description="Project in the vault (default: the one the current folder maps to, else every project)",
    )
    all: bool = Field(False, description="Search every project")
    vault: str | None = Field(None, description=VAULT_HELP)


class Recalled(BaseModel):
    query: str
    type: NoteType | None
    """The type filter that was asked for; the text names it when nothing of that type is recorded."""
    results: list[Recall]
    """One per project searched."""


def run(params: Input, ctx: ToolContext) -> Recalled:
    root = model.find_root(params.vault, ctx.cwd)
    query = (params.query or "").strip()
    limit = params.limit if params.limit is not None else (DEFAULT_LIMIT if query else 0)
    projects = model.scope(root, params.project, params.all, ctx.cwd)
    results = [recall.recall(root, name, query, params.type, limit) for name in projects]
    ctx.log(f"# {root}: {len(projects)} project(s), {sum(len(r.matches) for r in results)} match(es)")
    return Recalled(query=query, type=params.type, results=results)


def _lines(result: Recall, query: str, kind: str | None) -> list[str]:
    if not result.has_hub:
        return [f"{result.project}: no hub at {result.hub} — this project has no vault notes."]
    if not result.matches:
        if query:
            asked = f'no hook matches "{query}"'
        else:
            asked = f"no {kind} notes recorded" if kind else "no notes routed"
        return [
            f"{result.project}: {asked} ({result.total} routed notes in all). "
            "The vault has no note on this — do not search it further."
        ]
    about = f' match "{query}"' if query else ""
    lines = [f"{result.project}: {len(result.matches)} of {result.total} routed notes{about}"]
    for m in result.matches:
        via = f"  (via {m.via})" if m.via else ""
        points = f"  [{m.score}]" if m.score else ""
        lines.append(f"  {m.type:14} {m.slug} — {m.hook}{via}{points}")
    return lines


def render(found: Recalled) -> str:
    if not found.results:
        return NO_PROJECTS
    lines = [line for result in found.results for line in _lines(result, found.query, found.type)]
    if any(result.matches for result in found.results):
        lines.append(OPEN_HINT)
    return "\n".join(lines)


TOOL = Tool(
    name="vault-recall",
    description=(
        "Recall project knowledge from the Obsidian vault the way its protocol says: read the project hub "
        "and rank its note hooks against your keywords, then open exactly one note with vault-open. Use it "
        "before debugging or deciding something in a project that has a hub, to check whether it was already "
        "investigated or decided; it never greps the vault."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        'shed vault-recall --query "gcash split error"',
        "shed vault-recall --project PMS2.0_PH --type investigations --limit 5",
        'shed vault-recall --all --query "session expired" --json',
    ),
    version="0.2.0",
)
