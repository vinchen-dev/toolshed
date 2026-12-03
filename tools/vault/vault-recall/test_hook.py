from __future__ import annotations

import os
import shutil
from typing import Any

import pytest

from shed import ToolError, sh
from shed.registry import load_tool_module

library = load_tool_module("vault-recall")
doctor = library.doctor
kit = library.kit
hook = library.hook
model = library.model


@pytest.fixture(autouse=True)
def wired(vault: Any) -> None:
    vault.wire()


def test_hook_installs_the_export_right_after_the_rebuild(vault: Any) -> None:
    result = hook.hook_install(vault.root, "demo")
    assert (result.action, result.export_dir) == ("installed", vault.export)
    lines = vault.hook.read_text(encoding="utf-8").splitlines()
    at = lines.index("    _rebuild_code(_root, changed_paths=changed, force=_force)")
    assert lines[at + 1] == "    " + hook.EXPORT_TAG
    assert lines[at + 3] == f"    _obsidian_dir = '{vault.export}'"
    assert lines[at + 6].startswith("except Exception")
    assert '"' not in "\n".join(lines[at + 1 : at + 6])
    assert os.access(vault.hook, os.X_OK)


def test_hook_is_idempotent(vault: Any) -> None:
    hook.hook_install(vault.root, "demo")
    once = vault.hook.read_text(encoding="utf-8")
    assert hook.hook_install(vault.root, "demo").action == "already"
    assert vault.hook.read_text(encoding="utf-8") == once


def test_hook_retargets_an_export_that_points_elsewhere(vault: Any) -> None:
    old = "    _obsidian_dir = os.path.expanduser('~/Old/Projects/demo/graphify-auto/')  # macOS default"
    vault.hook.write_text(
        vault.stock_hook.replace("force=_force)\n", "force=_force)\n" + old + "\n"), encoding="utf-8"
    )
    assert hook.hook_install(vault.root, "demo").action == "retargeted"
    text = vault.hook.read_text(encoding="utf-8")
    assert f"    _obsidian_dir = '{vault.export}'\n" in text
    assert "~/Old" not in text


def test_hook_dry_run_leaves_the_hook_alone(vault: Any) -> None:
    assert hook.hook_install(vault.root, "demo", dry_run=True).dry_run
    assert vault.hook.read_text(encoding="utf-8") == vault.stock_hook


def test_hook_fails_safely_when_graphify_changed_its_hook(vault: Any) -> None:
    vault.hook.write_text("#!/bin/sh\n# graphify-hook-start\ngraphify update .\n", encoding="utf-8")
    with pytest.raises(ToolError) as caught:
        hook.hook_install(vault.root, "demo")
    assert "by hand" in str(caught.value)


def test_hook_needs_the_graphify_hook_first(vault: Any) -> None:
    vault.hook.unlink()
    with pytest.raises(ToolError) as caught:
        hook.hook_install(vault.root, "demo")
    assert "graphify hook install" in str(caught.value)


def test_hook_finds_a_husky_hook(vault: Any) -> None:
    vault.hook.unlink()
    husky = vault.repo / ".husky" / "post-commit"
    husky.parent.mkdir()
    husky.write_text(vault.stock_hook, encoding="utf-8")
    assert hook.hook_install(vault.root, "demo").file == str(husky)


def test_hook_honours_core_hooks_path(vault: Any) -> None:
    custom = vault.repo / "ci-hooks" / "post-commit"
    custom.parent.mkdir()
    custom.write_text(vault.stock_hook, encoding="utf-8")
    vault.hook.unlink()
    sh("git", ["-C", str(vault.repo), "config", "core.hooksPath", "ci-hooks"])
    result = hook.hook_install(vault.root, "demo")
    assert (result.file, result.action) == (str(custom), "installed")
    assert f"    _obsidian_dir = '{vault.export}'" in custom.read_text(encoding="utf-8")


def test_hook_refuses_an_export_path_it_cannot_embed_and_leaves_the_hook_alone(vault: Any) -> None:
    quoted = vault.tmp / "it's a vault"
    shutil.move(str(vault.root), str(quoted))
    before = vault.hook.read_bytes()
    with pytest.raises(ToolError, match=r"cannot embed .* in a shell hook safely"):
        hook.hook_install(quoted, "demo", repo=vault.repo)
    assert vault.hook.read_bytes() == before


def test_hook_export_target_reads_both_spellings_and_skips_comments() -> None:
    assert (
        hook.export_target("    _obsidian_dir = '/v/Projects/x/graphify-auto/'  # note")
        == "/v/Projects/x/graphify-auto/"
    )
    home = os.path.expanduser("~/V/graphify-auto/")
    assert hook.export_target("  _obsidian_dir = os.path.expanduser('~/V/graphify-auto/')") == home
    assert hook.export_target("    # _obsidian_dir = '/commented/out/'") is None


def test_hook_wiring_reports_what_is_missing(vault: Any) -> None:
    state = doctor.wiring(vault.root, "demo", kit.registry())
    joined = " | ".join(state.problems)
    assert "graphify-out/graph.json" in joined
    assert ".graphifyignore" in joined
    assert "does not export to the vault" in joined


def test_hook_wiring_is_clean_once_everything_is_in_place(vault: Any) -> None:
    (vault.repo / "graphify-out").mkdir()
    (vault.repo / "graphify-out" / "graph.json").write_text("{}", encoding="utf-8")
    (vault.repo / ".graphifyignore").write_text("node_modules/\n", encoding="utf-8")
    vault.commit()
    hook.hook_install(vault.root, "demo")
    vault.exported_at(vault.committed_at)
    state = doctor.wiring(vault.root, "demo", kit.registry())
    assert state.problems == []
    assert state.export_dir == vault.export


def test_hook_wiring_flags_a_stale_export(vault: Any) -> None:
    (vault.repo / "graphify-out").mkdir()
    (vault.repo / "graphify-out" / "graph.json").write_text("{}", encoding="utf-8")
    vault.commit()
    vault.exported_at(vault.committed_at - 10 * 86400)
    state = doctor.wiring(vault.root, "demo", kit.registry())
    assert any("export is stale" in p for p in state.problems)


def test_hook_block_written_by_the_retired_command_reads_as_already(vault: Any) -> None:
    block = (
        "    # graphify-obsidian-export (added by ovault hook install)\n"
        "    import subprocess as _sp\n"
        f"    _obsidian_dir = '{vault.export}'\n"
    )
    text = vault.stock_hook.replace("force=_force)\n", "force=_force)\n" + block)
    vault.hook.write_text(text, encoding="utf-8")
    assert hook.hook_install(vault.root, "demo").action == "already"
    assert vault.hook.read_text(encoding="utf-8") == text
