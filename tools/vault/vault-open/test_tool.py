from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-open")
TOOL = load_tool("vault-open")


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def test_from_a_projects_repo_it_prints_one_note_with_its_path(vault: Any) -> None:
    opened = TOOL.run(TOOL.input(slug="otp-ttl-split"), ctx(vault.repo))
    path = vault.project / "knowledge" / "otp-ttl-split.md"
    assert (opened.project, opened.type, opened.slug, opened.path) == (
        "demo",
        "knowledge",
        "otp-ttl-split",
        str(path),
    )
    assert module.render(opened) == (
        f"== knowledge/otp-ttl-split  ({path})\n\n" + path.read_text(encoding="utf-8").rstrip()
    )


def test_a_wikilink_a_file_name_and_a_folder_prefix_all_name_the_note(vault: Any) -> None:
    for raw in ("[[otp-ttl-split]]", "otp-ttl-split.md", "knowledge/otp-ttl-split"):
        assert TOOL.run(TOOL.input(slug=raw, project="demo"), ctx(vault.tmp)).slug == "otp-ttl-split"


def test_a_slug_with_path_parts_reads_nothing_outside_the_projects_notes(vault: Any) -> None:
    outside = vault.root / "Projects" / "secret.md"
    outside.write_text("# not a note of demo\n", encoding="utf-8")
    for raw in ("../secret", "../../Projects/secret", str(outside)):
        with pytest.raises(ToolError, match="no note 'secret' in demo"):
            TOOL.run(TOOL.input(slug=raw, project="demo"), ctx(vault.tmp))


def test_a_folder_that_maps_to_no_project_is_refused_rather_than_searching_them_all(vault: Any) -> None:
    with pytest.raises(ToolError, match="does not map to a vault project; pass --project"):
        TOOL.run(TOOL.input(slug="otp-ttl-split"), ctx(vault.tmp))


def test_an_unknown_slug_is_refused_with_the_closest_one(vault: Any) -> None:
    with pytest.raises(ToolError, match="closest: otp-ttl-split"):
        TOOL.run(TOOL.input(slug="otp-ttl-spilt"), ctx(vault.repo))
