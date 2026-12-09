from __future__ import annotations

import os
from typing import Any

import pytest

from shed import ToolError
from shed.registry import load_tool_module

library = load_tool_module("vault-recall")
model = library.model
frontmatter = library.frontmatter


# ---------------------------------------------------------------- where the vault is


def test_with_nothing_configured_the_vault_is_obsidian_claude_under_home(
    vault: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = vault.tmp / "home"
    (home / "Obsidian" / "Claude" / "Projects").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("SHED_VAULT_DIR")
    assert model.find_root(None, vault.tmp) == home / "Obsidian" / "Claude"


def test_shed_vault_dir_in_the_environment_wins_over_the_default(
    vault: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = vault.tmp / "home"
    (home / "Obsidian" / "Claude" / "Projects").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    assert model.find_root(None, vault.tmp) == vault.root


def test_the_settings_file_supplies_the_path_when_the_variable_is_unset(
    vault: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SHED_VAULT_DIR")
    model.VAULT_ENV.write_text(f"SHED_VAULT_DIR={vault.root}\n", encoding="utf-8")
    assert model.find_root(None, vault.tmp) == vault.root
    assert "SHED_VAULT_DIR" not in os.environ  # reading the file leaves the process environment alone


def test_the_vault_flag_is_read_against_the_current_folder_and_wins(vault: Any) -> None:
    other = vault.tmp / "work" / "v"
    (other / "Projects").mkdir(parents=True)
    assert model.find_root("v", vault.tmp / "work") == other
    assert model.find_root(str(vault.root), vault.tmp) == vault.root


def test_a_folder_without_projects_is_not_a_vault(vault: Any) -> None:
    empty = vault.tmp / "empty"
    empty.mkdir()
    with pytest.raises(ToolError) as refused:
        model.find_root(str(empty), vault.tmp)
    assert str(refused.value) == (
        f"No vault at {empty}: it has no Projects/ folder. Set SHED_VAULT_DIR in ~/.config/shed/vault.env "
        "or pass --vault; to start one there, run shed vault-init with --create-vault."
    )
    assert not (empty / "Projects").exists()


# ---------------------------------------------------------------- frontmatter


def test_parses_scalars_block_lists_inline_lists_and_comments() -> None:
    text = (
        "---\ntags:\n  - gotcha\n  - tooling   # secondary\nproject: demo\n"
        'format_version: "2.6.0"   # which FORMAT\nstatus: open   # open | resolved\nresolved:\n'
        "aliases: [one, 'two']\n---\n\n# Title\n"
    )
    meta, body = frontmatter.meta_of(text)
    assert meta["tags"] == ["gotcha", "tooling"]
    assert meta["project"] == "demo"
    assert meta["format_version"] == "2.6.0"
    assert meta["status"] == "open"
    assert meta["resolved"] is None
    assert meta["aliases"] == ["one", "two"]
    assert body == "\n# Title\n"


def test_no_frontmatter_block_is_none() -> None:
    meta, body = frontmatter.meta_of("# Just a title\n")
    assert meta is None
    assert body == "# Just a title\n"


def test_an_unclosed_block_is_treated_as_missing() -> None:
    meta, _ = frontmatter.meta_of("---\ntags:\n  - x\n# Title\n")
    assert meta is None


def test_set_keeps_other_lines_and_trailing_comments() -> None:
    text = (
        "---\ntags:\n  - plan\nstatus: active    # active | done\ncompleted:\n"
        'format_version: "2.5.0"\n---\nBody\n'
    )
    out = frontmatter.set_frontmatter(text, {"status": "done", "completed": "2026-11-19"})
    assert "status: done    # active | done\n" in out
    assert "completed: 2026-11-19\n" in out
    assert "tags:\n  - plan\n" in out
    assert out.endswith("---\nBody\n")


def test_set_inserts_a_missing_key_before_format_version() -> None:
    text = '---\ntags:\n  - plan\nformat_version: "2.5.0"\n---\nBody\n'
    out = frontmatter.set_frontmatter(text, {"status": "active"})
    assert 'status: active\nformat_version: "2.5.0"\n' in out


def test_set_refuses_a_note_without_frontmatter() -> None:
    with pytest.raises(ToolError):
        frontmatter.set_frontmatter("# Title\n", {"status": "done"})


# ---------------------------------------------------------------- which project


def test_a_named_project_wins_and_is_matched_without_regard_to_case(vault: Any) -> None:
    assert model.resolve_project(vault.root, "demo", cwd=vault.tmp) == "demo"
    assert model.resolve_project(vault.root, "DEMO", cwd=vault.tmp) == "demo"


def test_an_unknown_project_name_lists_the_known_ones(vault: Any) -> None:
    with pytest.raises(ToolError, match="demo"):
        model.resolve_project(vault.root, "nope", cwd=vault.tmp)


def test_a_folder_inside_the_hubs_repo_maps_to_the_project(vault: Any) -> None:
    nested = vault.repo / "src" / "deep"
    nested.mkdir(parents=True)
    assert model.resolve_project(vault.root, cwd=nested) == "demo"


def test_a_folder_name_maps_when_the_hubs_repo_is_stale(vault: Any) -> None:
    moved = vault.tmp / "elsewhere" / "demo" / "src"
    moved.mkdir(parents=True)
    assert model.resolve_project(vault.root, cwd=moved) == "demo"


def test_a_folder_inside_the_vaults_project_folder_maps_to_it(vault: Any) -> None:
    assert model.resolve_project(vault.root, cwd=vault.project / "specs") == "demo"


def test_a_folder_that_maps_to_no_project_is_refused(vault: Any) -> None:
    other = vault.tmp / "unrelated"
    other.mkdir()
    with pytest.raises(ToolError, match="does not map to a vault project"):
        model.resolve_project(vault.root, cwd=other)


def test_the_scope_is_every_project_when_asked_or_when_the_folder_maps_to_none(vault: Any) -> None:
    (vault.root / "Projects" / "other").mkdir()
    unrelated = vault.tmp / "unrelated"
    unrelated.mkdir()
    assert model.scope(vault.root, None, everything=True, cwd=vault.repo) == ["demo", "other"]
    assert model.scope(vault.root, None, everything=False, cwd=unrelated) == ["demo", "other"]
    assert model.scope(vault.root, None, everything=False, cwd=vault.repo) == ["demo"]
    assert model.scope(vault.root, "other", everything=False, cwd=vault.repo) == ["other"]


# ---------------------------------------------------------------- hub


def test_hub_sections_entries_and_markers(vault: Any) -> None:
    hub = model.load_hub(vault.root, "demo")
    assert [s.folder for s in hub.sections] == [
        "specs",
        "decisions",
        "knowledge",
        "plans",
        "investigations",
        "preferences",
        "graphify-auto",
    ]
    slugs = [e.slug for e in hub.entries]
    assert slugs[0] == "deposit-pipeline"
    assert "createDeposit" not in slugs
    late = next(e for e in hub.entries if e.slug == "late-deposit")
    assert late.type == "investigations"
    assert late.marker == "open"
    assert hub.meta["setup_version"] == "1.11.0"


def test_a_missing_hub_is_none(vault: Any) -> None:
    assert model.load_hub(vault.root, "ghost") is None


def test_a_section_without_a_folder_keeps_its_entries(vault: Any) -> None:
    vault.edit_hub("### Graph", "### Not covered yet\n- [[otp-ttl-split]] — deferred domains\n\n### Graph")
    hub = model.load_hub(vault.root, "demo")
    assert [e.slug for e in hub.entries if e.type is None] == ["otp-ttl-split"]


def test_index_entries_reads_bullets_and_table_rows(vault: Any) -> None:
    text = (vault.project / "specs/audit-report/audit-00-index.md").read_text(encoding="utf-8")
    found = dict(model.index_entries(text))
    assert found["audit-01-risk"] == "RISK line: LOW / MEDIUM / HIGH and its floor"
    assert found["audit-03-tamper"] == "3 · Tamper"
    assert "demo" not in found  # the See also line is not a route


def test_an_index_table_row_with_an_escaped_alias() -> None:
    row = "---\ntags: [spec]\n---\n| [[audit-03-tamper\\|Tamper]] | checks edits |\n"
    assert model.index_entries(row) == [("audit-03-tamper", "checks edits")]


# ---------------------------------------------------------------- notes


def test_note_files_skips_generated_nodes_and_index_noise(vault: Any) -> None:
    (vault.project / "specs" / "_Index_of_specs.md").write_text("noise", encoding="utf-8")
    notes = model.note_files(vault.root, "demo")
    assert len(notes) == 9
    assert "createDeposit" not in [n.slug for n in notes]
    part = next(n for n in notes if n.slug == "audit-01-risk")
    assert part.topic == "audit-report"
    assert part.rel == "specs/audit-report/audit-01-risk.md"


def test_links_in_strips_aliases_headings_and_folders() -> None:
    text = "[[a]] [[b|alias]] [[c#Heading]] [[specs/d]] [[e\\|x]]"
    assert model.links_in(text) == ["a", "b", "c", "d", "e"]
