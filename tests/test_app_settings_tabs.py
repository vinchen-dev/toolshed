"""The Settings page's Jobs, Appearance and feature tabs in headless Chromium on a running dashboard."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from playwright.sync_api import Locator, Page, expect

from shed.cron import RunRecord
from shed.ui import UIServer

WithSettings = Callable[..., Path]  # the with_settings fixture
NOW = datetime(2026, 12, 18, 9, 30, tzinfo=UTC)
"""When the tests' runs are recorded; the page's clock reads ten seconds later."""
REFRESH = 10_000  # ms: a stamp poll (3 s) plus the refetch it triggers, with room to spare


def open_app(page: Page, server: UIServer, address: str, *, ready: str = "#version") -> None:
    """Open an address and wait for the app (for `ready` at phone width, where the version is in the menu)."""
    page.clock.set_fixed_time(NOW + timedelta(seconds=10))
    page.goto(f"{server.url()}{address}")
    if ready == "#version":
        expect(page.locator("#version")).to_have_text(re.compile(r"^v\d"))
    else:
        expect(page.locator(ready).first).to_be_attached()
    page.evaluate("window.__still = true")


def tab_bar(page: Page) -> Locator:
    return page.get_by_role("navigation", name="Settings tabs")


def settings_link(page: Page) -> Locator:
    return page.locator("[data-slot=sidebar-footer]").get_by_role("link", name="Settings")


def card(page: Page, title: str) -> Locator:
    return page.locator("main").get_by_role("region", name=re.compile(f"^{re.escape(title)} "))


def record_run(server: UIServer) -> None:
    run = RunRecord(job="echo", tool="echo-x", args={}, started=NOW, finished=NOW, duration_ms=5, ok=True)
    server.store.save(run, keep=50)


def refreshed(page: Page, server: UIServer) -> None:
    """Wait until the page has fetched its data again since the last run was recorded."""
    expect(page.locator("main#main")).to_have_attribute("data-stamp", server.store.stamp(), timeout=REFRESH)


# --- Jobs ---------------------------------------------------------------------------------------------


def test_the_jobs_tab_lists_every_job_with_its_schedule_and_where_to_change_it(
    app_server: UIServer, browser_page: Page, no_setup_checks: None, feature_tree: Callable[..., Path]
) -> None:
    feature_tree(app_server.tools_dir, "late", "late-x", starter=False)
    app_server.cron_file.write_text(
        app_server.cron_file.read_text()
        + '[jobs.later]\ntool = "late-x"\nevery = "1d"\n'
        + '[jobs.paused]\ntool = "zeta-x"\nenabled = false\n'
    )
    open_app(browser_page, app_server, "/settings/jobs")
    schedule = browser_page.locator("main").get_by_role("region", name="Schedule")

    expect(schedule.get_by_role("columnheader")).to_have_text(["Job", "Tool", "Every", "Arguments", "State"])
    rows = schedule.get_by_role("row")
    expect(rows.nth(1).locator("th, td")).to_have_text(
        ["echo", "echo-x", "1h", "text=hi upper=true", "enabled"]
    )
    expect(rows.nth(2).locator("th, td")).to_have_text(
        ["later", "late-x", "1d", "none", "off: feature late is off · shed features on late"]
    )
    expect(rows.nth(3).locator("th, td")).to_have_text(["paused", "zeta-x", "10m", "none", "disabled"])
    expect(schedule).to_contain_text(
        f"Edit {app_server.cron_file} to change these; the scheduler reads it on every tick."
    )

    rows.nth(1).get_by_role("link", name="echo").click()
    expect(browser_page).to_have_url(f"{app_server.url()}/jobs/echo")


def test_the_jobs_tab_with_no_jobs_says_where_to_add_one(
    app_server: UIServer, browser_page: Page, no_setup_checks: None
) -> None:
    app_server.cron_file.write_text("")
    open_app(browser_page, app_server, "/settings/jobs")

    schedule = browser_page.locator("main").get_by_role("region", name="Schedule")
    expect(schedule).to_have_text(
        re.compile(rf"No jobs yet\. Add one to {re.escape(str(app_server.cron_file))}\.$")
    )
    expect(schedule.get_by_role("table")).to_have_count(0)


def test_a_job_page_points_to_every_jobs_schedule_in_settings(
    app_server: UIServer, browser_page: Page, no_setup_checks: None
) -> None:
    open_app(browser_page, app_server, "/jobs/echo")
    card = browser_page.locator("main").get_by_role("region", name="Settings")

    expect(card).to_contain_text("Every job's schedule is in Settings › Jobs.")
    card.get_by_role("link", name="Settings › Jobs").click()
    expect(browser_page).to_have_url(f"{app_server.url()}/settings/jobs")
    expect(tab_bar(browser_page).locator("[aria-current=page]")).to_have_text("Jobs")


# --- Appearance ---------------------------------------------------------------------------------------


def theme_of(page: Page) -> list[str | None]:
    """The theme in force on the page and the one remembered for the next visit."""
    return page.evaluate(
        "[document.documentElement.getAttribute('data-theme'), localStorage.getItem('shed-theme')]"
    )


def test_appearance_picks_the_theme_and_a_reload_keeps_it(
    app_server: UIServer, browser_page: Page, no_setup_checks: None
) -> None:
    browser_page.emulate_media(color_scheme="light")
    open_app(browser_page, app_server, "/settings/appearance")
    theme = browser_page.locator("main").get_by_role("region", name="Theme")
    radios = theme.get_by_role("radio")

    expect(radios).to_have_count(3)
    expect(theme.get_by_role("radio", name="Follow the Mac")).to_be_checked()
    expect(theme).to_contain_text("Light or dark, as the Mac is set.")
    expect(theme).to_contain_text("Always light.")
    expect(theme).to_contain_text("Always dark.")
    expect(theme).to_contain_text(
        "The theme button at the foot of the sidebar flips between light and dark, and always matches the "
        "choice here."
    )

    theme.get_by_role("radio", name="Dark").click()
    expect(browser_page.locator("html")).to_have_attribute("data-theme", "dark")
    assert theme_of(browser_page) == ["dark", "dark"]
    borders = theme.locator("label").evaluate_all(
        "cards => cards.map(c => getComputedStyle(c).borderTopColor)"
    )
    assert borders[0] == borders[1] != borders[2], borders  # the chosen card stands out
    browser_page.reload()
    expect(theme.get_by_role("radio", name="Dark")).to_be_checked()
    assert theme_of(browser_page) == ["dark", "dark"]

    theme.get_by_text("Light or dark, as the Mac is set.").click()  # anywhere on its card picks it
    expect(theme.get_by_role("radio", name="Follow the Mac")).to_be_checked()
    assert theme_of(browser_page) == [None, None]
    browser_page.reload()
    expect(theme.get_by_role("radio", name="Follow the Mac")).to_be_checked()


def test_the_theme_button_and_appearance_stay_in_step_without_a_reload(
    app_server: UIServer, browser_page: Page, no_setup_checks: None
) -> None:
    browser_page.emulate_media(color_scheme="light")
    open_app(browser_page, app_server, "/settings/appearance")
    theme = browser_page.locator("main").get_by_role("region", name="Theme")
    button = browser_page.get_by_role("button", name="Switch theme")

    button.click()
    expect(theme.get_by_role("radio", name="Dark")).to_be_checked()
    theme.get_by_role("radio", name="Light").click()
    expect(button).to_have_attribute("title", "Theme: light")
    button.click()
    expect(theme.get_by_role("radio", name="Dark")).to_be_checked()
    button.click()  # back to the Mac's own look, which follows the Mac again
    expect(theme.get_by_role("radio", name="Follow the Mac")).to_be_checked()
    expect(button).to_have_attribute("title", "Theme: system")
    assert browser_page.evaluate("window.__still === true")


# --- a feature's tab -----------------------------------------------------------------------------------


def test_a_feature_tab_shows_a_card_per_tool_with_settings_and_a_tool_added_later(
    app_server: UIServer,
    browser_page: Page,
    no_setup_checks: None,
    feature_tree: Callable[..., Path],
    with_settings: WithSettings,
) -> None:
    with_settings(app_server, "zeta-x", "Zeta settings")
    with_settings(app_server, "echo-x")
    open_app(browser_page, app_server, "/settings/kit")
    main = browser_page.locator("main")

    expect(tab_bar(browser_page).get_by_role("link")).to_have_text(
        ["This machine", "Features", "kit", "Jobs", "Appearance"]
    )
    expect(tab_bar(browser_page).locator("[aria-current=page]")).to_have_text("kit")
    expect(settings_link(browser_page)).to_have_attribute("aria-current", "page")
    expect(browser_page.locator("#status-box [role=status]")).to_have_text("Everything is set up")
    expect(main.get_by_role("region")).to_have_count(2)
    expect(main.locator("h2")).to_have_text(["Echo settings from echo-x", "Zeta settings from zeta-x"])
    expect(card(browser_page, "Echo settings").locator(".saved")).to_have_text("saved: nothing")
    expect(card(browser_page, "Echo settings").locator("#status-box")).to_have_count(0)

    feature_tree(app_server.tools_dir, "kit", "alpha-x")
    with_settings(app_server, "alpha-x", "Alpha settings")
    browser_page.reload()
    expect(main.locator("h2")).to_have_text(
        ["Alpha settings from alpha-x", "Echo settings from echo-x", "Zeta settings from zeta-x"]
    )


def test_a_save_in_a_card_shows_its_notice_or_error_in_that_card_only(
    app_server: UIServer, browser_page: Page, no_setup_checks: None, with_settings: WithSettings
) -> None:
    saved = with_settings(app_server, "echo-x")
    with_settings(app_server, "zeta-x", "Zeta settings")
    open_app(browser_page, app_server, "/settings/kit")
    echo, zeta = card(browser_page, "Echo settings"), card(browser_page, "Zeta settings")

    echo.get_by_label("Value").fill("x")
    echo.get_by_role("button", name="Save").click()
    expect(echo.locator("[data-slot=alert][role=status]")).to_have_text("saved x")
    expect(echo.locator(".saved")).to_have_text("saved: x")
    expect(zeta.locator("[data-slot=alert]")).to_have_count(0)
    assert saved.read_text() == "x"

    echo.get_by_label("Value").fill("bad")
    echo.get_by_role("button", name="Save").click()
    expect(echo.locator("[data-slot=alert][role=alert]")).to_have_text("that value is refused")
    assert saved.read_text() == "x"
    assert browser_page.evaluate("window.__still === true")


def test_a_broken_settings_section_shows_one_error_card_and_the_others_still_show(
    app_server: UIServer, browser_page: Page, no_setup_checks: None, with_settings: WithSettings
) -> None:
    with_settings(app_server, "zeta-x", "Zeta settings")
    (app_server.tools_dir / "kit" / "echo-x" / "settings_page.py").write_text(
        "raise RuntimeError('the import broke')\n"
    )
    open_app(browser_page, app_server, "/settings/kit")

    broken = card(browser_page, "echo-x")
    expect(broken.locator("h2")).to_have_text("echo-x its settings could not be read")
    expect(broken.locator("pre")).to_have_text("RuntimeError: the import broke")
    expect(card(browser_page, "Zeta settings").locator(".saved")).to_have_text("saved: nothing")


def test_a_half_typed_field_in_a_card_survives_the_tabs_refresh(
    app_server: UIServer, browser_page: Page, no_setup_checks: None, with_settings: WithSettings
) -> None:
    saved = with_settings(app_server, "echo-x")
    open_app(browser_page, app_server, "/settings/kit")
    echo = card(browser_page, "Echo settings")

    echo.get_by_label("Value").fill("half")
    saved.write_text("y")
    record_run(app_server)  # every page refetches
    refreshed(browser_page, app_server)
    expect(echo.get_by_label("Value")).to_have_value("half")
    expect(echo.locator(".saved")).to_have_text("saved: nothing")

    echo.get_by_label("Value").blur()
    expect(echo.locator(".saved")).to_have_text("saved: y")
