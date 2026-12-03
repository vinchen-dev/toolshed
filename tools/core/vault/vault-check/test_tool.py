from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from shed import ToolContext
from shed.lib.output import to_json
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-check")
TOOL = load_tool("vault-check")


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def broken_links(vault: Any, count: int) -> None:
    body = " ".join(f"[[gone-{n}]]" for n in range(count))
    vault.write_note("knowledge/otp-ttl-split.md", vault.note("gotcha", "OTP", body))


def test_a_clean_project_reports_its_counts_and_no_findings(vault: Any) -> None:
    checked = TOOL.run(TOOL.input(), ctx(vault.repo))
    assert (checked.errors, checked.report.findings) == (0, [])
    lines = module.render(checked).splitlines()
    assert lines[0].startswith(
        "demo — 9 notes (specs 5 · decisions 1 · knowledge 1 · plans 1 · investigations 1) · hub "
    )
    assert lines[1] == "  note format_version: 9 at 2.6.0 (registry 2.6.0)"
    assert lines[-1] == "1 project(s) · 9 notes · 0 errors · 0 warnings · 0 info"


def test_each_code_is_folded_after_twelve_findings_unless_full_is_asked(vault: Any) -> None:
    broken_links(vault, 14)
    folded = TOOL.run(TOOL.input(), ctx(vault.repo))
    assert folded.errors == 14
    shown = [line for line in module.render(folded).splitlines() if "broken-link" in line]
    assert len(shown) == 13
    assert shown[-1] == "  error broken-link            … 2 more (--full lists them)"
    full = TOOL.run(TOOL.input(full=True), ctx(vault.repo))
    assert len([line for line in module.render(full).splitlines() if "broken-link" in line]) == 14


def test_the_level_hides_lesser_findings_from_the_text_but_not_from_the_counts(vault: Any) -> None:
    broken_links(vault, 1)
    long_hook = " ".join(["word"] * 40)
    vault.edit_hub("why the Scrapling backend was dropped", long_hook)
    everything = module.render(TOOL.run(TOOL.input(), ctx(vault.repo)))
    errors_only = module.render(TOOL.run(TOOL.input(level="error"), ctx(vault.repo)))
    assert "  warn  hook-long" in everything
    assert "hook-long" not in errors_only and "  error broken-link" in errors_only
    assert errors_only.splitlines()[-1] == "1 project(s) · 9 notes · 1 errors · 1 warnings · 0 info"


def test_every_project_is_checked_when_asked_or_when_the_folder_maps_to_none(vault: Any) -> None:
    (vault.root / "Projects" / "other").mkdir()
    asked = TOOL.run(TOOL.input(all=True), ctx(vault.repo))
    unmapped = TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert [s.project for s in asked.report.projects] == [s.project for s in unmapped.report.projects]
    assert [s.project for s in asked.report.projects] == ["demo", "other"]
    assert "no-hub" in [f.code for f in asked.report.findings if f.project == "other"]


def test_the_result_serialises_with_the_error_count(vault: Any) -> None:
    broken_links(vault, 2)
    data = json.loads(to_json(TOOL.run(TOOL.input(project="demo"), ctx(vault.tmp)), compact=True))
    assert (data["errors"], data["level"], data["full"]) == (2, "info", False)
    assert data["report"]["findings"][0]["code"] == "broken-link"
    assert data["report"]["registry"] == {"format": "2.6.0", "setup": "1.11.0"}


def test_an_unknown_level_is_refused_by_the_input_model() -> None:
    with pytest.raises(ValidationError):
        TOOL.input(level="fatal")
