from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-hook")
TOOL = load_tool("vault-hook")
pytestmark = pytest.mark.usefixtures("wired")


@pytest.fixture
def wired(vault: Any) -> None:
    vault.wire()


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def test_from_the_repo_it_adds_the_vault_export_and_a_second_run_says_already(vault: Any) -> None:
    first = TOOL.run(TOOL.input(), ctx(vault.repo))
    assert (first.action, first.file, first.export_dir) == ("installed", str(vault.hook), vault.export)
    assert f"    _obsidian_dir = '{vault.export}'" in vault.hook.read_text(encoding="utf-8")
    assert module.render(first) == f"added the vault export to {vault.hook}\nexports to {vault.export}"
    once = vault.hook.read_bytes()
    again = TOOL.run(TOOL.input(), ctx(vault.repo))
    assert module.render(again) == f"export already wired in {vault.hook}\nexports to {vault.export}"
    assert vault.hook.read_bytes() == once


def test_a_dry_run_leaves_the_hook_byte_identical(vault: Any) -> None:
    before = vault.hook.read_bytes()
    result = TOOL.run(TOOL.input(dry_run=True), ctx(vault.repo))
    assert vault.hook.read_bytes() == before
    assert module.render(result).startswith(f"(dry run) added the vault export to {vault.hook}\n")


def test_the_repo_flag_is_read_against_the_current_folder(vault: Any) -> None:
    result = TOOL.run(TOOL.input(project="demo", repo="code/demo"), ctx(vault.tmp))
    assert (result.action, result.file) == ("installed", str(vault.hook))


def test_a_hook_without_the_rebuild_call_is_refused_and_left_unchanged(vault: Any) -> None:
    vault.hook.write_text("#!/bin/sh\n# graphify-hook-start\necho rebuilt\n", encoding="utf-8")
    before = vault.hook.read_bytes()
    with pytest.raises(ToolError, match="has no `_rebuild_code"):
        TOOL.run(TOOL.input(), ctx(vault.repo))
    assert vault.hook.read_bytes() == before


def test_a_repo_without_graphifys_hook_is_refused(vault: Any) -> None:
    vault.hook.unlink()
    with pytest.raises(ToolError, match="has no graphify post-commit hook; run `graphify hook install`"):
        TOOL.run(TOOL.input(), ctx(vault.repo))
