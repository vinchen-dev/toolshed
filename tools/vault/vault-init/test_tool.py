from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-init")
TOOL = load_tool("vault-init")
FOLDERS = ("specs", "decisions", "knowledge", "reference", "plans", "investigations", "preferences")


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def test_it_makes_the_seven_folders_and_a_hub_stamped_with_the_registrys_versions(vault: Any) -> None:
    code = vault.tmp / "code" / "fresh"
    code.mkdir()
    inited = TOOL.run(
        TOOL.input(project="fresh", repo="fresh", summary="Does things."), ctx(vault.tmp / "code")
    )
    base = vault.root / "Projects" / "fresh"
    assert all((base / kind).is_dir() for kind in FOLDERS)
    hub = (base / "fresh.md").read_text(encoding="utf-8")
    assert f'repo: {code}\nformat_version: "2.6.0"\nsetup_version: "1.11.0"\n' in hub
    assert "Does things." in hub
    assert inited.created == [*(str(base / kind) for kind in FOLDERS), str(base / "fresh.md")]
    assert module.render(inited).splitlines()[0] == f"created {base / 'specs'}"


def test_an_existing_hub_is_never_overwritten(vault: Any) -> None:
    before = vault.snapshot()
    with pytest.raises(ToolError, match="already has a hub"):
        TOOL.run(TOOL.input(project="demo", repo=str(vault.repo)), ctx(vault.tmp))
    assert vault.snapshot() == before


def test_create_vault_makes_projects_and_a_home_page_from_the_docs_then_the_project(vault: Any) -> None:
    fresh = vault.tmp / "new-vault"
    inited = TOOL.run(
        TOOL.input(project="first", repo=str(vault.repo), create_vault=True, vault=str(fresh)), ctx(vault.tmp)
    )
    assert (fresh / "Home.md").read_text(encoding="utf-8") == (vault.kit / "Home.md").read_text(
        encoding="utf-8"
    )
    assert (fresh / "Projects" / "first" / "first.md").is_file()
    assert inited.created[:2] == [str(fresh / "Projects"), str(fresh / "Home.md")]


def test_create_vault_keeps_a_home_page_that_is_already_there(vault: Any) -> None:
    fresh = vault.tmp / "new-vault"
    fresh.mkdir()
    (fresh / "Home.md").write_text("mine\n", encoding="utf-8")
    inited = TOOL.run(
        TOOL.input(project="first", repo=str(vault.repo), create_vault=True, vault=str(fresh)), ctx(vault.tmp)
    )
    assert (fresh / "Home.md").read_text(encoding="utf-8") == "mine\n"
    assert str(fresh / "Home.md") not in inited.created
    again = TOOL.input(project="second", repo=str(vault.repo), create_vault=True, vault=str(fresh))
    assert TOOL.run(again, ctx(vault.tmp)).created[0] == str(fresh / "Projects" / "second" / "specs")


def test_without_create_vault_a_path_with_no_vault_is_refused_and_nothing_is_created(vault: Any) -> None:
    missing = vault.tmp / "nowhere"
    with pytest.raises(ToolError) as refused:
        TOOL.run(TOOL.input(project="first", repo=str(vault.repo), vault=str(missing)), ctx(vault.tmp))
    assert str(refused.value) == (
        f"No vault at {missing}: it has no Projects/ folder. Set SHED_VAULT_DIR in ~/.config/shed/vault.env "
        "or pass --vault; to start one there, run shed vault-init with --create-vault."
    )
    assert not missing.exists()


def test_a_dry_run_names_what_it_would_create_and_writes_nothing(vault: Any) -> None:
    fresh = vault.tmp / "new-vault"
    before = vault.snapshot()
    dry = TOOL.input(project="first", repo=str(vault.repo), create_vault=True, vault=str(fresh), dry_run=True)
    inited = TOOL.run(dry, ctx(vault.tmp))
    assert not fresh.exists()
    assert vault.snapshot() == before
    assert module.render(inited).splitlines()[:2] == [
        f"would create {fresh / 'Projects'}",
        f"would create {fresh / 'Home.md'}",
    ]


def test_a_repo_that_is_not_a_folder_is_refused(vault: Any) -> None:
    with pytest.raises(ToolError, match="is not a folder"):
        TOOL.run(TOOL.input(project="fresh", repo="nope"), ctx(vault.tmp))


def test_create_vault_checks_the_project_and_the_repo_before_it_creates_anything(vault: Any) -> None:
    fresh = vault.tmp / "new-vault"
    bad_repo = TOOL.input(project="first", repo="nope", create_vault=True, vault=str(fresh))
    with pytest.raises(ToolError, match="is not a folder"):
        TOOL.run(bad_repo, ctx(vault.tmp))
    bad_name = TOOL.input(project="a/b", repo=str(vault.repo), create_vault=True, vault=str(fresh))
    with pytest.raises(ToolError, match="is not a usable project folder name"):
        TOOL.run(bad_name, ctx(vault.tmp))
    assert not fresh.exists()
