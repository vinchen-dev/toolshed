"""The vault's sections on the This machine tab of the dashboard's Settings: the machine's vault pieces,
and the projects set up.

Read-only: the pieces come from `vault-setup`'s dry run, and scan progress is read from each project's scan
document without listing the repo's files, so the page stays quick to refresh.
"""

from __future__ import annotations

import re
from pathlib import Path
from types import ModuleType
from typing import Any

from shed import SetupRow, SetupSection, ToolContext
from shed.lib.setup_rows import AGENT_NAMES, counted, skill_links_row, tilde
from shed.registry import load_tool_module, load_tool_part

PIECES = {
    "vault": ("Vault folder", "found"),
    "graphify": ("graphify", "installed"),
    "obsidian app": ("Obsidian app", "installed"),
}
PER_AGENT = re.compile(r"(graphify skill|directives) \((\w+)\)")
# A backticked span is a fix only when it reads as a command: words, or a slash command; never `repo:`.
COMMAND = re.compile(r"`((?:/[\w-]+|[\w.-]+ [^`]+))`")
PROJECT_COLUMNS = ("notes", "repo", "format · setup", "graph export", "codebase scan", "problems")
NO_VAULT = "No vault yet: `shed vault-setup` creates one."
NO_PROJECTS = "No projects yet: `/obsidian-setup` in a repo creates one."


def sections() -> list[SetupSection]:
    vault = load_tool_module("vault-recall")  # the vault library lives in that tool's folder
    return [_vault_section(vault), _projects_section(vault)]


def _vault_section(vault: ModuleType) -> SetupSection:
    setup = load_tool_module("vault-setup")
    pieces = load_tool_part("vault-setup", "pieces")
    home = vault.doctor.home()
    result = setup.run(setup.Input(dry_run=True), ToolContext(cwd=home, log=lambda _: None))
    rows = [_piece_row(piece, pieces, home) for piece in result.pieces]
    folders = vault.doctor.skill_folders()
    states = vault.doctor.skills_status()
    for agent in dict.fromkeys(s.agent for s in states):
        links = [(s.skill, s.state) for s in states if s.agent == agent]
        name = f"Vault skills, {AGENT_NAMES.get(agent, agent)}"
        rows.append(skill_links_row(name, links, folders[agent], home, vault.doctor.LINK_COMMAND[agent]))
    rows.append(_docs_row(vault))
    registry = vault.kit.registry()
    note = f"what `shed vault-setup` sets up · FORMAT {registry['format']} · setup {registry['setup']}"
    return SetupSection("Vault", note, ("detail",), rows)


def _piece_row(piece: Any, pieces: Any, home: Path) -> SetupRow:
    per_agent = PER_AGENT.fullmatch(piece.name)
    if per_agent:
        kind, agent = per_agent.groups()
        who = AGENT_NAMES.get(agent, agent)
        name, label = (
            (f"/graphify skill, {who}", "installed")
            if kind == "graphify skill"
            else (f"Directives, {who}", "present")
        )
    else:
        name, label = PIECES.get(piece.name, (piece.name, "set up"))
    cells = {"detail": tilde(piece.detail, home)}
    if piece.state in ("already", "done"):
        if piece.name == "graphify" and pieces.which("graphify") is None:
            return SetupRow(name, "attention", "not on PATH", cells, "uv tool update-shell")
        return SetupRow(name, "ok", label, cells)
    if piece.state == "skipped" and piece.name == "obsidian app" and not pieces.on_macos():
        return SetupRow(name, "absent", "not here", cells)
    labels = {"would": "missing", "skipped": "skipped", "failed": "failed"}
    return SetupRow(name, "missing", labels.get(piece.state, piece.state), cells, "shed vault-setup")


def _docs_row(vault: ModuleType) -> SetupRow:
    findings = vault.doctor.docs_findings()
    if not findings:
        detail = "FORMAT.md, the setup runbook and How to Setup agree with VERSIONS.md"
        return SetupRow("Vault docs", "ok", "consistent", {"detail": detail})
    return SetupRow(
        "Vault docs",
        "attention",
        counted(len(findings), "problem", "problems"),
        {"detail": "; ".join(findings)},
    )


def _projects_section(vault: ModuleType) -> SetupSection:
    model, home = vault.model, vault.doctor.home()
    try:
        root = model.find_root(None, home)
    except model.VaultError:
        return _projects_table([], "the projects set up in the vault", NO_VAULT)
    registry = vault.kit.registry()
    rows = [_project_row(vault, root, name, registry, home) for name in model.project_names(root)]
    return _projects_table(rows, f"set up in `{tilde(root, home)}`", NO_PROJECTS)


def _projects_table(rows: list[SetupRow], note: str, empty: str) -> SetupSection:
    return SetupSection(
        "Vault projects", note, PROJECT_COLUMNS, rows, name_title="project", state_title="wiring", empty=empty
    )


def _project_row(vault: ModuleType, root: Path, name: str, registry: dict[str, str], home: Path) -> SetupRow:
    wiring = vault.doctor.wiring(root, name, registry)
    notes = vault.model.note_files(root, name)
    problems = wiring.problems
    cells = {
        "notes": str(len(notes)),
        "repo": f"`{tilde(wiring.repo, home)}`" if wiring.repo else "-",
        "format · setup": f"{wiring.hub_format or '?'} · {wiring.hub_setup or '?'}",
        "graph export": wiring.last_export or "never",
        "codebase scan": _scan_progress(vault, root, name, {note.slug for note in notes}),
        "problems": "; ".join(problems) or "-",
    }
    if not problems:
        return SetupRow(name, "ok", "wired", cells)
    if "no hub" in problems:
        return SetupRow(name, "missing", "no hub", cells, "shed vault-init")
    fixes = [found.group(1) for problem in problems if (found := COMMAND.search(problem))]
    label = counted(len(problems), "problem", "problems")
    return SetupRow(name, "attention", label, cells, fixes[0] if fixes else "")


def _scan_progress(vault: ModuleType, root: Path, name: str, slugs: set[str]) -> str:
    """Units with a note out of units in the map, and the last check, as the scan document records them."""
    path = vault.model.project_dir(root, name) / vault.model.SCAN_FILE
    if not path.is_file():
        return "no scan document"
    try:
        doc = vault.scan_doc.parse(vault.model.read(path))
    except (OSError, ValueError, vault.model.VaultError) as exc:
        return f"scan.md unreadable: {exc}"
    parts = [f"{sum(unit.slug in slugs for unit in doc.units)} of {len(doc.units)} units"]
    if doc.meta.get("checked"):
        complete = "complete" if vault.scan_doc.recorded_complete(doc) else "not complete"
        parts.append(f"last check {complete} {doc.meta['checked']}")
    if doc.meta.get("commit"):
        parts.append(f"notes describe {doc.meta['commit']}")
    return " · ".join(parts)
