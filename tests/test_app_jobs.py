"""The Jobs page in headless Chromium on a running dashboard: summary cards, the jobs table, the run strip."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, expect

from shed.cron import RunRecord
from shed.ui import UIServer

FeatureTree = Callable[..., Path]  # the feature_tree fixture

NOW = datetime(2026, 12, 17, 9, 30, tzinfo=UTC)
"""When the tests' runs end; the page's clock reads ten seconds later."""


def open_jobs(page: Page, server: UIServer, *, ready: str = "#version", ticking: bool = False) -> None:
    """Open the Jobs page on a clock ten seconds after NOW: fixed, or (`ticking`) moved on by the test."""
    if ticking:
        page.clock.install(time=NOW + timedelta(seconds=10))
    else:
        page.clock.set_fixed_time(NOW + timedelta(seconds=10))
    page.goto(f"{server.url()}/")
    if ready == "#version":
        expect(page.locator("#version")).to_have_text(re.compile(r"^v\d"))
    else:
        expect(page.locator(ready).first).to_be_attached()
    page.evaluate("window.__still = true")


def record(server: UIServer, job: str, *, ok: bool = True, ago_min: int = 0, summary: str = "HI") -> None:
    at = NOW - timedelta(minutes=ago_min)
    run = RunRecord(
        job=job, tool="echo-x", args={}, started=at, finished=at, duration_ms=1250, ok=ok, summary=summary
    )
    server.store.save(run, keep=50)


def card(page: Page, title: str) -> Locator:
    """A summary card's value and caption."""
    return page.get_by_role("group", name=title).locator("p")


def row(page: Page, job: str) -> Locator:
    return page.get_by_role("row").filter(
        has=page.get_by_role("rowheader").filter(has_text=re.compile(f"^{job}"))
    )


LONG = " ".join(["a result long enough to need clamping"] * 8)


@pytest.fixture
def mixed(app_server: UIServer, feature_tree: FeatureTree) -> UIServer:
    """echo failed, zeta ran fine and is running again, quiet is disabled, gone's feature is off."""
    feature_tree(app_server.tools_dir, "spare", "off-x", starter=False)
    app_server.cron_file.write_text(
        '[jobs.echo]\ntool = "echo-x"\nevery = "1h"\n'
        '[jobs.zeta]\ntool = "zeta-x"\nevery = "15m"\n'
        '[jobs.quiet]\ntool = "zeta-x"\nevery = "1d"\nenabled = false\n'
        '[jobs.gone]\ntool = "off-x"\nevery = "1h"\n'
    )
    record(app_server, "echo", ok=False, summary="it broke")
    record(app_server, "zeta", summary=LONG)
    app_server.running.add("zeta")
    return app_server


def test_the_heading_names_the_cron_file(app_server: UIServer, browser_page: Page) -> None:
    open_jobs(browser_page, app_server)

    expect(browser_page.locator("main h1")).to_have_text("Jobs")
    expect(browser_page.locator("main h1 + p")).to_have_text(f"Scheduled from {app_server.cron_file}")


def test_the_summary_cards_count_and_name_failing_running_disabled_and_off_jobs(
    mixed: UIServer, browser_page: Page
) -> None:
    open_jobs(browser_page, mixed)

    expect(card(browser_page, "Jobs")).to_have_text(["4", "2 enabled · 1 disabled · 1 off"])
    expect(card(browser_page, "Failing")).to_have_text(["1", "echo"])
    expect(card(browser_page, "Running")).to_have_text(["1", "zeta"])
    expect(card(browser_page, "Next run")).to_have_text(["in 14 min 50 s", "zeta"])


def test_the_summary_cards_say_when_all_is_quiet(app_server: UIServer, browser_page: Page) -> None:
    app_server.cron_file.write_text(
        '[jobs.echo]\ntool = "echo-x"\nevery = "1h"\n[jobs.zeta]\ntool = "zeta-x"\nevery = "1h"\n'
    )
    open_jobs(browser_page, app_server)

    expect(card(browser_page, "Jobs")).to_have_text(["2", "all 2 enabled"])
    expect(card(browser_page, "Failing")).to_have_text(["0", "by each job's latest run"])
    expect(card(browser_page, "Running")).to_have_text(["0", "nothing in progress"])
    expect(card(browser_page, "Next run")).to_have_text(["due now", "echo, zeta"])  # never run: due now


def test_the_next_run_card_says_nothing_is_scheduled_when_no_job_will_run(
    app_server: UIServer, browser_page: Page
) -> None:
    app_server.cron_file.write_text('[jobs.echo]\ntool = "echo-x"\nevery = "1h"\nenabled = false\n')
    open_jobs(browser_page, app_server)

    expect(card(browser_page, "Next run")).to_have_text(["—", "nothing scheduled"])
    expect(card(browser_page, "Jobs")).to_have_text(["1", "1 disabled"])


def test_each_row_names_its_job_tool_interval_view_and_status(mixed: UIServer, browser_page: Page) -> None:
    (mixed.tools_dir / "kit" / "echo-x" / "view.py").write_text(
        "TITLE = 'Echo view'\ndef view(job, runs, now, query):\n    return ''\n"
    )
    mixed._views.clear()
    open_jobs(browser_page, mixed)
    table = browser_page.get_by_role("table")

    expect(table.get_by_role("columnheader")).to_have_text(
        ["Job", "Status", "Last 24 runs", "Last run", "Next", "Latest result", "Action"]
    )
    echo = row(browser_page, "echo")
    expect(echo.get_by_role("rowheader")).to_contain_text("echo-x · every 1h")
    expect(echo.get_by_role("link", name="echo", exact=True)).to_have_attribute("href", "/jobs/echo")
    expect(echo.get_by_role("link", name="Echo view")).to_have_attribute("href", "/view/echo")
    for job, status in (
        ("echo", "failed"),
        ("zeta", "running"),
        ("quiet", "never run"),
        ("gone", "never run"),
    ):
        expect(row(browser_page, job).locator("[data-slot=badge]")).to_have_text(status)


@pytest.mark.parametrize(("kept", "bars", "label"), [(30, 24, "19 of 24 runs ok"), (3, 3, "2 of 3 runs ok")])
def test_the_run_strip_shows_up_to_24_runs_oldest_first_and_announces_how_many_passed(
    app_server: UIServer, browser_page: Page, kept: int, bars: int, label: str
) -> None:
    for i in range(kept):
        record(app_server, "echo", ok=i % 5 != 4 if kept == 30 else i != 0, ago_min=kept - i)
    open_jobs(browser_page, app_server)
    strip = row(browser_page, "echo").get_by_role("img")

    expect(strip).to_have_attribute("aria-label", label)
    expect(strip.locator("span")).to_have_count(bars)
    oldest = NOW - timedelta(minutes=bars)
    outcome = "ok" if kept == 30 else "failed"  # the 7th of 30 passed; the first of 3 failed
    expect(strip.locator("span").first).to_have_attribute("title", f"{oldest:%Y-%m-%d %H:%M:%S} · {outcome}")


def test_a_job_with_no_runs_says_so_in_every_run_column(app_server: UIServer, browser_page: Page) -> None:
    open_jobs(browser_page, app_server)
    echo = row(browser_page, "echo")

    expect(echo.get_by_role("cell").nth(1)).to_have_text("no runs yet")
    expect(echo.get_by_role("cell").nth(2)).to_have_text("not run yet")
    expect(echo.get_by_role("cell").nth(4)).to_have_text("no result yet")
    expect(echo.get_by_role("img")).to_have_count(0)


def test_the_last_run_next_and_latest_result_columns(mixed: UIServer, browser_page: Page) -> None:
    open_jobs(browser_page, mixed, ticking=True)
    zeta, cells = row(browser_page, "zeta"), row(browser_page, "zeta").get_by_role("cell")

    expect(cells.nth(2)).to_have_text("just now1.2 s")
    expect(cells.nth(3)).to_have_text("in 14 min 50 s")
    browser_page.clock.run_for(2_000)
    expect(cells.nth(3)).to_have_text("in 14 min 48 s")
    result = zeta.get_by_role("cell").nth(4).locator("p")
    expect(result).to_have_attribute("title", LONG)
    assert result.evaluate("el => el.scrollHeight > el.clientHeight"), "a long result is clamped"
    gone = row(browser_page, "gone").get_by_role("cell")
    expect(gone.nth(3)).to_have_text("off: feature spare is off · shed features on spare")
    expect(gone.nth(3).locator("code")).to_have_text("shed features on spare")
    expect(row(browser_page, "quiet").get_by_role("cell").nth(3)).to_have_text("disabled")


def test_run_now_shows_the_job_running_and_then_its_result(
    app_server: UIServer, browser_page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(app_server, "run_async", app_server.running.add)  # running until the test says not
    open_jobs(browser_page, app_server)
    echo = row(browser_page, "echo")

    echo.get_by_role("button", name="Run now").click()
    expect(echo.locator("[data-slot=badge]")).to_have_text("running")
    record(app_server, "echo", summary="fresh result")
    app_server.running.discard("echo")

    expect(echo.locator("[data-slot=badge]")).to_have_text("ok", timeout=10_000)
    expect(echo.get_by_role("cell").nth(4)).to_have_text("fresh result")
    assert browser_page.evaluate("window.__still === true")


def test_a_refused_run_now_leaves_its_reason_on_the_job_page(
    app_server: UIServer, browser_page: Page, feature_tree: FeatureTree
) -> None:
    feature_tree(app_server.tools_dir, "spare", "off-x", starter=False)
    app_server.cron_file.write_text('[jobs.gone]\ntool = "off-x"\nevery = "1h"\n')
    open_jobs(browser_page, app_server)

    with browser_page.expect_response(lambda r: r.url.endswith("/api/ui/jobs/gone/run")):
        row(browser_page, "gone").get_by_role("button", name="Run now").click()
    expect(row(browser_page, "gone").locator("[data-slot=badge]")).to_have_text("never run")

    row(browser_page, "gone").get_by_role("link", name="gone", exact=True).click()
    expect(browser_page.get_by_text("Switch it on with `shed features on spare`.")).to_be_visible()


def test_the_page_lists_runs_kept_for_jobs_no_longer_configured(
    app_server: UIServer, browser_page: Page
) -> None:
    record(app_server, "old")
    open_jobs(browser_page, app_server)

    expect(browser_page.get_by_text("runs kept for jobs no longer configured: old")).to_be_visible()


def test_with_no_jobs_the_page_shows_how_to_add_one(app_server: UIServer, browser_page: Page) -> None:
    app_server.cron_file.write_text("")
    open_jobs(browser_page, app_server)
    empty = browser_page.get_by_role("group", name="No jobs yet")

    expect(empty.locator("pre")).to_have_text(re.compile(r'^\[jobs\.repo-status\]\ntool = "git-context"'))
    expect(empty.locator("code").nth(1)).to_have_text(str(app_server.cron_file))
    expect(browser_page.get_by_role("table")).to_have_count(0)
    expect(browser_page.get_by_role("group", name="Failing")).to_have_count(0)


def test_an_unreadable_run_among_the_last_24_shows_the_error(
    app_server: UIServer, browser_page: Page
) -> None:
    for i in range(3):
        record(app_server, "echo", ago_min=3 - i)
    stem = app_server.store.entries("echo")[1][0]
    broken = app_server.store.job_dir("echo") / f"{stem}.json"
    broken.write_text("{not json")
    open_jobs(browser_page, app_server, ready="main h1")

    expect(browser_page.locator("main h1")).to_have_text("Error")
    expect(browser_page.locator("main pre")).to_contain_text(f"cannot read run record {broken}: ")


def test_at_phone_width_the_table_scrolls_inside_its_card(mixed: UIServer, browser_page: Page) -> None:
    browser_page.set_viewport_size({"width": 390, "height": 844})
    open_jobs(browser_page, mixed, ready="main table")
    scroller = browser_page.locator("[data-slot=table-container]")

    assert scroller.evaluate("el => el.scrollWidth > el.clientWidth"), (
        "the table keeps its columns and scrolls"
    )
    assert browser_page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
