"""The dashboard app's look in headless Chromium: embedded pages keep the old stylesheet, the app its own."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from shed.cron import RunRecord
from shed.ui import UIServer

NOW = datetime(2026, 12, 17, 9, 30, tzinfo=UTC)

# A tool view built from the old stylesheet's classes, as the not-yet-ported tool views are.
LOOK_VIEW = """TITLE = 'Look view'
def view(job, runs, now, query):
    return ('<h1>Look view</h1><p class="para">first</p>'
            '<table class="data"><tr><th>Head</th></tr><tr><td>cell</td></tr></table>'
            '<button class="primary">Go</button><span class="pill ok">ok</span>')
"""

# What today's stylesheet (web/src/embedded.css) gives those elements, per theme.
OLD_LOOK = {
    "light": {"th": "rgb(244, 244, 245)", "primary": "rgb(94, 106, 210)", "pill": "rgb(21, 128, 61)"},
    "dark": {"th": "rgb(28, 28, 31)", "primary": "rgb(124, 134, 255)", "pill": "rgb(74, 222, 128)"},
}


def computed(locator: Locator, prop: str, pseudo: str | None = None) -> str:
    return locator.evaluate("(el, [p, ps]) => getComputedStyle(el, ps).getPropertyValue(p)", [prop, pseudo])


def go(page: Page, server: UIServer, address: str, *, ready: str = "#version") -> None:
    """Open an address and wait for the app (for `ready` at phone width, where the version is in the menu)."""
    page.goto(f"{server.url()}{address}")
    if ready == "#version":
        expect(page.locator("#version")).to_have_text(re.compile(r"^v\d"))
    else:
        expect(page.locator(ready).first).to_be_attached()
    page.evaluate("window.__still = true")


def open_themed(page: Page, server: UIServer, address: str, theme: str) -> None:
    page.add_init_script(f"localStorage.setItem('shed-theme', '{theme}')")
    go(page, server, address)


def with_tools(server: UIServer) -> None:
    """echo-x: a view naming the bot icon, and a tab of zeta-x; zeta-x: a hub naming an icon the app does not
    bundle, and a view naming none, for a second job."""
    kit = server.tools_dir / "kit"
    view = "def view(job, runs, now, query):\n    return '<h1>{0}</h1><p class=\"body\">{0} body</p>'\n"
    (kit / "echo-x" / "view.py").write_text("ICON = 'bot'\nTITLE = 'Echo view'\n" + view.format("Echo view"))
    (kit / "zeta-x" / "view.py").write_text("TITLE = 'Zeta view'\n" + view.format("Zeta view"))
    form = "def submit(form):\n    return 'saved'\n"
    (kit / "echo-x" / "page.py").write_text(
        "TITLE = 'Echo tab'\nTAB_OF = 'zeta-x'\ndef page(query):\n    return '<p class=\"tab\">tab</p>'\n"
        + form
    )
    (kit / "zeta-x" / "page.py").write_text(
        "ICON = 'nonsense'\nTITLE = 'Zeta hub'\nTAB = 'Own'\ndef page(query):\n    return '<p>hub</p>'\n"
        + form
    )
    server.cron_file.write_text(
        '[jobs.echo]\ntool = "echo-x"\nevery = "1h"\n[jobs.zeta]\ntool = "zeta-x"\nevery = "1h"\n'
    )
    server._views.clear()
    server._pages.clear()


def record_run(server: UIServer, *, ok: bool = True) -> None:
    run = RunRecord(job="echo", tool="echo-x", args={}, started=NOW, finished=NOW, duration_ms=5, ok=ok)
    server.store.save(run, keep=50)


def sidebar(page: Page) -> Locator:
    return page.get_by_role("navigation", name="Main")


def before(first: Locator, then: Locator) -> bool:
    """Whether `first` comes before `then` in the document."""
    return first.evaluate(
        "(a, b) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)", then.element_handle()
    )


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_an_embedded_page_keeps_the_old_stylesheets_look_in_both_themes(
    app_server: UIServer, browser_page: Page, theme: str
) -> None:
    (app_server.tools_dir / "kit" / "echo-x" / "view.py").write_text(LOOK_VIEW)
    app_server._views.clear()
    open_themed(browser_page, app_server, "/view/echo", theme)
    main = browser_page.locator("main")
    expect(main.locator("h1")).to_have_text("Look view")

    h1, para = main.locator("h1"), main.locator("p.para")
    th, primary, pill = (
        main.locator("table.data th"),
        main.locator("button.primary"),
        main.locator(".pill.ok"),
    )
    assert (computed(h1, "font-size"), computed(h1, "font-weight")) == ("18px", "600")
    assert (computed(h1, "margin-top"), computed(h1, "margin-bottom")) == ("8px", "4px")
    assert computed(para, "margin-top") == "13.5px"  # the browser's 1em, which Tailwind's reset would zero
    assert computed(th, "background-color") == OLD_LOOK[theme]["th"]
    assert (computed(th, "font-size"), computed(th, "padding-left")) == ("12px", "12px")
    assert computed(primary, "background-color") == OLD_LOOK[theme]["primary"]
    assert computed(primary, "border-top-left-radius") == "6px"
    assert computed(pill, "color") == OLD_LOOK[theme]["pill"]
    assert computed(pill, "width", "::before") == "6px"


def test_the_old_stylesheet_does_not_reach_a_page_the_app_draws(
    app_server: UIServer, browser_page: Page
) -> None:
    open_themed(browser_page, app_server, "/tools", "light")
    heading = browser_page.locator("main h1").first
    expect(heading).to_be_visible()

    assert (computed(heading, "font-size"), computed(heading, "font-weight")) == ("22px", "600")


def test_the_dashboard_text_is_inter(app_server: UIServer, browser_page: Page) -> None:
    open_themed(browser_page, app_server, "/", "light")

    assert computed(browser_page.locator("body"), "font-family").startswith("Inter")


def test_the_sidebar_groups_every_page_and_leaves_out_a_group_with_no_links(
    app_server: UIServer, browser_page: Page
) -> None:
    go(browser_page, app_server, "/")
    nav = sidebar(browser_page)
    overview = nav.get_by_role("group", name="Overview")
    expect(overview.get_by_role("link")).to_have_text(["Jobs", "Tools", "Tunnels", "Setup"])
    expect(overview.locator("[data-sidebar=menu-badge]")).to_have_text("1")  # the job count beside Jobs
    expect(nav.get_by_role("group", name="Views")).to_have_count(0)
    expect(nav.get_by_role("group", name="Pages")).to_have_count(0)

    with_tools(app_server)
    browser_page.reload()

    expect(nav.get_by_role("group", name="Views").get_by_role("link")).to_have_text(
        ["Echo view", "Zeta view"]
    )
    expect(nav.get_by_role("group", name="Pages").get_by_role("link")).to_have_text(["Zeta hub"])
    expect(overview.locator("[data-sidebar=menu-badge]")).to_have_text("2")


def test_each_sidebar_link_shows_its_declared_icon_or_its_groups_default(
    app_server: UIServer, browser_page: Page
) -> None:
    with_tools(app_server)
    go(browser_page, app_server, "/")
    links = sidebar(browser_page).get_by_role("link")
    expect(links).to_have_count(7)

    shown = {link.inner_text(): link.locator("svg").get_attribute("data-icon") for link in links.all()}

    assert shown == {
        "Jobs": "clock",
        "Tools": "wrench",
        "Tunnels": "arrow-right-left",
        "Setup": "settings-2",
        "Echo view": "bot",  # declared and bundled
        "Zeta view": "layout-dashboard",  # none declared
        "Zeta hub": "file-text",  # declared, but not one the app bundles
    }


def test_the_sidebar_shows_the_name_the_version_the_scheduler_and_the_theme_button(
    app_server: UIServer, browser_page: Page
) -> None:
    go(browser_page, app_server, "/")
    expect(browser_page.get_by_role("link", name="tool-shed")).to_be_visible()
    expect(browser_page.locator("#version")).to_have_attribute("title", "shed version")
    expect(browser_page.get_by_text("scheduler off", exact=True)).to_have_attribute("data-kind", "off")
    expect(browser_page.get_by_role("button", name="Switch theme")).to_be_visible()

    app_server.schedule = True
    browser_page.reload()

    expect(browser_page.get_by_text("scheduler on", exact=True)).to_have_attribute("data-kind", "ok")


def test_the_trail_starts_at_dashboard_and_links_each_step_above_the_page(
    app_server: UIServer, browser_page: Page
) -> None:
    with_tools(app_server)
    record_run(app_server)
    stem = app_server.store.entries("echo")[0][0]
    trail = browser_page.get_by_role("navigation", name="breadcrumb")
    for address, steps, links in (
        ("/", ["Dashboard", "Jobs"], []),
        ("/jobs/echo", ["Dashboard", "Jobs", "echo"], ["Jobs"]),
        (f"/jobs/echo/runs/{stem}", ["Dashboard", "Jobs", "echo", stem], ["Jobs", "echo"]),
        ("/tools", ["Dashboard", "Tools"], []),
        ("/tunnels", ["Dashboard", "Tunnels"], []),
        ("/view/echo", ["Dashboard", "Echo view"], []),
        ("/page/echo-x", ["Dashboard", "Zeta hub"], []),
        ("/no/such/page", ["Dashboard", "Not found"], []),
    ):
        go(browser_page, app_server, address)
        expect(trail.get_by_role("listitem")).to_have_text(steps)
        expect(trail.get_by_role("link")).to_have_text(links)


def test_the_header_says_when_the_page_refreshed_and_how_often(
    app_server: UIServer, browser_page: Page
) -> None:
    go(browser_page, app_server, "/")
    expect(browser_page.get_by_role("banner")).to_contain_text(
        re.compile(r"refreshed \d\d:\d\d:\d\d · every 30 s")
    )

    app_server.running.add("echo")  # a page with a job running asks again every 3 s
    go(browser_page, app_server, "/")

    expect(browser_page.get_by_role("banner")).to_contain_text(
        re.compile(r"refreshed \d\d:\d\d:\d\d · every 3 s")
    )


def unknown_state(route: Route) -> None:
    shell = route.fetch().json()
    route.fulfill(json={**shell, "strip": {**shell["strip"], "state": "sideways", "headline": "Who knows"}})


@pytest.mark.parametrize(
    ("given", "state", "headline", "icon"),
    [
        ("nothing run", "off", "1 of 1 not run yet", "circle-dashed"),
        ("a passing run", "ok", "All healthy", "circle-check"),
        ("a failed run", "fail", "1 failing: echo", "circle-x"),
        ("a running job", "running", "running echo", "circle-alert"),
        ("no jobs", "off", "No jobs yet", "circle-dashed"),
        ("a state the app does not know", "sideways", "Who knows", "circle-dashed"),
    ],
)
def test_the_status_box_shows_the_health_headline_and_its_state(
    app_server: UIServer, browser_page: Page, given: str, state: str, headline: str, icon: str
) -> None:
    if given in ("a passing run", "a failed run"):
        record_run(app_server, ok=given == "a passing run")
    if given == "a running job":
        app_server.running.add("echo")
    if given == "no jobs":
        app_server.cron_file.write_text("")
    if given == "a state the app does not know":
        browser_page.route("**/api/ui/shell", unknown_state)
    go(browser_page, app_server, "/")
    box = browser_page.locator("#status-box")

    expect(box).to_have_attribute("data-state", state)
    expect(box.get_by_role("status")).to_have_text(headline)  # only the headline is announced
    expect(box.locator(f"svg.lucide-{icon}")).to_have_count(1)
    if given == "a passing run":
        expect(box).to_contain_text("1 job")
        expect(box).to_contain_text("last run")


def test_the_setup_tab_s_status_box_shows_the_setup_headline(
    app_server: UIServer, browser_page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    from shed import setup_report

    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: [])
    go(browser_page, app_server, "/setup")
    box = browser_page.locator("#status-box")

    expect(box.get_by_role("status")).to_have_text("Everything is set up")
    expect(box).to_have_attribute("data-state", "ok")
    expect(box).to_contain_text(re.compile(r"\d+ of \d+ checks pass"))


def test_the_setup_tab_s_status_box_warns_when_a_row_only_needs_attention(
    app_server: UIServer, browser_page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    from shed import SetupRow, SetupSection, setup_report

    section = SetupSection(
        "Tool", "note", ("detail",), [SetupRow("piece", "attention", "stale", {}, "shed update")]
    )
    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: [section])
    go(browser_page, app_server, "/setup")
    box = browser_page.locator("#status-box")

    expect(box.get_by_role("status")).to_have_text("1 thing needs attention")
    expect(box).to_have_attribute("data-state", "warn")
    expect(box.locator("svg.lucide-circle-alert")).to_have_count(1)


def test_the_status_box_countdown_is_in_no_live_region(app_server: UIServer, browser_page: Page) -> None:
    record_run(app_server)
    go(browser_page, app_server, "/")
    countdown = browser_page.locator("#status-box .countdown")
    expect(countdown).to_be_visible()

    assert countdown.evaluate("el => el.closest('[role=status], [role=alert], [aria-live]') === null")


def test_the_status_box_sits_under_the_heading_or_above_a_tool_view(
    app_server: UIServer, browser_page: Page
) -> None:
    with_tools(app_server)
    box = browser_page.locator("#status-box")

    go(browser_page, app_server, "/tools")
    assert before(browser_page.locator("main h1"), box)
    go(browser_page, app_server, "/page/echo-x")  # a tab: its heading and tabs come from the server
    assert before(browser_page.locator("main .tabs"), box) and before(box, browser_page.locator("main .tab"))
    go(browser_page, app_server, "/view/echo")  # a view: its heading is the view's own
    assert before(box, browser_page.locator("main h1"))


def test_at_phone_width_the_menu_opens_the_sidebar_and_a_pick_closes_it(
    app_server: UIServer, browser_page: Page
) -> None:
    browser_page.set_viewport_size({"width": 390, "height": 844})
    go(browser_page, app_server, "/", ready="#status-box")
    expect(sidebar(browser_page)).to_be_hidden()

    browser_page.get_by_role("button", name="Open menu").click()
    sidebar(browser_page).get_by_role("link", name="Tools").click()

    expect(browser_page).to_have_url(f"{app_server.url()}/tools")
    expect(browser_page.get_by_role("dialog")).to_have_count(0)
    expect(sidebar(browser_page)).to_be_hidden()
    assert browser_page.evaluate("window.__still === true")


FOCUSED = """() => {
  const el = document.activeElement;
  if (!el || el === document.body) return null;
  const s = getComputedStyle(el);
  const shown = (s.outlineStyle !== "none" && s.outlineWidth !== "0px") || s.boxShadow !== "none";
  const label = el.labels?.length ? el.labels[0].textContent : el.textContent;
  const name = el.getAttribute("aria-label") || label;
  return [(name || "").trim(), shown];
}"""


def test_tab_reaches_the_sidebar_links_and_the_theme_button_each_with_a_visible_focus_indicator(
    app_server: UIServer, browser_page: Page
) -> None:
    go(browser_page, app_server, "/")
    reached: dict[str, bool] = {}
    for _ in range(10):
        browser_page.keyboard.press("Tab")
        if found := browser_page.evaluate(FOCUSED):
            reached[found[0]] = found[1]

    for name in ("Jobs", "Tools", "Tunnels", "Setup", "Switch theme"):
        assert reached.get(name), f"{name}: {reached}"


@pytest.fixture
def uninstall_offer(app_server: UIServer, features_list: Path, feature_tree: Callable[..., Path]) -> UIServer:
    """late is off and still registered in Claude Code, so /setup?uninstall=late offers to remove it."""
    feature_tree(app_server.tools_dir, "late", "late-x", starter=False)
    features_list.write_text('on = ["kit"]\n')
    assert app_server.home is not None
    (app_server.home / ".claude").mkdir(parents=True)
    late = {"command": "shed", "args": ["mcp", "--group", "late"]}
    (app_server.home / ".claude.json").write_text(json.dumps({"mcpServers": {"tool-shed-late": late}}))
    return app_server


def test_tab_reaches_run_now_and_the_dialogs_controls_each_with_a_visible_focus_indicator(
    uninstall_offer: UIServer, browser_page: Page
) -> None:
    go(browser_page, uninstall_offer, "/")
    reached: dict[str, bool] = {}
    for _ in range(25):
        browser_page.keyboard.press("Tab")
        if found := browser_page.evaluate(FOCUSED):
            reached[found[0]] = found[1]
    assert reached.get("Run now"), reached

    go(browser_page, uninstall_offer, "/setup?uninstall=late")
    expect(browser_page.get_by_role("dialog")).to_be_visible()
    inside: dict[str, bool] = {}
    for _ in range(6):
        browser_page.keyboard.press("Tab")
        if found := browser_page.evaluate(FOCUSED):
            inside[found[0]] = found[1]
    names = ["MCP server tool-shed-lateits registration in Claude Code", "Keep it installed"]
    for name in [*names, "Uninstall in Terminal", "Close"]:
        assert inside.get(name), f"{name}: {inside}"
    assert browser_page.get_by_role("dialog").evaluate("(d) => d.contains(document.activeElement)")


# WCAG contrast of an element: "text" is its colour against what is behind it; "indicator" the strongest of
# the outline, border and ring colours a focused control shows, against what is behind the control.
CONTRAST = """(el, mode) => {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 1;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  const rgba = (css) => {
    ctx.clearRect(0, 0, 1, 1);
    ctx.fillStyle = "#000";
    ctx.fillStyle = css;
    ctx.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
    return [r, g, b, a / 255];
  };
  const over = (top, under) => [0, 1, 2].map((i) => top[i] * top[3] + under[i] * (1 - top[3])).concat(1);
  const behind = (start) => {
    const layers = [];
    for (let e = start; e; e = e.parentElement) {
      const c = rgba(getComputedStyle(e).backgroundColor);
      if (c[3] > 0) layers.push(c);
      if (c[3] === 1) break;
    }
    return layers.reverse().reduce((under, top) => over(top, under), [255, 255, 255, 1]);
  };
  const lum = (c) => {
    const linear = (v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4);
    const [r, g, b] = c.slice(0, 3).map(linear);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const ratio = (a, b) => {
    const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
    return Math.round(((hi + 0.05) / (lo + 0.05)) * 100) / 100;
  };
  const s = getComputedStyle(el);
  if (mode === "text") {
    const bg = behind(el);
    return ratio(over(rgba(s.color), bg), bg);
  }
  for (const transition of el.getAnimations()) transition.finish();  // the ring as it ends, not mid-fade
  const bg = behind(el.parentElement);
  const colors = [s.borderTopColor, ...(s.outlineStyle === "none" ? [] : [s.outlineColor])];
  for (const m of s.boxShadow.matchAll(/(?:rgba?|oklab|oklch|lab|lch|color)\\([^)]*\\)/g)) colors.push(m[0]);
  return Math.max(...colors.map((c) => ratio(over(rgba(c), bg), bg)));
}"""


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_text_badges_and_focus_rings_have_enough_contrast_in_both_themes(
    app_server: UIServer, browser_page: Page, theme: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from shed import setup_report

    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: [])
    app_server.cron_file.write_text(
        '[jobs.echo]\ntool = "echo-x"\nevery = "1h"\n[jobs.zeta]\ntool = "zeta-x"\nevery = "1h"\n'
        '[jobs.quiet]\ntool = "zeta-x"\nevery = "1d"\n'
    )
    record_run(app_server, ok=False)
    app_server.running.add("zeta")
    open_themed(browser_page, app_server, "/", theme)
    main = browser_page.locator("main")
    texts = {
        "heading": main.locator("h1"),
        "muted subtitle": main.locator("h1 + p"),
        "table header": main.get_by_role("columnheader").first,
        "card caption": main.get_by_role("group", name="Running").locator("p").last,
        "refresh line": browser_page.get_by_role("banner").get_by_text(re.compile("^refreshed")),
        **{
            f"{kind} badge": browser_page.locator(f"[data-kind={kind}]").first
            for kind in ("fail", "running", "never", "off")
        },
    }
    expect(texts["running badge"]).to_be_visible()
    ratios = {name: el.evaluate(CONTRAST, "text") for name, el in texts.items()}

    rings: dict[str, float] = {}
    for _ in range(25):
        browser_page.keyboard.press("Tab")
        if (found := browser_page.evaluate(FOCUSED)) and found[0] in ("Jobs", "Switch theme", "Run now"):
            rings[found[0]] = browser_page.evaluate(f"({CONTRAST})(document.activeElement, 'indicator')")

    go(browser_page, app_server, "/setup")
    legend = browser_page.get_by_role("list", name="Legend")
    for kind in ("ok", "warn"):
        ratios[f"{kind} badge"] = legend.locator(f"[data-kind={kind}]").evaluate(CONTRAST, "text")

    assert all(r >= 4.5 for r in ratios.values()), ratios
    assert sorted(rings) == ["Jobs", "Run now", "Switch theme"] and all(r >= 3 for r in rings.values()), rings


def test_under_reduced_motion_the_running_badges_dot_is_still(
    app_server: UIServer, browser_page: Page
) -> None:
    app_server.running.add("echo")
    go(browser_page, app_server, "/")
    dot = browser_page.locator("main tbody [data-kind=running] > span").first
    assert computed(dot, "animation-name") != "none", "the dot pulses when motion is welcome"

    browser_page.emulate_media(reduced_motion="reduce")
    expect(dot).to_have_css("animation-name", "none")
