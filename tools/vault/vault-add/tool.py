"""Create one note in the vault, in the format FORMAT.md sets, and route it from the hub in the same step."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from shed import Tool, ToolContext, ToolError
from shed.registry import load_tool_module

VAULT_HELP = load_tool_module("vault-recall").VAULT_HELP  # one wording of the vault rule for every vault tool

NoteType = Literal["specs", "decisions", "knowledge", "reference", "plans", "investigations", "preferences"]


class Input(BaseModel):
    type: NoteType = Field(description="Type folder the note goes in")
    slug: str = Field(description="File name of the note without .md: lowercase words joined by hyphens")
    hook: str = Field(
        description="One line, under about 30 words, saying what the note answers; it becomes its router line"
    )
    tag: list[str] = Field(
        default_factory=list,
        description="Frontmatter tag, repeatable. knowledge needs one of gotcha, pattern, api-quirk, bug; "
        "the other types default theirs",
    )
    title: str | None = Field(
        None, description="Title (default: the body's first heading, else made from the slug)"
    )
    topic: str | None = Field(
        None,
        description="Topic folder inside specs, decisions or plans; the part is then routed from the topic's "
        "index note instead of the hub",
    )
    section: str | None = Field(
        None,
        description="With --topic: the heading of the topic's index note to list the part under "
        "(default: the index's first list)",
    )
    scope: str | None = Field(None, description="preferences only: the repo path the rule governs")
    body: str | None = Field(None, description="The note body as text")
    body_file: str | None = Field(
        None, description="File holding the note body, read against the current folder; instead of --body"
    )
    date: str | None = Field(None, description="Note date, YYYY-MM-DD (default: today)")
    dry_run: bool = Field(False, description="Show what would be written without writing it")
    project: str | None = Field(
        None, description="Project in the vault (default: the one the current folder maps to)"
    )
    vault: str | None = Field(None, description=VAULT_HELP)


def _body(params: Input, cwd: Path) -> str:
    if params.body is not None and params.body_file is not None:
        raise ToolError("pass --body or --body-file, not both")
    if params.body_file is None:
        return params.body or ""
    path = cwd / Path(params.body_file).expanduser()
    if not path.is_file():
        raise ToolError(f"--body-file {path} does not exist")
    return path.read_text(encoding="utf-8", errors="replace")


def run(params: Input, ctx: ToolContext) -> Any:
    vault = load_tool_module("vault-recall")  # the vault library lives in that tool's folder
    root = vault.model.find_root(params.vault, ctx.cwd)
    project = vault.model.resolve_project(root, params.project, ctx.cwd)
    return vault.write.add_note(
        root,
        project,
        params.type,
        params.slug,
        params.hook,
        _body(params, ctx.cwd),
        tags=params.tag or None,
        title=params.title,
        topic=params.topic,
        date=params.date,
        dry_run=params.dry_run,
        scope=params.scope,
        section=params.section,
    )


def render(added: Any) -> str:
    verb = "would create" if added.dry_run else "created"
    lines = [f"{verb} {added.path}", f"routed from {added.routed_in}: {added.entry}"]
    lines += [f"note: {n}" for n in added.notes]
    if added.dry_run:
        lines += ["", added.content.rstrip()]
    return "\n".join(lines)


TOOL = Tool(
    name="vault-add",
    description=(
        "Create a note in the Obsidian vault with stamped frontmatter, a title and its See also line, and "
        "add its one-line hook to the project hub (or to a topic's index note). Use it to persist a "
        "decision, gotcha, spec, plan, investigation or convention; it refuses an existing slug and never "
        "overwrites."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        "shed vault-add --type knowledge --slug sls-prod-refusals --tag gotcha "
        "--hook 'why PROD log pulls are refused at random' --body-file note.md",
        "shed vault-add --type decisions --slug tools-in-the-shed "
        "--hook 'why the vault tools live in the shed' --body 'The decision and its reasons.' --dry-run",
        "shed vault-add --type specs --topic host --slug host-02-registry --section 'Running a tool' "
        "--hook 'how tools are found and loaded' --body-file note.md",
    ),
    version="0.2.0",
)
