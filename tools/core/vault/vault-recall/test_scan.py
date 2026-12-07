from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from shed import ToolError, sh
from shed.registry import load_tool_module

library = load_tool_module("vault-recall")
scan = library.scan
inventory = library.inventory
frontmatter = library.frontmatter
CHECKED = "2026-07-15 09:30"
FILES: dict[str, str | bytes] = {
    "src/app.py": "line\n" * 30,
    "src/util.py": "a\nb",
    "src/big.py": "x\n" * 1200,
    "README.md": "# demo\n",
    "assets/logo.png": b"\x89PNG\x00\x00data",
    ".gitignore": "build/\n",
    ".graphifyignore": "vendor/\n*.lock\n",
    "build/out.js": "ignored by git\n",
    "vendor/lib.js": "ignored by graphify\n",
    "poetry.lock": "ignored by graphify\n",
}
INVENTORY = [
    ".gitignore",
    ".graphifyignore",
    "README.md",
    "assets/logo.png",
    "notes.txt",
    "src/app.py",
    "src/big.py",
    "src/util.py",
]
MAP = """### app — the application code
#### Core — how it starts
- [ ] app-01-entry — how the app starts · `src/app.py`
- [ ] app-02-util — small helpers · `src/util.py`
#### Heavy
- [ ] app-03-big — the big module · `src/big.py`
### repo — files about the repo itself
- [ ] repo-01-ignores — what git and the graph leave out · `.gitignore` `.graphifyignore`"""
SKIPPED = (
    "- `assets/` — images, nothing to describe\n- `README.md` `notes.txt` — prose the repo already holds"
)
FINDINGS = "- [ ] knowledge/big-module-trap — why big.py is slow\nA free line the tool leaves alone."
NOTES = (
    "specs/app/app-00-index.md",
    "specs/app/app-01-entry.md",
    "specs/app/app-02-util.md",
    "specs/app/app-03-big.md",
    "specs/repo/repo-00-index.md",
    "specs/repo/repo-01-ignores.md",
    "knowledge/big-module-trap.md",
)


def git(repo: Path, *args: str) -> str:
    return sh("git", ["-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=repo).stdout.strip()


@pytest.fixture
def repo(vault: Any, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The demo project's repo: one commit of FILES, plus an untracked notes.txt."""
    monkeypatch.setattr(scan, "stamp", lambda: CHECKED)
    repo: Path = vault.repo
    git(repo, "init", "-q", "-b", "main")
    for rel, content in FILES.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "first")
    (repo / "notes.txt").write_text("todo\n", encoding="utf-8")
    return repo


def document(vault: Any) -> str:
    return (vault.project / "scan.md").read_text(encoding="utf-8")


def fill(vault: Any, **sections: str) -> None:
    """Write text under the named sections of the scan document, the way an agent would."""
    text = document(vault)
    for name, content in sections.items():
        text = text.replace(f"## {name}\n", f"## {name}\n\n{content}\n", 1)
    (vault.project / "scan.md").write_text(text, encoding="utf-8")


def mapped(vault: Any) -> Any:
    scan.run_scan(vault.root, "demo", start=True)
    fill(vault, Overview="The demo app and its repo files.", Map=MAP, Skipped=SKIPPED, Findings=FINDINGS)
    return scan.run_scan(vault.root, "demo")


def write_notes(vault: Any) -> None:
    for rel in NOTES:
        vault.write_note(rel, vault.note("gotcha" if rel.startswith("knowledge") else "spec", rel))


# ---------------------------------------------------------------- inventory


def test_the_inventory_is_tracked_and_untracked_files_minus_both_ignore_files(vault: Any, repo: Path) -> None:
    assert inventory.list_files(repo) == INVENTORY


def test_lines_are_counted_and_a_nul_byte_marks_a_binary_file(vault: Any, repo: Path) -> None:
    assert inventory.measure(repo, "src/util.py") == inventory.Source("src/util.py", 2, False)
    assert inventory.measure(repo, "src/app.py").lines == 30
    assert inventory.measure(repo, "assets/logo.png") == inventory.Source("assets/logo.png", 0, True)


@pytest.mark.parametrize(
    ("path", "test"),
    [
        ("tools/core/x/test_tool.py", True),
        ("pkg/thing_test.go", True),
        ("web/app.test.ts", True),
        ("web/app.spec.js", True),
        ("tools/core/x/conftest.py", True),
        ("tests/helpers.py", True),
        ("src/__tests__/a.js", True),
        ("src/testing.py", False),
        ("src/contest.py", False),
        ("docs/tests.md", False),
    ],
)
def test_test_files_are_known_by_the_common_naming_conventions(path: str, test: bool) -> None:
    assert inventory.is_test(path) is test


def test_a_path_is_a_file_a_folder_or_a_glob_that_may_cross_folders() -> None:
    files = ["src/a.py", "src/deep/b.py", "docs/c.md", "top.txt"]
    claims = [
        inventory.Claim("one", "top.txt"),
        inventory.Claim("two", "src/deep"),
        inventory.Claim("three", "docs/"),
        inventory.Claim("four", "src/*.py"),
        inventory.Claim("five", "gone.py"),
    ]
    owners, unmatched = inventory.assign(files, claims)
    assert owners == {
        "src/a.py": ["four"],
        "src/deep/b.py": ["two", "four"],
        "docs/c.md": ["three"],
        "top.txt": ["one"],
    }
    assert unmatched == [inventory.Claim("five", "gone.py")]


def test_a_repo_over_the_file_limit_is_refused(
    vault: Any, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(inventory, "MAX_FILES", 3)
    with pytest.raises(ToolError, match=r"8 files to scan \(limit 3\)"):
        inventory.list_files(repo)


def test_a_folder_that_is_not_a_git_repo_is_refused(vault: Any) -> None:
    with pytest.raises(ToolError, match="is not a git repository"):
        scan.run_scan(vault.root, "demo", start=True)
    assert not (vault.project / "scan.md").exists()


# ---------------------------------------------------------------- start


def test_start_writes_the_document_with_every_file_still_to_cover(vault: Any, repo: Path) -> None:
    started = scan.run_scan(vault.root, "demo", start=True)
    text = document(vault)
    meta, _ = frontmatter.meta_of(text)
    assert meta["commit"] == git(repo, "rev-parse", "--short", "HEAD")
    assert (meta["started"], meta["checked"], meta["repo"]) == ("2026-07-15", CHECKED, str(repo))
    assert (started.action, started.files, started.covered, started.uncovered_count) == ("started", 8, 0, 8)
    assert started.uncovered == INVENTORY
    assert started.problems[0].startswith("the Overview is empty")
    assert "| `src/` | 3 | 1,232 |" in text
    assert "| `./` | 4 | 5 |" in text
    assert "### Not covered (8)" in text
    assert not started.complete


def test_start_never_overwrites_a_scan_in_progress(vault: Any, repo: Path) -> None:
    scan.run_scan(vault.root, "demo", start=True)
    fill(vault, Overview="Mine.")
    before = document(vault)
    with pytest.raises(ToolError, match="already has a scan document"):
        scan.run_scan(vault.root, "demo", start=True)
    assert document(vault) == before


def test_a_check_needs_a_document_and_start_and_finish_do_not_mix(vault: Any, repo: Path) -> None:
    with pytest.raises(ToolError, match="no scan document yet"):
        scan.run_scan(vault.root, "demo")
    with pytest.raises(ToolError, match="pass one of them"):
        scan.run_scan(vault.root, "demo", start=True, finish=True)


# ---------------------------------------------------------------- check


def test_a_full_map_covers_every_file_and_names_what_is_left_to_write(vault: Any, repo: Path) -> None:
    checked = mapped(vault)
    assert (checked.covered, checked.uncovered_count, checked.skipped) == (8, 0, 3)
    assert (checked.units, checked.units_done, checked.next_unit) == (4, 0, "app-01-entry")
    assert [(c.slug, c.units, c.done, c.index) for c in checked.chunks] == [
        ("app", 3, 0, False),
        ("repo", 1, 0, False),
    ]
    assert [(o.unit, o.lines) for o in checked.oversized] == [("app-03-big", 1200)]
    assert checked.findings_open == ["knowledge/big-module-trap"]
    assert (checked.problems, checked.overlaps, checked.unmatched) == ([], [], [])
    assert not checked.complete
    assert "- Continue with: `app-01-entry`" in document(vault)


def test_units_and_findings_are_ticked_from_the_notes_on_disk(vault: Any, repo: Path) -> None:
    mapped(vault)
    before = document(vault)
    write_notes(vault)
    checked = scan.run_scan(vault.root, "demo")
    text = document(vault)
    assert checked.complete and checked.units_done == 4 and checked.next_unit is None
    assert "- [x] app-01-entry — how the app starts · `src/app.py`" in text
    assert "- [x] knowledge/big-module-trap — why big.py is slow" in text
    # Everything the agent wrote is kept byte for byte; only the checkboxes flipped.
    ticked = before.split("## Inventory")[0]
    for prefix in ("app-", "repo-", "knowledge/big"):  # not the template's examples inside comments
        ticked = ticked.replace(f"- [ ] {prefix}", f"- [x] {prefix}")
    assert text.split("## Inventory")[0] == ticked
    (vault.project / "specs/app/app-02-util.md").unlink()
    scan.run_scan(vault.root, "demo")
    assert "- [ ] app-02-util — small helpers" in document(vault)


def test_shape_problems_overlaps_and_unmatched_paths_are_reported(vault: Any, repo: Path) -> None:
    scan.run_scan(vault.root, "demo", start=True)
    bad_map = (
        "- [ ] loose-unit — before any chunk · `src/app.py`\n"
        "### a — one\n- [ ] a-01 — first · `src/`\n- [ ] a-01 — again · `src/util.py`\n"
        "- [ ] a-02 — no files\n"
        "### b — two\n### c — three\n### D_bad — four\n- [ ] d-01 — gone · `src/missing.py`"
    )
    fill(
        vault,
        Overview="x",
        Map=bad_map,
        Skipped="- `assets/`\n- a line without a path",
        Findings="- [ ] widgets/thing — not a type",
    )
    checked = scan.run_scan(vault.root, "demo")
    assert checked.problems == [
        "unit `loose-unit` sits outside a chunk (a `###` heading)",
        "unit `a-01` is listed twice",
        "unit `a-02` lists no files (end its line with · `path`)",
        "chunk `D_bad`: its first word names a topic folder, so kebab-case",
        "4 top-level chunks; slice the repo into 1-3 first",
        "skipped `assets/` has no reason",
        "Skipped line `- a line without a path` names no backticked path",
        "finding `widgets/thing` is not <type>/<slug> (types: specs, decisions, knowledge, reference, plans, "
        "investigations, preferences)",
    ]
    assert checked.overlaps == []  # one slug listed twice still owns its files once
    assert [(u.owner, u.path) for u in checked.unmatched] == [("d-01", "src/missing.py")]


def test_a_file_in_two_units_or_in_a_unit_and_skipped_is_an_overlap(vault: Any, repo: Path) -> None:
    scan.run_scan(vault.root, "demo", start=True)
    fill(
        vault,
        Overview="x",
        Map="### app — code\n- [ ] app-01 — all · `src/`\n- [ ] app-02 — one · `src/util.py`",
        Skipped="- `src/big.py` — generated",
    )
    checked = scan.run_scan(vault.root, "demo")
    assert [(o.path, o.owners) for o in checked.overlaps] == [
        ("src/big.py", ["app-01", "(skipped)"]),
        ("src/util.py", ["app-01", "app-02"]),
    ]
    assert "- `src/util.py` — app-01, app-02" in document(vault)


def test_a_units_tests_do_not_count_toward_its_size(vault: Any, repo: Path) -> None:
    (repo / "src" / "test_app.py").write_text("t\n" * 2000, encoding="utf-8")
    scan.run_scan(vault.root, "demo", start=True)
    fill(vault, Overview="x", Map="### app — code\n- [ ] app-01 — entry · `src/app.py` `src/test_app.py`")
    assert scan.run_scan(vault.root, "demo").oversized == []


def test_a_map_with_no_unit_says_what_to_write_first(vault: Any, repo: Path) -> None:
    scan.run_scan(vault.root, "demo", start=True)
    assert "- No unit yet: write the Overview, then slice the Map" in document(vault)


def test_a_dry_run_checks_without_writing(vault: Any, repo: Path) -> None:
    mapped(vault)
    before = vault.snapshot()
    write_notes(vault)
    after_notes = vault.snapshot()
    checked = scan.run_scan(vault.root, "demo", dry_run=True)
    assert checked.complete and checked.dry_run
    assert vault.snapshot() == after_notes != before


def test_the_limit_caps_the_listed_paths_but_not_the_count(vault: Any, repo: Path) -> None:
    started = scan.run_scan(vault.root, "demo", start=True, limit=2)
    assert (started.uncovered, started.uncovered_count) == ([".gitignore", ".graphifyignore"], 8)
    assert "- … and 6 more" in document(vault)


def test_a_lost_frontmatter_block_is_refused(vault: Any, repo: Path) -> None:
    scan.run_scan(vault.root, "demo", start=True)
    (vault.project / "scan.md").write_text("# Scan\n\n## Map\n", encoding="utf-8")
    with pytest.raises(ToolError, match="lost its frontmatter block"):
        scan.run_scan(vault.root, "demo")


# ---------------------------------------------------------------- finish and re-scan


def test_finish_is_refused_until_the_scan_is_complete(vault: Any, repo: Path) -> None:
    mapped(vault)
    before = document(vault)
    with pytest.raises(ToolError, match=r"not complete yet \(0 of 4 units"):
        scan.run_scan(vault.root, "demo", finish=True)
    assert document(vault) == before


def test_finish_records_head_and_later_commits_name_the_units_they_touched(vault: Any, repo: Path) -> None:
    mapped(vault)
    write_notes(vault)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "notes file")
    finished = scan.run_scan(vault.root, "demo", finish=True)
    head = git(repo, "rev-parse", "--short", "HEAD")
    assert finished.commit == head and finished.action == "finished"
    assert frontmatter.meta_of(document(vault))[0]["commit"] == head
    (repo / "src" / "util.py").write_text("a\nb\nc\n", encoding="utf-8")
    git(repo, "commit", "-q", "-am", "change util")
    checked = scan.run_scan(vault.root, "demo")
    assert [(c.unit, c.files) for c in checked.changed] == [("app-02-util", ["src/util.py"])]
    assert checked.commit == head
    assert "- app-02-util — `src/util.py`" in document(vault)


def test_a_scan_commit_missing_from_the_history_is_noted(vault: Any, repo: Path) -> None:
    mapped(vault)
    text = document(vault)
    meta, _ = frontmatter.meta_of(text)
    (vault.project / "scan.md").write_text(
        text.replace(f"commit: {meta['commit']}", "commit: abc1234"), "utf-8"
    )
    checked = scan.run_scan(vault.root, "demo")
    assert checked.notes == [
        "scan commit abc1234 is not in this repo's history, so changes since it are unknown"
    ]
