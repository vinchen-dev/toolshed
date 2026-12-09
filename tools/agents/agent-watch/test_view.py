from __future__ import annotations

import importlib
import time
from collections import Counter
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from shed.cron import RunRecord
from shed.registry import load_tool_module

module = load_tool_module("agent-watch")
fakes = importlib.import_module(f"{module.__package__}.fakes")
view = importlib.import_module(f"{module.__package__}.view")
models = importlib.import_module(f"{module.__package__}.models")
NOW, MODEL, OTHER = fakes.NOW, fakes.MODEL, fakes.OTHER
ago, result, reading, finished, spawning = (
    fakes.ago,
    fakes.result,
    fakes.reading,
    fakes.finished,
    fakes.spawning,
)

NOTES = "/tmp/work/notes"


def record(report: Any, started: datetime, ok: bool = True) -> RunRecord:
    return RunRecord(
        job="agents",
        tool="agent-watch",
        args={},
        started=started,
        finished=started + timedelta(seconds=1),
        duration_ms=400,
        ok=ok,
        error=None if ok else "ps timed out after 10s",
        summary="x",
        result=report.model_dump(mode="json") if ok else None,
    )


def snapshot(home: Any, at: datetime | None = None) -> RunRecord:
    """Run the tool on the fake home as of ``at`` and wrap the result as the scheduler would record it."""
    home.probe.at = at or NOW
    return record(home.run(), home.probe.at)


def mixed(home: Any) -> None:
    """A working session with a stalled background subagent, an idle session, and one that ended."""
    home.session(pid=4412)
    launched = result(ago(minutes=12), "toolu_agent", "launched", isAsync=True, status="async_launched")
    home.transcript([*spawning(ago(minutes=12)), launched, *reading(ago(seconds=10))])
    home.subagent(
        "a111", [result(ago(minutes=8), "toolu_s0")], use_id="toolu_agent", requestShape="background"
    )
    home.session(pid=4413, sid=OTHER, status="idle", name="notes-4f", cwd=NOTES)
    home.transcript(finished(ago(hours=3)), sid=OTHER, cwd=NOTES)
    home.transcript(finished(ago(hours=5)), sid="33333333-aaaa-bbbb-cccc-000000000003", written=ago(hours=5))


def session_item(index: int, state: str, **more: Any) -> Any:
    """A session as a stored result holds it; ``more`` overrides or adds fields."""
    fields: dict[str, Any] = {
        "id": f"{index:08d}-aaaa",
        "agent": "claude",
        "name": f"project-{index}",
        "project": f"/tmp/work/p{index}",
        "pid": 4000 + index,
        "model": MODEL,
        "state": state,
        "reason": "Idle for 3h 00m." if state == "idle" else "Busy for 3m; last sign of progress 20s ago.",
        "quiet_s": 20,
    }
    return models.SessionItem(**(fields | more))


def subagent_item(agent_id: str, state: str, description: str, under: Sequence[Any] = ()) -> Any:
    return models.SubagentItem(
        id=agent_id,
        type="Explore",
        description=description,
        mode="foreground",
        depth=1,
        state=state,
        reason="-",
        subagents=list(under),
    )


def command_item(command_id: str, state: str, command: str) -> Any:
    return models.CommandItem(id=command_id, command=command, state=state, reason="-")


def report_of(sessions: Sequence[Any]) -> Any:
    return models.Report(
        taken="2026-11-23 17:00:00",
        stall_after_s=300,
        window_s=1800,
        retain_s=86400,
        versions={},
        counts=dict(Counter(session.state for session in sessions)),
        attention=0,
        sessions=list(sessions),
        notes=[],
    )


def named(index: int) -> str:
    """The cell that names the session ``session_item(index, ...)`` makes."""
    return f'<b class="name">project-{index}</b>'


def page(runs: list[RunRecord], query: dict[str, str] | None = None, now: datetime | None = None) -> str:
    return view.view("agents", runs, now or NOW + timedelta(seconds=40), query or {})


def sessions_part(html: str) -> str:
    return html[html.index("Sessions <small>") : html.index("Recent changes")]


def block_of(html: str, session_id: str) -> str:
    """The block of one session: its own row and everything listed under it."""
    start = html.index(f'id="s-{session_id[:8]}"')
    return html[
        start : html.index('<div class="group"', start) if '<div class="group"' in html[start:] else None
    ]


def test_the_page_lists_each_session_as_a_block_with_what_it_started_under_it(home: Any) -> None:
    mixed(home)
    html = page([snapshot(home)])
    assert '<h1>Agents <small><a href="/jobs/agents">agents</a></small></h1>' in html
    order = [html.index(text) for text in ("Sessions <small>", "Recent changes", "Ended in the last day")]
    assert order == sorted(order) and "Needs attention" not in html
    assert "snapshot <b>just now</b>" in html
    for count in ("1 stalled", "1 working", "1 idle", "1 ended"):
        assert count in html
    assert "<span>Model</span>" in html and MODEL in html
    assert "<span>Started</span>" in html and "<span>Agent</span>" not in html
    assert '<details id="ended">' in html, "the ended sessions stay folded"

    busy = block_of(html, fakes.SID)
    assert busy.startswith(f'id="s-{fakes.SID[:8]}" open>'), "a session that started something opens unfolded"
    head, under = busy.split("</summary>")
    assert "checkout-api-97" in head and '<span class="pill fail">1 stalled</span>' in head
    assert "<small>/tmp/work/checkout-api · claude · cli</small>" in head, "its folder and what runs it"
    assert '<span class="time">15:00</span>' in head, "when the session started"
    assert '<span class="muted">subagent · background</span>' in under
    assert '<span class="time">16:52</span>' in under, "when the subagent started"
    assert "Explore: find the retry policy" in under and "No progress for 8m" in under
    assert "notes-4f" not in busy

    alone = html[html.index("notes-4f") - 200 : html.index("notes-4f")]
    assert '<div class="group">' in alone, "a session that started nothing is a plain block with no fold"
    assert html.index("checkout-api-97") < html.index("notes-4f")
    assert "· 1 call<" in html and "1 calls" not in html, "one call is not written as a plural"


def test_a_session_with_trouble_under_it_comes_before_the_ones_without(home: Any) -> None:
    mixed(home)
    fine = "44444444-aaaa-bbbb-cccc-000000000004"
    home.session(pid=4414, sid=fine, name="aaa-app", cwd="/tmp/work/aaa")
    home.transcript(reading(ago(seconds=5)), sid=fine, cwd="/tmp/work/aaa")
    html = page([snapshot(home)])
    part = sessions_part(html)
    assert part.index("checkout-api-97") < part.index("aaa-app") < part.index("notes-4f")
    assert "3 live, 1 needs attention and comes first" in part


def test_sessions_come_newest_activity_first_after_the_ones_that_need_attention() -> None:
    sessions = [
        session_item(1, "idle", quiet_s=3600),
        session_item(2, "working", quiet_s=200),
        session_item(3, "idle", quiet_s=None),
        session_item(4, "stalled", quiet_s=900),
        session_item(5, "idle", quiet_s=60),
        session_item(6, "working", quiet_s=5),
    ]
    part = sessions_part(page([record(report_of(sessions), NOW)]))
    assert [index for _, index in sorted((part.index(named(i)), i) for i in range(1, 7))] == [
        4,
        6,
        5,
        2,
        1,
        3,
    ]


def test_how_long_an_item_has_been_in_its_state_spans_the_kept_runs(home: Any) -> None:
    home.session(pid=4412)
    home.transcript(reading(ago(seconds=30)))
    runs = [snapshot(home, NOW + timedelta(minutes=minutes)) for minutes in (7, 6, 0)]  # newest first
    html = page(runs, now=NOW + timedelta(minutes=7, seconds=40))
    assert "since 17:06" in sessions_part(html)
    assert "Claims busy but quiet for" in sessions_part(html), "a stalled row shows its evidence"
    changes = html[html.index("Recent changes") :]
    assert changes.count('class="change"') == 1
    assert "17:06" in changes and "working" in changes and "stalled" in changes


def test_the_change_list_is_capped(home: Any) -> None:
    home.session(pid=4412)
    home.transcript(reading(ago(seconds=30)))
    fresh, late = snapshot(home, NOW), snapshot(home, NOW + timedelta(minutes=6))
    flips = [
        (late if step % 2 else fresh).model_copy(update={"started": NOW + timedelta(minutes=step)})
        for step in range(260, 0, -1)
    ]
    html = page(flips, now=NOW + timedelta(minutes=261))
    assert html.count('class="change"') == 10
    assert "Showing the newest 10 changes." in html
    newest = html[html.index("Recent changes") :]
    assert "21:20" in newest and "21:11" in newest and "21:10" not in newest, (
        "the ten newest are the ones kept"
    )
    assert "Showing the newest" not in page(flips[:3], now=NOW + timedelta(minutes=261))


def test_every_active_session_is_listed_and_only_the_five_most_recent_idle_ones() -> None:
    active = [session_item(0, "working"), session_item(1, "needs-input")]
    idle = [session_item(10 + n, "idle", quiet_s=n * 3600) for n in range(1, 9)]  # project-11 is the newest
    unknown = session_item(30, "idle", quiet_s=None)
    runs = [record(report_of([*reversed(idle), unknown, *active]), NOW)]
    part = sessions_part(page(runs))
    assert "11 live, 1 needs attention and comes first" in part, "the count is of every live session"
    assert all(named(index) in part for index in (0, 1, 11, 12, 13, 14, 15))
    assert not any(named(index) in part for index in (16, 17, 18, 30))
    assert 'Showing the 5 most recent of 9 idle sessions. <a href="?state=idle">Show all idle</a>' in part
    every_idle = sessions_part(page(runs, {"state": "idle"}))
    assert all(named(index) in every_idle for index in (*range(11, 19), 30))
    assert "Showing the 5 most recent" not in every_idle
    assert "Showing the 5 most recent" not in sessions_part(page([record(report_of(idle[:5]), NOW)]))


def test_the_link_to_every_idle_session_keeps_the_project_filter() -> None:
    idle = [session_item(n, "idle", quiet_s=n, project="/tmp/work/shared") for n in range(1, 8)]
    other = session_item(9, "idle", quiet_s=0)
    part = sessions_part(page([record(report_of([*idle, other]), NOW)], {"project": "shared"}))
    assert 'Showing the 5 most recent of 7 idle sessions. <a href="?project=shared&amp;state=idle">' in part
    assert named(5) in part and named(6) not in part and named(9) not in part


def test_an_idle_session_with_trouble_under_it_counts_as_active() -> None:
    stuck = subagent_item("a1", "stalled", "wait for approval")
    idle = [session_item(n, "idle", quiet_s=n) for n in range(1, 7)]
    troubled = session_item(8, "idle", quiet_s=90000, subagents=[stuck], subagents_running=1)
    part = sessions_part(page([record(report_of([*idle, troubled]), NOW)]))
    assert named(8) in part and "wait for approval" in part
    assert "Showing the 5 most recent of 6 idle sessions." in part


def test_a_subagent_that_is_over_is_not_listed_under_its_session() -> None:
    parent = subagent_item(
        "a2", "done", "plan the rollout", [subagent_item("a3", "working", "read the docs")]
    )
    under = [subagent_item("a1", "done", "lint the change"), parent, subagent_item("a4", "failed", "run it")]
    owner = session_item(0, "working", subagents=under, subagents_running=1, subagents_finished=3)
    alone = session_item(
        1, "working", subagents=[subagent_item("a5", "done", "tidy up")], subagents_finished=1
    )
    html = page([record(report_of([owner, alone]), NOW)])
    part = sessions_part(html)
    assert "lint the change" not in part and "tidy up" not in part
    assert "plan the rollout" in part and "read the docs" in part, "one with work still under it stays"
    assert "run it" not in part, "a subagent that failed is over too"
    assert "subagents: 1 running, 3 finished" in part and "subagents: 0 running, 1 finished" in part
    assert f'id="s-{alone.id[:8]}"' not in part, "a session left with nothing under it has no fold"


def test_a_command_that_is_over_is_not_listed_and_does_not_flag_its_session() -> None:
    commands = [
        command_item("c1", "done", "npm test"),
        command_item("c2", "failed", "npm run lint"),
        command_item("c3", "gone", "npm run build"),
        command_item("c4", "working", "npm run watch"),
        command_item("c5", "serving", "npm run dev"),
    ]
    owner = session_item(0, "working", commands=commands, commands_running=2, commands_finished=3)
    gone = [command_item("c6", "gone", "pytest -x")]
    quiet = session_item(1, "idle", quiet_s=60, commands=gone, commands_finished=1)
    part = sessions_part(page([record(report_of([owner, quiet]), NOW)]))
    assert not any(text in part for text in ("npm test", "npm run lint", "npm run build", "pytest -x"))
    assert "npm run watch" in part and "npm run dev" in part
    assert "nothing needs attention" in part and 'class="pill fail"' not in part
    assert f'id="s-{quiet.id[:8]}"' not in part, "a session left with nothing under it has no fold"


def test_the_state_and_project_filters_narrow_the_session_tree(home: Any) -> None:
    mixed(home)
    runs = [snapshot(home)]

    def tree(query: dict[str, str]) -> str:
        return sessions_part(page(runs, query))

    assert "notes-4f" in tree({}) and "checkout-api-97" in tree({})
    assert "subagents: 1 running, 0 finished" in tree({})
    attention = tree({"state": "attention"})
    assert "checkout-api-97" in attention and "notes-4f" not in attention
    assert "Explore: find the retry policy" in attention
    assert "notes-4f" in tree({"state": "idle"}) and "checkout-api-97" not in tree({"state": "idle"})
    assert "notes-4f" in tree({"state": "nonsense"}) and "checkout-api-97" in tree({"state": "nonsense"})
    assert "notes-4f" in tree({"project": "notes"}) and "checkout-api-97" not in tree({"project": "notes"})
    assert "No sessions match." in tree({"project": "elsewhere"})


def test_a_failed_latest_run_falls_back_to_the_last_good_snapshot(home: Any) -> None:
    mixed(home)
    good = snapshot(home)
    failed = record(None, NOW + timedelta(minutes=1), ok=False)
    html = page([failed, good], now=NOW + timedelta(minutes=1, seconds=30))
    assert (
        "The latest run failed: ps timed out after 10s. Everything below comes from the last good run."
        in html
    )
    assert "checkout-api-97" in html
    assert "No successful run yet" in page([failed]) and "No successful run yet" in page([])


def test_a_quiet_machine_says_nothing_needs_attention(home: Any) -> None:
    home.session(pid=4413, status="idle", name="notes-4f", cwd=NOTES)
    home.transcript(finished(ago(hours=3)), cwd=NOTES)
    assert "1 live, nothing needs attention" in page([snapshot(home)])


def test_a_day_of_snapshots_of_fifteen_sessions_renders_quickly() -> None:
    def report(flip: bool) -> Any:
        return report_of([session_item(i, "working" if (i < 3) != flip else "idle") for i in range(15)])

    runs = [record(report(step % 2 == 0), NOW - timedelta(minutes=step)) for step in range(1440)]
    began = time.perf_counter()
    html = page(runs)
    assert time.perf_counter() - began < 5
    assert html.count('class="change"') == 10
