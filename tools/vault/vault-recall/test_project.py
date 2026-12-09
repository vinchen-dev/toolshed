from __future__ import annotations

from typing import Any

import pytest

from shed import ToolError
from shed.registry import load_tool_module

library = load_tool_module("vault-recall")
model = library.model
project = library.project
write = library.write


# ---------------------------------------------------------------- init


def test_init_scaffolds_folders_and_a_hub_with_current_versions(vault: Any) -> None:
    inited = project.init_project(
        vault.root, "fresh", str(vault.repo), summary="Does things.", stack="Go · Redis"
    )
    base = vault.root / "Projects" / "fresh"
    for kind in model.TYPES:
        assert (base / kind).is_dir()
    hub = model.load_hub(vault.root, "fresh")
    assert hub is not None
    assert hub.meta["format_version"] == "2.6.0"
    assert hub.meta["setup_version"] == "1.11.0"
    assert hub.meta["repo"] == str(vault.repo)
    assert "Does things." in hub.body
    assert "**Stack:** Go · Redis" in hub.body
    assert [s.folder for s in hub.sections] == ["preferences", "graphify-auto"]
    assert "### Preferences (`preferences/`)\n_None yet._\n" in hub.body
    assert (base / "preferences").is_dir()
    assert str(base / "fresh.md") in inited.created


def test_init_first_note_lands_above_the_graph_section(vault: Any) -> None:
    project.init_project(vault.root, "fresh", str(vault.repo))
    write.add_note(vault.root, "fresh", "specs", "main-flow", "how the main flow works", "Body.")
    lines = (vault.root / "Projects/fresh/fresh.md").read_text(encoding="utf-8").splitlines()
    assert lines.index("### Specs (`specs/`)") < lines.index("### Graph (`graphify-auto/`)")


def test_init_never_overwrites_an_existing_hub(vault: Any) -> None:
    before = vault.hub()
    with pytest.raises(ToolError):
        project.init_project(vault.root, "demo", str(vault.repo))
    assert vault.hub() == before


def test_init_rejects_bad_names_and_missing_repos(vault: Any) -> None:
    for name in ("", ".hidden", "a/b"):
        with pytest.raises(ToolError):
            project.init_project(vault.root, name, str(vault.repo))
    with pytest.raises(ToolError):
        project.init_project(vault.root, "fresh", str(vault.tmp / "nowhere"))


def test_init_dry_run_creates_nothing(vault: Any) -> None:
    project.init_project(vault.root, "fresh", str(vault.repo), dry_run=True)
    assert not (vault.root / "Projects" / "fresh").exists()


# ---------------------------------------------------------------- bump


def test_bump_stamps_only_what_is_behind(vault: Any) -> None:
    vault.edit_hub('setup_version: "1.11.0"', 'setup_version: "1.9.0"')
    changes = project.bump(vault.root, ["demo"])
    assert [(c.field, c.old, c.new) for c in changes] == [("setup_version", "1.9.0", "1.11.0")]
    assert 'setup_version: "1.11.0"' in vault.hub()
    assert project.bump(vault.root, ["demo"]) == []


def test_bump_notes_are_untouched_unless_asked(vault: Any) -> None:
    path = vault.write_note("knowledge/old-note.md", vault.note("gotcha", "Old").replace("2.6.0", "2.4.0"))
    assert project.bump(vault.root, ["demo"]) == []
    assert '"2.4.0"' in path.read_text(encoding="utf-8")
    changes = project.bump(vault.root, ["demo"], notes=True)
    assert len(changes) == 1
    assert 'format_version: "2.6.0"' in path.read_text(encoding="utf-8")


def test_bump_dry_run_reports_without_writing(vault: Any) -> None:
    vault.edit_hub('format_version: "2.6.0"', 'format_version: "2.5.0"')
    assert len(project.bump(vault.root, ["demo"], dry_run=True)) == 1
    assert 'format_version: "2.5.0"' in vault.hub()
