from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from shed.cron import RunRecord
from shed.ui import (
    Coalescer,
    UIServer,
    ago,
    fmt_scalar,
    local_request,
    page,
    plain,
    render_data,
    run_page,
    took,
    tools_page,
    tunnels_page,
    until,
)
from shed.version import current as shed_version

Tree = Callable[..., Path]  # the feature_tree fixture


@pytest.fixture
def server(tmp_path: Path, feature_tree: Tree) -> Iterator[UIServer]:
    tools = feature_tree(tmp_path / "tools", "kit", "echo-x").parent
    cron = tmp_path / "cron.toml"
    cron.write_text('[jobs.echo]\ntool = "echo-x"\nevery = "1h"\nargs = { text = "hi <b>", upper = true }\n')
    srv = UIServer(("127.0.0.1", 0), cron_file=cron, state_dir=tmp_path / "state", tools_dir=tools)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.stop()


def get(url: str, method: str = "GET") -> tuple[int, str]:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method=method), timeout=5) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def wait_for(check: Callable[[], bool], timeout: float = 5) -> None:
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError("timed out waiting")
        time.sleep(0.05)


def test_dashboard_run_now_and_api(server: UIServer) -> None:
    base = server.url()
    status, body = get(f"{base}/")
    assert status == 200 and "never run" in body and 'href="/jobs/echo"' in body
    badge = f'<span class="version" id="version" title="shed version">v{shed_version()}</span>'
    assert f"tool-shed</a>{badge}<a " in body  # beside the brand, where people look for a version
    assert "getElementById('version')" in body  # the refresh keeps it current after `shed start`
    status, payload = get(f"{base}/health")
    assert json.loads(payload) == {
        "ok": True,
        "schedule": False,
        "running": [],
        "pid": os.getpid(),
        "version": shed_version(),
    }

    assert post_form(f"{base}/jobs/echo/run") == (303, "/jobs/echo")
    wait_for(lambda: server.store.latest("echo") is not None)

    status, body = get(f"{base}/jobs/echo")
    assert (
        "<dd>HI &lt;B&gt;</dd>" in body and "<pre>HI &lt;B&gt;</pre>" in body
    )  # table view and escaped text
    assert 'class="countdown" data-due="' in body and "next <b>" in body
    assert "History" in body and "Settings" in body and "Run now" in body
    assert 'class="pill ok"' in body
    status, payload = get(f"{base}/api/jobs/echo/latest")
    latest = json.loads(payload)
    assert latest["ok"] is True and latest["result"] == {"result": "HI <B>"}
    jobs = json.loads(get(f"{base}/api/jobs")[1])
    assert jobs[0]["name"] == "echo" and jobs[0]["runs"] == 1 and jobs[0]["latest"]["summary"] == "HI <B>"

    stem = server.store.entries("echo")[0][0]
    status, body = get(f"{base}/jobs/echo/runs/{stem}")
    assert status == 200 and "Result as JSON" in body
    runs = json.loads(get(f"{base}/api/jobs/echo/runs?limit=5")[1])
    assert runs[0]["id"] == stem and runs[0]["ok"] is True

    assert get(f"{base}/jobs/nope")[0] == 404
    assert get(f"{base}/jobs/echo/runs/20000101-000000")[0] == 404
    assert get(f"{base}/api/jobs/ghost/latest")[0] == 404
    status, body = get(f"{base}/tools")
    assert status == 200 and "<code>--text</code>" in body and "required" in body
    assert 'href="#tool-echo-x"' in body and '<details class="tool" id="tool-echo-x">' in body
    status, body = get(f"{base}/favicon.svg")
    assert status == 200 and body.startswith("<svg")
    with urllib.request.urlopen(f"{base}/static/inter.woff2", timeout=5) as resp:
        assert resp.status == 200 and resp.headers["Content-Type"] == "font/woff2" and resp.read(4) == b"wOF2"


def test_tools_page_sections_tools_by_feature_with_their_server(tmp_path: Path, feature_tree: Tree) -> None:
    tools = tmp_path / "tools"
    for feature, name in (("lark", "beta-x"), ("kit", "echo-x"), ("database", "gamma-x"), ("git", "alpha-x")):
        feature_tree(tools, feature, name)
    body = tools_page(tools)
    database = body.index(
        'id="group-database">database <small>tool-shed-database · shed mcp --group database'
    )
    git = body.index('id="group-git">git <small>tool-shed-git · shed mcp --group git · 1 tool</small>')
    kit = body.index('id="group-kit">kit <small>tool-shed-kit ·')
    lark = body.index('id="group-lark">lark <small>tool-shed-lark · shed mcp --group lark · 1 tool</small>')
    assert database < git < kit < lark
    assert body.count('<details class="tool" id="tool-') == 4 and 'href="#tool-beta-x"' in body
    assert body.index('id="tool-alpha-x"') < body.index('id="tool-beta-x"') < body.index('id="tool-echo-x"')


def test_tool_view_page(server: UIServer, tmp_path: Path) -> None:
    base = server.url()
    assert get(f"{base}/view/echo")[0] == 404 and get(f"{base}/view/nope")[0] == 404
    (tmp_path / "tools" / "kit" / "echo-x" / "view.py").write_text(
        "TITLE = 'Echo view'\n"
        "def view(job, runs, now, query):\n"
        '    return f\'<h1>Echo view</h1><p>{job} {len(runs)} runs {query.get("hours", "-")}</p>\'\n'
    )
    server._views.clear()
    post_form(f"{base}/jobs/echo/run")
    wait_for(lambda: server.store.latest("echo") is not None and not server.running)
    status, body = get(f"{base}/view/echo?hours=3")
    assert status == 200 and "<p>echo 1 runs 3</p>" in body
    assert '<a href="/view/echo">Echo view</a>' in body  # nav link on every page
    assert "Echo view page" in get(f"{base}/jobs/echo")[1] and 'href="/view/echo"' in get(f"{base}/")[1]


def test_scheduler_runs_due_jobs(server: UIServer) -> None:
    server.start_scheduler()
    wait_for(lambda: server.store.latest("echo") is not None)
    latest = server.store.latest("echo")
    assert latest is not None and latest.ok


def test_plain_strips_markdown_decoration() -> None:
    assert plain("```\n**QAT:** 3 incidents\n```\n") == "QAT: 3 incidents"


def test_empty_dashboard_explains_how_to_add_a_job(tmp_path: Path) -> None:
    srv = UIServer(
        ("127.0.0.1", 0), cron_file=tmp_path / "none.toml", state_dir=tmp_path / "state", tools_dir=tmp_path
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        status, body = get(f"{srv.url()}/")
        assert status == 200 and "No jobs yet" in body and "[jobs.repo-status]" in body
    finally:
        srv.stop()


def test_render_data_makes_facts_tables_and_sections() -> None:
    data = {
        "now": "2026-10-27T11:24:57+08:00",
        "mode": "events",
        "envs": [
            {
                "env": "qat",
                "error": None,
                "downtime_percent": 1.5,
                "incidents": [],
                "events": [{"time": "2026-10-27T11:14:21", "kind": "VISIT", "text": "timer visit <x>"}],
            }
        ],
    }
    out = render_data(data)
    assert "<dt>now</dt><dd>2026-10-27 11:24:57</dd>" in out
    assert "<h3>envs <small>1</small></h3>" in out and "<h4>QAT</h4>" in out
    assert '<dt>incidents</dt><dd><span class="muted">none</span></dd>' in out
    assert "<th>time</th><th>kind</th><th>text</th>" in out and "<td>timer visit &lt;x&gt;</td>" in out
    assert "<td>2026-10-27 11:14:21</td>" in out
    assert render_data([{"a": 1, "b": [1, 2]}, {"a": 2}]) == (
        '<div class="scroll"><table class="data"><tr><th>a</th><th>b</th></tr>'
        '<tr><td class="num">1</td><td>1, 2</td></tr><tr><td class="num">2</td><td>-</td></tr></table></div>'
    )
    assert render_data([]) == '<p class="muted">none</p>' and render_data("x") == "<p>x</p>"
    rows = [
        {"flag": "a", "failed_steps": {}},
        {"flag": "b", "failed_steps": {"30s wait": 2, "page crash": 1}},
    ]
    table = render_data(rows)
    assert (
        table.startswith('<div class="scroll"><table class="data">')
        and "<td>30s wait 2, page crash 1</td>" in table
    )


def test_time_and_scalar_formatting() -> None:
    now = datetime(2026, 10, 27, 12, 0, 0)
    assert ago(now - timedelta(seconds=10), now) == "just now"
    assert ago(now - timedelta(minutes=3), now) == "3 min ago"
    assert ago(now - timedelta(hours=5), now) == "5 h ago"
    assert ago(now - timedelta(days=3), now) == "3 d ago"
    assert until(now - timedelta(seconds=1), now) == "due now"
    assert until(now + timedelta(seconds=42), now) == "in 42 s"
    assert until(now + timedelta(minutes=1, seconds=42), now) == "in 1 min 42 s"
    assert until(now + timedelta(minutes=6), now) == "in 6 min 0 s"
    assert until(now + timedelta(hours=2), now) == "in 2 h"
    assert (took(850), took(1100), took(125_000)) == ("850 ms", "1.1 s", "2 min 5 s")
    assert (fmt_scalar(None), fmt_scalar(True), fmt_scalar(2.50), fmt_scalar("plain")) == (
        "-",
        "yes",
        "2.5",
        "plain",
    )


def test_the_stamp_changes_when_a_job_records_a_run_and_every_page_watches_it(server: UIServer) -> None:
    base = server.url()
    before = json.loads(get(f"{base}/api/stamp")[1])["stamp"]
    now = datetime(2026, 11, 25, 9, 0, tzinfo=UTC)
    run = RunRecord(job="echo", tool="echo-x", args={}, started=now, finished=now, duration_ms=5, ok=True)
    server.store.save(run, keep=5)
    after = json.loads(get(f"{base}/api/stamp")[1])["stamp"]
    assert before != after and after == json.loads(get(f"{base}/api/stamp")[1])["stamp"]
    html = get(base)[1]
    assert f'<main id="main" data-stamp="{after}">' in html, "a page says which runs it was built from"
    assert "fetch('/api/stamp'" in html, "and its script asks for the stamp and refreshes when it differs"


def test_pages_show_the_shed_version_and_a_run_shows_the_versions_that_produced_it() -> None:
    now = datetime(2026, 11, 4, 12, 0)
    html = page("x", "<p>body</p>", now, scheduler=False)
    assert f"v{shed_version()}" in html
    record = RunRecord(
        job="j",
        tool="echo-x",
        args={},
        started=now,
        finished=now,
        duration_ms=5,
        ok=True,
        version="1.4.0",
        tool_version="0.2.0",
    )
    html = run_page("j", "20261104-120000", record, now)
    assert "echo-x</b> v0.2.0" in html and "shed <b>v1.4.0</b>" in html
    old = record.model_copy(update={"version": None, "tool_version": None})  # a record from before versioning
    assert "shed <b>" not in run_page("j", "x", old, now)


class FakeTunnelProcess:
    """Stands in for cloudflared: `emit` writes a line of its output to the tunnel's log file."""

    def __init__(self, args: list[str], log: Path, pid: int = 5100) -> None:
        self.args, self.log, self.pid, self.returncode = args, log, pid, None
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("", encoding="utf-8")
        self.ended = threading.Event()

    def emit(self, line: str) -> None:
        with self.log.open("a", encoding="utf-8") as out:
            out.write(line + "\n")

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.returncode = -15
        self.ended.set()

    kill = terminate

    def wait(self, timeout: float | None = None) -> int:
        self.ended.wait(timeout)
        return self.returncode or 0


def post_form(url: str, **fields: str) -> tuple[int, str]:
    """A form POST the way the dashboard's own page sends it, with the dashboard's Origin."""
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    parts = urllib.parse.urlsplit(url)
    req.add_header("Origin", f"{parts.scheme}://{parts.netloc}")
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(req, timeout=5) as resp:
            return resp.status, resp.headers.get("Location", "")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Location", "")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def test_tunnels_page_adds_starts_shows_the_public_url_and_stops(tmp_path: Path) -> None:
    from shed.tunnels import TunnelManager

    spawned: list[FakeTunnelProcess] = []

    def spawn(args: list[str], log: Path) -> FakeTunnelProcess:
        proc = FakeTunnelProcess(args, log)
        spawned.append(proc)
        return proc

    connections = [1]
    manager = TunnelManager(
        tmp_path / "tunnels.json",
        spawn=spawn,
        binary=lambda: "/opt/homebrew/bin/cloudflared",
        probe=lambda port: connections[0],
        check_every=0.01,
        follow_every=0.005,
    )
    tools = tmp_path / "tools"
    tools.mkdir()
    cron = tmp_path / "cron.toml"
    cron.write_text("")
    srv = UIServer(
        ("127.0.0.1", 0), cron_file=cron, state_dir=tmp_path / "state", tools_dir=tools, tunnels=manager
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = srv.url()
    try:
        status, html = get(f"{base}/tunnels")
        assert status == 200 and 'href="/tunnels"' in html and "No tunnels yet" in html

        assert post_form(f"{base}/tunnels", target="http://localhost:8000", label="dev", start="1") == (
            303,
            "/tunnels",
        )
        assert spawned[0].args[-1] == "http://localhost:8000"
        html = get(f"{base}/tunnels")[1]
        assert "<b>dev</b>" in html and "waiting for cloudflared" in html

        spawned[0].emit("INF |  https://neat-tunnel-example.trycloudflare.com  |")
        wait_for(lambda: '<span class="pill ok">running</span>' in get(f"{base}/tunnels")[1])
        html = get(f"{base}/tunnels")[1]
        assert 'data-copy="https://neat-tunnel-example.trycloudflare.com"' in html
        assert 'href="https://neat-tunnel-example.trycloudflare.com"' in html
        api = json.loads(get(f"{base}/api/tunnels")[1])
        assert api["cloudflared"] == "installed" and api["tunnels"][0]["public_url"].endswith(
            "trycloudflare.com"
        )
        assert api["tunnels"][0]["connections"] == 1
        tunnel_id = api["tunnels"][0]["id"]

        connections[0] = 0
        wait_for(lambda: '<span class="pill fail">unreachable</span>' in get(f"{base}/tunnels")[1])
        html = get(f"{base}/tunnels")[1]
        assert "no Cloudflare connection since" in html and "cloudflared is reconnecting" in html
        assert 'data-copy="https://neat-tunnel-example.trycloudflare.com"' in html
        assert ">stop</button>" in html and ">restart</button>" in html
        assert post_form(f"{base}/tunnels/{api['tunnels'][0]['id']}/restart") == (303, "/tunnels")
        assert len(spawned) == 2 and spawned[0].returncode == -15

        assert post_form(f"{base}/tunnels/{tunnel_id}/stop")[0] == 303
        assert "stopped" in get(f"{base}/tunnels")[1] and spawned[0].returncode == -15

        assert post_form(f"{base}/tunnels", target="example.com")[0] == 303
        assert "http://host:port" in get(f"{base}/tunnels")[1]  # the notice shows once
        assert "http://host:port" not in get(f"{base}/tunnels")[1]

        assert post_form(f"{base}/tunnels/{tunnel_id}/remove")[0] == 303
        assert "No tunnels yet" in get(f"{base}/tunnels")[1]
    finally:
        srv.stop()


def test_a_tunnel_stays_on_when_the_dashboard_stops_and_the_next_dashboard_shows_it(tmp_path: Path) -> None:
    from shed.tunnels import TunnelManager

    spawned: list[FakeTunnelProcess] = []
    commands: dict[int, str] = {}  # the machine's processes, as a dashboard that did not start them sees them

    def spawn(args: list[str], log: Path) -> FakeTunnelProcess:
        proc = FakeTunnelProcess(args, log)
        spawned.append(proc)
        commands[proc.pid] = " ".join(args)
        return proc

    def dashboard() -> UIServer:
        manager = TunnelManager(
            tmp_path / "tunnels.json",
            spawn=spawn,
            binary=lambda: "/opt/homebrew/bin/cloudflared",
            metrics_port=lambda: 20400,
            probe=lambda port: 1,
            check_every=0.01,
            follow_every=0.005,
            command_of=commands.get,
        )
        (tmp_path / "tools").mkdir(exist_ok=True)
        (tmp_path / "cron.toml").write_text("")
        srv = UIServer(
            ("127.0.0.1", 0),
            cron_file=tmp_path / "cron.toml",
            state_dir=tmp_path / "state",
            tools_dir=tmp_path / "tools",
            tunnels=manager,
        )
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv

    first = dashboard()
    post_form(f"{first.url()}/tunnels", target="http://localhost:3333", label="finance", start="1")
    spawned[0].emit("INF |  https://neat-tunnel-example.trycloudflare.com  |")
    wait_for(lambda: '<span class="pill ok">running</span>' in get(f"{first.url()}/tunnels")[1])
    first.stop()
    assert spawned[0].poll() is None, "stopping the dashboard does not stop the tunnel"

    second = dashboard()
    try:
        wait_for(lambda: '<span class="pill ok">running</span>' in get(f"{second.url()}/tunnels")[1])
        html = get(f"{second.url()}/tunnels")[1]
        assert 'data-copy="https://neat-tunnel-example.trycloudflare.com"' in html
        assert "on until you stop them" in html and len(spawned) == 1
    finally:
        second.tunnels.stop_all()
        second.stop()


def test_tunnel_to_the_dashboard_itself_is_flagged_and_install_button_shows_when_missing(
    tmp_path: Path,
) -> None:
    from shed.tunnels import TunnelManager

    manager = TunnelManager(tmp_path / "tunnels.json", spawn=FakeTunnelProcess, binary=lambda: None)
    tools = tmp_path / "tools"
    tools.mkdir()
    cron = tmp_path / "cron.toml"
    cron.write_text("")
    srv = UIServer(
        ("127.0.0.1", 0), cron_file=cron, state_dir=tmp_path / "state", tools_dir=tools, tunnels=manager
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = srv.url()
    try:
        port = srv.server_address[1]
        post_form(f"{base}/tunnels", target=f"http://127.0.0.1:{port}")
        html = get(f"{base}/tunnels")[1]
        assert "this dashboard, no login" in html
        assert ("Install with Homebrew" in html) or ("Homebrew is missing" in html)
    finally:
        srv.stop()


def test_an_unreachable_tunnel_row_says_the_mac_slept_and_shows_cloudflareds_error() -> None:
    from shed.tunnels import TunnelStatus

    at = datetime(2026, 11, 6, 13, 1, 33)
    row = TunnelStatus(
        id="5a4f1bd6",
        target="http://localhost:3333",
        label="finance",
        state="unreachable",
        public_url="https://asia-hammer-packard-awareness.trycloudflare.com",
        since=at,
        connections=0,
        last_error='Register tunnel error from server side error="Unauthorized"',
        slept_from=datetime(2026, 11, 6, 12, 47, 37),
        slept_until=datetime(2026, 11, 6, 13, 1, 27),
        asleep_s=830,
    )

    class Rows:
        def install_state(self) -> str:
            return "installed"

        def install_error(self) -> None:
            return None

        def statuses(self) -> list[TunnelStatus]:
            return [row]

    html = tunnels_page(Rows(), 8765, at)  # type: ignore[arg-type]
    assert "the Mac was asleep for 14 min, between 12:47 and 13:01" in html
    assert "cloudflared: Register tunnel error from server side error=&quot;Unauthorized&quot;" in html
    assert 'action="/tunnels/5a4f1bd6/restart"' in html


PAGE_MODULE = (
    "from pathlib import Path\n"
    "from shed import ToolError\n"
    "TITLE = 'Echo settings'\n"
    "SAVED = Path(__file__).with_name('saved.txt')\n"
    "def page(query):\n"
    "    if query.get('fail'):\n"
    "        raise ToolError('the page could not be built')\n"
    "    saved = SAVED.read_text() if SAVED.exists() else 'nothing'\n"
    "    return '<h1>Echo settings</h1><p>saved: ' + saved + '</p>'\n"
    "def submit(form):\n"
    "    if form.get('value') == 'bad':\n"
    "        raise ToolError('that value is refused')\n"
    "    SAVED.write_text(form.get('value', ''))\n"
    "    return 'saved ' + form.get('value', '')\n"
)
FORWARDED = (
    "Forwarded",
    "X-Forwarded-For",
    "X-Forwarded-Host",
    "X-Forwarded-Proto",
    "X-Real-Ip",
    "True-Client-Ip",
    "Cf-Connecting-Ip",
    "Cf-Ray",
    "Cf-Visitor",
    "Cdn-Loop",
)


def ask(
    url: str, *, data: dict[str, str] | None = None, extra: dict[str, str] | None = None, **headers: str
) -> tuple[int, str, str]:
    """One request with chosen headers: (status, body, Location). A dict as ``data`` makes it a form POST."""
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method="POST" if data is not None else "GET")
    for name, value in {**headers, **(extra or {})}.items():
        req.add_header(name, value)
    try:
        with urllib.request.build_opener(_NoRedirect()).open(req, timeout=5) as resp:
            return resp.status, resp.read().decode(), resp.headers.get("Location", "")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode(), exc.headers.get("Location", "")


@pytest.fixture
def paged(server: UIServer, tmp_path: Path) -> tuple[str, Path]:
    """The dashboard with a settings page beside its scaffolded tool: (base url, the file a save writes)."""
    folder = tmp_path / "tools" / "kit" / "echo-x"
    (folder / "page.py").write_text(PAGE_MODULE)
    server._pages.clear()
    return server.url(), folder / "saved.txt"


def test_a_tool_with_a_page_gets_a_nav_link_and_its_own_route(server: UIServer, tmp_path: Path) -> None:
    base = server.url()
    assert get(f"{base}/page/echo-x")[0] == 404 and get(f"{base}/page/nope")[0] == 404
    (tmp_path / "tools" / "kit" / "echo-x" / "page.py").write_text(PAGE_MODULE)
    server._pages.clear()
    status, body = get(f"{base}/page/echo-x")
    assert status == 200 and "<p>saved: nothing</p>" in body
    assert '<a href="/page/echo-x">Echo settings</a>' in body
    assert '<a href="/page/echo-x">Echo settings</a>' in get(f"{base}/")[1]  # nav link on every page
    assert get(f"{base}/page/nope")[0] == 404


PARENT_PAGE = (
    "TITLE = 'Echo hub'\nTAB = 'Settings'\nSUBTITLE = 'all things echo'\n"
    "def page(query):\n    return '<p>parent body</p>'\n"
    "def submit(form):\n    return 'saved on the parent'\n"
)


def tab_module(title: str, tab_of: str, badge: str = "") -> str:
    """A page.py shown as a tab of `tab_of`'s page; its badge() raises a ToolError when `badge` is "raise"."""
    count = "    raise ToolError('the record is broken')\n" if badge == "raise" else f"    return {badge!r}\n"
    return (
        "from shed import ToolError\n"
        f"TITLE = {title!r}\nTAB_OF = {tab_of!r}\n"
        f"def page(query):\n    return '<p>{title} body</p>'\n"
        f"def submit(form):\n    return 'saved on {title}'\n"
        f"def badge():\n{count}"
    )


def between(text: str, start: str, end: str) -> str:
    """The part of `text` from `start` up to the first `end` after it."""
    begin = text.index(start)
    return text[begin : text.index(end, begin)]


@pytest.fixture
def tabbed(server: UIServer, tmp_path: Path, feature_tree: Tree) -> str:
    """echo-x's page with zeta-x's and alpha-x's as its tabs; alpha-x counts 7 and zeta-x's count fails."""
    tools = tmp_path / "tools"
    feature_tree(tools, "kit", "zeta-x", "alpha-x")
    (tools / "kit" / "echo-x" / "page.py").write_text(PARENT_PAGE)
    (tools / "kit" / "zeta-x" / "page.py").write_text(tab_module("Zeta", "echo-x", badge="raise"))
    (tools / "kit" / "alpha-x" / "page.py").write_text(tab_module("Alpha", "echo-x", badge="7"))
    server._pages.clear()
    return server.url()


def test_pages_that_name_another_in_tab_of_are_its_tabs_under_one_nav_link(tabbed: str) -> None:
    for here, body_text in (("echo-x", "parent body"), ("zeta-x", "Zeta body"), ("alpha-x", "Alpha body")):
        body = get(f"{tabbed}/page/{here}")[1]
        nav = between(body, "<nav>", "</nav>")
        assert '<a href="/page/alpha-x" aria-current="page">Echo hub</a>' in nav
        assert "/page/zeta-x" not in nav and "/page/echo-x" not in nav
        assert "<title>Echo hub - tool-shed</title>" in body
        assert "<h1>Echo hub <small>all things echo</small></h1>" in body
        tabs = between(body, '<div class="tabs"', "</div>")
        assert re.findall(r'href="/page/([a-z-]+)"', tabs) == ["alpha-x", "zeta-x", "echo-x"]
        assert re.findall(r'href="/page/([a-z-]+)" aria-current="page"', tabs) == [here]
        assert f"<p>{body_text}</p>" in body
    assert '>Alpha <span class="badge">7</span></a>' in tabs
    assert ">Zeta</a>" in tabs and ">Settings</a>" in tabs  # a count that fails, and none at all
    assert '<a href="/page/alpha-x">Echo hub</a>' in get(f"{tabbed}/")[1]


def test_a_save_on_a_tab_lands_back_on_that_tab_with_its_notice_once_under_the_tabs(tabbed: str) -> None:
    status, _, location = ask(f"{tabbed}/page/zeta-x", data={"value": "x"}, Origin=tabbed)
    assert (status, location) == (303, "/page/zeta-x")
    first = get(f"{tabbed}/page/zeta-x")[1]
    notice = '<p class="summary">saved on Zeta</p>'
    assert first.index('<div class="tabs"') < first.index(notice) < first.index("<p>Zeta body</p>")
    assert notice not in get(f"{tabbed}/page/zeta-x")[1]


def test_a_tab_whose_page_is_missing_or_switched_off_stands_alone(
    server: UIServer, tmp_path: Path, feature_tree: Tree
) -> None:
    tools = tmp_path / "tools"
    feature_tree(tools, "kit", "lone-x", "half-x")
    feature_tree(tools, "spare", "off-x", starter=False)
    (tools / "kit" / "echo-x" / "page.py").write_text(PAGE_MODULE)
    (tools / "kit" / "lone-x" / "page.py").write_text(tab_module("Lone", "gone-x"))
    (tools / "kit" / "half-x" / "page.py").write_text(tab_module("Half", "off-x"))
    (tools / "spare" / "off-x" / "page.py").write_text(PARENT_PAGE)
    server._pages.clear()
    base = server.url()
    nav = between(get(f"{base}/")[1], "<nav>", "</nav>")
    assert re.findall(r'href="/page/([a-z-]+)"', nav) == ["echo-x", "half-x", "lone-x"]
    for tool, title in (("lone-x", "Lone"), ("half-x", "Half")):
        body = get(f"{base}/page/{tool}")[1]
        assert f"<h1>{title}</h1>" in body and 'class="tabs"' not in body
    plain = get(f"{base}/page/echo-x")[1]  # neither TAB_OF nor TAB: its own h1, nothing added
    assert plain.count("<h1>") == 1 and "<h1>Echo settings</h1>" in plain and 'class="tabs"' not in plain


def test_saving_on_a_tool_page_calls_the_tool_and_shows_its_notice_once(paged: tuple[str, Path]) -> None:
    base, saved = paged
    status, _, location = ask(f"{base}/page/echo-x", data={"value": "hello"}, Origin=base)
    assert (status, location, saved.read_text()) == (303, "/page/echo-x", "hello")
    first = get(f"{base}/page/echo-x")[1]
    assert '<p class="summary">saved hello</p>' in first and "<p>saved: hello</p>" in first
    assert "saved hello</p>" not in get(f"{base}/page/echo-x")[1]


@pytest.mark.parametrize("origin", [None, "http://evil.example", "null", "https://127.0.0.1:1"])
def test_a_save_from_another_site_or_with_no_origin_is_refused(
    paged: tuple[str, Path], server: UIServer, origin: str | None
) -> None:
    base, saved = paged
    headers = {"Origin": origin} if origin else {}
    status, body, _ = ask(f"{base}/page/echo-x", data={"value": "forged"}, extra=headers)
    port = server.server_address[1]
    assert status == 403 and not saved.exists()
    assert (
        "This page changes settings, so it only answers this machine. "
        f"Open it at http://localhost:{port}/page/echo-x." in body
    )


def test_a_request_addressed_to_another_host_or_port_is_refused(
    paged: tuple[str, Path], server: UIServer
) -> None:
    base, saved = paged
    port = server.server_address[1]
    for host in (f"shed.example.com:{port}", "shed.trycloudflare.com", "127.0.0.1:1", "127.0.0.1"):
        assert ask(f"{base}/page/echo-x", Host=host)[0] == 403
        forged = ask(f"{base}/page/echo-x", data={"value": "x"}, Host=host, Origin=f"http://{host}")
        assert forged[0] == 403
    assert not saved.exists()
    assert ask(f"{base}/page/echo-x", Host=f"localhost:{port}")[0] == 200


@pytest.mark.parametrize("origin", [None, "http://evil.example"])
def test_run_now_from_another_site_or_with_no_origin_is_refused_and_runs_nothing(
    server: UIServer, origin: str | None
) -> None:
    base, port = server.url(), server.server_address[1]
    headers = {"Origin": origin} if origin else {}
    status, body, _ = ask(f"{base}/jobs/echo/run", data={}, extra=headers)
    assert status == 403
    why = f"This form starts a job, so it only answers this machine. Open it at http://localhost:{port}/jobs/echo."
    assert why in body
    assert server.store.latest("echo") is None and not server.running  # refused before anything was started


def test_tunnel_forms_through_a_tunnel_or_from_another_site_are_refused(server: UIServer) -> None:
    base = server.url()
    forged = {"target": "http://localhost:22", "start": "1"}
    assert ask(f"{base}/tunnels", data=forged, Origin="http://evil.example")[0] == 403
    assert ask(f"{base}/tunnels", data=forged, Origin=base, extra={"Cf-Ray": "8f00"})[0] == 403
    assert ask(f"{base}/tunnels/install", data={}, extra={})[0] == 403
    assert ask(f"{base}/tunnels/5a4f1bd6/start", data={}, Origin="http://evil.example")[0] == 403
    assert server.tunnels.statuses() == []


def test_pages_holding_run_now_or_tunnel_forms_cannot_be_framed(server: UIServer) -> None:
    base = server.url()
    for path in ("/", "/jobs/echo", "/tunnels"):
        with urllib.request.urlopen(f"{base}{path}", timeout=5) as resp:
            assert resp.headers["X-Frame-Options"] == "DENY", path
            assert resp.headers["Content-Security-Policy"] == "frame-ancestors 'none'", path


@pytest.mark.parametrize("header", FORWARDED)
def test_a_request_that_came_through_a_proxy_or_tunnel_is_refused(
    paged: tuple[str, Path], header: str
) -> None:
    base, saved = paged
    assert ask(f"{base}/page/echo-x", extra={header: "203.0.113.7"})[0] == 403
    assert (
        ask(f"{base}/page/echo-x", data={"value": "x"}, Origin=base, extra={header: "203.0.113.7"})[0] == 403
    )
    assert not saved.exists()


def test_an_oversized_form_is_refused_before_the_tool_sees_it(paged: tuple[str, Path]) -> None:
    base, saved = paged
    status, body, _ = ask(f"{base}/page/echo-x", data={"value": "x" * 70_000}, Origin=base)
    assert status == 413 and "That form is too large." in body
    assert not saved.exists()


def test_a_refused_save_becomes_the_notice_and_a_failing_page_is_the_error_page(
    paged: tuple[str, Path],
) -> None:
    base, saved = paged
    status, _, location = ask(f"{base}/page/echo-x", data={"value": "bad"}, Origin=base)
    assert (status, location) == (303, "/page/echo-x") and not saved.exists()
    assert '<p class="error">that value is refused</p>' in get(f"{base}/page/echo-x")[1]
    status, body = get(f"{base}/page/echo-x?fail=1")
    assert status == 500 and "the page could not be built" in body


def test_only_a_request_from_this_machine_counts_as_local() -> None:
    good = {"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765"}
    assert local_request(good, "127.0.0.1", 8765, post=True)
    assert local_request({"host": "LOCALHOST:8765"}, "::1", 8765, post=False)
    assert local_request({"Host": "[::1]:8765"}, "127.0.0.1", 8765, post=False)
    assert not local_request(good, "192.168.1.20", 8765, post=True)
    assert not local_request(good, "not-an-address", 8765, post=True)
    assert not local_request({"Host": "127.0.0.1:8765"}, "127.0.0.1", 8765, post=True)
    assert not local_request({}, "127.0.0.1", 8765, post=False)
    assert not local_request({**good, "cf-ray": "8f1"}, "127.0.0.1", 8765, post=False)


def test_a_tool_page_cannot_be_shown_inside_another_sites_frame(paged: tuple[str, Path]) -> None:
    base, _ = paged
    seen: list[int] = []
    too_large = urllib.parse.urlencode({"value": "x" * 70_000}).encode()
    for request in (
        urllib.request.Request(f"{base}/page/echo-x"),
        urllib.request.Request(f"{base}/page/echo-x", headers={"Host": "elsewhere.example"}),
        urllib.request.Request(f"{base}/page/echo-x", data=too_large, headers={"Origin": base}),
    ):
        try:
            with urllib.request.urlopen(request, timeout=5) as resp:
                status, headers = resp.status, resp.headers
        except urllib.error.HTTPError as exc:
            status, headers = exc.code, exc.headers
        seen.append(status)
        assert headers["X-Frame-Options"] == "DENY"
        assert headers["Content-Security-Policy"] == "frame-ancestors 'none'"
    assert seen == [200, 403, 413]


def test_a_page_is_not_refreshed_while_a_field_on_it_is_being_typed_in(server: UIServer) -> None:
    script = get(f"{server.url()}/tunnels")[1]
    assert "function typing()" in script and "INPUT|TEXTAREA|SELECT" in script
    assert script.index("if (typing()) return;") < script.index("const r = await fetch(location.pathname")
    # The cursor can enter a field while the page is fetched, so it is checked again once it has arrived.
    again = script.find("if (typing()) return;", script.index("parseFromString(await r.text()"))
    assert again != -1
    assert again < script.index("stamp = d.getElementById('main')")
    assert again < script.index("document.getElementById('main').innerHTML =")


# --- agent-event hooks ---------------------------------------------------------------------------


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0


def coalescer(
    clock: FakeClock, *, settle: float = 2.0, min_gap: float = 10.0
) -> tuple[Coalescer, list[str], list[list[Any]]]:
    """A Coalescer whose clock and timer the test drives: it, the runs it makes, and its pending timers."""
    runs: list[str] = []
    timers: list[list[Any]] = []
    coal = Coalescer(
        runs.append,
        settle=settle,
        min_gap=min_gap,
        clock=lambda: clock.now,
        schedule=lambda delay, fire: timers.append([delay, fire]),
    )
    return coal, runs, timers


def fire(clock: FakeClock, timers: list[list[Any]]) -> None:
    """Advance the clock by the head timer's delay and fire it, as the real timer thread would."""
    delay, run = timers.pop(0)
    clock.now += delay
    run()


def test_a_burst_of_events_settles_into_one_run() -> None:
    clock = FakeClock()
    coal, runs, timers = coalescer(clock)
    coal.event("a")
    coal.event("a")
    coal.event("a")
    assert len(timers) == 1 and timers[0][0] == 2.0  # one run, scheduled at the settle delay
    fire(clock, timers)
    assert runs == ["a"] and timers == []


def test_runs_start_no_closer_than_the_minimum_gap() -> None:
    clock = FakeClock()
    coal, runs, timers = coalescer(clock)
    coal.event("a")
    fire(clock, timers)  # first run, at the settle delay
    coal.event("a")  # a moment later
    assert len(timers) == 1 and timers[0][0] == 10.0  # the next run is a full gap after the last one started
    fire(clock, timers)
    assert runs == ["a", "a"]


def test_an_event_while_a_run_is_pending_is_absorbed_and_one_more_follows() -> None:
    clock = FakeClock()
    coal, runs, timers = coalescer(clock)
    coal.event("a")
    fire(clock, timers)  # run 1
    coal.event("a")  # during the gap: schedules run 2
    coal.event("a")  # while run 2 is pending: absorbed, no extra timer
    assert len(timers) == 1
    fire(clock, timers)
    assert runs == ["a", "a"]  # exactly one more
    assert timers == []


def test_each_job_is_coalesced_on_its_own() -> None:
    clock = FakeClock()
    coal, runs, timers = coalescer(clock)
    coal.event("a")
    coal.event("b")
    assert len(timers) == 2  # one per job, independent
    fire(clock, timers)
    fire(clock, timers)
    assert sorted(runs) == ["a", "b"]


def test_a_later_request_waits_its_delay_keeps_the_gap_and_absorbs_events() -> None:
    clock = FakeClock()
    coal, runs, timers = coalescer(clock)
    coal.later("a", 15.0)
    coal.event("a")  # absorbed: a run is already scheduled
    assert len(timers) == 1 and timers[0][0] == 15.0
    fire(clock, timers)
    coal.later("a", 3.0)  # sooner than the gap allows
    assert len(timers) == 1 and timers[0][0] == 10.0
    fire(clock, timers)
    assert runs == ["a", "a"]


def recheck_tools(tmp_path: Path, body: str, feature_tree: Tree) -> tuple[Path, Path]:
    """A tools tree whose echo tool has a `recheck` with ``body``, and a cron file with two jobs on it."""
    tools = tmp_path / "tools"
    kit = feature_tree(tools, "kit", "echo-x")
    with (kit / "echo-x" / "tool.py").open("a", encoding="utf-8") as file:
        file.write(f"\n\ndef recheck(result):\n    {body}\n")
    cron = tmp_path / "cron.toml"
    cron.write_text(
        '[jobs.again]\ntool = "echo-x"\nevery = "1h"\nargs = { text = "again" }\n'
        '[jobs.settled]\ntool = "echo-x"\nevery = "1h"\nargs = { text = "settled" }\n'
    )
    return tools, cron


def asked_again(
    tmp_path: Path, body: str, feature_tree: Tree
) -> tuple[list[tuple[str, float]], list[RunRecord]]:
    """Run every job once; the follow-up runs the tool's `recheck` asked for, and the records."""
    tools, cron = recheck_tools(tmp_path, body, feature_tree)
    srv = UIServer(("127.0.0.1", 0), cron_file=cron, state_dir=tmp_path / "state", tools_dir=tools)
    try:
        asked: list[tuple[str, float]] = []
        srv.events.later = lambda name, delay: asked.append((name, delay))  # type: ignore[method-assign]
        return asked, srv.run_jobs(force=True)
    finally:
        srv.server_close()


def test_a_tool_can_ask_for_another_run_after_a_result(tmp_path: Path, feature_tree: Tree) -> None:
    asked, records = asked_again(
        tmp_path, 'return 5.0 if result.get("result") == "again" else None', feature_tree
    )
    assert asked == [("again", 5.0)], "the settled result asks for nothing"
    assert all(record.ok for record in records)


def test_a_recheck_that_raises_schedules_nothing_and_keeps_the_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], feature_tree: Tree
) -> None:
    asked, records = asked_again(tmp_path, 'raise ValueError("broken")', feature_tree)
    assert asked == [] and len(records) == 2 and all(record.ok for record in records)
    assert "recheck: echo-x: broken" in capsys.readouterr().err


def test_a_tool_without_a_recheck_is_never_run_again_on_its_own(tmp_path: Path, feature_tree: Tree) -> None:
    tools = feature_tree(tmp_path / "tools", "kit", "echo-x").parent
    cron = tmp_path / "cron.toml"
    cron.write_text('[jobs.echo]\ntool = "echo-x"\nevery = "1h"\nargs = { text = "hi" }\n')
    srv = UIServer(("127.0.0.1", 0), cron_file=cron, state_dir=tmp_path / "state", tools_dir=tools)
    try:
        asked: list[str] = []
        srv.events.later = lambda name, delay: asked.append(name)  # type: ignore[method-assign]
        assert len(srv.run_jobs(force=True)) == 1 and asked == []
    finally:
        srv.server_close()


def events_cron(tmp_path: Path, tools: Path) -> Path:
    """A cron file with two enabled jobs on the echo tool and one disabled, for the routing test."""
    cron = tmp_path / "cron.toml"
    cron.write_text(
        '[jobs.a]\ntool = "echo-x"\nevery = "1h"\nargs = { text = "a" }\n'
        '[jobs.b]\ntool = "echo-x"\nevery = "1h"\nargs = { text = "b" }\n'
        '[jobs.c]\ntool = "echo-x"\nevery = "1h"\nenabled = false\nargs = { text = "c" }\n'
    )
    return cron


def test_on_event_schedules_only_the_enabled_jobs_that_run_the_tool(
    tmp_path: Path, feature_tree: Tree
) -> None:
    tools = feature_tree(tmp_path / "tools", "kit", "echo-x").parent
    srv = UIServer(
        ("127.0.0.1", 0),
        cron_file=events_cron(tmp_path, tools),
        state_dir=tmp_path / "state",
        tools_dir=tools,
    )
    try:
        scheduled: list[str] = []
        srv.events.event = lambda name: scheduled.append(name)  # type: ignore[method-assign]
        srv.on_event("echo-x")
        assert sorted(scheduled) == ["a", "b"]  # both enabled jobs; the disabled one is skipped
        scheduled.clear()
        srv.on_event("not-a-tool")
        assert scheduled == []  # a tool no job runs schedules nothing
    finally:
        srv.server_close()


def post(url: str, body: bytes = b"") -> int:
    req = urllib.request.Request(url, data=body, method="POST")
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status


def test_an_agent_event_through_a_tunnel_or_from_another_site_is_refused(server: UIServer) -> None:
    base, seen = server.url(), []
    server.on_event = lambda tool: seen.append(tool)  # type: ignore[method-assign]
    assert ask(f"{base}/events/echo-x", data={}, extra={"Cf-Ray": "8f00"})[0] == 403
    assert ask(f"{base}/events/echo-x", data={}, Origin="http://evil.example")[0] == 403
    assert seen == []
    assert ask(f"{base}/events/echo-x", data={}, Origin=base)[0] == 204  # the dashboard's own page may post
    assert post(f"{base}/events/echo-x") == 204  # an agent's hook: local, no Origin
    wait_for(lambda: seen == ["echo-x", "echo-x"])  # the 204 goes out before the event is handed on


def test_an_agent_event_is_answered_at_once_and_triggers_a_snapshot(
    tmp_path: Path, feature_tree: Tree
) -> None:
    tools = feature_tree(tmp_path / "tools", "kit", "echo-x").parent
    cron = tmp_path / "cron.toml"
    cron.write_text('[jobs.echo]\ntool = "echo-x"\nevery = "1h"\nargs = { text = "hi" }\n')
    srv = UIServer(
        ("127.0.0.1", 0),
        cron_file=cron,
        state_dir=tmp_path / "state",
        tools_dir=tools,
        event_settle=0,
        event_min_gap=0,
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert post(f"{srv.url()}/events/echo-x", body=b'{"prompt": "a-secret-prompt"}') == 204
        wait_for(lambda: srv.store.latest("echo") is not None)
        assert post(f"{srv.url()}/events/ghost") == 204  # a tool with no job is still answered
    finally:
        srv.stop()
    # nothing from the posted body was written to any run record or state file
    for file in (tmp_path / "state").rglob("*"):
        if file.is_file():
            assert "a-secret-prompt" not in file.read_text(encoding="utf-8", errors="ignore")
