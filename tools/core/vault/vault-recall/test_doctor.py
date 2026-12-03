from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import pytest

from shed.lib.manila import MANILA
from shed.registry import load_tool_module

library = load_tool_module("vault-recall")
doctor = library.doctor
kit = library.kit
REAL_TODAY = library.write.today  # before the `vault` fixture pins it
model = library.model


# ---------------------------------------------------------------- wiringwithoutrepo


def test_wiringwithoutrepo_moved_repo_is_called_out(vault: Any) -> None:
    vault.edit_hub(f"repo: {vault.repo}", "repo: /nowhere/demo")
    vault.edit_hub('setup_version: "1.11.0"', 'setup_version: "1.10.0"')
    state = doctor.wiring(vault.root, "demo", kit.registry())
    assert any("does not exist on this machine" in p for p in state.problems)
    assert any("setup_version 1.10.0 is behind 1.11.0" in p for p in state.problems)


def test_wiringwithoutrepo_a_patch_only_gap_is_not_a_problem(vault: Any) -> None:
    vault.edit_hub('setup_version: "1.11.0"', 'setup_version: "1.11.4"')
    vault.edit_hub(f"repo: {vault.repo}", "repo: /nowhere/demo")
    problems = doctor.wiring(vault.root, "demo", kit.registry()).problems
    assert not any("behind" in p for p in problems)


def test_wiringwithoutrepo_project_without_hub(vault: Any) -> None:
    (vault.root / "Projects" / "empty").mkdir()
    assert doctor.wiring(vault.root, "empty", kit.registry()).problems == ["no hub"]


# ---------------------------------------------------------------- docs


def test_docs_consistent_docs_have_no_findings(vault: Any) -> None:
    assert doctor.docs_findings() == []


def test_docs_each_drifted_doc_is_named(vault: Any) -> None:
    (vault.kit / "How to Setup.md").write_text('---\nmirrors_setup: "1.9.0"\n---\n', encoding="utf-8")
    (vault.kit / "versions" / "format.md").write_text("### 2.5.0 — 2026-07-06\n", encoding="utf-8")
    text = (vault.kit / "FORMAT.md").read_text(encoding="utf-8")
    (vault.kit / "FORMAT.md").write_text(text.replace("— v2.6.0", "— v2.5.0"), encoding="utf-8")
    found = " | ".join(doctor.docs_findings())
    assert "How to Setup.md mirrors_setup is 1.9.0; the registry says 1.11.0" in found
    assert "versions/format.md top entry is 2.5.0" in found
    assert "FORMAT.md title version is 2.5.0" in found


def test_docs_a_new_format_type_the_tool_does_not_know_is_reported(vault: Any) -> None:
    path = vault.kit / "FORMAT.md"
    path.write_text(
        path.read_text(encoding="utf-8") + '| `meetings/` | minutes | `meeting` | "Who said?" |\n',
        encoding="utf-8",
    )
    assert any("built-in types differ" in f for f in doctor.docs_findings())


def test_docs_skill_whose_name_does_not_match_its_folder(vault: Any) -> None:
    skill = vault.skills / "core" / "vault" / "obsidian-recall" / "SKILL.md"
    skill.write_text("---\nname: recall\ndescription: x\n---\n", encoding="utf-8")
    assert any("obsidian-recall/SKILL.md has name `recall`" in f for f in doctor.docs_findings())


# ---------------------------------------------------------------- skills and directives

RECALL_OLD = (
    '# Vault Recall (obsidian-recall)\nBefore deriving from scratch, run `ovault recall "<keywords>"`.\n'
)
RECALL_NEW = '# Vault Recall (obsidian-recall)\nRun `shed vault-recall --query "<keywords>"` first.\n'
GRAPH = "# Knowledge Graph (graph-first)\nConsult the graph first.\n"


def skill_states(vault: Any) -> dict[tuple[str, str], str]:
    return {(s.agent, s.skill): s.state for s in doctor.skills_status()}


def test_skills_are_linked_missing_or_blocked_in_each_agents_folder(vault: Any) -> None:
    assert doctor.skills_status() == []  # no agent folder on this machine
    claude = vault.home / ".claude" / "skills"
    claude.mkdir(parents=True)
    (claude / "obsidian-audit").symlink_to(
        vault.skills / "core" / "vault" / "obsidian-audit", target_is_directory=True
    )
    (claude / "obsidian-recall").mkdir()  # a copied folder left by an older setup
    assert skill_states(vault) == {
        ("claude", "obsidian-audit"): "linked",
        ("claude", "obsidian-recall"): "conflict",
    }
    (vault.home / ".codex").mkdir()
    states = skill_states(vault)
    assert (states["codex", "obsidian-audit"], states["codex", "obsidian-recall"]) == ("missing", "missing")
    assert len(states) == 4  # only the vault group's skills, for the two agents present


def test_a_link_to_somewhere_else_blocks_and_a_dangling_link_counts_as_missing(vault: Any) -> None:
    claude = vault.home / ".claude" / "skills"
    claude.mkdir(parents=True)
    (claude / "obsidian-audit").symlink_to(vault.skills / "core" / "agent-status", target_is_directory=True)
    (claude / "obsidian-recall").symlink_to(vault.tmp / "gone", target_is_directory=True)
    assert skill_states(vault) == {
        ("claude", "obsidian-audit"): "conflict",
        ("claude", "obsidian-recall"): "missing",
    }


def test_a_missing_directive_is_named_for_each_agent_present(vault: Any) -> None:
    assert doctor.directives() == []  # no agent on this machine
    (vault.home / ".claude").mkdir()
    (vault.home / ".claude" / "CLAUDE.md").write_text(GRAPH, encoding="utf-8")
    (vault.home / ".codex").mkdir()
    assert doctor.directives() == [
        "claude: `# Vault Recall` directive is missing from ~/.claude/CLAUDE.md",
        "codex: `# Knowledge Graph` directive is missing from ~/.codex/AGENTS.md",
        "codex: `# Vault Recall` directive is missing from ~/.codex/AGENTS.md",
    ]


def test_a_vault_recall_directive_that_names_the_retired_command_is_flagged(vault: Any) -> None:
    (vault.home / ".claude").mkdir()
    instructions = vault.home / ".claude" / "CLAUDE.md"
    instructions.write_text(GRAPH + "\n" + RECALL_OLD + "\n# Notes\nold habits: ovault\n", encoding="utf-8")
    assert doctor.directives() == [
        "claude: the # Vault Recall directive in ~/.claude/CLAUDE.md still names ovault; "
        "replace it with the text in docs/vault/graphify-obsidian-setup.md (Step 2)"
    ]
    instructions.write_text(GRAPH + "\n" + RECALL_NEW + "\n# Notes\nold habits: ovault\n", encoding="utf-8")
    assert doctor.directives() == []


# ---------------------------------------------------------------- times


def test_export_and_head_times_are_shown_in_manila_time_whatever_the_machines_zone(
    vault: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    try:
        vault.exported_at(vault.committed_at)  # 2027-01-15 08:00:00 UTC
        state = doctor.wiring(vault.root, "demo", kit.registry())
    finally:
        monkeypatch.undo()
        time.tzset()
    assert state.last_export == "2027-01-15 16:00:00"


def test_a_notes_date_is_the_manila_date(monkeypatch: pytest.MonkeyPatch) -> None:
    late_utc = datetime.fromisoformat("2026-07-15T23:30:00+00:00")  # already the 16th in Manila
    monkeypatch.setattr(library.write, "now_manila", lambda: late_utc.astimezone(MANILA))
    assert REAL_TODAY() == "2026-07-16"
