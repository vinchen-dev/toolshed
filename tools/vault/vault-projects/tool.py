"""Say where the vault is and list its projects with their note count, status and repo."""

from __future__ import annotations

from pydantic import BaseModel, Field

from shed import Tool, ToolContext
from shed.registry import load_tool_module

VAULT_HELP = load_tool_module("vault-recall").VAULT_HELP  # one wording of the vault rule for every vault tool

NO_PROJECTS = "no projects yet (create one with shed vault-init)"


class Input(BaseModel):
    vault: str | None = Field(None, description=VAULT_HELP)


class ProjectRow(BaseModel):
    project: str
    has_hub: bool
    notes: int
    status: str | None
    repo: str | None
    format_version: str | None
    setup_version: str | None


class Projects(BaseModel):
    vault: str
    """The vault folder the tools on this machine use."""
    projects: list[ProjectRow]


def run(params: Input, ctx: ToolContext) -> Projects:
    model = load_tool_module("vault-recall").model  # the vault library lives in that tool's folder
    root = model.find_root(params.vault, ctx.cwd)
    rows: list[ProjectRow] = []
    for name in model.project_names(root):
        meta = model.hub_meta(root, name)
        rows.append(
            ProjectRow(
                project=name,
                has_hub=model.hub_path(root, name).is_file(),
                notes=len(model.note_files(root, name)),
                status=meta.get("status"),
                repo=meta.get("repo"),
                format_version=meta.get("format_version"),
                setup_version=meta.get("setup_version"),
            )
        )
    return Projects(vault=str(root), projects=rows)


def render(listed: Projects) -> str:
    lines = [
        f"{r.project:24} {r.notes:4} notes  {r.status or 'no hub':9} {r.repo or ''}" for r in listed.projects
    ]
    return "\n".join([f"vault: {listed.vault}", *(lines or [NO_PROJECTS])])


TOOL = Tool(
    name="vault-projects",
    description=(
        "Print where the Obsidian vault is on this machine and list its projects with note count, status and "
        "repo. Use it to find the vault folder or to see which projects have notes."
    ),
    input=Input,
    run=run,
    render=render,
    examples=("shed vault-projects", "shed vault-projects --json"),
    version="0.1.0",
)
