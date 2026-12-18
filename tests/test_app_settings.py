"""The Settings page in headless Chromium on a running dashboard: its tabs and addresses, This machine and
Features. The other tabs are in test_app_settings_tabs.py."""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, expect

from shed.cron import RunRecord
from shed.ui import UIServer

WithSettings = Callable[..., Path]  # the with_settings fixture
NOW = datetime(2026, 12, 18, 9, 30, tzinfo=UTC)
"""When the tests' runs are recorded; the page's clock reads ten seconds later."""
REFRESH = 10_000  # ms: a stamp poll (3 s) plus the refetch it triggers, with room to spare
SUBTITLE = "How this machine and the shed are set up, and what each tool is told to do."
TABS = ["/settings/machine", "/settings/features", "/settings/kit", "/settings/jobs", "/settings/appearance"]
"""Every kind of tab; the kit tab is there once a kit tool has settings (the with_settings fixture)."""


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


def record_run(server: UIServer) -> None:
    run = RunRecord(job="echo", tool="echo-x", args={}, started=NOW, finished=NOW, duration_ms=5, ok=True)
    server.store.save(run, keep=50)


def refreshed(page: Page, server: UIServer) -> None:
    """Wait until the page has fetched its data again since the last run was recorded."""
    expect(page.locator("main#main")).to_have_attribute("data-stamp", server.store.stamp(), timeout=REFRESH)


@pytest.fixture
def setup_app(
    app_server: UIServer,
    features_list: Path,
    feature_tree: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> UIServer:
    """kit and lark are on (so sls is too, and locked); late is off but still registered in Claude Code. The
    sections are a tool's hostile text and an empty one, and the setup buttons open nothing."""
    from shed import SetupRow, SetupSection, setup_button, setup_report

    tools = app_server.tools_dir
    feature_tree(tools, "sls", "sls-x", starter=False)
    feature_tree(tools, "lark", "lark-x", starter=False, needs=["sls"])
    feature_tree(tools, "late", "late-x", starter=False)
    features_list.write_text('on = ["kit", "lark"]\n')
    assert app_server.home is not None
    (app_server.home / ".claude").mkdir(parents=True)
    late = {"command": "shed", "args": ["mcp", "--group", "late"]}
    (app_server.home / ".claude.json").write_text(json.dumps({"mcpServers": {"tool-shed-late": late}}))
    hostile = SetupRow(
        "<b>name</b>",
        "missing",
        "<i>label</i>",
        {"detail": "<script>alert(1)</script> run `shed update`"},
        "a && b",
    )
    sections = [
        SetupSection("Tool <x>", "the `note`", ("detail",), [hostile]),
        SetupSection("Vault projects", "note", ("notes",), [], empty="No projects yet."),
    ]
    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: sections)
    monkeypatch.setattr(setup_button, "run_setup", lambda *a: "Opened Terminal to set up this machine.")
    monkeypatch.setattr(setup_button, "run_uninstall", lambda *a: "Opened Terminal to uninstall late.")
    return app_server


# --- the page, its tabs and its addresses -------------------------------------------------------------


def test_the_sidebar_foot_holds_settings_and_the_overview_has_no_setup(
    app_server: UIServer, browser_page: Page, no_setup_checks: None
) -> None:
    open_app(browser_page, app_server, "/")
    nav = browser_page.get_by_role("navigation", name="Main")

    assert nav.get_by_role("link").all_inner_texts()[:3] == ["Jobs", "Tools", "Tunnels"]
    expect(nav.get_by_role("link", name="Setup")).to_have_count(0)
    foot = browser_page.locator("[data-slot=sidebar-footer]")
    first = foot.locator(":scope > *").first
    expect(first.get_by_role("link", name="Settings")).to_have_attribute("href", "/settings")
    expect(first.locator("[data-icon=settings]")).to_have_count(1)
    expect(foot.get_by_role("button", name="Switch theme")).to_be_visible()


@pytest.mark.parametrize("address", ["/settings", *TABS])
def test_settings_is_the_one_marked_link_on_every_tab(
    app_server: UIServer, browser_page: Page, no_setup_checks: None, address: str, with_settings: WithSettings
) -> None:
    with_settings(app_server, "echo-x")
    open_app(browser_page, app_server, address)

    expect(settings_link(browser_page)).to_have_attribute("aria-current", "page")
    expect(browser_page.get_by_role("navigation", name="Main").locator("[aria-current=page]")).to_have_count(
        0
    )


def test_settings_opens_on_this_machine_with_its_heading_tabs_and_trail(
    app_server: UIServer, browser_page: Page, no_setup_checks: None
) -> None:
    open_app(browser_page, app_server, "/settings")
    main = browser_page.locator("main")

    expect(main.locator("h1")).to_have_text("Settings")
    expect(main.get_by_text(SUBTITLE)).to_be_visible()
    expect(tab_bar(browser_page).get_by_role("link")).to_have_text(
        ["This machine", "Features", "Jobs", "Appearance"]
    )
    expect(tab_bar(browser_page).locator("[aria-current=page]")).to_have_text("This machine")
    trail = browser_page.get_by_role("navigation", name="breadcrumb")
    expect(trail.get_by_role("link", name="Settings")).to_have_attribute("href", "/settings")
    expect(trail.locator("[aria-current=page]")).to_have_text("This machine")
    expect(browser_page).to_have_title("settings - tool-shed")
    expect(main.get_by_role("button", name="Set up this machine")).to_be_visible()


def test_each_tab_has_its_own_address_and_back_and_forward_move_between_tabs(
    app_server: UIServer, browser_page: Page, no_setup_checks: None
) -> None:
    page = browser_page
    open_app(page, app_server, "/settings")
    trail = page.get_by_role("navigation", name="breadcrumb")

    tab_bar(page).get_by_role("link", name="Features").click()
    expect(page).to_have_url(f"{app_server.url()}/settings/features")
    expect(tab_bar(page).locator("[aria-current=page]")).to_have_text("Features")
    expect(trail.locator("[aria-current=page]")).to_have_text("Features")
    expect(page.locator("main").get_by_role("switch", name="Switch kit off")).to_be_visible()
    expect(page.locator("main").get_by_role("button", name="Set up this machine")).to_have_count(0)

    page.go_back()
    expect(page).to_have_url(f"{app_server.url()}/settings")
    expect(tab_bar(page).locator("[aria-current=page]")).to_have_text("This machine")
    page.go_forward()
    expect(page).to_have_url(f"{app_server.url()}/settings/features")
    assert page.evaluate("window.__still === true"), "moving between tabs loads no new document"


def test_the_old_setup_address_lands_on_its_settings_tab(setup_app: UIServer, browser_page: Page) -> None:
    asked: list[str] = []
    browser_page.on("request", lambda req: asked.append(req.url))

    open_app(browser_page, setup_app, "/setup?from=note")
    expect(browser_page).to_have_url(f"{setup_app.url()}/settings/machine?from=note")
    expect(tab_bar(browser_page).locator("[aria-current=page]")).to_have_text("This machine")

    open_app(browser_page, setup_app, "/setup?uninstall=late")
    expect(browser_page).to_have_url(f"{setup_app.url()}/settings/features?uninstall=late")
    expect(browser_page.get_by_role("dialog", name="late is off. Uninstall it too?")).to_be_visible()
    assert not [url for url in asked if "/api/ui/setup" in url], asked


@pytest.mark.parametrize("address", TABS)
def test_every_tab_shows_the_setup_headline_in_the_status_box(
    setup_app: UIServer, browser_page: Page, address: str, with_settings: WithSettings
) -> None:
    with_settings(setup_app, "echo-x")
    open_app(browser_page, setup_app, address)
    box = browser_page.locator("#status-box")

    expect(box.get_by_role("status")).to_have_text("1 thing is missing")
    expect(box).to_have_attribute("data-state", "fail")


@pytest.mark.parametrize("address", TABS)
def test_at_phone_width_the_tabs_fit_and_no_tab_scrolls_sideways(
    app_server: UIServer, browser_page: Page, no_setup_checks: None, address: str, with_settings: WithSettings
) -> None:
    with_settings(app_server, "echo-x")
    browser_page.set_viewport_size({"width": 390, "height": 844})
    open_app(browser_page, app_server, address, ready="main h1")

    expect(tab_bar(browser_page)).to_be_visible()
    for link in tab_bar(browser_page).get_by_role("link").all():
        box = link.bounding_box()
        assert box is not None and box["x"] + box["width"] <= 390, link.inner_text()
    assert browser_page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def held(monkeypatch: pytest.MonkeyPatch, module: object, name: str) -> threading.Event:
    """Hold the dashboard's answer that calls `module.name` until the returned event is set."""
    gate, real = threading.Event(), getattr(module, name)

    def wait_then(*args: object) -> object:
        gate.wait(10)
        return real(*args)

    monkeypatch.setattr(module, name, wait_then)
    return gate


def test_changing_tab_keeps_the_page_and_shows_a_loading_placeholder_until_the_tab_arrives(
    app_server: UIServer, browser_page: Page, no_setup_checks: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from shed import ui_settings

    page, main = browser_page, browser_page.locator("main")
    open_app(page, app_server, "/settings/machine")
    expect(main.get_by_role("button", name="Set up this machine")).to_be_visible()
    page.evaluate("document.querySelector('main h1').dataset.kept = 'yes'")
    gate = held(monkeypatch, ui_settings, "jobs_tab")

    tab_bar(page).get_by_role("link", name="Jobs").click()
    expect(tab_bar(page).locator("[aria-current=page]")).to_have_text("Jobs")
    expect(page.get_by_role("navigation", name="breadcrumb").locator("[aria-current=page]")).to_have_text(
        "Jobs"
    )
    loading = main.get_by_role("status", name="Loading")
    expect(loading).to_be_visible()
    expect(loading.locator("[data-slot=skeleton]").first).to_be_visible()
    expect(main).to_have_attribute("aria-busy", "true")
    expect(main.get_by_role("button", name="Set up this machine")).to_have_count(0)
    expect(page.locator("#status-box [role=status]")).to_have_text("Everything is set up")
    expect(main.locator("h1[data-kept=yes]")).to_have_text("Settings")  # the same heading, never drawn again

    gate.set()
    expect(main.get_by_role("region", name="Schedule")).to_be_visible()
    expect(loading).to_have_count(0)
    expect(main).not_to_have_attribute("aria-busy", "true")
    expect(main.locator("h1[data-kept=yes]")).to_have_text("Settings")
    assert page.evaluate("window.__still === true")


def test_another_page_shows_a_loading_placeholder_instead_of_the_page_before(
    app_server: UIServer, browser_page: Page, no_setup_checks: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from shed import ui_data

    page, main = browser_page, browser_page.locator("main")
    open_app(page, app_server, "/settings/machine")
    gate = held(monkeypatch, ui_data, "tools_page")

    page.get_by_role("navigation", name="Main").get_by_role("link", name="Tools").click()
    expect(main.get_by_role("status", name="Loading")).to_be_visible()
    expect(main.locator("h1")).to_have_count(0)
    expect(tab_bar(page)).to_have_count(0)

    gate.set()
    expect(main.locator("h1")).to_have_text(re.compile(r"^Tools\b"))  # the count of tools follows
    expect(main.get_by_role("status", name="Loading")).to_have_count(0)


# --- This machine and Features ------------------------------------------------------------------------


def test_this_machine_shows_each_section_and_text_from_a_tool_as_text(
    setup_app: UIServer, browser_page: Page
) -> None:
    open_app(browser_page, setup_app, "/settings/machine")
    main = browser_page.locator("main")

    expect(browser_page.locator("#status-box [role=status]")).to_have_text("1 thing is missing")
    tool = main.locator("h2").filter(has_text="Tool <x>")
    expect(tool).to_have_text("Tool <x> the note")
    expect(tool.locator("code")).to_have_text("note")
    region = main.get_by_role("region", name="Tool <x> the note")
    expect(region.get_by_role("columnheader")).to_have_text(["piece", "state", "detail", "fix"])
    row = region.get_by_role("row").nth(1)
    expect(row).to_have_attribute("data-state", "missing")
    expect(row.get_by_role("rowheader")).to_have_text("<b>name</b>")
    expect(row.locator("[data-kind=fail]")).to_have_text("<i>label</i>")
    expect(row.locator("td").nth(1)).to_have_text("<script>alert(1)</script> run shed update")
    expect(row.locator("td").nth(1).locator("code")).to_have_text("shed update")
    expect(main.locator("script")).to_have_count(0)
    expect(main.get_by_role("region", name="Vault projects note")).to_contain_text("No projects yet.")
    expect(main.get_by_role("list", name="Legend").locator("[data-slot=badge]")).to_have_text(
        ["set up", "attention", "missing", "not here"]
    )
    expect(main.get_by_role("region", name=re.compile("^Features"))).to_have_count(0)

    browser_page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=setup_app.url())
    row.get_by_role("button", name="copy").click()
    assert browser_page.evaluate("navigator.clipboard.readText()") == "a && b"

    main.get_by_role("button", name="Set up this machine").click()
    expect(main.locator("[data-slot=alert][role=status]")).to_have_text(
        "Opened Terminal to set up this machine."
    )


def test_a_feature_switch_flips_at_once_and_a_needed_feature_cannot_be_switched_off(
    setup_app: UIServer, browser_page: Page
) -> None:
    open_app(browser_page, setup_app, "/settings/features")
    kit = browser_page.get_by_role("row").filter(
        has=browser_page.get_by_role("rowheader", name="kit", exact=True)
    )
    expect(kit.get_by_role("switch")).to_have_attribute("aria-checked", "true")

    browser_page.get_by_role("switch", name="Switch kit off").click()
    offer = browser_page.get_by_role("dialog", name="kit is off. Uninstall it too?")
    expect(offer).to_be_visible()  # modal: the page behind is out of reach until it closes
    browser_page.keyboard.press("Escape")
    expect(offer).to_have_count(0)
    expect(kit.get_by_role("switch")).to_have_attribute("aria-checked", "false")
    expect(kit.locator("[data-slot=badge]").first).to_have_text("off")
    expect(browser_page.get_by_role("switch", name="Switch sls off")).to_be_disabled()
    expect(browser_page.get_by_role("row").filter(has_text="needed by lark")).to_have_count(1)

    browser_page.get_by_role("switch", name="Switch kit on").press("Space")
    expect(kit.get_by_role("switch")).to_have_attribute("aria-checked", "true")
    expect(kit.locator("[data-slot=badge]").first).to_have_text("on")
    assert browser_page.evaluate("window.__still === true")


def test_the_uninstall_pop_up_keeps_its_ticks_through_a_refresh_and_can_be_closed_or_used(
    setup_app: UIServer, browser_page: Page
) -> None:
    features = f"{setup_app.url()}/settings/features"
    open_app(browser_page, setup_app, "/settings/features")
    browser_page.get_by_role("switch", name="Switch late on").click()
    expect(browser_page.get_by_role("switch", name="Switch late off")).to_be_visible()
    browser_page.get_by_role("switch", name="Switch late off").click()
    expect(browser_page).to_have_url(f"{features}?uninstall=late")
    dialog = browser_page.get_by_role("dialog")
    expect(dialog.locator("h2")).to_have_text("late is off. Uninstall it too?")
    box = dialog.get_by_role("checkbox")
    expect(box).to_be_checked()
    expect(dialog.locator("label b")).to_have_text("MCP server tool-shed-late")

    browser_page.route(
        "**/api/ui/shell", lambda route: route.fulfill(json={**route.fetch().json(), "build": "new"})
    )
    box.uncheck()
    record_run(setup_app)  # every page refetches
    refreshed(browser_page, setup_app)
    expect(box).not_to_be_checked()
    assert browser_page.evaluate("window.__still === true"), "a new build waits while the dialog is open"
    browser_page.unroute("**/api/ui/shell")

    dialog.get_by_role("link", name="Keep it installed").click()
    expect(browser_page).to_have_url(features)
    expect(browser_page.get_by_role("dialog")).to_have_count(0)

    open_app(browser_page, setup_app, "/settings/features?uninstall=late")
    expect(browser_page.get_by_role("dialog")).to_be_visible()
    browser_page.keyboard.press("Escape")
    expect(browser_page).to_have_url(features)
    expect(browser_page.get_by_role("dialog")).to_have_count(0)

    open_app(browser_page, setup_app, "/settings/features?uninstall=late")
    browser_page.get_by_role("dialog").get_by_role("button", name="Uninstall in Terminal").click()
    expect(browser_page.locator("main [data-slot=alert][role=status]")).to_have_text(
        "Opened Terminal to uninstall late."
    )
    expect(browser_page).to_have_url(features)
    expect(browser_page.get_by_role("dialog")).to_have_count(0)
