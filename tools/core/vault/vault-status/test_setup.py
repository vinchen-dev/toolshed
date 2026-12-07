"""The vault's sections on the dashboard's Setup page, against a temp vault and home."""

from __future__ import annotations

import importlib
from typing import Any

import pytest

from shed import SetupRow, SetupSection
from shed.registry import load_tool_module, load_tool_part

setup = load_tool_part("vault-status", "setup")
library = load_tool_module("vault-recall")
pieces = importlib.import_module(f"{load_tool_module('vault-setup').__package__}.pieces")
inventory = library.inventory


@pytest.fixture
def machine(vault: Any, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Nothing installed, not a Mac, no graphify anywhere; gives back the commands anything tried to run."""
    ran: list[str] = []
    monkeypatch.setattr(pieces, "sh", lambda cmd, args=(), **kw: ran.append(" ".join([cmd, *args])))
    monkeypatch.setattr(pieces, "which", lambda name: None)
    monkeypatch.setattr(pieces, "on_macos", lambda: False)
    monkeypatch.setattr(pieces, "OBSIDIAN_APP", vault.tmp / "Applications" / "Obsidian.app")
    for name in ("UV_TOOL_BIN_DIR", "XDG_BIN_HOME", "XDG_DATA_HOME"):
        monkeypatch.delenv(name, raising=False)
    return ran


def sections() -> list[SetupSection]:
    assert setup is not None
    return setup.sections()


def row(found: list[SetupSection], title: str, name: str) -> SetupRow:
    return next(r for s in found if s.title == title for r in s.rows if r.name == name)


def vault_rows(found: list[SetupSection]) -> list[tuple[str, str, str, str]]:
    return [(r.name, r.state, r.label, r.fix) for s in found if s.title == "Vault" for r in s.rows]


def everything_installed(vault: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """graphify on PATH, a Mac with Obsidian, Claude Code with the skill, the directives and vault skills."""
    graphify = vault.tmp / "bin" / "graphify"
    graphify.parent.mkdir(parents=True)
    graphify.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setattr(pieces, "which", lambda name: str(graphify) if name == "graphify" else None)
    monkeypatch.setattr(pieces, "on_macos", lambda: True)
    (vault.tmp / "Applications" / "Obsidian.app").mkdir(parents=True)
    claude = vault.home / ".claude"
    (claude / "skills" / "graphify").mkdir(parents=True)
    (claude / "skills" / "graphify" / "SKILL.md").write_text("# graphify\n", encoding="utf-8")
    (claude / "CLAUDE.md").write_text("# Knowledge Graph\nx\n\n# Vault Recall\ny\n", encoding="utf-8")
    for name in ("obsidian-audit", "obsidian-recall"):
        (claude / "skills" / name).symlink_to(
            vault.skills / "core" / "vault" / name, target_is_directory=True
        )


def test_a_fully_set_up_vault_shows_every_piece_set_up_and_the_registry_versions(
    vault: Any, machine: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    everything_installed(vault, monkeypatch)
    found = sections()
    assert vault_rows(found) == [
        ("Vault folder", "ok", "found", ""),
        ("graphify", "ok", "installed", ""),
        ("/graphify skill, Claude Code", "ok", "installed", ""),
        ("Directives, Claude Code", "ok", "present", ""),
        ("Obsidian app", "ok", "installed", ""),
        ("Vault skills, Claude Code", "ok", "2 of 2", ""),
        ("Vault docs", "ok", "consistent", ""),
    ]
    vault_section = next(s for s in found if s.title == "Vault")
    assert vault_section.note == "what `shed vault-setup` sets up · FORMAT 2.6.0 · setup 1.11.0"
    assert row(found, "Vault", "Vault skills, Claude Code").cells["detail"] == "linked in `~/.claude/skills`"


def test_what_vault_setup_would_install_is_missing_and_obsidian_off_a_mac_is_not_here(
    vault: Any, machine: list[str]
) -> None:
    (vault.home / ".claude").mkdir()
    assert vault_rows(sections())[:5] == [
        ("Vault folder", "ok", "found", ""),
        ("graphify", "missing", "missing", "shed vault-setup"),
        ("/graphify skill, Claude Code", "missing", "missing", "shed vault-setup"),
        ("Directives, Claude Code", "missing", "missing", "shed vault-setup"),
        ("Obsidian app", "absent", "not here", ""),
    ]


def test_directives_the_runbook_cannot_supply_have_failed_and_graphify_off_path_needs_attention(
    vault: Any, machine: list[str]
) -> None:
    (vault.home / ".claude").mkdir()
    (vault.kit / "graphify-obsidian-setup.md").write_text(
        '---\ndoc_version: "1.11.0"\n---\n', encoding="utf-8"
    )
    local = vault.home / ".local" / "bin"
    local.mkdir(parents=True)
    (local / "graphify").write_text("#!/bin/sh\n", encoding="utf-8")
    found = sections()
    directives = row(found, "Vault", "Directives, Claude Code")
    assert (directives.state, directives.label, directives.fix) == ("missing", "failed", "shed vault-setup")
    assert "cannot read the Knowledge Graph directive" in directives.cells["detail"]
    graphify = row(found, "Vault", "graphify")
    assert (graphify.state, graphify.label, graphify.fix) == (
        "attention",
        "not on PATH",
        "uv tool update-shell",
    )


def test_vault_skills_not_linked_are_missing_with_that_agents_link_command_and_a_conflict_needs_attention(
    vault: Any, machine: list[str]
) -> None:
    (vault.home / ".codex").mkdir()
    agents = vault.home / ".agents" / "skills"
    (agents / "obsidian-audit").mkdir(parents=True)
    codex = row(sections(), "Vault", "Vault skills, Codex")
    assert (codex.state, codex.label, codex.fix) == ("missing", "0 of 2", "shed skills link ~/.agents/skills")
    (agents / "obsidian-recall").symlink_to(
        vault.skills / "core" / "vault" / "obsidian-recall", target_is_directory=True
    )
    blocked = row(sections(), "Vault", "Vault skills, Codex")
    assert (blocked.state, blocked.label, blocked.fix) == ("attention", "1 of 2", "")
    assert blocked.cells["detail"] == "something else is at `~/.agents/skills/obsidian-audit`"


def test_vault_docs_that_disagree_with_the_registry_need_attention(vault: Any, machine: list[str]) -> None:
    (vault.kit / "How to Setup.md").write_text('---\nmirrors_setup: "1.10.0"\n---\n', encoding="utf-8")
    docs = row(sections(), "Vault", "Vault docs")
    assert (docs.state, docs.label) == ("attention", "1 problem")
    assert docs.cells["detail"] == "How to Setup.md mirrors_setup is 1.10.0; the registry says 1.11.0"


def test_the_dry_run_behind_the_vault_rows_creates_writes_and_runs_nothing(
    vault: Any, machine: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    fresh = vault.tmp / "no-vault-yet"
    monkeypatch.setenv("SHED_VAULT_DIR", str(fresh))
    (vault.home / ".claude").mkdir()
    found = sections()
    assert row(found, "Vault", "Vault folder").state == "missing"
    assert not fresh.exists()
    assert not (vault.home / ".claude" / "CLAUDE.md").exists()
    assert machine == []
    projects = next(s for s in found if s.title == "Vault projects")
    assert (projects.rows, projects.empty) == ([], "No vault yet: `shed vault-setup` creates one.")


def test_a_project_shows_its_notes_repo_versions_and_export_and_its_problems_with_their_fix(
    vault: Any, machine: list[str]
) -> None:
    vault.wire()
    unwired = row(sections(), "Vault projects", "demo")
    assert (unwired.state, unwired.label) == ("attention", "3 problems")
    assert unwired.fix == "/graphify"
    assert unwired.cells["notes"] == "9"
    assert unwired.cells["format · setup"] == "2.6.0 · 1.11.0"

    (vault.repo / "graphify-out").mkdir()
    (vault.repo / "graphify-out" / "graph.json").write_text("{}", encoding="utf-8")
    (vault.repo / ".graphifyignore").write_text("node_modules/\n", encoding="utf-8")
    vault.commit()
    library.hook.hook_install(vault.root, "demo")
    vault.exported_at(vault.committed_at)
    wired = row(sections(), "Vault projects", "demo")
    assert (wired.state, wired.label, wired.fix, wired.cells["problems"]) == ("ok", "wired", "", "-")
    assert wired.cells["repo"] == f"`{vault.repo}`"


def test_a_project_folder_without_a_hub_is_missing_with_vault_init_as_the_fix(
    vault: Any, machine: list[str]
) -> None:
    (vault.root / "Projects" / "half-made").mkdir()
    half = row(sections(), "Vault projects", "half-made")
    assert (half.state, half.label, half.fix) == ("missing", "no hub", "shed vault-init")


def test_scan_progress_comes_from_the_scan_document_without_listing_the_repos_files(
    vault: Any, machine: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert row(sections(), "Vault projects", "demo").cells["codebase scan"] == "no scan document"

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the Setup page must not take an inventory")

    monkeypatch.setattr(inventory, "list_files", refuse)
    (vault.project / "scan.md").write_text(SCAN, encoding="utf-8")
    scan = row(sections(), "Vault projects", "demo").cells["codebase scan"]
    assert scan == "1 of 2 units · last check not complete 2026-07-15 09:30 · notes describe abc1234"


def test_a_project_fix_is_always_a_command_never_a_field_name_from_the_problem_text(
    vault: Any, machine: list[str]
) -> None:
    vault.edit_hub(f"repo: {vault.repo}\n", "")
    no_repo = row(sections(), "Vault projects", "demo")
    assert (no_repo.state, no_repo.cells["problems"], no_repo.fix) == ("attention", "hub has no `repo:`", "")
    vault.edit_hub("status: active\n", f"status: active\nrepo: {vault.tmp / 'moved-away'}\n")
    moved = row(sections(), "Vault projects", "demo")
    assert (
        moved.cells["problems"].startswith("repo ")
        and "does not exist on this machine" in moved.cells["problems"]
    )
    assert moved.fix == ""


def test_versions_behind_the_registry_and_a_stale_export_each_name_their_own_fix(
    vault: Any, machine: list[str]
) -> None:
    vault.wire()
    (vault.repo / "graphify-out").mkdir()
    (vault.repo / "graphify-out" / "graph.json").write_text("{}", encoding="utf-8")
    (vault.repo / ".graphifyignore").write_text("node_modules/\n", encoding="utf-8")
    vault.commit()
    library.hook.hook_install(vault.root, "demo")
    vault.exported_at(vault.committed_at - 10 * 86400)
    stale = row(sections(), "Vault projects", "demo")
    assert (stale.state, stale.label) == ("attention", "1 problem")
    assert stale.fix == f"graphify export obsidian --dir {vault.export}"
    vault.exported_at(vault.committed_at)
    vault.edit_hub('format_version: "2.6.0"', 'format_version: "2.5.0"')
    behind = row(sections(), "Vault projects", "demo")
    assert (behind.label, behind.fix, behind.cells["format · setup"]) == (
        "1 problem",
        "shed vault-bump",
        "2.5.0 · 1.11.0",
    )


def test_a_vault_folder_not_made_yet_says_what_vault_setup_would_create(
    vault: Any, machine: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SHED_VAULT_DIR", str(vault.home / "Obsidian" / "Claude"))
    folder = row(sections(), "Vault", "Vault folder")
    assert (folder.state, folder.cells["detail"]) == (
        "missing",
        "would create ~/Obsidian/Claude (Projects/, Home.md)",
    )


SCAN = """---
project: demo
repo: /code/demo
commit: abc1234
started: 2026-07-14
checked: 2026-07-15 09:30
---

# demo codebase scan

## Overview

The demo app.

## Map

### deposit — the deposit flow
- [x] deposit-pipeline — how a deposit is saved · `src/deposit.py`
- [ ] deposit-retry — how a failed deposit is retried · `src/retry.py`

## Skipped

## Findings

## Coverage

- Units with their note: 1 of 2
- Complete: no
"""
