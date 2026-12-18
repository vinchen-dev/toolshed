"""meegle-todo's dashboard page through its page() and submit(): the to-do from the record, the weekly
report's status and Check now; its settings are on the Meegle tab of Settings."""

from __future__ import annotations

import importlib
import tomllib
from typing import Any

import pytest

from shed import ToolError, cron
from shed.registry import load_tool_module

module = load_tool_module("meegle-todo")
fakes = importlib.import_module(f"{module.__package__}.fakes")
page = importlib.import_module(f"{module.__package__}.page")
BE, DAY, FINANCE, HOUR, MASTER, NOW = fakes.BE, fakes.DAY, fakes.FINANCE, fakes.HOUR, fakes.MASTER, fakes.NOW
state_item, node_item = fakes.state_item, fakes.node_item


@pytest.fixture
def view(world: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """The world behind the tool, with the page's clock on it."""
    monkeypatch.setattr(page, "now", lambda: world.now)
    monkeypatch.setattr(cron, "CRON_FILE", world.folder / "cron.toml")
    return world


def saved(world: Any) -> dict[str, Any]:
    path = world.folder / "meegle.toml"
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def refused(form: dict[str, str]) -> str:
    with pytest.raises(ToolError) as caught:
        page.submit(form)
    return str(caught.value)


def ran(world: Any) -> None:
    """Alerts began at 08:00 and the 10:00 run sent the reminder."""
    world.meegle.put(
        state_item(1, "Oldest", updated=NOW - 5 * DAY),
        state_item(2, "Weekly", space=BE, state="to_do", updated=NOW - 3 * DAY),
        node_item(3, "Fresh review", updated=NOW - HOUR),
    )
    world.now = NOW - 2 * HOUR
    world.run(notify=True)
    world.now = NOW
    world.run(notify=True)


def test_before_any_run_the_page_says_so_and_gives_the_cron_lines(view: Any) -> None:
    html = page.page({})

    assert "The job hasn&#x27;t run yet" in html or "The job hasn't run yet" in html
    assert "[jobs.meegle-todo]" in html and "args = { notify = true }" in html
    assert "every = &quot;15m&quot;" in html
    assert view.claude.sessions == []


def test_after_a_run_the_page_shows_the_to_do_by_space_with_untouched_items_marked(view: Any) -> None:
    ran(view)
    calls = len(view.claude.sessions)

    html = page.page({})

    assert html.index("Finance AI") < html.index("Master") < html.index("SNSofttech BE_PH")
    assert html.count('<details class="tool" open>') == 3
    assert html.count('<span class="pill warn">untouched</span>') == 2
    assert 'href="https://project.larksuite.com/4pzkfw/task/detail/1"' in html
    assert "In Progress" in html and "before alerts" in html
    assert "listed 3 of 3" in html
    assert len(view.claude.sessions) == calls


def test_a_work_item_name_is_escaped(view: Any) -> None:
    view.meegle.put(state_item(1, "<script>alert(1)</script>"))
    view.run(notify=True)

    html = page.page({})

    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html and "<script>alert" not in html


def test_after_a_run_that_could_not_read_meegle_the_page_does_not_say_the_job_never_ran(
    view: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fakes.connector, "find_claude", lambda: None)
    with pytest.raises(ToolError):
        view.run(notify=True)

    html = page.page({})

    assert "hasn't run yet" not in html and "hasn&#x27;t run yet" not in html
    assert "has run but hasn't read Meegle yet" in html


def one_in_each(world: Any) -> None:
    """A work item in each of the three spaces, so the job sees them all."""
    world.meegle.put(
        node_item(1, "Story"), state_item(2, "Task"), state_item(3, "Weekly", space=BE, state="to_do")
    )


def test_the_page_shows_the_counts_and_each_spaces_count(view: Any) -> None:
    ran(view)

    html = page.page({})

    assert "<dt>On your to-do</dt><dd>3</dd>" in html
    assert "<dt>Untouched</dt><dd>2 " in html
    assert "3 work items in 3 spaces" in html
    assert html.count("1 work item, 1 untouched") == 2 and "1 work item, 0 untouched" in html


def test_with_a_meegle_todo_job_the_page_offers_check_now(view: Any) -> None:
    assert 'action="/jobs/' not in page.page({})
    (view.folder / "cron.toml").write_text(
        '[jobs.meegle]\ntool = "meegle-todo"\nenabled = false\nargs = { notify = true }\n', encoding="utf-8"
    )

    html = page.page({})

    button = '<button class="primary" type="submit">Check now</button>'
    assert f'<form method="post" action="/jobs/meegle/run">{button}' in html


def test_the_cron_lines_say_how_to_check_only_by_hand(view: Any) -> None:
    html = page.page({})

    assert "enabled = false" in html and "Check now" in html


def test_the_page_shows_the_weekly_reports_as_of_the_last_check(view: Any) -> None:
    one_in_each(view)
    view.settings(f'weekly_report = "{BE}/task"\n')
    view.run(notify=True)
    assert "Checked on the next reminder morning." not in page.page({})  # checked: 10:00 is the reminder run
    view.meegle.reports.append(fakes.report(8, "Vince", state="dev_done"))
    view.now += DAY

    view.run(notify=True)
    html = page.page({})

    assert "<h2>Weekly report <small>SNSofttech BE_PH · Task</small></h2>" in html
    assert (
        '<tr><td>Last week</td><td><a href="https://project.larksuite.com/d2svz8/task/detail/8">Vince</a></td>'
        "<td>Dev Done</td></tr>"
    ) in html
    assert '<tr><td>This week</td><td class="muted" colspan="2">not created</td></tr>' in html
    assert "As of 2025-12-09 10:00" in html


def test_before_the_first_weekly_check_the_page_says_when_it_comes(view: Any) -> None:
    one_in_each(view)
    view.settings(f'weekly_report = "{BE}/task"\n')
    view.now = NOW - 2 * HOUR  # 08:00, before the reminder hour

    view.run(notify=True)

    assert "Checked on the next reminder morning." in page.page({})


def test_the_page_points_to_its_settings_and_the_send_list_and_holds_no_settings_form(view: Any) -> None:
    ran(view)

    html = page.page({})

    pointer = (
        '<p class="muted">Settings for this page are in <a href="/settings/meegle">Settings › Meegle</a>.</p>'
    )
    assert pointer in html and '<a href="/settings/lark">send list</a>' in html
    assert 'action="/page/meegle-todo"' not in html and 'name="weekly_report"' not in html
    assert 'name="watch-' not in html and "Save settings" not in html


@pytest.mark.parametrize(
    "form",
    [
        {"action": "alerts", "state": "off"},
        {"action": "settings", "reminder_hour": "8", "reminder_days": "every day", "untouched_days": "3"},
        {"action": "weekly", "weekly_report": ""},
        {},
    ],
)
def test_the_page_saves_nothing(view: Any, form: dict[str, str]) -> None:
    assert refused(form) == "Unknown request; nothing was changed"
    assert saved(view) == {}
