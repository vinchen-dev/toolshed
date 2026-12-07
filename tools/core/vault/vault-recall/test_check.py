from __future__ import annotations

from typing import Any

from shed.registry import load_tool_module

library = load_tool_module("vault-recall")
check = library.check
model = library.model
write = library.write


def finding_codes(vault: Any, level: str | None = None) -> list[str]:
    report = check.check(vault.root, ["demo"])
    return [f.code for f in report.findings if level is None or f.level == level]


def find(vault: Any, code: str) -> list[Any]:
    return [f for f in check.check(vault.root, ["demo"]).findings if f.code == code]


# ---------------------------------------------------------------- check


def test_check_a_well_formed_project_is_clean(vault: Any) -> None:
    report = check.check(vault.root, ["demo"])
    assert [(f.code, f.where, f.message) for f in report.findings] == []
    stats = report.projects[0]
    assert stats.notes == {"specs": 5, "decisions": 1, "knowledge": 1, "plans": 1, "investigations": 1}
    assert stats.hub_entries == 6
    assert stats.format_versions == {"2.6.0": 9}


def test_check_missing_hub(vault: Any) -> None:
    (vault.project / "demo.md").unlink()
    assert "no-hub" in finding_codes(vault, "error")


def test_check_links_to_a_standard_doc_or_to_a_page_at_the_vaults_root_resolve(vault: Any) -> None:
    (vault.root / "Home.md").write_text("# Home\n", encoding="utf-8")
    body = "See [[FORMAT]], [[graphify-obsidian-setup]], [[versions/setup]], [[Home]] and [[nowhere]]."
    vault.write_note("knowledge/otp-ttl-split.md", vault.note("gotcha", "OTP", body))
    assert [f.message for f in find(vault, "broken-link")] == ["[[nowhere]] resolves to no note"]


def test_check_broken_wikilink_is_an_error_but_code_and_graph_links_are_not(vault: Any) -> None:
    vault.write_note(
        "knowledge/otp-ttl-split.md",
        vault.note(
            "gotcha",
            "OTP",
            "Real [[gone-note]]. Graph [[createDeposit]]. Vault doc [[FORMAT]]. Inline `[[not-a-link]]`.\n\n"
            "```md\n[[also-not-a-link]]\n```\n\nImage ![[shot.png]].",
        ),
    )
    broken = find(vault, "broken-link")
    assert [f.message for f in broken] == ["[[gone-note]] resolves to no note"]
    assert broken[0].level == "error"


def test_check_link_to_another_projects_note_resolves(vault: Any) -> None:
    other = vault.root / "Projects" / "other" / "knowledge"
    other.mkdir(parents=True)
    (other / "shared-lesson.md").write_text(vault.note("gotcha", "Shared"), encoding="utf-8")
    vault.write_note("knowledge/otp-ttl-split.md", vault.note("gotcha", "OTP", "See [[shared-lesson]]."))
    assert find(vault, "broken-link") == []


def test_check_orphan_note(vault: Any) -> None:
    vault.write_note("knowledge/forgotten.md", vault.note("gotcha", "Forgotten"))
    orphans = find(vault, "orphan")
    assert [f.where for f in orphans] == ["knowledge/forgotten.md"]


def test_check_part_linked_only_from_index_prose_is_not_an_orphan(vault: Any) -> None:
    vault.write_note(
        "specs/audit-report/audit-risk-floor.md", vault.note("spec", "Floor", see="[[audit-00-index]]")
    )
    index = vault.project / "specs/audit-report/audit-00-index.md"
    index.write_text(
        index.read_text(encoding="utf-8") + "\nBounded by [[audit-risk-floor]].\n", encoding="utf-8"
    )
    assert find(vault, "orphan") == []


def test_check_hub_entry_without_a_note(vault: Any) -> None:
    vault.edit_hub("### Decisions", "- [[ghost-spec]] — a note that was deleted\n\n### Decisions")
    assert [f.message for f in find(vault, "hub-target-missing")] == [
        "[[ghost-spec]] is routed but no such note exists"
    ]


def test_check_hub_entry_under_the_wrong_section_and_listed_twice(vault: Any) -> None:
    vault.edit_hub(
        "### Decisions (`decisions/`)\n", "### Decisions (`decisions/`)\n- [[otp-ttl-split]] — misfiled\n"
    )
    assert len(find(vault, "hub-wrong-section")) == 1
    assert len(find(vault, "hub-duplicate")) == 1


def test_check_duplicate_slug_across_folders(vault: Any) -> None:
    vault.write_note("decisions/otp-ttl-split.md", vault.note("decision", "Twin"))
    assert len(find(vault, "duplicate-slug")) == 1


def test_check_nesting_rules(vault: Any) -> None:
    vault.write_note("knowledge/group/nested.md", vault.note("gotcha", "Nested"))
    vault.write_note("specs/audit-report/deeper/too-deep.md", vault.note("spec", "Deep"))
    vault.write_note("decisions/infra/infra-01-db.md", vault.note("decision", "DB"))
    vault.write_note("preferences/naming/nested-rule.md", vault.note("preference", "Nested", "## Rule\nx"))
    vault.write_note(
        "plans/rollout/rollout-00-index.md",
        vault.note("plan", "Rollout", extra="status: active\ncompleted:\n"),
    )
    vault.edit_hub("### Investigations", "- [[rollout-00-index]] — the rollout phases\n\n### Investigations")
    where = sorted(f.where for f in find(vault, "bad-nesting"))
    assert where == ["knowledge/group/", "preferences/naming/", "specs/audit-report/deeper/"]
    flat = next(f for f in find(vault, "bad-nesting") if f.where == "knowledge/group/")
    assert "only specs/, decisions/, plans/ may hold" in flat.message
    assert [f.where for f in find(vault, "topic-no-index")] == ["decisions/infra/"]


def test_check_preferences_subsection_stays_even_when_empty(vault: Any) -> None:
    assert find(vault, "preferences-placeholder") == []
    vault.edit_hub("### Preferences (`preferences/`)\n_None yet._\n", "### Preferences (`preferences/`)\n")
    assert "lacks its `_None yet._` line" in find(vault, "preferences-placeholder")[0].message
    vault.edit_hub("### Preferences (`preferences/`)\n\n", "")
    assert (
        "no `### Preferences (`preferences/`)` subsection"
        in find(vault, "preferences-placeholder")[0].message
    )


def test_check_none_yet_must_go_once_a_preference_is_listed(vault: Any) -> None:
    vault.write_note(
        "preferences/test-file-placement.md",
        vault.note("preference", "Tests beside source", "## Rule\nBeside the source."),
    )
    vault.edit_hub(
        "_None yet._", "_None yet._\n- [[test-file-placement]] — where tests go and how they are named"
    )
    found = find(vault, "preferences-placeholder")
    assert len(found) == 1
    assert "beside its entries" in found[0].message
    vault.edit_hub("_None yet._\n", "")
    assert check.check(vault.root, ["demo"]).findings == []


def test_check_preference_note_needs_its_rule_section(vault: Any) -> None:
    vault.write_note(
        "preferences/test-file-placement.md", vault.note("preference", "Tests beside source", "Just prose.")
    )
    vault.edit_hub("_None yet._", "- [[test-file-placement]] — where tests go and how they are named")
    assert [f.message for f in find(vault, "preference-sections")] == ["missing section(s): rule"]


def test_check_hook_rules(vault: Any) -> None:
    vault.edit_hub("— why the Scrapling backend was dropped", "— " + " ".join(["word"] * 31))
    vault.edit_hub(
        "- [[otp-ttl-split]] — forwarded OTPs persist, UI OTPs expire through a TTL index",
        "- [[otp-ttl-split]]",
    )
    assert len(find(vault, "hook-long")) == 1
    assert len(find(vault, "hook-missing")) == 1


def test_check_prose_in_the_router_is_flagged_but_group_headings_are_not(vault: Any) -> None:
    vault.edit_hub(
        "### Decisions (`decisions/`)\n",
        "### Decisions (`decisions/`)\nThese are the rulings we made.\n#### Infra\n",
    )
    prose = find(vault, "hub-prose")
    assert len(prose) == 1
    assert "These are the rulings" in prose[0].message


def test_check_a_long_hub_is_fine_since_format_2_7(vault: Any) -> None:
    for n in range(60):
        vault.write_note(f"decisions/ruling-{n}.md", vault.note("decision", f"Ruling {n}"))
        vault.edit_hub(
            "### Knowledge", f"- [[ruling-{n}]] — the ruling on question number {n} and why\n\n### Knowledge"
        )
    report = check.check(vault.root, ["demo"])
    assert report.projects[0].hub_words > 400
    assert report.findings == []


def test_check_hub_fields_repo_and_placeholders(vault: Any) -> None:
    vault.edit_hub(f"repo: {vault.repo}", "repo: ~/nowhere/demo")
    vault.edit_hub("status: active", "status: sleeping")
    vault.edit_hub("A demo project.", "<One-paragraph summary.>")
    codes = finding_codes(vault)
    assert codes.count("hub-field") == 2
    assert "repo-missing" in codes
    assert "hub-placeholder" in codes


def test_check_version_gap_levels(vault: Any) -> None:
    vault.edit_hub('setup_version: "1.11.0"', 'setup_version: "1.10.0"')
    assert [f.level for f in find(vault, "version-behind")] == ["warn"]
    vault.edit_hub('setup_version: "1.10.0"', 'setup_version: "1.11.9"')
    assert [f.level for f in find(vault, "version-behind")] == ["info"]
    assert check.version_gap("2.6.0", "2.6.0") is None
    assert check.version_gap(None, "2.6.0") == "behind"


def test_check_note_frontmatter_rules(vault: Any) -> None:
    vault.write_note("knowledge/otp-ttl-split.md", "# No frontmatter at all\n\nSee also: [[demo]]\n")
    vault.write_note(
        "decisions/dropped-scrapling.md",
        "---\ntags:\n  - gotcha\nproject: other\ndate: July\n---\n\nNo heading.\n",
    )
    codes = finding_codes(vault)
    assert "no-frontmatter" in codes
    for code in ("tag", "project-field", "date", "no-format-version", "no-title", "no-see-also"):
        assert code in codes


def test_check_lifecycle_status_and_hub_markers(vault: Any) -> None:
    vault.write_note(
        "plans/stale-grid-requery.md", vault.note("plan", "Plan", extra="status: done\ncompleted:\n")
    )
    vault.write_note(
        "investigations/late-deposit.md",
        vault.note(
            "investigation", "Late", "## Symptom\nx\n", extra="status: resolved\nresolved: 2026-11-01\n"
        ),
    )
    status = find(vault, "status")
    assert [f.where for f in status] == ["plans/stale-grid-requery.md"]
    markers = {f.where: f.message for f in find(vault, "marker")}
    assert "expected (done)" in markers["plans/stale-grid-requery.md"]
    assert "has (open); expected no marker" in markers["investigations/late-deposit.md"]
    assert len(find(vault, "investigation-sections")) == 1


def test_check_missing_status_is_reported(vault: Any) -> None:
    vault.write_note("plans/stale-grid-requery.md", vault.note("plan", "Plan"))
    assert [f.message for f in find(vault, "status")] == ["`status: None` is not active or done"]


def test_check_oversize_note(vault: Any) -> None:
    vault.write_note(
        "knowledge/otp-ttl-split.md", vault.note("gotcha", "Long but fine", " ".join(["word"] * 650))
    )
    assert find(vault, "oversize") == []
    vault.write_note("knowledge/otp-ttl-split.md", vault.note("gotcha", "Big", " ".join(["word"] * 950)))
    assert len(find(vault, "oversize")) == 1
    vault.write_note(
        "plans/stale-grid-requery.md",
        vault.note("plan", "Long plan", " ".join(["word"] * 1900), extra="status: active\ncompleted:\n"),
    )
    assert len(find(vault, "oversize")) == 1


def test_an_index_note_has_no_word_limit_because_it_only_routes(vault: Any) -> None:
    routes = "\n".join(f"- [[audit-{n:02d}-part]] — {' '.join(['word'] * 20)}" for n in range(1, 60))
    vault.write_note("specs/audit-report/audit-00-index.md", vault.note("spec", "Audit index", routes))
    assert [f.where for f in find(vault, "oversize")] == []


def test_check_stray_entries_and_missing_folders(vault: Any) -> None:
    (vault.project / "notes.txt").write_text("x", encoding="utf-8")
    (vault.project / "specs" / "diagram.png").write_bytes(b"x")
    (vault.project / "specs" / ".DS_Store").write_bytes(b"x")
    (vault.project / "_Index_of_demo.md").write_text("x", encoding="utf-8")
    (vault.project / "scan.md").write_text("x", encoding="utf-8")  # the scan document belongs there
    (vault.project / "reference").rmdir()
    assert sorted(f.where for f in find(vault, "stray-entry")) == ["notes.txt", "specs/diagram.png"]
    assert [f.where for f in find(vault, "missing-folder")] == ["reference/"]


def test_check_report_counts(vault: Any) -> None:
    vault.write_note("knowledge/forgotten.md", vault.note("gotcha", "Forgotten"))
    report = check.check(vault.root, ["demo"])
    assert (report.count("error"), report.count("warn")) == (1, 0)
