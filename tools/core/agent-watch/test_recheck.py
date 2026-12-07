from __future__ import annotations

import importlib
from typing import Any

from shed.registry import load_tool_module

module = load_tool_module("agent-watch")
models = importlib.import_module(f"{module.__package__}.models")


def session(index: int, state: str, quiet_s: int | None, children: tuple[Any, ...] = ()) -> Any:
    return models.SessionItem(
        id=f"{index:08d}-aaaa",
        agent="claude",
        name=f"project-{index}",
        project=f"/tmp/work/p{index}",
        state=state,
        reason="-",
        quiet_s=quiet_s,
        children=list(children),
    )


def stored(*sessions: Any) -> dict[str, Any]:
    """The result as a run record stores it: plain JSON."""
    report = models.Report(
        taken="2026-12-03 17:00:00",
        stall_after_s=300,
        window_s=1800,
        retain_s=86400,
        versions={},
        counts={},
        attention=0,
        sessions=list(sessions),
        notes=[],
    )
    return report.model_dump(mode="json")


def test_a_session_waiting_on_you_asks_for_another_snapshot_in_fifteen_seconds() -> None:
    assert module.recheck(stored(session(1, "idle", 9000), session(2, "needs-input", 30))) == 15
    launched = session(4, "needs-input", 5)
    assert module.recheck(stored(session(3, "working", 2, children=(launched,)))) == 15


def test_a_wait_of_ten_minutes_or_more_is_left_to_the_scheduled_scan() -> None:
    assert module.recheck(stored(session(1, "needs-input", 600))) is None
    assert module.recheck(stored(session(1, "needs-input", None))) is None, (
        "an unknown wait is not a fresh one"
    )


def test_nothing_waiting_or_a_result_it_cannot_read_asks_for_nothing() -> None:
    assert module.recheck(stored(session(1, "working", 3), session(2, "stalled", 400))) is None
    for unreadable in (None, {}, {"sessions": "x"}, {"sessions": [1, {"children": "x"}]}):
        assert module.recheck(unreadable) is None
