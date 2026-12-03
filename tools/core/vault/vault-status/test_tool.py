from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from shed import ToolContext
from shed.lib.output import to_json
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-status")
TOOL = load_tool("vault-status")
TOOLS = (
    "vault-add",
    "vault-bump",
    "vault-check",
    "vault-hook",
    "vault-init",
    "vault-mark",
    "vault-open",
    "vault-projects",
    "vault-recall",
    "vault-setup",
    "vault-status",
)


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def test_a_machine_with_no_agent_and_an_unwired_project_is_described_line_by_line(vault: Any) -> None:
    state = TOOL.run(TOOL.input(), ctx(vault.repo))
    assert module.render(state).splitlines() == [
        f"vault     {vault.root}",
        "registry  FORMAT 2.6.0 · setup 1.11.0",
        "docs      consistent with the registry",
        "projects",
        "  demo: format 2.6.0 · setup 1.11.0 · last export "
        + state.projects[0].last_export
        + " · repo HEAD unknown",
        "    ! repo is not a git repository",
        "skills",
        "  no agent skill folder found",
        "directives present",
    ]


def test_skills_and_directives_are_reported_for_each_agent_present(vault: Any) -> None:
    claude = vault.home / ".claude" / "skills"
    claude.mkdir(parents=True)
    (claude / "obsidian-audit").symlink_to(
        vault.skills / "core" / "vault" / "obsidian-audit", target_is_directory=True
    )
    (claude / "obsidian-recall").mkdir()
    (vault.home / ".claude" / "CLAUDE.md").write_text("# Knowledge Graph\ngraph first\n", encoding="utf-8")
    (vault.home / ".codex").mkdir()
    lines = module.render(TOOL.run(TOOL.input(project="demo"), ctx(vault.tmp))).splitlines()
    assert lines[lines.index("skills") + 1 :] == [
        "  claude: 1/2 linked — obsidian-recall (conflict) — run shed skills link",
        "  codex: 0/2 linked — obsidian-audit (missing), obsidian-recall (missing)"
        " — run shed skills link ~/.agents/skills",
        "directives ",
        "  ! claude: `# Vault Recall` directive is missing from ~/.claude/CLAUDE.md",
        "  ! codex: `# Knowledge Graph` directive is missing from ~/.codex/AGENTS.md",
        "  ! codex: `# Vault Recall` directive is missing from ~/.codex/AGENTS.md",
    ]


def test_docs_that_disagree_with_the_registry_are_listed(vault: Any) -> None:
    (vault.kit / "How to Setup.md").write_text('---\nmirrors_setup: "1.9.0"\n---\n', encoding="utf-8")
    lines = module.render(TOOL.run(TOOL.input(), ctx(vault.repo))).splitlines()
    assert lines[2:4] == [
        "docs      1 problem(s)",
        "  ! How to Setup.md mirrors_setup is 1.9.0; the registry says 1.11.0",
    ]


def test_every_project_is_covered_when_asked_and_the_result_serialises(vault: Any) -> None:
    (vault.root / "Projects" / "other").mkdir()
    state = TOOL.run(TOOL.input(all=True), ctx(vault.repo))
    data = json.loads(to_json(state, compact=True))
    assert [p["project"] for p in data["projects"]] == ["demo", "other"]
    assert data["projects"][1]["problems"] == ["no hub"]
    assert data["registry"] == {"format": "2.6.0", "setup": "1.11.0"}


def test_all_eleven_vault_tools_load_through_the_registry_in_the_core_vault_group() -> None:
    for name in TOOLS:
        tool = load_tool(name)
        assert tool.name == name
        assert str(load_tool_module(name).__file__).endswith(f"tools/core/vault/{name}/tool.py")
        assert all(field.description for field in tool.input.model_fields.values()), name


def test_the_vault_tools_in_core_are_served_as_tool_shed_vault() -> None:
    from shed import update

    assert update.server_names(update.groups_to_register())["core/vault"] == "tool-shed-vault"
