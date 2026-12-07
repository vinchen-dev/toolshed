from __future__ import annotations

from typing import Any

import pytest

from shed import ToolError
from shed.registry import load_tool_module

library = load_tool_module("vault-recall")
frontmatter = library.frontmatter
model = library.model
write = library.write
TODAY = "2026-07-15"  # the `vault` fixture pins write.today() to this


def add(
    vault: Any,
    kind: str,
    slug: str,
    hook: str = "what this note answers",
    body: str = "The knowledge.",
    **kw: Any,
) -> Any:
    return write.add_note(vault.root, "demo", kind, slug, hook, body, **kw)


# ---------------------------------------------------------------- add


def test_add_creates_the_note_with_stamped_frontmatter(vault: Any) -> None:
    added = add(vault, "knowledge", "balance-ipc-marker", tags=["gotcha"], title="Balance IPC marker")
    text = (vault.project / "knowledge" / "balance-ipc-marker.md").read_text(encoding="utf-8")
    meta, body = frontmatter.meta_of(text)
    assert meta["tags"] == ["gotcha"]
    assert meta["project"] == "demo"
    assert meta["date"] == TODAY
    assert meta["format_version"] == "2.6.0"
    assert "# Balance IPC marker\n\nSee also: [[demo]]\n\nThe knowledge.\n" in body
    assert added.entry == "- [[balance-ipc-marker]] — what this note answers"
    assert not added.dry_run


def test_add_routes_the_note_at_the_end_of_its_hub_section(vault: Any) -> None:
    add(vault, "knowledge", "balance-ipc-marker", tags=["gotcha"])
    lines = vault.hub().splitlines()
    at = lines.index("- [[balance-ipc-marker]] — what this note answers")
    assert lines[at - 1].startswith("- [[otp-ttl-split]]")
    assert lines[at + 1] == ""
    assert lines[at + 2] == "### Plans (`plans/`)"


def test_add_creates_a_missing_hub_section_in_template_order(vault: Any) -> None:
    add(vault, "reference", "env-vars", hook="required env vars")
    lines = vault.hub().splitlines()
    at = lines.index("### Reference (`reference/`)")
    assert lines[at + 1] == "- [[env-vars]] — required env vars"
    assert lines.index("### Knowledge (`knowledge/`)") < at
    assert at < lines.index("### Plans (`plans/`)")


def test_add_appends_a_section_when_no_later_one_exists(vault: Any) -> None:
    hub_file = vault.project / "demo.md"
    text = vault.hub()
    cut = text.index("### Investigations")
    hub_file.write_text(text[:cut] + "## Key Paths\n\n| Path | Purpose |\n", encoding="utf-8")
    (vault.project / "investigations" / "late-deposit.md").unlink()
    add(vault, "investigations", "otp-delay", hook="OTP SMS arrived late", body="")
    lines = vault.hub().splitlines()
    at = lines.index("### Investigations (`investigations/`)")
    assert lines[at + 1] == "- [[otp-delay]] — OTP SMS arrived late (open)"
    assert lines[at + 2] == ""
    assert lines[at + 3] == "## Key Paths"


def test_add_new_entries_stay_above_sub_grouped_entries(vault: Any) -> None:
    vault.edit_hub(
        "- [[audit-00-index]] — audit report: sections, risk floor and modes",
        "#### Reports\n- [[audit-00-index]] — audit report: sections, risk floor and modes",
    )
    add(vault, "specs", "scraper-modes", hook="playwright versus direct api mode")
    lines = vault.hub().splitlines()
    assert lines.index("- [[scraper-modes]] — playwright versus direct api mode") < lines.index(
        "#### Reports"
    )


def test_add_knowledge_needs_an_explicit_tag_and_rejects_foreign_ones(vault: Any) -> None:
    with pytest.raises(ToolError):
        add(vault, "knowledge", "no-tag")
    with pytest.raises(ToolError):
        add(vault, "knowledge", "wrong-tag", tags=["spec"])
    add(vault, "knowledge", "extra-tag", tags=["gotcha", "tooling"])
    meta, _ = frontmatter.meta_of((vault.project / "knowledge" / "extra-tag.md").read_text(encoding="utf-8"))
    assert meta["tags"] == ["gotcha", "tooling"]


def test_add_single_tag_types_default_their_tag(vault: Any) -> None:
    add(vault, "decisions", "single-env")
    meta, _ = frontmatter.meta_of((vault.project / "decisions" / "single-env.md").read_text(encoding="utf-8"))
    assert meta["tags"] == ["decision"]


def test_add_refuses_a_slug_that_already_exists_in_any_folder(vault: Any) -> None:
    with pytest.raises(ToolError) as caught:
        add(vault, "decisions", "otp-ttl-split")
    assert "knowledge/otp-ttl-split.md" in str(caught.value)


def test_add_rejects_bad_slug_empty_hook_empty_body_and_bad_date(vault: Any) -> None:
    for kwargs in (
        {"slug": "Not_Kebab"},
        {"slug": "ok-slug", "hook": "   "},
        {"slug": "ok-slug", "body": "\n\n"},
        {"slug": "ok-slug", "date": "19-11-2026"},
    ):
        params = {"kind": "decisions", "slug": "ok-slug", **kwargs}
        with pytest.raises(ToolError):
            add(vault, **params)
    assert not (vault.project / "decisions" / "ok-slug.md").exists()


def test_add_body_heading_becomes_the_title_and_its_see_also_is_not_doubled(vault: Any) -> None:
    add(
        vault,
        "decisions",
        "single-env",
        body="# One flat env\n\nSee also: [[demo]]\n\nBecause isolation broke prod.",
    )
    text = (vault.project / "decisions" / "single-env.md").read_text(encoding="utf-8")
    assert text.count("# One flat env") == 1
    assert text.count("See also:") == 1
    assert "Because isolation broke prod." in text


def test_add_plans_and_investigations_carry_their_lifecycle(vault: Any) -> None:
    add(vault, "plans", "requery-v2", hook="second pass at the requery")
    meta, _ = frontmatter.meta_of((vault.project / "plans" / "requery-v2.md").read_text(encoding="utf-8"))
    assert (meta["status"], meta["completed"]) == ("active", None)
    added = add(vault, "investigations", "otp-delay", hook="OTP SMS arrived late", body="")
    text = (vault.project / "investigations" / "otp-delay.md").read_text(encoding="utf-8")
    assert "status: open\nresolved:\n" in text
    for heading in ("## Symptom", "## Ruled out", "## Root cause", "## Resolution"):
        assert heading in text
    assert added.entry.endswith("(open)")


def test_add_long_hook_is_allowed_but_flagged(vault: Any) -> None:
    added = add(vault, "decisions", "wordy", hook=" ".join(["word"] * 40))
    assert any("40 words" in n for n in added.notes)


def test_add_topic_part_is_routed_from_its_index_not_the_hub(vault: Any) -> None:
    added = add(vault, "specs", "audit-04-summary", hook="Summary section rules", topic="audit-report")
    assert added.path.endswith("specs/audit-report/audit-04-summary.md")
    assert "audit-04-summary" not in vault.hub()
    index = (vault.project / "specs/audit-report/audit-00-index.md").read_text(encoding="utf-8")
    lines = index.splitlines()
    at = lines.index("- [[audit-04-summary]] — Summary section rules")
    assert lines[at - 1].startswith("- [[audit-02-action]]")
    part = (vault.project / "specs/audit-report/audit-04-summary.md").read_text(encoding="utf-8")
    assert "See also: [[demo]] · [[audit-00-index]]" in part


def test_add_topic_index_is_routed_from_the_hub(vault: Any) -> None:
    add(vault, "decisions", "infra-00-index", hook="infra ADRs", topic="infra")
    assert "- [[infra-00-index]] — infra ADRs" in vault.hub()
    assert (vault.project / "decisions/infra/infra-00-index.md").is_file()


def test_add_topic_part_needs_an_index_and_a_nestable_type(vault: Any) -> None:
    with pytest.raises(ToolError):
        add(vault, "specs", "lonely-part", topic="no-index-yet")
    with pytest.raises(ToolError):
        add(vault, "knowledge", "nested", tags=["gotcha"], topic="group")


HOST_INDEX = """The host: how a tool is found and run.

## Running a tool — flags to result
How a command line becomes a run.

## Scheduling
- [[host-03-cron]] — when jobs run

## Dashboard
"""


def test_add_section_lists_the_part_under_that_heading_of_its_index(vault: Any) -> None:
    add(vault, "specs", "host-00-index", hook="the shed host", topic="host", body=HOST_INDEX)
    add(vault, "specs", "host-01-cli", hook="how flags become a run", topic="host", section="Running a tool")
    add(vault, "specs", "host-04-jobs", hook="how a job records a run", topic="host", section="scheduling")
    add(vault, "specs", "host-05-ui", hook="the dashboard pages", topic="host", section="Dashboard")
    lines = (vault.project / "specs/host/host-00-index.md").read_text(encoding="utf-8").splitlines()
    running = lines.index("## Running a tool — flags to result")
    assert lines[running + 1 : running + 3] == [
        "How a command line becomes a run.",
        "- [[host-01-cli]] — how flags become a run",
    ]
    assert (
        lines[lines.index("- [[host-03-cron]] — when jobs run") + 1]
        == "- [[host-04-jobs]] — how a job records a run"
    )
    assert lines[lines.index("## Dashboard") + 1] == "- [[host-05-ui]] — the dashboard pages"


def test_add_section_needs_a_part_and_a_heading_the_index_has(vault: Any) -> None:
    add(vault, "specs", "host-00-index", hook="the shed host", topic="host", body=HOST_INDEX)
    with pytest.raises(ToolError, match="no heading 'Tunnels'") as refused:
        add(vault, "specs", "host-06-tunnels", topic="host", section="Tunnels")
    assert "'Scheduling'" in str(refused.value)
    assert not (vault.project / "specs/host/host-06-tunnels.md").exists()
    with pytest.raises(ToolError, match="pass --topic"):
        add(vault, "specs", "loose-note", section="Scheduling")
    with pytest.raises(ToolError, match="pass --topic"):
        add(vault, "specs", "other-00-index", topic="other", section="Scheduling")


def test_add_first_preference_replaces_the_none_yet_line_and_carries_its_scope(vault: Any) -> None:
    body = "## Rule\nTests sit beside the source.\n\n## Exceptions\nNone.\n\n## Source\nVince, 2026-11-24."
    added = add(
        vault,
        "preferences",
        "test-file-placement",
        hook="where tests go and how they are named",
        body=body,
        scope="/",
    )
    assert added.entry == "- [[test-file-placement]] — where tests go and how they are named"
    lines = vault.hub().splitlines()
    at = lines.index("### Preferences (`preferences/`)")
    assert lines[at + 1] == added.entry
    assert "_None yet._" not in vault.hub()
    meta, _ = frontmatter.meta_of(
        (vault.project / "preferences" / "test-file-placement.md").read_text(encoding="utf-8")
    )
    assert (meta["tags"], meta["scope"]) == (["preference"], "/")
    assert "status" not in meta


def test_add_second_preference_is_appended_after_the_first(vault: Any) -> None:
    add(
        vault,
        "preferences",
        "test-file-placement",
        hook="where tests go",
        body="## Rule\nBeside the source.",
        scope="/",
    )
    add(
        vault,
        "preferences",
        "script-placement",
        hook="where one-off scripts go",
        body="## Rule\nIn scripts/.",
        scope="scripts/",
    )
    lines = vault.hub().splitlines()
    at = lines.index("### Preferences (`preferences/`)")
    assert lines[at + 1].startswith("- [[test-file-placement]]")
    assert lines[at + 2].startswith("- [[script-placement]]")
    text = (vault.project / "preferences" / "script-placement.md").read_text(encoding="utf-8")
    assert "date: " + TODAY + "\nscope: scripts/\nformat_version:" in text


def test_add_scope_belongs_to_preferences_only(vault: Any) -> None:
    with pytest.raises(ToolError) as caught:
        add(vault, "decisions", "scoped-ruling", scope="apps/web/")
    assert "--scope" in str(caught.value)
    add(vault, "preferences", "no-scope-given", hook="a rule without a scope", body="## Rule\nx")
    meta, _ = frontmatter.meta_of(
        (vault.project / "preferences" / "no-scope-given.md").read_text(encoding="utf-8")
    )
    assert "scope" not in meta


def test_add_plans_may_nest_a_topic_and_preferences_may_not(vault: Any) -> None:
    add(vault, "plans", "rollout-00-index", hook="the rollout phases", topic="rollout")
    add(vault, "plans", "rollout-01-pilot", hook="phase one: pilot", topic="rollout")
    assert (vault.project / "plans/rollout/rollout-01-pilot.md").is_file()
    assert "- [[rollout-00-index]] — the rollout phases" in vault.hub()
    assert "rollout-01-pilot" not in vault.hub()
    with pytest.raises(ToolError):
        add(vault, "preferences", "nested-rule", body="## Rule\nx", topic="naming")


def test_add_table_only_index_is_left_for_a_manual_edit(vault: Any) -> None:
    vault.write_note(
        "specs/jobs/jobs-00-index.md",
        vault.note("spec", "Jobs", "| Note | What |\n|---|---|\n| [[deposit-pipeline]] | poller |"),
    )
    before = (vault.project / "specs/jobs/jobs-00-index.md").read_text(encoding="utf-8")
    added = add(vault, "specs", "transfer-jobs", topic="jobs")
    assert (vault.project / "specs/jobs/jobs-00-index.md").read_text(encoding="utf-8") == before
    assert any("by hand" in n for n in added.notes)
    assert (vault.project / "specs/jobs/transfer-jobs.md").is_file()


def test_add_dry_run_writes_nothing(vault: Any) -> None:
    hub = vault.hub()
    added = add(vault, "decisions", "single-env", dry_run=True)
    assert added.dry_run
    assert "# Single env" in added.content
    assert not (vault.project / "decisions" / "single-env.md").exists()
    assert vault.hub() == hub


def test_add_needs_a_hub(vault: Any) -> None:
    (vault.root / "Projects" / "empty").mkdir()
    with pytest.raises(ToolError) as caught:
        write.add_note(vault.root, "empty", "decisions", "x-y", "hook", "body")
    assert "create it with `shed vault-init --project empty --repo <path>`" in str(caught.value)


def test_add_removes_the_new_note_when_its_router_line_cannot_be_written(vault: Any) -> None:
    vault.project.chmod(0o555)  # the hub cannot be replaced; the type folder below still takes the note
    try:
        with pytest.raises(ToolError, match=r"could not write demo\.md"):
            add(vault, "knowledge", "lost-note", tags=["gotcha"])
    finally:
        vault.project.chmod(0o755)
    assert not (vault.project / "knowledge" / "lost-note.md").exists()
    assert "lost-note" not in vault.hub()


# ---------------------------------------------------------------- mark


def test_mark_plan_done_sets_status_date_and_hub_marker(vault: Any) -> None:
    marked = write.mark(vault.root, "demo", "stale-grid-requery", "done", date="2026-11-19")
    text = (vault.project / "plans" / "stale-grid-requery.md").read_text(encoding="utf-8")
    assert "status: done\ncompleted: 2026-11-19\n" in text
    assert "- [[stale-grid-requery]] — plan to requery a stale grid (done)" in vault.hub()
    assert marked.hub_entry.endswith("(done)")


def test_mark_plan_back_to_active_clears_both(vault: Any) -> None:
    write.mark(vault.root, "demo", "stale-grid-requery", "done", date="2026-11-19")
    write.mark(vault.root, "demo", "stale-grid-requery", "active")
    text = (vault.project / "plans" / "stale-grid-requery.md").read_text(encoding="utf-8")
    assert "status: active\ncompleted:\n" in text
    assert "- [[stale-grid-requery]] — plan to requery a stale grid\n" in vault.hub()


def test_mark_investigation_resolved_drops_the_open_marker(vault: Any) -> None:
    write.mark(vault.root, "demo", "[[late-deposit]]", "resolved", date="2026-11-20")
    text = (vault.project / "investigations" / "late-deposit.md").read_text(encoding="utf-8")
    assert "status: resolved\nresolved: 2026-11-20\n" in text
    assert "- [[late-deposit]] — deposit saved six minutes late\n" in vault.hub()


def test_marking_twice_does_not_stack_markers(vault: Any) -> None:
    write.mark(vault.root, "demo", "late-deposit", "open")
    write.mark(vault.root, "demo", "late-deposit", "open")
    assert vault.hub().count("(open)") == 1


def test_marker_before_a_closing_full_stop_is_understood(vault: Any) -> None:
    assert write.set_marker("- [[a]] — export failed (open).", None) == "- [[a]] — export failed."
    assert write.set_marker("- [[a]] — export failed.", "open") == "- [[a]] — export failed (open)."
    assert write.set_marker("- [[a]] — plan (done)", "done") == "- [[a]] — plan (done)"
    vault.edit_hub("six minutes late (open)", "six minutes late (open).")
    hub = model.load_hub(vault.root, "demo")
    assert hub is not None
    assert next(e for e in hub.entries if e.slug == "late-deposit").marker == "open"
    write.mark(vault.root, "demo", "late-deposit", "resolved", date="2026-11-20")
    assert "- [[late-deposit]] — deposit saved six minutes late.\n" in vault.hub()


def test_mark_wrong_type_or_state_is_refused(vault: Any) -> None:
    with pytest.raises(ToolError):
        write.mark(vault.root, "demo", "otp-ttl-split", "done")
    with pytest.raises(ToolError):
        write.mark(vault.root, "demo", "late-deposit", "done")


def test_mark_dry_run_changes_nothing(vault: Any) -> None:
    hub = vault.hub()
    write.mark(vault.root, "demo", "stale-grid-requery", "done", dry_run=True)
    assert vault.hub() == hub
    assert "status: active" in (vault.project / "plans" / "stale-grid-requery.md").read_text(encoding="utf-8")
