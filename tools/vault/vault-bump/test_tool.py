from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from shed import ToolContext
from shed.lib.output import to_json
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-bump")
TOOL = load_tool("vault-bump")


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def newer_registry(vault: Any) -> None:
    text = (vault.kit / "VERSIONS.md").read_text(encoding="utf-8")
    text = text.replace("| 2.6.0 |", "| 2.7.0 |").replace("| 1.11.0 |", "| 1.12.0 |")
    (vault.kit / "VERSIONS.md").write_text(text, encoding="utf-8")


def test_hubs_that_are_behind_are_stamped_with_the_registrys_versions(vault: Any) -> None:
    newer_registry(vault)
    bumped = TOOL.run(TOOL.input(), ctx(vault.repo))
    hub = vault.project / "demo.md"
    assert 'format_version: "2.7.0"\nsetup_version: "1.12.0"\n' in vault.hub()
    assert module.render(bumped).splitlines() == [
        f"set format_version 2.6.0 -> 2.7.0  {hub}",
        f"set setup_version 1.11.0 -> 1.12.0  {hub}",
    ]
    assert json.loads(to_json(bumped, compact=True))["changes"][0] == {
        "path": str(hub),
        "field": "format_version",
        "old": "2.6.0",
        "new": "2.7.0",
    }


def test_notes_are_stamped_too_when_asked(vault: Any) -> None:
    newer_registry(vault)
    bumped = TOOL.run(TOOL.input(notes=True), ctx(vault.repo))
    assert len(bumped.changes) == 2 + 9
    assert 'format_version: "2.7.0"' in (vault.project / "knowledge" / "otp-ttl-split.md").read_text(
        encoding="utf-8"
    )


def test_nothing_to_do_says_every_hub_is_current(vault: Any) -> None:
    before = vault.snapshot()
    bumped = TOOL.run(TOOL.input(all=True), ctx(vault.tmp))
    assert bumped.changes == []
    assert module.render(bumped) == "every hub already carries the registry's versions"
    assert vault.snapshot() == before


def test_a_dry_run_says_what_it_would_set_and_leaves_the_vault_byte_identical(vault: Any) -> None:
    newer_registry(vault)
    before = vault.snapshot()
    bumped = TOOL.run(TOOL.input(project="demo", dry_run=True), ctx(vault.tmp))
    assert vault.snapshot() == before
    assert module.render(bumped).splitlines()[0].startswith("would set format_version 2.6.0 -> 2.7.0")
