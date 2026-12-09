from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-projects")
TOOL = load_tool("vault-projects")


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def test_lists_the_vault_path_and_each_project_with_notes_status_and_repo(vault: Any) -> None:
    (vault.root / "Projects" / "empty").mkdir()
    listed = TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert listed.vault == str(vault.root)
    demo, empty = listed.projects
    assert (demo.project, demo.has_hub, demo.notes, demo.status, demo.repo) == (
        "demo",
        True,
        9,
        "active",
        str(vault.repo),
    )
    assert (demo.format_version, demo.setup_version) == ("2.6.0", "1.11.0")
    assert (empty.project, empty.has_hub, empty.notes, empty.status, empty.repo) == (
        "empty",
        False,
        0,
        None,
        None,
    )
    assert module.render(listed).splitlines() == [
        f"vault: {vault.root}",
        f"demo                        9 notes  active    {vault.repo}",
        "empty                       0 notes  no hub    ",
    ]


def test_a_vault_with_no_projects_says_how_to_make_one(vault: Any) -> None:
    blank = vault.tmp / "blank"
    (blank / "Projects").mkdir(parents=True)
    listed = TOOL.run(TOOL.input(vault=str(blank)), ctx(vault.tmp))
    assert listed.projects == []
    assert module.render(listed) == f"vault: {blank}\nno projects yet (create one with shed vault-init)"


def test_a_path_without_projects_is_refused_and_nothing_is_created(vault: Any) -> None:
    missing = vault.tmp / "nowhere"
    with pytest.raises(ToolError) as refused:
        TOOL.run(TOOL.input(vault=str(missing)), ctx(vault.tmp))
    assert str(refused.value) == (
        f"No vault at {missing}: it has no Projects/ folder. Set SHED_VAULT_DIR in ~/.config/shed/vault.env "
        "or pass --vault; to start one there, run shed vault-init with --create-vault."
    )
    assert not missing.exists()
