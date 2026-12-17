"""The dashboard app in headless Chromium on a running dashboard: moving, refreshing, embedded pages."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, Route, expect

from shed.cron import RunRecord
from shed.ui import UIServer

REFRESH = 10_000  # ms: a stamp poll (3 s) plus the refetch it triggers, with room to spare
NOW = datetime(2026, 12, 17, 9, 30, tzinfo=UTC)  # when the tests' runs are recorded

VIEW = """TITLE = 'Echo view'
def view(job, runs, now, query):
    hours = query.get('hours', '6')
    order = ('a', 'b') if len(runs) % 2 == 0 else ('b', 'a')
    folds = ''.join(f'<details id="fold-{x}"><summary>{x}</summary><p>{x} body</p></details>' for x in order)
    tall = '<div style="height: 3000px"></div>'
    return (f'<h1>Echo view</h1><p class="window">window {hours} h, {len(runs)} runs</p>'
            f'<a href="/view/{job}?hours=24">24 h</a><input name="note">' + folds + tall)
"""
TAB_PAGE = """from pathlib import Path
from shed import ToolError
TITLE = 'Echo tab'
TAB_OF = 'zeta-x'
SAVED = Path(__file__).with_name('saved.txt')
def page(query):
    saved = SAVED.read_text() if SAVED.exists() else 'nothing'
    return ('<p class="saved">saved: ' + saved + ', q ' + query.get('q', '-') + '</p>'
            '<form method="post" action="/page/echo-x"><input name="value"><button>Save</button></form>'
            '<form method="get" action="/page/echo-x"><input name="q"><button>Go</button></form>')
def submit(form):
    if form.get('value') == 'bad':
        raise ToolError('that value is refused')
    SAVED.write_text(form.get('value', ''))
    return 'saved ' + form.get('value', '')
def badge():
    return '3'
"""
HUB_PAGE = (
    "TITLE = 'Zeta hub'\nTAB = 'Own'\n"
    "def page(query):\n    return '<p>hub body</p>'\n"
    "def submit(form):\n    return 'saved'\n"
)


def kit(server: UIServer) -> Path:
    return server.tools_dir / "kit"


def with_view(server: UIServer) -> None:
    (kit(server) / "echo-x" / "view.py").write_text(VIEW)
    server._views.clear()


def with_tabs(server: UIServer) -> None:
    (kit(server) / "echo-x" / "page.py").write_text(TAB_PAGE)
    (kit(server) / "zeta-x" / "page.py").write_text(HUB_PAGE)
    server._pages.clear()


def record_run(server: UIServer, *, ok: bool = True) -> None:
    run = RunRecord(job="echo", tool="echo-x", args={}, started=NOW, finished=NOW, duration_ms=5, ok=ok)
    server.store.save(run, keep=50)


def open_app(page: Page, server: UIServer, address: str) -> None:
    page.goto(f"{server.url()}{address}")
    expect(page.locator("#version")).to_have_text(re.compile(r"^v\d"))
    page.evaluate("window.__still = true")


def refreshed(page: Page, server: UIServer) -> None:
    """Wait until the page has fetched its data again since the last run was recorded."""
    expect(page.locator("main#main")).to_have_attribute("data-stamp", server.store.stamp(), timeout=REFRESH)


def same_document(page: Page) -> bool:
    return page.evaluate("window.__still === true")


def test_the_nav_view_links_and_history_change_the_page_without_loading_a_new_document(
    app_server: UIServer, browser_page: Page
) -> None:
    page = browser_page
    with_view(app_server)
    open_app(page, app_server, "/")
    nav = page.locator("nav")
    expect(nav.get_by_role("link", name="Jobs")).to_have_attribute("aria-current", "page")
    assert nav.locator("a:not(.brand)").all_inner_texts()[:4] == ["Jobs", "Tools", "Tunnels", "Setup"]

    nav.get_by_role("link", name="Tools").click()
    expect(page).to_have_url(f"{app_server.url()}/tools")
    expect(page.locator("#tool-echo-x")).to_be_attached()
    expect(nav.get_by_role("link", name="Tools")).to_have_attribute("aria-current", "page")

    nav.get_by_role("link", name="Echo view").click()
    expect(page.locator(".window")).to_have_text("window 6 h, 0 runs")
    page.get_by_role("link", name="24 h").click()
    expect(page).to_have_url(f"{app_server.url()}/view/echo?hours=24")
    expect(page.locator(".window")).to_have_text("window 24 h, 0 runs")

    page.go_back()
    expect(page.locator(".window")).to_have_text("window 6 h, 0 runs")
    page.go_back()
    expect(page).to_have_url(f"{app_server.url()}/tools")
    page.go_forward()
    expect(page.locator(".window")).to_have_text("window 6 h, 0 runs")
    assert same_document(page)


def test_a_tab_marks_its_hubs_nav_link(app_server: UIServer, browser_page: Page) -> None:
    with_tabs(app_server)
    open_app(browser_page, app_server, "/page/zeta-x")
    expect(browser_page.locator('nav a[href="/page/echo-x"]')).to_have_attribute("aria-current", "page")
    expect(browser_page.locator(".tabs .badge")).to_have_text("3")


@pytest.mark.parametrize(
    ("address", "title", "shown"),
    [
        ("/", "jobs - tool-shed", 'a[href="/jobs/echo"]'),
        ("/jobs/echo", "echo - tool-shed", "text=Settings"),
        ("/tools", "tools - tool-shed", "#tool-echo-x"),
        ("/tunnels", "tunnels - tool-shed", "text=No tunnels yet"),
    ],
)
def test_a_deep_link_or_a_reload_opens_that_page_with_its_title(
    app_server: UIServer, browser_page: Page, address: str, title: str, shown: str
) -> None:
    open_app(browser_page, app_server, address)
    expect(browser_page.locator(shown).first).to_be_attached()
    expect(browser_page).to_have_title(title)
    browser_page.reload()
    expect(browser_page.locator(shown).first).to_be_attached()
    expect(browser_page).to_have_title(title)


def test_a_deep_link_or_a_reload_opens_the_setup_view_tab_and_run_pages_with_their_titles(
    app_server: UIServer, browser_page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    from shed import setup_report

    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: [])
    with_view(app_server)
    with_tabs(app_server)
    record_run(app_server)
    stem = app_server.store.entries("echo")[0][0]
    for address, title, shown in (
        ("/setup", "setup - tool-shed", "main h2:has-text('Features')"),
        ("/view/echo", "Echo view - tool-shed", ".window"),
        ("/page/echo-x", "Zeta hub - tool-shed", ".saved"),
        (f"/jobs/echo/runs/{stem}", f"echo {stem} - tool-shed", "text=Arguments"),
    ):
        open_app(browser_page, app_server, address)
        expect(browser_page.locator(shown).first).to_be_attached()
        expect(browser_page).to_have_title(title)
        browser_page.reload()
        expect(browser_page.locator(shown).first).to_be_attached()
        expect(browser_page).to_have_title(title)


def test_an_unknown_address_is_not_found_with_the_nav_and_a_tool_link_opens_its_block(
    app_server: UIServer, browser_page: Page
) -> None:
    open_app(browser_page, app_server, "/no/such/page")
    expect(browser_page.locator("main h1")).to_have_text("Not found")
    expect(browser_page.locator("main p")).to_have_text("/no/such/page")
    expect(browser_page.locator("nav").get_by_role("link", name="Jobs")).to_be_visible()

    open_app(browser_page, app_server, "/tools#tool-echo-x")
    expect(browser_page.locator("details#tool-echo-x")).to_have_attribute("open", "")


def test_a_run_recorded_while_a_page_is_open_shows_without_a_reload(
    app_server: UIServer, browser_page: Page
) -> None:
    open_app(browser_page, app_server, "/")
    expect(browser_page.locator("#strip b")).to_have_text("1 of 1 not run yet")
    record_run(app_server)
    expect(browser_page.locator("#strip b")).to_have_text("All healthy", timeout=REFRESH)
    expect(browser_page.locator("main .pill.ok").first).to_be_visible()
    assert same_document(browser_page)


def test_an_embedded_page_is_not_replaced_while_a_field_in_it_has_the_cursor(
    app_server: UIServer, browser_page: Page
) -> None:
    with_view(app_server)
    open_app(browser_page, app_server, "/view/echo")
    field = browser_page.locator('main input[name="note"]')
    field.fill("half typed")
    record_run(app_server)  # the view's HTML changes with the runs it shows
    refreshed(browser_page, app_server)  # the new HTML has arrived and waits for the field
    expect(field).to_have_value("half typed")
    expect(browser_page.locator(".window")).to_have_text("window 6 h, 0 runs")
    browser_page.locator("main h1").click()  # the cursor leaves the field
    expect(browser_page.locator(".window")).to_have_text("window 6 h, 1 runs")


def test_an_open_fold_stays_open_and_the_scroll_stays_put_across_a_refresh_that_reorders(
    app_server: UIServer, browser_page: Page
) -> None:
    with_view(app_server)
    browser_page.set_viewport_size({"width": 1000, "height": 600})
    open_app(browser_page, app_server, "/view/echo")
    browser_page.locator("#fold-a summary").click()
    browser_page.evaluate("window.scrollTo(0, 400)")
    assert browser_page.locator("details").evaluate_all("els => els.map(e => e.id)") == ["fold-a", "fold-b"]

    record_run(app_server)
    expect(browser_page.locator(".window")).to_have_text("window 6 h, 1 runs", timeout=REFRESH)
    assert browser_page.locator("details").evaluate_all("els => els.map(e => e.id)") == ["fold-b", "fold-a"]
    expect(browser_page.locator("#fold-a")).to_have_attribute("open", "")
    expect(browser_page.locator("#fold-b")).not_to_have_attribute("open", "")
    assert browser_page.evaluate("window.scrollY") == 400


def test_the_next_run_counts_down_every_second(app_server: UIServer, browser_page: Page) -> None:
    record_run(app_server)
    browser_page.clock.install(time=NOW + timedelta(seconds=10))
    open_app(browser_page, app_server, "/")
    countdown = browser_page.locator("#strip .countdown")
    expect(countdown).to_have_text("in 59 min 50 s")
    browser_page.clock.run_for(61_000)
    expect(countdown).to_have_text("in 58 min 49 s")


def test_a_failed_refresh_keeps_the_page_and_it_catches_up_when_the_dashboard_answers(
    app_server: UIServer, browser_page: Page
) -> None:
    open_app(browser_page, app_server, "/")
    strip = browser_page.locator("#strip b")
    expect(strip).to_have_text("1 of 1 not run yet")
    browser_page.route("**/api/ui/**", lambda route: route.abort())  # the stamp still answers
    with browser_page.expect_event("requestfailed", lambda req: "/api/ui/" in req.url, timeout=REFRESH):
        record_run(app_server)  # the stamp changes, so the page asks for its data again, and that fails
    expect(strip).to_have_text("1 of 1 not run yet")
    expect(browser_page.locator("main article.card .pill")).to_have_text("never run")
    expect(browser_page.get_by_text("The dashboard is not answering.")).to_have_count(0)

    browser_page.unroute("**/api/ui/**")
    record_run(app_server)  # the stamp changes again, and now the page can follow it
    expect(strip).to_have_text("All healthy", timeout=REFRESH)
    expect(browser_page.locator("main article.card .pill")).to_have_text("ok")


def newer_build(route: Route) -> None:
    shell: dict[str, Any] = route.fetch().json()
    route.fulfill(json={**shell, "build": "a-newer-one"})


def test_a_new_build_is_loaded_at_the_next_refresh(app_server: UIServer, browser_page: Page) -> None:
    open_app(browser_page, app_server, "/")
    browser_page.route("**/api/ui/shell", newer_build, times=1)
    with browser_page.expect_event("load", timeout=REFRESH):
        record_run(app_server)  # the stamp changes, so the shell is asked again and names the newer build
    expect(browser_page.locator('main a[href="/jobs/echo"]')).to_be_visible()
    assert not same_document(browser_page)


def test_a_new_build_waits_while_a_field_has_the_cursor_and_loads_at_the_next_navigation(
    app_server: UIServer, browser_page: Page
) -> None:
    open_app(browser_page, app_server, "/tunnels")
    field = browser_page.locator('main input[name="target"]')
    field.fill("http://localhost:80")
    browser_page.route("**/api/ui/shell", newer_build)
    with browser_page.expect_response(lambda r: r.url.endswith("/api/ui/shell"), timeout=REFRESH):
        record_run(app_server)
    expect(field).to_have_value("http://localhost:80")
    assert same_document(browser_page), "nothing on the screen is reloaded under the owner"

    browser_page.unroute("**/api/ui/shell")
    with browser_page.expect_navigation():
        browser_page.locator("nav").get_by_role("link", name="Tools").click()
    expect(browser_page.locator("#tool-echo-x")).to_be_attached()
    assert not same_document(browser_page)


def test_saving_on_an_embedded_tool_page_shows_its_notice_once_under_the_tabs(
    app_server: UIServer, browser_page: Page
) -> None:
    with_tabs(app_server)
    open_app(browser_page, app_server, "/page/echo-x")
    expect(browser_page.locator(".saved")).to_have_text("saved: nothing, q -")
    browser_page.locator('input[name="value"]').fill("hello")
    browser_page.get_by_role("button", name="Save").click()

    notice = browser_page.locator("main p.summary")
    expect(notice).to_have_text("saved hello")
    expect(browser_page.locator(".saved")).to_have_text("saved: hello, q -")
    order = browser_page.locator("main .tabs, main p.summary, main .saved")
    assert order.evaluate_all("els => els.map(e => e.className)") == ["tabs", "summary", "saved"]

    browser_page.locator('input[name="value"]').fill("bad")
    browser_page.get_by_role("button", name="Save").click()
    expect(browser_page.locator("main p.error")).to_have_text("that value is refused")
    expect(notice).to_have_count(0)

    browser_page.locator('input[name="q"]').fill("x")
    browser_page.get_by_role("button", name="Go").click()
    expect(browser_page).to_have_url(f"{app_server.url()}/page/echo-x?q=x")
    expect(browser_page.locator(".saved")).to_have_text("saved: hello, q x")
    expect(browser_page.locator("main p.error")).to_have_count(0)  # shown once: gone on the next page
    assert same_document(browser_page)


def test_the_theme_cycles_and_is_remembered_across_a_reload(app_server: UIServer, browser_page: Page) -> None:
    open_app(browser_page, app_server, "/")
    theme = browser_page.get_by_role("button", name="Switch theme")
    root = browser_page.locator("html")
    theme.click()
    expect(root).to_have_attribute("data-theme", "light")
    theme.click()
    expect(root).to_have_attribute("data-theme", "dark")
    browser_page.reload()
    expect(root).to_have_attribute("data-theme", "dark")
    expect(theme).to_have_attribute("title", "Theme: dark")
    theme.click()
    expect(root).not_to_have_attribute("data-theme", re.compile(".*"))


def test_a_saved_theme_is_on_the_page_before_the_app_has_loaded(
    app_server: UIServer, browser_page: Page
) -> None:
    open_app(browser_page, app_server, "/")
    browser_page.evaluate("localStorage.setItem('shed-theme', 'dark')")
    browser_page.route("**/static/app/assets/*.js", lambda route: route.abort())

    browser_page.goto(f"{app_server.url()}/tools")

    expect(browser_page.locator("html")).to_have_attribute("data-theme", "dark")
    expect(browser_page.locator("nav")).to_have_count(0)  # the app itself never ran


@pytest.mark.parametrize(
    "address",
    ["/", "/jobs/echo", "/tools", "/tunnels", "/setup", "/view/echo", "/page/echo-x", "/no/such/page"],
)
def test_at_phone_width_no_page_scrolls_sideways(
    app_server: UIServer, browser_page: Page, monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    from shed import setup_report

    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: [])  # no machine checks to run
    with_view(app_server)
    with_tabs(app_server)
    browser_page.set_viewport_size({"width": 390, "height": 844})
    open_app(browser_page, app_server, address)
    expect(browser_page.locator("main > *").first).to_be_attached()
    assert browser_page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_a_missing_chromium_fails_with_the_command_that_installs_it(chromium_launcher: Any) -> None:
    from playwright.sync_api import Error

    class NoChromium:
        def launch(self) -> None:
            raise Error("Executable doesn't exist at /ms-playwright/chromium-1234/chrome")

    class Playwright:
        chromium = NoChromium()

    with pytest.raises(pytest.fail.Exception, match=re.escape("run `uv run playwright install chromium`")):
        chromium_launcher(Playwright())
