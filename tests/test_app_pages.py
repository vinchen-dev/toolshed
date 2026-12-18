"""The pages the dashboard app draws itself, in headless Chromium on a running dashboard."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, expect

from shed.cron import CRON_FILE, RunRecord
from shed.ui import UIServer

NOW = datetime(2026, 12, 17, 9, 30, tzinfo=UTC)
"""When the tests' runs are recorded; the page's clock reads ten seconds later."""


def open_app(page: Page, server: UIServer, address: str) -> None:
    page.clock.set_fixed_time(NOW + timedelta(seconds=10))
    page.goto(f"{server.url()}{address}")
    expect(page.locator("#version")).to_have_text(re.compile(r"^v\d"))


NOTICE = "main [data-slot=alert][role=status]"
"""A notice the page shows: an action's answer, or the job's own note such as "Running now"."""


def refreshed(page: Page, server: UIServer) -> None:
    """Wait until the page has fetched its data again since the last run was recorded."""
    expect(page.locator("main#main")).to_have_attribute("data-stamp", server.store.stamp(), timeout=10_000)


def record_run(server: UIServer, job: str = "echo", *, ok: bool = True, summary: str = "HI") -> None:
    now = NOW
    run = RunRecord(
        job=job, tool="echo-x", args={}, started=now, finished=now, duration_ms=1250, ok=ok, summary=summary
    )
    server.store.save(run, keep=50)


# --- a job and a run -------------------------------------------------------------------------------

RESULT = {
    "now": "2026-10-27T11:24:57+08:00",
    "mode": "events",
    "ratio": 2.5,
    "flag": True,
    "envs": [
        {
            "env": "qat",
            "error": None,
            "downtime_percent": 1.5,
            "incidents": [],
            "events": [{"time": "2026-10-27T11:14:21", "kind": "VISIT", "text": "timer visit <x>"}],
        }
    ],
    "rows": [{"a": 1, "b": [1, 2]}, {"a": 2}],
    "steps": [
        {"flag": "a", "failed_steps": {}},
        {"flag": "b", "failed_steps": {"30s wait": 2, "page crash": 1}},
    ],
}


def failed_run(server: UIServer) -> str:
    """A failed run with a structured result, CLI text in Markdown, a log and versions; gives its id."""
    now = NOW
    run = RunRecord(
        job="echo",
        tool="echo-x",
        args={"text": "hi"},
        started=now,
        finished=now,
        duration_ms=850,
        ok=False,
        error="it broke",
        summary="it broke",
        rendered="```\n**QAT:** 3 incidents\n```\n",
        result=RESULT,
        log=["one", "two"],
        version="1.4.0",
        tool_version="0.2.0",
    )
    server.store.save(run, keep=50)
    return server.store.entries("echo")[0][0]


def test_run_now_shows_the_job_running_and_then_its_result(
    app_server: UIServer, browser_page: Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(app_server, "run_async", lambda name: app_server.running.add(name))
    open_app(browser_page, app_server, "/jobs/echo")
    expect(browser_page.get_by_text(re.compile("^No run recorded yet"))).to_have_text(
        "No run recorded yet. Press Run now, or wait for the scheduler."
    )

    browser_page.get_by_role("button", name="Run now").click()
    expect(browser_page.locator("main h1 [data-slot=badge]")).to_have_text("running")
    expect(browser_page.locator(NOTICE)).to_have_text("Running now. This page updates when it finishes.")

    record_run(app_server)
    app_server.running.discard("echo")
    expect(browser_page.locator("main h1 [data-slot=badge]")).to_have_text("ok", timeout=10_000)
    expect(browser_page.locator("main h2").first).to_have_text(re.compile(r"^Latest result \d{4}-\d\d-\d\d "))
    expect(browser_page.locator(NOTICE)).to_have_count(0)


def test_run_now_on_a_switched_off_feature_leaves_its_reason_on_the_job_page(
    app_server: UIServer, browser_page: Page, features_list: Path
) -> None:
    features_list.write_text("on = []\n")
    open_app(browser_page, app_server, "/jobs/echo")
    details = browser_page.get_by_role("group", name="Job details")
    expect(details.locator("[data-kind=off]")).to_have_text("off: feature kit is off")
    expect(details.locator("code")).to_have_text("shed features on kit")

    browser_page.get_by_role("button", name="Run now").click()
    expect(browser_page.locator(NOTICE)).to_have_text(
        "echo-x is in the kit feature, which is off on this machine. "
        "Switch it on with `shed features on kit`."
    )
    assert app_server.store.latest("echo") is None


def test_a_jobs_page_shows_its_latest_result_history_and_settings(
    app_server: UIServer, browser_page: Page
) -> None:
    stem = failed_run(app_server)
    open_app(browser_page, app_server, "/jobs/echo")

    expect(browser_page.locator("main h1 [data-slot=badge]")).to_have_text("failed")
    expect(browser_page.get_by_role("group", name="Job details")).to_contain_text("tool echo-x")
    expect(browser_page.locator("main h2")).to_have_text(
        [re.compile(r"^Latest result \d{4}-"), "History 1 runs", "Settings"]
    )
    latest = browser_page.get_by_role("region", name=re.compile("^Latest result"))
    expect(latest.get_by_role("group", name="Run error")).to_have_text("Failed: it broke")
    history = browser_page.get_by_role("region", name="History 1 runs")
    expect(history.get_by_role("columnheader")).to_have_text(["Run", "Started", "Status", "Took", "Summary"])
    link = history.get_by_role("link")
    expect(link).to_have_attribute("href", f"/jobs/echo/runs/{stem}")
    expect(link).to_have_text("just now")
    region = browser_page.get_by_role("region", name="Settings")
    settings = region.locator("dl").first
    assert settings.locator("dt").all_inner_texts() == ["tool", "every", "keep", "cwd", "enabled"]
    expect(settings.locator("dd").nth(3)).to_have_text("~")
    expect(settings.locator("dd").nth(4)).to_have_text("yes")
    expect(region.locator("h3")).to_have_text("args")
    args = region.locator("dl").last
    assert args.locator("dd").all_inner_texts() == ["hi", "yes"]
    expect(region.locator("p").last).to_have_text(
        f"Edit {CRON_FILE} to change these; the scheduler reads it on every tick."
    )

    link.click()
    expect(browser_page).to_have_url(f"{app_server.url()}/jobs/echo/runs/{stem}")


def test_a_runs_page_shows_its_result_as_facts_tables_and_sections(
    app_server: UIServer, browser_page: Page
) -> None:
    stem = failed_run(app_server)
    open_app(browser_page, app_server, f"/jobs/echo/runs/{stem}")
    main = browser_page.locator("main")

    expect(main.locator("h1")).to_have_text(f"echo run {stem} failed")
    expect(main.locator("h1 a")).to_have_attribute("href", "/jobs/echo")
    details = main.get_by_role("group", name="Run details")
    expect(details).to_contain_text("tool echo-x v0.2.0")
    expect(details).to_contain_text("shed v1.4.0")
    result = main.get_by_role("group", name="Result")
    facts = result.locator(":scope > dl")
    assert facts.locator("dt").all_inner_texts() == ["now", "mode", "ratio", "flag"]
    assert facts.locator("dd").all_inner_texts() == ["2026-10-27 11:24:57", "events", "2.5", "yes"]
    expect(result.locator("section > h3").first).to_have_text("envs 1")
    qat = result.locator("article")
    expect(qat.locator("h4").first).to_have_text("QAT")
    expect(qat.locator("dd > span")).to_have_text("none")
    expect(qat.get_by_role("columnheader")).to_have_text(["time", "kind", "text"])
    expect(qat.get_by_role("cell")).to_have_text(["2026-10-27 11:14:21", "VISIT", "timer visit <x>"])
    rows = result.locator("section").filter(has=browser_page.locator("h3", has_text="rows"))
    expect(rows.locator("td")).to_have_text(["1", "1, 2", "2", "-"])
    aligned = rows.locator("td").evaluate_all("cells => cells.map(c => getComputedStyle(c).textAlign)")
    assert [a == "right" for a in aligned] == [True, False, True, False], "only numbers are right-aligned"
    steps = result.locator("section").filter(has=browser_page.locator("h3", has_text="steps"))
    expect(steps.locator("td").nth(1)).to_have_text("none")
    expect(steps.locator("td").nth(3)).to_have_text("30s wait 2, page crash 1")

    text = main.locator("details").filter(has_text="Text output")
    expect(text).not_to_have_attribute("open", "")  # folded: the result above says it already
    expect(text.locator("pre")).to_have_text("QAT: 3 incidents")
    expect(main.locator("details summary").filter(has_text="Tool log")).to_have_text("Tool log 2 lines")
    expect(main.locator("h2").last).to_have_text("Arguments")
    assert main.get_by_role("region", name="Arguments").locator("dd").all_inner_texts() == ["hi"]

    browser_page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=app_server.url())
    as_json = main.locator("details").filter(has_text="Result as JSON")
    as_json.get_by_role("button", name="copy").click()
    expect(as_json.get_by_role("button", name="copied")).to_be_visible()
    assert browser_page.evaluate("navigator.clipboard.readText()").startswith(
        '{\n  "now": "2026-10-27T11:24:57+08:00"'
    )


def test_a_runs_page_shows_its_error_and_each_copy_button_fills_the_clipboard(
    app_server: UIServer, browser_page: Page
) -> None:
    stem = failed_run(app_server)
    open_app(browser_page, app_server, f"/jobs/echo/runs/{stem}")
    main = browser_page.locator("main")
    expect(main.get_by_role("group", name="Run error")).to_have_text("Failed: it broke")

    browser_page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=app_server.url())
    for fold, copied in (("Text output", "QAT: 3 incidents"), ("Result as JSON", '{\n  "now"')):
        main.locator("details").filter(has_text=fold).get_by_role("button", name="copy").click()
        assert browser_page.evaluate("navigator.clipboard.readText()").startswith(copied), fold


# --- Tools -----------------------------------------------------------------------------------------


def test_the_tools_page_lists_each_features_tools_and_their_flags_and_examples(
    app_server: UIServer, browser_page: Page, feature_tree: Callable[..., Path]
) -> None:
    feature_tree(app_server.tools_dir, "late", "late-x", starter=False)
    open_app(browser_page, app_server, "/tools")
    main = browser_page.locator("main")

    expect(main.locator("h1")).to_have_text("Tools 2")
    expect(main.locator("#group-kit")).to_have_text("kit tool-shed-kit · shed mcp --group kit · 2 tools")
    expect(main.get_by_text(re.compile("^Switched off on this machine"))).to_have_text(
        "Switched off on this machine: late. Switch them on from the Setup tab."
    )
    kit = main.get_by_role("region", name=re.compile("^kit "))
    expect(kit.get_by_role("columnheader")).to_have_text(["Tool", "What it does", "Example"])
    expect(kit.get_by_role("rowheader")).to_have_text(["echo-x", "zeta-x"])
    expect(main.locator("#tool-late-x")).to_have_count(0)
    echo = main.locator("details#tool-echo-x")
    expect(echo).not_to_have_attribute("open", "")
    main.locator('a[href="#tool-echo-x"]').click()
    expect(echo).to_have_attribute("open", "")
    expect(echo.locator("summary")).to_have_text(re.compile(r"^echo-x \d+ flags?, \d+ examples?$"))
    text = echo.locator("tr").filter(has=browser_page.locator("code", has_text="--text"))
    expect(text.locator("td").nth(2)).to_have_text("required")

    browser_page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=app_server.url())
    examples = echo.get_by_role("figure", name="examples")
    examples.get_by_role("button", name="copy").click()
    shown = examples.locator("pre").inner_text()
    assert browser_page.evaluate("navigator.clipboard.readText()") == shown and shown.startswith(
        "shed echo-x"
    )


# --- Tunnels ---------------------------------------------------------------------------------------


class FakeTunnels:
    """In-memory tunnels: nothing starts; each action changes a row the way the real manager would."""

    URL = "https://neat-tunnel-example.trycloudflare.com"

    def __init__(self, install: str = "installed") -> None:
        from shed.tunnels import TunnelStatus

        self.rows: dict[str, TunnelStatus] = {}
        self.install_now = install
        self.calls: list[str] = []

    def resume(self) -> None: ...

    def close(self) -> None: ...

    def install_state(self) -> str:
        return self.install_now

    def install_error(self) -> str | None:
        return None

    def statuses(self) -> list[Any]:
        return list(self.rows.values())

    def add(self, target: str, label: str | None = None) -> Any:
        from shed.tunnels import TunnelStatus

        if not target.startswith("http://"):
            raise ValueError(f"{target} is not a local URL like http://host:port")
        row = TunnelStatus(id=f"{len(self.rows) + 1:08x}", target=target, label=label, state="stopped")
        self.rows[row.id] = row
        return row

    def _set(self, tunnel_id: str, **changes: Any) -> None:
        self.rows[tunnel_id] = self.rows[tunnel_id].model_copy(update=changes)

    def start(self, tunnel_id: str) -> None:
        self.calls.append(f"start {tunnel_id}")
        self._set(
            tunnel_id, state="running", public_url=self.URL, since=datetime(2026, 12, 17, 9), connections=1
        )

    def stop(self, tunnel_id: str) -> None:
        self.calls.append(f"stop {tunnel_id}")
        self._set(tunnel_id, state="stopped", public_url=None)

    def restart(self, tunnel_id: str) -> None:
        self.calls.append(f"restart {tunnel_id}")
        self.start(tunnel_id)

    def remove(self, tunnel_id: str) -> None:
        self.calls.append(f"remove {tunnel_id}")
        del self.rows[tunnel_id]

    def install(self) -> None:
        self.calls.append("install")
        self.install_now = "installing"


@pytest.fixture
def tunnel_server(tmp_path: Path) -> Iterator[tuple[UIServer, FakeTunnels]]:
    import threading

    (tmp_path / "tools").mkdir()
    fake = FakeTunnels(install="missing")
    srv = UIServer(
        ("127.0.0.1", 0),
        cron_file=tmp_path / "cron.toml",
        state_dir=tmp_path / "state",
        tools_dir=tmp_path / "tools",
        tunnels=fake,  # type: ignore[arg-type]  # FakeTunnels has the methods the dashboard calls
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv, fake
    srv.stop()


def test_tunnels_are_added_started_stopped_restarted_and_removed_from_the_page(
    tunnel_server: tuple[UIServer, FakeTunnels], browser_page: Page
) -> None:
    server, fake = tunnel_server
    open_app(browser_page, server, "/tunnels")
    main = browser_page.locator("main")
    expect(main.get_by_text("No tunnels yet. Add a local URL above.")).to_be_visible()

    main.get_by_role("button", name="Install with Homebrew").click()
    expect(main.get_by_text(re.compile("^Installing cloudflared"))).to_have_text(
        "Installing cloudflared with Homebrew, this takes a minute..."
    )

    main.get_by_label("Local URL").fill(f"http://localhost:{server.server_address[1]}")
    main.get_by_label("Label").fill("dev")
    main.get_by_role("button", name="Add and start").click()
    expect(main.get_by_role("columnheader")).to_have_text(["Local target", "Public URL", "Status", "Actions"])
    row = main.get_by_role("row").nth(1)
    expect(row.locator("td").first).to_have_text(
        f"devhttp://localhost:{server.server_address[1]} (this dashboard, no login)"
    )
    expect(row.locator("[data-slot=badge]")).to_have_text("running")
    expect(row.locator("td").nth(2)).to_have_text("running since 2026-12-17 09:00:00")
    expect(main.locator('input[name="target"]')).to_have_value("")  # cleared after a successful add

    browser_page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=server.url())
    row.get_by_role("button", name="copy").click()
    assert browser_page.evaluate("navigator.clipboard.readText()") == FakeTunnels.URL

    row.get_by_role("button", name="stop").click()
    expect(row.locator("[data-slot=badge]")).to_have_text("stopped")
    row.get_by_role("button", name="start").click()
    expect(row.locator("[data-slot=badge]")).to_have_text("running")
    fake._set("00000001", state="unreachable", connections=0, last_error="Unauthorized")
    expect(row.locator("[data-slot=badge]")).to_have_text("unreachable", timeout=10_000)
    expect(row.locator("td").nth(2)).to_have_text(
        "unreachable no Cloudflare connection since 2026-12-17 09:00:00, cloudflared is reconnecting"
        "cloudflared: Unauthorized"
    )
    row.get_by_role("button", name="restart").click()
    expect(row.locator("[data-slot=badge]")).to_have_text("running")
    row.get_by_role("button", name="remove").click()
    expect(main.get_by_text("No tunnels yet. Add a local URL above.")).to_be_visible()
    assert fake.calls == [
        "install",
        "start 00000001",
        "stop 00000001",
        "start 00000001",
        "restart 00000001",
        "start 00000001",
        "remove 00000001",
    ]


def test_a_refused_tunnel_keeps_what_was_typed_and_says_why(
    tunnel_server: tuple[UIServer, FakeTunnels], browser_page: Page
) -> None:
    server, _ = tunnel_server
    open_app(browser_page, server, "/tunnels")
    target = browser_page.locator('main input[name="target"]')
    target.fill("example.com")
    browser_page.locator("main").get_by_role("button", name="Add", exact=True).click()
    expect(browser_page.locator("main [role=alert]")).to_have_text(
        "example.com is not a local URL like http://host:port"
    )
    expect(target).to_have_value("example.com")


def test_a_value_typed_in_the_tunnels_box_survives_a_refresh(
    app_server: UIServer, browser_page: Page
) -> None:
    open_app(browser_page, app_server, "/tunnels")
    field = browser_page.locator('main input[name="target"]')
    field.fill("http://localhost:80")
    record_run(app_server)  # every page refetches
    refreshed(browser_page, app_server)
    expect(field).to_have_value("http://localhost:80")


# --- Setup -----------------------------------------------------------------------------------------


@pytest.fixture
def setup_app(
    app_server: UIServer,
    features_list: Path,
    feature_tree: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> UIServer:
    """kit and lark are on (so sls is too, and locked); late is off but still registered in Claude Code. The
    sections are a tool's hostile text and an empty one, and the setup buttons open nothing."""
    import json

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


def test_the_setup_tab_shows_each_section_and_text_from_a_tool_as_text(
    setup_app: UIServer, browser_page: Page
) -> None:
    open_app(browser_page, setup_app, "/setup")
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
    open_app(browser_page, setup_app, "/setup")
    browser_page.evaluate("window.__still = true")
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
    open_app(browser_page, setup_app, "/setup")
    browser_page.get_by_role("switch", name="Switch late on").click()
    expect(browser_page.get_by_role("switch", name="Switch late off")).to_be_visible()
    browser_page.get_by_role("switch", name="Switch late off").click()
    expect(browser_page).to_have_url(f"{setup_app.url()}/setup?uninstall=late")
    dialog = browser_page.get_by_role("dialog")
    expect(dialog.locator("h2")).to_have_text("late is off. Uninstall it too?")
    box = dialog.get_by_role("checkbox")
    expect(box).to_be_checked()
    expect(dialog.locator("label b")).to_have_text("MCP server tool-shed-late")

    browser_page.evaluate("window.__still = true")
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
    expect(browser_page).to_have_url(f"{setup_app.url()}/setup")
    expect(browser_page.get_by_role("dialog")).to_have_count(0)

    open_app(browser_page, setup_app, "/setup?uninstall=late")
    expect(browser_page.get_by_role("dialog")).to_be_visible()
    browser_page.keyboard.press("Escape")
    expect(browser_page).to_have_url(f"{setup_app.url()}/setup")
    expect(browser_page.get_by_role("dialog")).to_have_count(0)

    open_app(browser_page, setup_app, "/setup?uninstall=late")
    browser_page.get_by_role("dialog").get_by_role("button", name="Uninstall in Terminal").click()
    expect(browser_page.locator("main [data-slot=alert][role=status]")).to_have_text(
        "Opened Terminal to uninstall late."
    )
    expect(browser_page).to_have_url(f"{setup_app.url()}/setup")
    expect(browser_page.get_by_role("dialog")).to_have_count(0)


def test_an_action_the_dashboard_does_not_answer_says_so(app_server: UIServer, browser_page: Page) -> None:
    open_app(browser_page, app_server, "/jobs/echo")
    browser_page.route("**/api/ui/jobs/echo/run", lambda route: route.abort())
    errors: list[str] = []
    browser_page.on("pageerror", lambda error: errors.append(str(error)))

    browser_page.get_by_role("button", name="Run now").click()

    expect(browser_page.locator("main [role=alert]")).to_have_text("The dashboard is not answering.")
    assert errors == []
    assert app_server.store.latest("echo") is None
