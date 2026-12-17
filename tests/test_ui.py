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
    local_request,
    took,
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


def html_of(base: str, address: str) -> str:
    """What a page shows today: the HTML the server builds for it, as its `/api/ui` answer carries it."""
    status, body = get(f"{base}/api/ui{address}")
    assert status == 200, (address, body)
    answer = json.loads(body)
    return answer.get("head", "") + answer["html"]


def tunnels(base: str) -> list[dict[str, Any]]:
    """The Tunnels page's rows, as its `/api/ui` answer carries them."""
    return json.loads(get(f"{base}/api/ui/tunnels")[1])["data"]["tunnels"]


def state(base: str) -> str | None:
    rows = tunnels(base)
    return rows[0]["state"] if rows else None


def act(base: str, address: str, **fields: str) -> tuple[int, Any]:
    """Post a form the way the app does, to `/api/ui` + address with the dashboard's Origin."""
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(f"{base}/api/ui{address}", data=data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    req.add_header("Origin", base)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def wait_for(check: Callable[[], bool], timeout: float = 5) -> None:
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError("timed out waiting")
        time.sleep(0.05)


def test_dashboard_run_now_and_api(server: UIServer) -> None:
    base = server.url()
    (card,) = json.loads(get(f"{base}/api/ui")[1])["data"]["jobs"]
    assert card["name"] == "echo" and card["latest"] is None  # never run
    status, payload = get(f"{base}/health")
    assert json.loads(payload) == {
        "ok": True,
        "schedule": False,
        "running": [],
        "pid": os.getpid(),
        "version": shed_version(),
    }

    assert act(base, "/jobs/echo/run") == (200, {})
    wait_for(lambda: server.store.latest("echo") is not None)

    page = json.loads(get(f"{base}/api/ui/jobs/echo")[1])["data"]
    assert page["latest"]["result"] == {"result": "HI <B>"} and page["latest"]["text"] == "HI <B>"
    assert page["latest"]["ok"] is True and page["next_due"] and page["runs"] == 1
    status, payload = get(f"{base}/api/jobs/echo/latest")
    latest = json.loads(payload)
    assert latest["ok"] is True and latest["result"] == {"result": "HI <B>"}
    jobs_api = json.loads(get(f"{base}/api/jobs")[1])
    assert jobs_api[0]["name"] == "echo" and jobs_api[0]["runs"] == 1
    assert jobs_api[0]["latest"]["summary"] == "HI <B>"

    stem = server.store.entries("echo")[0][0]
    assert json.loads(get(f"{base}/api/ui/jobs/echo/runs/{stem}")[1])["data"]["id"] == stem
    runs = json.loads(get(f"{base}/api/jobs/echo/runs?limit=5")[1])
    assert runs[0]["id"] == stem and runs[0]["ok"] is True

    assert get(f"{base}/api/ui/jobs/nope")[0] == 404
    assert get(f"{base}/api/ui/jobs/echo/runs/20000101-000000")[0] == 404
    assert get(f"{base}/api/jobs/ghost/latest")[0] == 404
    (tool,) = json.loads(get(f"{base}/api/ui/tools")[1])["data"]["tools"]
    text = next(flag for flag in tool["flags"] if flag["option"] == "--text")
    assert tool["name"] == "echo-x" and text["default"] == "required"
    status, body = get(f"{base}/favicon.svg")
    assert status == 200 and body.startswith("<svg")
    with urllib.request.urlopen(f"{base}/static/inter.woff2", timeout=5) as resp:
        assert resp.status == 200 and resp.headers["Content-Type"] == "font/woff2" and resp.read(4) == b"wOF2"


def test_tools_page_sections_tools_by_feature_with_their_server(tmp_path: Path, feature_tree: Tree) -> None:
    from shed.ui_data import tools_page

    tools = tmp_path / "tools"
    for feature, name in (("lark", "beta-x"), ("kit", "echo-x"), ("database", "gamma-x"), ("git", "alpha-x")):
        feature_tree(tools, feature, name)
    page = tools_page(tools)
    assert [(f["name"], f["server"], [t["name"] for t in f["tools"]]) for f in page["features"]] == [
        ("database", "tool-shed-database", ["gamma-x"]),
        ("git", "tool-shed-git", ["alpha-x"]),
        ("kit", "tool-shed-kit", ["echo-x"]),
        ("lark", "tool-shed-lark", ["beta-x"]),
    ]
    assert [tool["name"] for tool in page["tools"]] == ["alpha-x", "beta-x", "echo-x", "gamma-x"]
    assert page["count"] == 4 and page["switched_off"] == []


def test_tool_view_page(server: UIServer, tmp_path: Path) -> None:
    base = server.url()
    assert get(f"{base}/api/ui/view/echo")[0] == 404 and get(f"{base}/api/ui/view/nope")[0] == 404
    (tmp_path / "tools" / "kit" / "echo-x" / "view.py").write_text(
        "TITLE = 'Echo view'\n"
        "def view(job, runs, now, query):\n"
        '    return f\'<h1>Echo view</h1><p>{job} {len(runs)} runs {query.get("hours", "-")}</p>\'\n'
    )
    server._views.clear()
    act(base, "/jobs/echo/run")
    wait_for(lambda: server.store.latest("echo") is not None and not server.running)
    assert "<p>echo 1 runs 3</p>" in html_of(base, "/view/echo?hours=3")
    assert json.loads(get(f"{base}/api/ui/shell")[1])["views"] == {"echo": "Echo view"}  # a nav link
    assert json.loads(get(f"{base}/api/ui/jobs/echo")[1])["data"]["view"] == "Echo view"
    assert json.loads(get(f"{base}/api/ui")[1])["data"]["jobs"][0]["view"] == "Echo view"


def test_scheduler_runs_due_jobs(server: UIServer) -> None:
    server.start_scheduler()
    wait_for(lambda: server.store.latest("echo") is not None)
    latest = server.store.latest("echo")
    assert latest is not None and latest.ok


def test_plain_strips_markdown_decoration() -> None:
    from shed.ui_data import plain

    assert plain("```\n**QAT:** 3 incidents\n```\n") == "QAT: 3 incidents"


def test_empty_dashboard_explains_how_to_add_a_job(tmp_path: Path) -> None:
    srv = UIServer(
        ("127.0.0.1", 0), cron_file=tmp_path / "none.toml", state_dir=tmp_path / "state", tools_dir=tmp_path
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        page = json.loads(get(f"{srv.url()}/api/ui")[1])["data"]
        assert page["jobs"] == [] and page["sample_config"].startswith("[jobs.repo-status]")
        assert json.loads(get(f"{srv.url()}/api/ui/shell")[1])["strip"]["headline"] == "No jobs yet"
    finally:
        srv.stop()


def test_time_and_scalar_formatting() -> None:
    from shed.ui_data import fmt_scalar

    now = datetime(2026, 10, 27, 12, 0, 0)
    assert ago(now - timedelta(seconds=10), now) == "just now"
    assert ago(now - timedelta(minutes=3), now) == "3 min ago"
    assert ago(now - timedelta(hours=5), now) == "5 h ago"
    assert ago(now - timedelta(days=3), now) == "3 d ago"
    assert (took(850), took(1100), took(125_000)) == ("850 ms", "1.1 s", "2 min 5 s")
    assert (fmt_scalar(None), fmt_scalar(True), fmt_scalar(2.50), fmt_scalar("plain")) == (
        "-",
        "yes",
        "2.5",
        "plain",
    )


def test_the_stamp_changes_when_a_job_records_a_run_and_every_page_carries_it(server: UIServer) -> None:
    base = server.url()
    before = json.loads(get(f"{base}/api/stamp")[1])["stamp"]
    now = datetime(2026, 11, 25, 9, 0, tzinfo=UTC)
    run = RunRecord(job="echo", tool="echo-x", args={}, started=now, finished=now, duration_ms=5, ok=True)
    server.store.save(run, keep=5)
    after = json.loads(get(f"{base}/api/stamp")[1])["stamp"]
    assert before != after and after == json.loads(get(f"{base}/api/stamp")[1])["stamp"]
    assert json.loads(get(f"{base}/api/ui")[1])["stamp"] == after, "a page says which runs it was built from"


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
        assert tunnels(base) == []

        assert act(base, "/tunnels", target="http://localhost:8000", label="dev", start="1") == (200, {})
        assert spawned[0].args[-1] == "http://localhost:8000"
        (row,) = tunnels(base)
        assert row["label"] == "dev" and row["state"] == "starting" and row["public_url"] is None

        spawned[0].emit("INF |  https://neat-tunnel-example.trycloudflare.com  |")
        wait_for(lambda: state(base) == "running")
        assert tunnels(base)[0]["public_url"] == "https://neat-tunnel-example.trycloudflare.com"
        api = json.loads(get(f"{base}/api/tunnels")[1])
        assert api["cloudflared"] == "installed" and api["tunnels"][0]["public_url"].endswith(
            "trycloudflare.com"
        )
        assert api["tunnels"][0]["connections"] == 1
        tunnel_id = api["tunnels"][0]["id"]

        connections[0] = 0
        wait_for(lambda: state(base) == "unreachable")
        (row,) = tunnels(base)
        assert row["public_url"] == "https://neat-tunnel-example.trycloudflare.com" and row["since"] != "-"
        assert act(base, f"/tunnels/{api['tunnels'][0]['id']}/restart") == (200, {})
        assert len(spawned) == 2 and spawned[0].returncode == -15

        assert act(base, f"/tunnels/{tunnel_id}/stop")[0] == 200
        assert state(base) == "stopped" and spawned[0].returncode == -15

        status, answer = act(base, "/tunnels", target="example.com")
        assert status == 400 and "http://host:port" in answer["error"]  # answered, not kept for the page
        assert len(tunnels(base)) == 1  # nothing was added

        assert act(base, f"/tunnels/{tunnel_id}/remove")[0] == 200
        assert tunnels(base) == []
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
    act(first.url(), "/tunnels", target="http://localhost:3333", label="finance", start="1")
    spawned[0].emit("INF |  https://neat-tunnel-example.trycloudflare.com  |")
    wait_for(lambda: state(first.url()) == "running")
    first.stop()
    assert spawned[0].poll() is None, "stopping the dashboard does not stop the tunnel"

    second = dashboard()
    try:
        wait_for(lambda: state(second.url()) == "running")
        assert tunnels(second.url())[0]["public_url"] == "https://neat-tunnel-example.trycloudflare.com"
        assert len(spawned) == 1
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
        act(base, "/tunnels", target=f"http://127.0.0.1:{port}")
        page = json.loads(get(f"{base}/api/ui/tunnels")[1])["data"]
        assert page["tunnels"][0]["self"] is True and page["install"] in ("missing", "no-brew")
    finally:
        srv.stop()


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
    assert get(f"{base}/api/ui/page/echo-x")[0] == 404 and get(f"{base}/api/ui/page/nope")[0] == 404
    (tmp_path / "tools" / "kit" / "echo-x" / "page.py").write_text(PAGE_MODULE)
    server._pages.clear()
    assert "<p>saved: nothing</p>" in html_of(base, "/page/echo-x")
    assert json.loads(get(f"{base}/api/ui/shell")[1])["pages"] == {"echo-x": "Echo settings"}  # a nav link
    assert get(f"{base}/api/ui/page/nope")[0] == 404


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
        answer = json.loads(get(f"{tabbed}/api/ui/page/{here}")[1])
        assert answer["title"] == "Echo hub" and answer["current"] == "alpha-x"  # the nav link to mark
        head = answer["head"]
        assert head.startswith("<h1>Echo hub <small>all things echo</small></h1>")
        tabs = between(head, '<div class="tabs"', "</div>")
        assert re.findall(r'href="/page/([a-z-]+)"', tabs) == ["alpha-x", "zeta-x", "echo-x"]
        assert re.findall(r'href="/page/([a-z-]+)" aria-current="page"', tabs) == [here]
        assert answer["html"] == f"<p>{body_text}</p>"
    assert '>Alpha <span class="badge">7</span></a>' in tabs
    assert ">Zeta</a>" in tabs and ">Settings</a>" in tabs  # a count that fails, and none at all
    assert json.loads(get(f"{tabbed}/api/ui/shell")[1])["pages"] == {"alpha-x": "Echo hub"}


def test_a_save_on_a_tab_answers_that_tabs_notice(tabbed: str) -> None:
    assert act(tabbed, "/page/zeta-x", value="x") == (200, {"notice": "saved on Zeta"})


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
    nav = json.loads(get(f"{base}/api/ui/shell")[1])["pages"]
    assert list(nav) == ["echo-x", "half-x", "lone-x"]
    for tool, title in (("lone-x", "Lone"), ("half-x", "Half")):
        body = html_of(base, f"/page/{tool}")
        assert f"<h1>{title}</h1>" in body and 'class="tabs"' not in body
    plain = html_of(base, "/page/echo-x")  # neither TAB_OF nor TAB: its own h1, nothing added
    assert plain.count("<h1>") == 1 and "<h1>Echo settings</h1>" in plain and 'class="tabs"' not in plain


def test_saving_on_a_tool_page_calls_the_tool_and_answers_its_notice(paged: tuple[str, Path]) -> None:
    base, saved = paged
    assert act(base, "/page/echo-x", value="hello") == (200, {"notice": "saved hello"})
    assert saved.read_text() == "hello" and "<p>saved: hello</p>" in html_of(base, "/page/echo-x")


@pytest.mark.parametrize("origin", [None, "http://evil.example", "null", "https://127.0.0.1:1"])
def test_a_save_from_another_site_or_with_no_origin_is_refused(
    paged: tuple[str, Path], server: UIServer, origin: str | None
) -> None:
    base, saved = paged
    headers = {"Origin": origin} if origin else {}
    status, body, _ = ask(f"{base}/api/ui/page/echo-x", data={"value": "forged"}, extra=headers)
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
        assert ask(f"{base}/api/ui/page/echo-x", Host=host)[0] == 403
        forged = ask(f"{base}/api/ui/page/echo-x", data={"value": "x"}, Host=host, Origin=f"http://{host}")
        assert forged[0] == 403
    assert not saved.exists()
    assert ask(f"{base}/api/ui/page/echo-x", Host=f"localhost:{port}")[0] == 200


@pytest.mark.parametrize("origin", [None, "http://evil.example"])
def test_run_now_from_another_site_or_with_no_origin_is_refused_and_runs_nothing(
    server: UIServer, origin: str | None
) -> None:
    base, port = server.url(), server.server_address[1]
    headers = {"Origin": origin} if origin else {}
    status, body, _ = ask(f"{base}/api/ui/jobs/echo/run", data={}, extra=headers)
    assert status == 403
    why = f"This form starts a job, so it only answers this machine. Open it at http://localhost:{port}/jobs/echo."
    assert why in body
    assert server.store.latest("echo") is None and not server.running  # refused before anything was started


def test_tunnel_forms_through_a_tunnel_or_from_another_site_are_refused(server: UIServer) -> None:
    base = server.url()
    forged = {"target": "http://localhost:22", "start": "1"}
    assert ask(f"{base}/api/ui/tunnels", data=forged, Origin="http://evil.example")[0] == 403
    assert ask(f"{base}/api/ui/tunnels", data=forged, Origin=base, extra={"Cf-Ray": "8f00"})[0] == 403
    assert ask(f"{base}/api/ui/tunnels/install", data={}, extra={})[0] == 403
    assert ask(f"{base}/api/ui/tunnels/5a4f1bd6/start", data={}, Origin="http://evil.example")[0] == 403
    assert server.tunnels.statuses() == []


@pytest.mark.parametrize("header", FORWARDED)
def test_a_request_that_came_through_a_proxy_or_tunnel_is_refused(
    paged: tuple[str, Path], header: str
) -> None:
    base, saved = paged
    assert ask(f"{base}/api/ui/page/echo-x", extra={header: "203.0.113.7"})[0] == 403
    assert (
        ask(f"{base}/api/ui/page/echo-x", data={"value": "x"}, Origin=base, extra={header: "203.0.113.7"})[0]
        == 403
    )
    assert not saved.exists()


def test_an_oversized_form_is_refused_before_the_tool_sees_it(paged: tuple[str, Path]) -> None:
    base, saved = paged
    status, body, _ = ask(f"{base}/api/ui/page/echo-x", data={"value": "x" * 70_000}, Origin=base)
    assert status == 413 and "That form is too large." in body
    assert not saved.exists()


def test_a_refused_save_is_the_error_and_a_failing_page_is_a_500(paged: tuple[str, Path]) -> None:
    base, saved = paged
    assert act(base, "/page/echo-x", value="bad") == (400, {"error": "that value is refused"})
    assert not saved.exists()
    status, body = get(f"{base}/api/ui/page/echo-x?fail=1")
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
