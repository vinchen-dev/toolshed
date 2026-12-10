"""Say whether the vault setup is healthy: docs, each project's wiring, linked skills, global directives."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext
from shed.registry import load_tool_module

VAULT_HELP = load_tool_module("vault-recall").VAULT_HELP  # one wording of the vault rule for every vault tool


class Input(BaseModel):
    all: bool = Field(False, description="Cover every project")
    project: str | None = Field(
        None,
        description="Project in the vault (default: the one the current folder maps to, else every project)",
    )
    vault: str | None = Field(None, description=VAULT_HELP)


def run(params: Input, ctx: ToolContext) -> Any:
    vault = load_tool_module("vault-recall")  # the vault library lives in that tool's folder
    root = vault.model.find_root(params.vault, ctx.cwd)
    projects = vault.model.scope(root, params.project, params.all, ctx.cwd)
    return vault.doctor.status(root, projects)


def _skill_lines(state: Any, commands: dict[str, str]) -> list[str]:
    agents = list(dict.fromkeys(s.agent for s in state.skills))
    if not agents:
        return ["  no agent skill folder found"]
    lines: list[str] = []
    for agent in agents:
        mine = [s for s in state.skills if s.agent == agent]
        off = [f"{s.skill} ({s.state})" for s in mine if s.state != "linked"]
        fix = f" — {', '.join(off)} — run {commands[agent]}" if off else ""
        lines.append(f"  {agent}: {len(mine) - len(off)}/{len(mine)} linked{fix}")
    return lines


def render(state: Any) -> str:
    vault = load_tool_module("vault-recall")
    reg = state.registry
    lines = [
        f"vault     {state.root}",
        f"registry  FORMAT {reg['format']} · setup {reg['setup']}",
        "docs      "
        + ("consistent with the registry" if not state.docs else f"{len(state.docs)} problem(s)"),
    ]
    lines += [f"  ! {problem}" for problem in state.docs]
    lines.append("projects")
    for w in state.projects:
        lines.append(
            f"  {w.project}: format {w.hub_format} · setup {w.hub_setup}"
            f" · last export {w.last_export or 'never'} · repo HEAD {w.head or 'unknown'}"
        )
        lines += [f"    ! {problem}" for problem in w.problems]
    lines.append("skills")
    lines += _skill_lines(state, vault.doctor.LINK_COMMAND)
    lines.append("directives " + ("present" if not state.directives else ""))
    lines += [f"  ! {problem}" for problem in state.directives]
    return "\n".join(lines)


TOOL = Tool(
    name="vault-status",
    description=(
        "Report whether the Obsidian vault setup is healthy: the standard docs against their version "
        "registry, each project's wiring (hub versions, repo, graph, commit hook, export age), whether the "
        "vault skills are linked for each agent, and the two global directives. Read-only; each problem "
        "names its fix."
    ),
    input=Input,
    run=run,
    render=render,
    examples=("shed vault-status", "shed vault-status --all", "shed vault-status --project PMS2.0_PH --json"),
    version="0.1.0",
)
