"""Plan and track a codebase scan through the project's scan document, checked against the repo's files."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext
from shed.registry import load_tool_module

VAULT_HELP = load_tool_module("vault-recall").VAULT_HELP  # one wording of the vault rule for every vault tool


class Input(BaseModel):
    start: bool = Field(
        False,
        description="Create the project's scan document from the repo's file list; refused when one exists",
    )
    finish: bool = Field(
        False,
        description="Record the repo's current commit as the one the notes describe; refused until every "
        "file is accounted for and every unit and finding has its note",
    )
    max_lines: int = Field(
        1000, ge=1, description="Lines, tests aside, above which a unit is reported as too large for one note"
    )
    limit: int = Field(50, ge=0, description="Paths listed per problem (0: all)")
    dry_run: bool = Field(False, description="Check without writing the document")
    project: str | None = Field(
        None, description="Project in the vault (default: the one the current folder maps to)"
    )
    vault: str | None = Field(None, description=VAULT_HELP)


def run(params: Input, ctx: ToolContext) -> Any:
    vault = load_tool_module("vault-recall")  # the vault library lives in that tool's folder
    root = vault.model.find_root(params.vault, ctx.cwd)
    project = vault.model.resolve_project(root, params.project, ctx.cwd)
    return vault.scan.run_scan(
        root,
        project,
        start=params.start,
        finish=params.finish,
        max_lines=params.max_lines,
        limit=params.limit,
        dry_run=params.dry_run,
    )


def render(scan: Any) -> str:
    lines = [
        f"{'(dry run) ' if scan.dry_run else ''}{scan.action} {scan.document}",
        f"units with their note: {scan.units_done} of {scan.units}; "
        f"files accounted for: {scan.covered} of {scan.files} ({scan.skipped} skipped)",
    ]
    if scan.next_unit:
        lines.append(f"continue with: {scan.next_unit}")
    counts = [
        ("problems", len(scan.problems)),
        ("not covered", scan.uncovered_count),
        ("in two places", len(scan.overlaps)),
        ("paths matching nothing", len(scan.unmatched)),
        ("chunks without an index", sum(1 for c in scan.chunks if not c.index)),
        ("findings to write", len(scan.findings_open)),
        ("units too large", len(scan.oversized)),
        ("units changed since the scan commit", len(scan.changed)),
    ]
    lines += [f"{name}: {count}" for name, count in counts if count]
    lines += [f"problem: {p}" for p in scan.problems]
    lines += [f"note: {n}" for n in scan.notes]
    lines.append(
        "complete" if scan.complete else "not complete; the document's Coverage section lists what is left"
    )
    return "\n".join(lines)


TOOL = Tool(
    name="vault-scan",
    description=(
        "Plan and track a full scan of a project's code for the Obsidian vault. --start writes the scan "
        "document (Projects/<project>/scan.md) from the repo's file list; each later run checks the "
        "document's Map of chunks and units against the code, reports files no unit covers, overlaps and "
        "units too large for one note, ticks units whose notes exist and records it in the document. "
        "--finish records the commit the notes describe. Use it for /obsidian-setup's codebase scan."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        "shed vault-scan --start",
        "shed vault-scan",
        "shed vault-scan --dry-run --limit 0",
        "shed vault-scan --finish",
    ),
    version="0.1.0",
)
