from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-mark")
TOOL = load_tool("vault-mark")


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def test_marking_a_plan_done_sets_its_status_and_date_and_the_hub_marker(vault: Any) -> None:
    marked = TOOL.run(TOOL.input(slug="stale-grid-requery", state="done"), ctx(vault.repo))
    note = vault.project / "plans" / "stale-grid-requery.md"
    text = note.read_text(encoding="utf-8")
    assert "status: done\ncompleted: 2026-07-15\n" in text
    assert "- [[stale-grid-requery]] — plan to requery a stale grid (done)\n" in vault.hub()
    assert module.render(marked) == (
        f"marked {note} as done\nhub entry: - [[stale-grid-requery]] — plan to requery a stale grid (done)"
    )


def test_resolving_an_investigation_drops_its_open_marker(vault: Any) -> None:
    TOOL.run(TOOL.input(slug="late-deposit", state="resolved", date="2026-07-20"), ctx(vault.repo))
    text = (vault.project / "investigations" / "late-deposit.md").read_text(encoding="utf-8")
    assert "status: resolved\nresolved: 2026-07-20\n" in text
    assert "- [[late-deposit]] — deposit saved six minutes late\n" in vault.hub()


def test_a_dry_run_leaves_the_vault_byte_identical(vault: Any) -> None:
    before = vault.snapshot()
    marked = TOOL.run(TOOL.input(slug="stale-grid-requery", state="done", dry_run=True), ctx(vault.repo))
    assert vault.snapshot() == before
    assert module.render(marked).startswith("would mark ")


def test_a_note_that_is_not_a_plan_or_investigation_is_refused(vault: Any) -> None:
    before = vault.snapshot()
    with pytest.raises(ToolError):
        TOOL.run(TOOL.input(slug="otp-ttl-split", state="done"), ctx(vault.repo))
    with pytest.raises(ToolError):
        TOOL.run(TOOL.input(slug="stale-grid-requery", state="resolved"), ctx(vault.repo))
    assert vault.snapshot() == before


def test_an_unknown_state_is_refused_by_the_input_model() -> None:
    with pytest.raises(ValidationError):
        TOOL.input(slug="stale-grid-requery", state="finished")
