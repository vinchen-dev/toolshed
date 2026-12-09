from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-add")
TOOL = load_tool("vault-add")
HOOK = "why the balance marker is read from IPC"


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def test_from_a_projects_repo_it_writes_the_note_and_its_hub_line(vault: Any) -> None:
    added = TOOL.run(
        TOOL.input(
            type="knowledge", slug="balance-ipc-marker", hook=HOOK, tag=["gotcha"], body="The knowledge."
        ),
        ctx(vault.repo),
    )
    note = vault.project / "knowledge" / "balance-ipc-marker.md"
    hub = vault.project / "demo.md"
    assert (added.project, added.type, added.slug, added.path) == (
        "demo",
        "knowledge",
        "balance-ipc-marker",
        str(note),
    )
    assert note.read_text(encoding="utf-8") == (
        "---\ntags:\n  - gotcha\nproject: demo\ndate: 2026-07-15\n"
        'format_version: "2.6.0"\n---\n\n# Balance ipc marker\n\nSee also: [[demo]]\n\nThe knowledge.\n'
    )
    assert f"- [[balance-ipc-marker]] — {HOOK}\n" in vault.hub()
    assert module.render(added) == (f"created {note}\nrouted from {hub}: - [[balance-ipc-marker]] — {HOOK}")


def test_the_body_comes_from_a_file_read_against_the_current_folder(vault: Any) -> None:
    (vault.repo / "draft.md").write_text("From the file.\n", encoding="utf-8")
    TOOL.run(
        TOOL.input(type="reference", slug="env-vars", hook="required env vars", body_file="draft.md"),
        ctx(vault.repo),
    )
    assert "From the file.\n" in (vault.project / "reference" / "env-vars.md").read_text(encoding="utf-8")


def test_a_body_and_a_body_file_together_are_refused_and_so_is_a_missing_file(vault: Any) -> None:
    before = vault.snapshot()
    both = TOOL.input(
        type="reference", slug="env-vars", hook="required env vars", body="x", body_file="draft.md"
    )
    with pytest.raises(ToolError, match="pass --body or --body-file, not both"):
        TOOL.run(both, ctx(vault.repo))
    missing = TOOL.input(type="reference", slug="env-vars", hook="required env vars", body_file="nope.md")
    with pytest.raises(ToolError, match=r"--body-file .*nope\.md does not exist"):
        TOOL.run(missing, ctx(vault.repo))
    assert vault.snapshot() == before


def test_a_dry_run_shows_the_note_and_leaves_the_vault_byte_identical(vault: Any) -> None:
    before = vault.snapshot()
    added = TOOL.run(
        TOOL.input(type="reference", slug="env-vars", hook="required env vars", body="KEY=1", dry_run=True),
        ctx(vault.repo),
    )
    assert vault.snapshot() == before
    text = module.render(added)
    assert text.startswith(f"would create {vault.project / 'reference' / 'env-vars.md'}\n")
    assert text.endswith("See also: [[demo]]\n\nKEY=1")


def test_an_empty_body_and_an_existing_slug_are_refused_with_nothing_written(vault: Any) -> None:
    before = vault.snapshot()
    with pytest.raises(ToolError, match="the note body is empty; pass it with --body or --body-file"):
        TOOL.run(TOOL.input(type="reference", slug="env-vars", hook="required env vars"), ctx(vault.repo))
    with pytest.raises(ToolError, match="already has a note 'otp-ttl-split'"):
        TOOL.run(TOOL.input(type="reference", slug="otp-ttl-split", hook="x y", body="b"), ctx(vault.repo))
    assert vault.snapshot() == before


def test_an_unknown_type_is_refused_by_the_input_model() -> None:
    with pytest.raises(ValidationError):
        TOOL.input(type="notes", slug="x", hook="y")


def test_a_folder_that_maps_to_no_project_is_refused(vault: Any) -> None:
    with pytest.raises(ToolError, match="does not map to a vault project; pass --project"):
        TOOL.run(
            TOOL.input(type="reference", slug="env-vars", hook="required env vars", body="b"), ctx(vault.tmp)
        )
