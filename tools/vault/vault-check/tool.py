"""Lint a project's hub and notes against the rules in FORMAT.md. Read-only."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field

from shed import Tool, ToolContext
from shed.registry import load_tool_module

VAULT_HELP = load_tool_module("vault-recall").VAULT_HELP  # one wording of the vault rule for every vault tool

CAP = 12  # findings shown per code before the rest are folded (--full lists them)


class Input(BaseModel):
    all: bool = Field(False, description="Check every project")
    level: Literal["error", "warn", "info"] = Field(
        "info", description="Least serious level to list in the text; the counts always cover all three"
    )
    full: bool = Field(False, description="List every finding instead of folding each code after 12")
    project: str | None = Field(
        None,
        description="Project in the vault (default: the one the current folder maps to, else every project)",
    )
    vault: str | None = Field(None, description=VAULT_HELP)


@dataclass
class Checked:
    report: Any
    """The registry's versions, per-project counts, and each finding: level, code, project, where, message."""
    level: str
    full: bool
    errors: int
    """How many findings are errors; zero means the vault follows the format."""


def run(params: Input, ctx: ToolContext) -> Checked:
    vault = load_tool_module("vault-recall")  # the vault library lives in that tool's folder
    root = vault.model.find_root(params.vault, ctx.cwd)
    projects = vault.model.scope(root, params.project, params.all, ctx.cwd)
    report = vault.check.check(root, projects)
    return Checked(report=report, level=params.level, full=params.full, errors=report.count("error"))


def _project_lines(checked: Checked, stats: Any, shown: list[str], types: tuple[str, ...]) -> list[str]:
    report = checked.report
    total = sum(stats.notes.values())
    kinds = " · ".join(f"{k} {stats.notes[k]}" for k in types if stats.notes.get(k))
    hub = (
        f"hub {stats.hub_words} words, {stats.hub_entries} entries, median hook {stats.hook_median:g} words"
        if stats.has_hub
        else "no hub"
    )
    lines = [f"{stats.project} — {total} notes ({kinds}) · {hub}"]
    versions = " · ".join(f"{count} at {v}" for v, count in sorted(stats.format_versions.items()))
    if versions:
        lines.append(f"  note format_version: {versions} (registry {report.registry['format']})")
    mine = [f for f in report.findings if f.project == stats.project and f.level in shown]
    for level in shown:
        for code in dict.fromkeys(f.code for f in mine if f.level == level):
            group = [f for f in mine if f.level == level and f.code == code]
            for finding in group if checked.full else group[:CAP]:
                lines.append(f"  {level:5} {code:22} {finding.where}: {finding.message}")
            if not checked.full and len(group) > CAP:
                lines.append(f"  {level:5} {code:22} … {len(group) - CAP} more (--full lists them)")
    return lines


def render(checked: Checked) -> str:
    vault = load_tool_module("vault-recall")
    report = checked.report
    levels = list(vault.check.LEVELS)
    shown = levels[: levels.index(checked.level) + 1]
    lines = [
        line for stats in report.projects for line in _project_lines(checked, stats, shown, vault.model.TYPES)
    ]
    notes = sum(sum(s.notes.values()) for s in report.projects)
    lines.append(
        f"{len(report.projects)} project(s) · {notes} notes · {report.count('error')} errors · "
        f"{report.count('warn')} warnings · {report.count('info')} info"
    )
    return "\n".join(lines)


TOOL = Tool(
    name="vault-check",
    description=(
        "Lint a project's hub and notes in the Obsidian vault against FORMAT.md: frontmatter, links, hub "
        "routing, hook length, nesting, lifecycle markers. Read-only. Use it after writing notes, or to see "
        "what a format change left behind; the result carries the error count."
    ),
    input=Input,
    run=run,
    render=render,
    examples=("shed vault-check", "shed vault-check --all --level error", "shed vault-check --full --json"),
    version="0.1.0",
)
