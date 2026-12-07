from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from shed import ToolContext, ToolError, sh
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-scan")
TOOL = load_tool("vault-scan")
library = load_tool_module("vault-recall")


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def git(repo: Path, *args: str) -> None:
    sh("git", ["-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=repo)


@pytest.fixture
def repo(vault: Any, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The demo project's repo with two committed files."""
    monkeypatch.setattr(library.scan, "stamp", lambda: "2026-07-15 09:30")
    repo: Path = vault.repo
    git(repo, "init", "-q", "-b", "main")
    (repo / "app.py").write_text("print('hi')\n", encoding="utf-8")
    (repo / "README.md").write_text("# demo\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "first")
    return repo


def test_start_from_the_repo_writes_the_document_of_the_project_it_maps_to(vault: Any, repo: Path) -> None:
    started = TOOL.run(TOOL.input(start=True), ctx(repo))
    assert started.project == "demo" and started.action == "started"
    assert (vault.project / "scan.md").is_file()
    text = module.render(started)
    assert text.splitlines()[:2] == [
        f"started {vault.project / 'scan.md'}",
        "units with their note: 0 of 0; files accounted for: 0 of 2 (0 skipped)",
    ]
    assert "problem: the Overview is empty; write what the whole codebase is before the Map" in text
    assert text.endswith("not complete; the document's Coverage section lists what is left")


def test_a_check_renders_what_is_left_and_where_to_continue(vault: Any, repo: Path) -> None:
    TOOL.run(TOOL.input(start=True), ctx(repo))
    path = vault.project / "scan.md"
    text = path.read_text(encoding="utf-8")
    text = text.replace("## Overview\n", "## Overview\n\nThe demo app.\n", 1)
    text = text.replace(
        "## Map\n", "## Map\n\n### app — the code\n- [ ] app-01-main — the entry · `app.py`\n", 1
    )
    path.write_text(text, encoding="utf-8")
    checked = TOOL.run(TOOL.input(), ctx(repo))
    assert module.render(checked).splitlines()[1:5] == [
        "units with their note: 0 of 1; files accounted for: 1 of 2 (0 skipped)",
        "continue with: app-01-main",
        "not covered: 1",
        "chunks without an index: 1",
    ]


def test_dry_run_writes_nothing_and_says_so(vault: Any, repo: Path) -> None:
    before = vault.snapshot()
    started = TOOL.run(TOOL.input(start=True, dry_run=True), ctx(repo))
    assert vault.snapshot() == before
    assert module.render(started).startswith("(dry run) started ")


def test_finish_on_an_incomplete_scan_is_refused(vault: Any, repo: Path) -> None:
    TOOL.run(TOOL.input(start=True), ctx(repo))
    with pytest.raises(ToolError, match="not complete yet"):
        TOOL.run(TOOL.input(finish=True), ctx(repo))
