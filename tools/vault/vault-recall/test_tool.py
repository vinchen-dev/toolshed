from __future__ import annotations

from pathlib import Path
from typing import Any, get_args

import pytest

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-recall")
TOOL = load_tool("vault-recall")

STOP = "The vault has no note on this — do not search it further."


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def test_from_a_projects_repo_it_ranks_that_projects_hooks_and_says_how_to_open_one(vault: Any) -> None:
    found = TOOL.run(TOOL.input(query="risk floor"), ctx(vault.repo))
    assert [r.project for r in found.results] == ["demo"]
    assert module.render(found).splitlines() == [
        'demo: 2 of 9 routed notes match "risk floor"',
        "  specs          audit-01-risk — RISK line: LOW / MEDIUM / HIGH and its floor"
        "  (via audit-00-index)  [4]",
        "  specs          audit-00-index — audit report: sections, risk floor and modes  [2]",
        "Open exactly one: shed vault-open --slug <slug>",
    ]


def test_without_a_query_every_routed_note_is_listed_and_with_one_at_most_eight(vault: Any) -> None:
    assert len(TOOL.run(TOOL.input(), ctx(vault.repo)).results[0].matches) == 9
    for n in range(10):
        vault.write_note(f"knowledge/deposit-extra-{n}.md", vault.note("pattern", f"Extra {n}"))
        vault.edit_hub("- [[otp-ttl-split]]", f"- [[deposit-extra-{n}]] — extra {n}\n- [[otp-ttl-split]]")
    assert len(TOOL.run(TOOL.input(query="deposit"), ctx(vault.repo)).results[0].matches) == 8
    assert len(TOOL.run(TOOL.input(query="deposit", limit=3), ctx(vault.repo)).results[0].matches) == 3
    assert len(TOOL.run(TOOL.input(query="deposit", limit=0), ctx(vault.repo)).results[0].matches) > 8


def test_the_type_filter_keeps_one_kind_of_note(vault: Any) -> None:
    found = TOOL.run(TOOL.input(type="investigations"), ctx(vault.repo))
    assert [m.slug for m in found.results[0].matches] == ["late-deposit"]


def test_a_named_project_is_searched_from_any_folder(vault: Any) -> None:
    (vault.root / "Projects" / "other").mkdir()
    found = TOOL.run(TOOL.input(project="DEMO", query="scrapling"), ctx(vault.tmp))
    assert [r.project for r in found.results] == ["demo"]
    assert found.results[0].matches[0].slug == "dropped-scrapling"


def test_every_project_is_searched_when_asked_or_when_the_folder_maps_to_none(vault: Any) -> None:
    (vault.root / "Projects" / "other").mkdir()
    asked = TOOL.run(TOOL.input(query="scrapling", all=True), ctx(vault.repo))
    unmapped = TOOL.run(TOOL.input(query="scrapling"), ctx(vault.tmp))
    assert [r.project for r in asked.results] == [r.project for r in unmapped.results] == ["demo", "other"]
    hub = vault.root / "Projects" / "other" / "other.md"
    assert module.render(asked).splitlines() == [
        'demo: 1 of 9 routed notes match "scrapling"',
        "  decisions      dropped-scrapling — why the Scrapling backend was dropped  [3]",
        f"other: no hub at {hub} — this project has no vault notes.",
        "Open exactly one: shed vault-open --slug <slug>",
    ]


def test_no_match_says_to_stop_searching_the_vault(vault: Any) -> None:
    nothing = TOOL.run(TOOL.input(query="kubernetes helm"), ctx(vault.repo))
    assert (
        module.render(nothing) == f'demo: no hook matches "kubernetes helm" (9 routed notes in all). {STOP}'
    )
    no_type = TOOL.run(TOOL.input(type="reference"), ctx(vault.repo))
    assert module.render(no_type) == f"demo: no reference notes recorded (9 routed notes in all). {STOP}"


def test_the_vault_flag_points_one_run_at_another_vault(vault: Any) -> None:
    other = vault.tmp / "second"
    (other / "Projects" / "solo").mkdir(parents=True)
    found = TOOL.run(TOOL.input(vault=str(other)), ctx(vault.repo))
    assert [(r.project, r.has_hub) for r in found.results] == [("solo", False)]


def test_a_vault_with_no_projects_says_so(vault: Any) -> None:
    empty = vault.tmp / "blank"
    (empty / "Projects").mkdir(parents=True)
    found = TOOL.run(TOOL.input(vault=str(empty), query="x"), ctx(vault.tmp))
    assert module.render(found) == "no projects yet (create one with shed vault-init)"


def test_a_path_that_is_not_a_vault_is_refused(vault: Any) -> None:
    with pytest.raises(ToolError, match="No vault at "):
        TOOL.run(TOOL.input(vault=str(vault.tmp / "code")), ctx(vault.tmp))


def test_the_type_choices_of_the_tools_are_the_librarys_types() -> None:
    for name in ("vault-recall", "vault-add"):
        assert get_args(load_tool_module(name).NoteType) == module.model.TYPES, name
