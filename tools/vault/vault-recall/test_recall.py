from __future__ import annotations

from typing import Any

import pytest

from shed import ToolError
from shed.registry import load_tool_module

recall = load_tool_module("vault-recall").recall


def test_no_query_lists_every_routed_note_in_hub_order(vault: Any) -> None:
    result = recall.recall(vault.root, "demo", limit=0)
    assert result.has_hub
    assert result.total == 9
    slugs = [m.slug for m in result.matches]
    assert slugs[:2] == ["deposit-pipeline", "audit-00-index"]
    assert set(slugs[-3:]) == {"audit-01-risk", "audit-02-action", "audit-03-tamper"}


def test_ranks_slug_hits_above_hook_hits(vault: Any) -> None:
    vault.write_note("knowledge/poll-loop.md", vault.note("pattern", "Poll loop"))
    vault.edit_hub(
        "- [[otp-ttl-split]]", "- [[poll-loop]] — the deposit poller backs off\n- [[otp-ttl-split]]"
    )
    result = recall.recall(vault.root, "demo", "deposit")
    assert result.matches[0].slug == "deposit-pipeline"
    assert result.matches[0].score > result.matches[-1].score
    assert "poll-loop" in [m.slug for m in result.matches]


def test_parts_behind_an_index_are_found_and_say_which_index(vault: Any) -> None:
    top = recall.recall(vault.root, "demo", "risk floor").matches[0]
    assert (top.slug, top.via, top.type) == ("audit-01-risk", "audit-00-index", "specs")
    assert top.path.endswith("specs/audit-report/audit-01-risk.md")


def test_a_lone_common_word_does_not_drag_in_noise(vault: Any) -> None:
    slugs = [m.slug for m in recall.recall(vault.root, "demo", "deposit saved late").matches]
    assert slugs[0] == "late-deposit"
    assert "dropped-scrapling" not in slugs


def test_a_plural_keyword_matches_its_singular(vault: Any) -> None:
    assert recall.recall(vault.root, "demo", "deposits pipeline").matches[0].slug == "deposit-pipeline"


def test_the_type_filter_and_the_limit(vault: Any) -> None:
    only = recall.recall(vault.root, "demo", kind="investigations")
    assert [m.slug for m in only.matches] == ["late-deposit"]
    assert len(recall.recall(vault.root, "demo", limit=2).matches) == 2


def test_no_match_returns_nothing_rather_than_guessing(vault: Any) -> None:
    result = recall.recall(vault.root, "demo", "kubernetes helm")
    assert result.matches == []
    assert result.total == 9


def test_a_project_without_a_hub_has_no_matches(vault: Any) -> None:
    (vault.root / "Projects" / "empty").mkdir()
    result = recall.recall(vault.root, "empty", "anything")
    assert not result.has_hub
    assert result.matches == []


def test_stop_words_are_not_keywords() -> None:
    assert recall.keywords("Why did we drop the Scrapling backend?") == ["drop", "scrapling", "backend"]


# ---------------------------------------------------------------- opening one note


def test_opens_by_slug_wikilink_or_file_name(vault: Any) -> None:
    for raw in ("otp-ttl-split", "[[otp-ttl-split]]", "[[otp-ttl-split|OTP]]", "otp-ttl-split.md"):
        opened = recall.open_note(vault.root, "demo", raw)
        assert (opened.slug, opened.type) == ("otp-ttl-split", "knowledge")
        assert "# OTP TTL split" in opened.content


def test_opens_a_part_inside_a_topic_folder(vault: Any) -> None:
    assert recall.open_note(vault.root, "demo", "audit-02-action").path.endswith("audit-02-action.md")


def test_a_missing_slug_suggests_the_closest_and_names_the_recall_tool(vault: Any) -> None:
    with pytest.raises(ToolError) as refused:
        recall.open_note(vault.root, "demo", "otp-ttl-spilt")
    assert str(refused.value) == (
        "no note 'otp-ttl-spilt' in demo; closest: otp-ttl-split (list hooks with `shed vault-recall`)"
    )


def test_an_ambiguous_slug_needs_its_folder(vault: Any) -> None:
    vault.write_note("decisions/otp-ttl-split.md", vault.note("decision", "Twin"))
    with pytest.raises(ToolError, match="names 2 notes in demo"):
        recall.open_note(vault.root, "demo", "otp-ttl-split")
    assert recall.open_note(vault.root, "demo", "decisions/otp-ttl-split").type == "decisions"


def test_generated_graph_nodes_are_refused(vault: Any) -> None:
    with pytest.raises(ToolError, match="graphify query"):
        recall.open_note(vault.root, "demo", "graphify-auto/createDeposit")
