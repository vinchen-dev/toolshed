"""The app's private JSON API under /api/ui, reached over HTTP on a running dashboard."""

from __future__ import annotations

import http.client
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from shed.cron import CRON_FILE, RunRecord
from shed.lib.errors import ToolError
from shed.ui import UIServer
from shed.version import current as shed_version

Tree = Callable[..., Path]  # the feature_tree fixture

TAB_PAGE = (
    "TITLE = 'Echo tab'\nTAB_OF = 'zeta-x'\n"
    "def page(query):\n    return '<p>tab body</p>'\n"
    "def submit(form):\n    return 'saved'\n"
)
PARENT_PAGE = (
    "TITLE = 'Zeta hub'\nTAB = 'Own'\n"
    "def page(query):\n    return '<p>hub body</p>'\n"
    "def submit(form):\n    return 'saved'\n"
)


@pytest.fixture
def server(tmp_path: Path, feature_tree: Tree) -> Iterator[UIServer]:
    """A dashboard with one job (echo, running echo-x) and its Settings page looking at a fake home."""
    tools = feature_tree(tmp_path / "tools", "kit", "echo-x", "zeta-x").parent
    cron = tmp_path / "cron.toml"
    cron.write_text('[jobs.echo]\ntool = "echo-x"\nevery = "1h"\nargs = { text = "hi", upper = true }\n')
    srv = UIServer(
        ("127.0.0.1", 0),
        cron_file=cron,
        state_dir=tmp_path / "state",
        tools_dir=tools,
        home=tmp_path / "home",
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.stop()


NOW = datetime(2026, 12, 17, 9, 30, tzinfo=UTC)
SIMPLE_PAGE = (
    "from shed import ToolError\nTITLE = 'Echo settings'\n"
    "def page(query):\n"
    "    if query.get('fail'):\n        raise ToolError('the page could not be built')\n"
    "    return '<p>settings ' + query.get('q', '-') + '</p>'\n"
    "def submit(form):\n    return 'saved'\n"
)


@pytest.fixture
def frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    """One clock for the server-built pages and the API, and a Settings page with no machine checks to run."""
    from shed import setup_report

    monkeypatch.setattr("shed.cron.local_now", lambda: NOW)
    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: [])


def fetch(url: str, **headers: str) -> tuple[int, Any, dict[str, str]]:
    """GET one address: (status, parsed JSON body, headers)."""
    req = urllib.request.Request(url)
    for name, value in headers.items():
        req.add_header(name.replace("_", "-"), value)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read()), dict(resp.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read()), dict(exc.headers)


def test_the_shell_names_the_version_scheduler_nav_strip_and_stamp(server: UIServer, tmp_path: Path) -> None:
    kit = tmp_path / "tools" / "kit"
    (kit / "echo-x" / "view.py").write_text(
        "TITLE = 'Echo view'\ndef view(job, runs, now, query):\n    return ''\n"
    )
    (kit / "echo-x" / "page.py").write_text(TAB_PAGE)
    (kit / "zeta-x" / "page.py").write_text(PARENT_PAGE)

    status, shell, _ = fetch(f"{server.url()}/api/ui/shell")

    assert status == 200
    assert shell["version"] == shed_version() and shell["scheduler"] is False
    assert shell["views"] == {"echo": "Echo view"}
    assert shell["pages"] == {"echo-x": "Zeta hub"}  # the hub's one link, to its first tab
    assert shell["strip"]["state"] == "off" and shell["strip"]["headline"] == "1 of 1 not run yet"
    assert shell["stamp"] == server.store.stamp() and isinstance(shell["build"], str)


def test_an_unreadable_cron_file_leaves_the_shell_without_views_and_strip(server: UIServer) -> None:
    server.cron_file.write_text("[jobs.echo\n")

    status, shell, _ = fetch(f"{server.url()}/api/ui/shell")

    assert status == 200 and shell["views"] == {} and shell["strip"] is None


def test_every_page_has_its_server_built_body_as_an_embedded_answer(
    server: UIServer, tmp_path: Path, frozen: None
) -> None:
    kit = tmp_path / "tools" / "kit"
    (kit / "echo-x" / "view.py").write_text(
        "TITLE = 'Echo view'\ndef view(job, runs, now, query):\n"
        '    return f\'<p>{job} {len(runs)} runs {query.get("hours", "-")}</p>\'\n'
    )
    (kit / "echo-x" / "page.py").write_text(SIMPLE_PAGE)
    server.run_jobs(force=True, only=["echo"])
    base = server.url()

    for address, title, shown in (
        ("/view/echo?hours=3", "Echo view", "<p>echo 1 runs 3</p>"),
        ("/page/echo-x?q=x", "Echo settings", "<p>settings x</p>"),
    ):
        status, answer, _ = fetch(f"{base}/api/ui{address}")
        assert status == 200 and answer["kind"] == "html" and shown in answer["html"], address
        assert answer["title"] == title and answer["stamp"] == server.store.stamp(), address
        assert answer["refresh_s"] == 30, address


def test_the_settings_answer_carries_its_own_strip_and_a_tab_page_its_head_and_nav_link(
    server: UIServer, tmp_path: Path, frozen: None
) -> None:
    kit = tmp_path / "tools" / "kit"
    (kit / "echo-x" / "page.py").write_text(TAB_PAGE)
    (kit / "zeta-x" / "page.py").write_text(PARENT_PAGE)
    base = server.url()

    setup = fetch(f"{base}/api/ui/settings/machine")[1]
    tab = fetch(f"{base}/api/ui/page/echo-x")[1]

    assert setup["strip"]["headline"] == "Everything is set up" and setup["strip"]["state"] == "ok"
    assert tab["head"].startswith("<h1>Zeta hub</h1>") and 'aria-current="page">Echo tab' in tab["head"]
    assert tab["html"] == "<p>tab body</p>" and tab["current"] == "echo-x" and tab["title"] == "Zeta hub"


def test_a_running_job_or_a_starting_tunnel_asks_for_the_three_second_refresh(
    server: UIServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = server.url()
    server.running.add("echo")
    monkeypatch.setattr(server.tunnels, "install_state", lambda: "installing")

    assert [fetch(f"{base}/api/ui{a}")[1]["refresh_s"] for a in ("/", "/jobs/echo", "/tunnels")] == [3, 3, 3]
    assert fetch(f"{base}/api/ui/tools")[1]["refresh_s"] == 30


def test_an_address_that_names_nothing_is_a_json_not_found_with_todays_words(
    server: UIServer, tmp_path: Path, frozen: None
) -> None:
    base = f"{server.url()}/api/ui"
    assert fetch(f"{base}/jobs/nope")[:2] == (404, {"error": "job nope"})
    assert fetch(f"{base}/jobs/echo/runs/20000101-000000")[:2] == (
        404,
        {"error": "run 20000101-000000 of echo"},
    )
    assert fetch(f"{base}/view/echo")[:2] == (404, {"error": "echo-x has no dashboard page"})
    assert fetch(f"{base}/page/echo-x")[:2] == (404, {"error": "echo-x has no page"})
    assert fetch(f"{base}/bogus/address")[:2] == (404, {"error": "/bogus/address"})


def test_a_switched_off_features_view_or_page_says_how_to_switch_it_on(
    server: UIServer, tmp_path: Path, features_list: Path
) -> None:
    kit = tmp_path / "tools" / "kit" / "echo-x"
    (kit / "view.py").write_text("TITLE = 'Echo view'\ndef view(job, runs, now, query):\n    return ''\n")
    (kit / "page.py").write_text(SIMPLE_PAGE)
    features_list.write_text("on = []\n")
    off = (
        "echo-x is in the kit feature, which is off on this machine. "
        "Switch it on with `shed features on kit`."
    )

    assert fetch(f"{server.url()}/api/ui/view/echo")[:2] == (404, {"error": off})
    assert fetch(f"{server.url()}/api/ui/page/echo-x")[:2] == (404, {"error": off})


def test_a_page_that_fails_to_build_answers_500_with_its_error(server: UIServer, tmp_path: Path) -> None:
    (tmp_path / "tools" / "kit" / "echo-x" / "page.py").write_text(SIMPLE_PAGE)

    assert fetch(f"{server.url()}/api/ui/page/echo-x?fail=1")[:2] == (
        500,
        {"error": "the page could not be built"},
    )


FORWARDED = ("Forwarded", "X-Forwarded-For", "X-Real-Ip", "Cf-Connecting-Ip", "Cf-Ray", "Cdn-Loop")


@pytest.mark.parametrize("address", ["/settings/machine", "/page/echo-x"])
def test_settings_and_tool_pages_answer_this_machine_only(
    server: UIServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    from shed import setup_report

    built: list[str] = []
    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: built.append("setup") or [])
    (tmp_path / "tools" / "kit" / "echo-x" / "page.py").write_text(
        SIMPLE_PAGE.replace("def page(query):\n", "def page(query):\n    raise AssertionError('built')\n")
    )
    port = server.server_address[1]
    what = (
        "This page shows how this machine is set up"
        if address.startswith("/settings")
        else "This page changes settings"
    )
    refused = {
        "error": f"{what}, so it only answers this machine. Open it at http://localhost:{port}{address}.",
        "local_url": f"http://localhost:{port}{address}",
    }
    url = f"{server.url()}/api/ui{address}"

    for header in FORWARDED:
        assert fetch(url, **{header: "203.0.113.9"})[:2] == (403, refused), header
    assert fetch(url, Host=f"evil.example:{port}")[:2] == (403, refused)
    assert fetch(url, Host="localhost:1")[:2] == (403, refused)
    assert built == []


RECORD_KEYS = {
    "job",
    "tool",
    "args",
    "started",
    "finished",
    "duration_ms",
    "ok",
    "error",
    "summary",
    "rendered",
    "result",
    "log",
    "version",
    "tool_version",
}
SUMMARY_KEYS = {"started", "duration_ms", "ok", "error", "summary"}


def test_the_documented_api_keeps_its_shapes(server: UIServer) -> None:
    """`shed start` reads /health and /api/tunnels, and the README documents the rest."""
    server.run_jobs(force=True, only=["echo"])
    stem = server.store.entries("echo")[0][0]
    base = server.url()

    assert set(fetch(f"{base}/health")[1]) == {"ok", "schedule", "running", "pid", "version"}
    assert set(fetch(f"{base}/api/stamp")[1]) == {"stamp"}
    (job,) = fetch(f"{base}/api/jobs")[1]
    assert set(job) == {
        "name",
        "tool",
        "every",
        "enabled",
        "off_feature",
        "running",
        "next_due",
        "runs",
        "latest",
    }
    assert set(job["latest"]) == SUMMARY_KEYS
    assert set(fetch(f"{base}/api/jobs/echo/latest")[1]) == RECORD_KEYS
    (run,) = fetch(f"{base}/api/jobs/echo/runs")[1]
    assert set(run) == {"id", *SUMMARY_KEYS}
    assert set(fetch(f"{base}/api/jobs/echo/runs/{stem}")[1]) == RECORD_KEYS
    assert {frozenset(tool) for tool in fetch(f"{base}/api/tools")[1]} == {
        frozenset({"name", "description", "input"})
    }
    assert set(fetch(f"{base}/api/tunnels")[1]) == {"cloudflared", "tunnels"}
    assert fetch(f"{base}/api/jobs/ghost/latest")[:2] == (404, {"error": "no runs"})


# --- actions: POST /api/ui + the address a form posted to --------------------------------------------


def send(
    server: UIServer,
    address: str,
    data: dict[str, Any] | None = None,
    *,
    origin: str | None = "",
    **headers: str,
) -> tuple[int, Any]:
    """POST a form to `/api/ui` + address the way the app does, with the dashboard's own Origin unless given.

    `origin=None` sends no Origin; a `Content-Length` keyword overrides the real length."""
    host, port = server.server_address[0], server.server_address[1]
    body = urllib.parse.urlencode(data or {}, doseq=True).encode()
    sent = {"Content-Type": "application/x-www-form-urlencoded", "Content-Length": str(len(body))}
    if origin is not None:
        sent["Origin"] = origin or f"http://{host}:{port}"
    sent.update({name.replace("_", "-"): value for name, value in headers.items()})
    conn = http.client.HTTPConnection(str(host), int(port), timeout=5)
    try:
        conn.putrequest("POST", f"/api/ui{address}")
        for name, value in sent.items():
            conn.putheader(name, value)
        conn.endheaders(body)
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read() or b"null")
    finally:
        conn.close()


@pytest.fixture
def watched(
    server: UIServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, features_list: Path
) -> list[str]:
    """What the actions did: a run started, Terminal opened for setup or uninstall, a page saved."""
    from shed import setup_button

    did: list[str] = []
    monkeypatch.setattr(server, "run_async", lambda name: did.append(f"run {name}"))
    monkeypatch.setattr(setup_button, "run_setup", lambda *a: did.append("setup") or "Opened Terminal.")
    monkeypatch.setattr(
        setup_button, "run_uninstall", lambda *a: did.append("uninstall") or "Opened Terminal."
    )
    (tmp_path / "tools" / "kit" / "echo-x" / "page.py").write_text(
        "from shed import ToolError\nTITLE = 'Echo settings'\n"
        "def page(query):\n    return ''\n"
        "def submit(form):\n"
        "    if form.get('value') == 'bad':\n        raise ToolError('that value is refused')\n"
        f"    open({str(tmp_path / 'saved.txt')!r}, 'w').write(form.get('value', ''))\n"
        "    return 'saved ' + form.get('value', '')\n"
    )
    features_list.write_text('on = ["kit"]\n')
    return did


ACTIONS = (
    ("/jobs/echo/run", {}, "/jobs/echo", "This form starts a job"),
    ("/tunnels", {"target": "http://localhost:8000"}, "/tunnels", "This form controls tunnels"),
    ("/tunnels/install", {}, "/tunnels", "This form controls tunnels"),
    ("/tunnels/0a1b2c3d/start", {}, "/tunnels", "This form controls tunnels"),
    ("/setup/run", {}, "/settings/machine", "This button sets up this machine"),
    (
        "/setup/feature",
        {"name": "kit", "state": "off"},
        "/settings/features",
        "This switch changes what this machine runs",
    ),
    (
        "/setup/uninstall",
        {"name": "kit", "remove": "skills"},
        "/settings/features",
        "This button uninstalls a feature",
    ),
    ("/page/echo-x", {"value": "x"}, "/page/echo-x", "This page changes settings"),
)


def nothing_done(server: UIServer, did: list[str], features_list: Path, tmp_path: Path) -> bool:
    return (
        did == []
        and server.tunnels.statuses() == []
        and features_list.read_text() == 'on = ["kit"]\n'
        and not (tmp_path / "saved.txt").exists()
    )


@pytest.mark.parametrize(("address", "form", "back", "what"), ACTIONS)
def test_an_action_from_another_site_a_tunnel_or_another_host_is_refused_and_does_nothing(
    server: UIServer,
    watched: list[str],
    features_list: Path,
    tmp_path: Path,
    address: str,
    form: dict[str, str],
    back: str,
    what: str,
) -> None:
    port = server.server_address[1]
    refused = {
        "error": f"{what}, so it only answers this machine. Open it at http://localhost:{port}{back}.",
        "local_url": f"http://localhost:{port}{back}",
    }

    assert send(server, address, form, origin="https://evil.example") == (403, refused)
    assert send(server, address, form, origin=None) == (403, refused)
    assert send(server, address, form, X_Forwarded_For="203.0.113.9") == (403, refused)
    assert send(server, address, form, Host=f"evil.example:{port}", origin=f"http://evil.example:{port}") == (
        403,
        refused,
    )
    assert nothing_done(server, watched, features_list, tmp_path)


@pytest.mark.parametrize(("address", "form", "back", "what"), ACTIONS)
def test_an_oversized_or_unmeasured_action_is_refused_before_it_is_read(
    server: UIServer,
    watched: list[str],
    features_list: Path,
    tmp_path: Path,
    address: str,
    form: dict[str, str],
    back: str,
    what: str,
) -> None:
    too_large = (413, {"error": "That form is too large."})

    assert send(server, address, {**form, "pad": "x" * (64 * 1024)}) == too_large
    assert send(server, address, form, Content_Length="lots") == too_large
    assert nothing_done(server, watched, features_list, tmp_path)


def test_run_now_starts_the_job_and_a_switched_off_one_leaves_its_notice_on_the_job_page(
    server: UIServer, watched: list[str], features_list: Path
) -> None:
    assert send(server, "/jobs/echo/run") == (200, {})
    assert watched == ["run echo"]

    features_list.write_text("on = []\n")
    assert send(server, "/jobs/echo/run") == (200, {})
    assert watched == ["run echo"]
    assert "Switch it on with `shed features on kit`." in server.notices["echo"]
    assert send(server, "/jobs/ghost/run") == (404, {"error": "job ghost"})


def test_tunnel_actions_answer_json_and_their_failures_are_errors(
    server: UIServer, watched: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_brew() -> None:
        raise RuntimeError("Homebrew is not installed")

    monkeypatch.setattr(server.tunnels, "install", no_brew)

    assert send(server, "/tunnels", {"target": "http://localhost:8000", "label": "dev"}) == (200, {})
    assert [t.target for t in server.tunnels.statuses()] == ["http://localhost:8000"]
    assert send(server, "/tunnels/0a1b2c3d/start") == (400, {"error": "no tunnel '0a1b2c3d'"})
    assert send(server, "/tunnels/install") == (400, {"error": "Homebrew is not installed"})
    status, answer = send(server, "/tunnels", {"target": "not a url"})
    assert status == 400 and answer["error"]


def test_the_setup_actions_answer_their_notice_location_or_error(
    server: UIServer, watched: list[str], features_list: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from shed import setup_button

    assert send(server, "/setup/run") == (200, {"notice": "Opened Terminal."})
    assert send(server, "/setup/uninstall", {"name": "kit"}) == (
        200,
        {"notice": "Nothing was ticked, so nothing was removed."},
    )
    assert send(server, "/setup/uninstall", {"name": "kit", "remove": ["skills"]}) == (
        200,
        {"notice": "Opened Terminal."},
    )
    assert watched == ["setup", "uninstall"]

    monkeypatch.setattr("shed.uninstall.installed", lambda feature, machine: ["a skill"])
    assert send(server, "/setup/feature", {"name": "kit", "state": "off"}) == (
        200,
        {"location": "/settings/features?uninstall=kit"},
    )
    monkeypatch.setattr("shed.uninstall.installed", lambda feature, machine: [])
    assert send(server, "/setup/feature", {"name": "kit", "state": "on"}) == (200, {})
    assert features_list.read_text().splitlines()[-1] == 'on = ["kit"]'

    def broken(*args: object) -> str:
        raise ToolError("Terminal could not be opened")

    monkeypatch.setattr(setup_button, "run_setup", broken)
    assert send(server, "/setup/run") == (400, {"error": "Terminal could not be opened"})


@pytest.mark.parametrize(
    ("address", "form", "error"),
    [
        ("/setup/feature", {"name": "kit"}, 'Unknown state "" (on or off)'),
        ("/setup/feature", {"name": "kit", "state": "maybe"}, 'Unknown state "maybe" (on or off)'),
        ("/setup/feature", {"name": "ghost", "state": "on"}, 'Unknown feature "ghost" (features: kit)'),
        (
            "/setup/uninstall",
            {"name": "ghost", "remove": "skills"},
            'Unknown feature "ghost" (features: kit)',
        ),
        ("/setup/uninstall", {"name": "kit", "remove": "$set"}, 'Unknown piece "$set"'),
    ],
)
def test_bad_setup_input_is_refused_with_its_reason_and_changes_nothing(
    server: UIServer,
    watched: list[str],
    features_list: Path,
    tmp_path: Path,
    address: str,
    form: dict[str, str],
    error: str,
) -> None:
    status, answer = send(server, address, form)

    assert status == 400 and answer["error"].startswith(error)
    assert nothing_done(server, watched, features_list, tmp_path)


def test_a_tool_page_save_answers_the_tools_notice_or_its_refusal(
    server: UIServer, watched: list[str], tmp_path: Path, features_list: Path
) -> None:
    assert send(server, "/page/echo-x", {"value": "x"}) == (200, {"notice": "saved x"})
    assert (tmp_path / "saved.txt").read_text() == "x"
    assert send(server, "/page/echo-x", {"value": "bad"}) == (400, {"error": "that value is refused"})
    assert send(server, "/page/zeta-x", {"value": "x"}) == (404, {"error": "zeta-x has no page"})
    assert send(server, "/page/echo-x/extra") == (404, {"error": "/page/echo-x/extra"})
    features_list.write_text("on = []\n")
    status, answer = send(server, "/page/echo-x", {"value": "y"})
    assert status == 404 and "shed features on kit" in answer["error"]
    assert (tmp_path / "saved.txt").read_text() == "x"


# --- pages the app draws itself: their answers are data -------------------------------------------


def test_the_jobs_page_is_each_jobs_state_with_its_view_and_the_runs_of_jobs_gone(
    server: UIServer, tmp_path: Path, features_list: Path
) -> None:
    (tmp_path / "tools" / "kit" / "echo-x" / "view.py").write_text(
        "TITLE = 'Echo view'\ndef view(job, runs, now, query):\n    return ''\n"
    )
    server.run_jobs(force=True, only=["echo"])
    gone = RunRecord(job="old", tool="x", args={}, started=NOW, finished=NOW, duration_ms=1, ok=True)
    server.store.save(gone, keep=5)
    server.running.add("echo")

    status, answer, _ = fetch(f"{server.url()}/api/ui")

    assert (
        status == 200 and answer["kind"] == "data" and answer["title"] == "jobs" and answer["refresh_s"] == 3
    )
    page = answer["data"]
    (job,) = page["jobs"]
    assert {k: job[k] for k in ("name", "tool", "every", "enabled", "running", "off_feature", "view")} == {
        "name": "echo",
        "tool": "echo-x",
        "every": "1h",
        "enabled": True,
        "running": True,
        "off_feature": None,
        "view": "Echo view",
    }
    assert job["latest"]["ok"] is True and job["latest"]["summary"] == "HI"
    assert job["next_due"] is not None and job["latest"]["duration_ms"] >= 0
    assert page["orphans"] == ["old"] and "sample_config" not in page

    features_list.write_text("on = []\n")
    (job,) = fetch(f"{server.url()}/api/ui")[1]["data"]["jobs"]
    assert job["off_feature"] == "kit" and job["view"] is None


def test_with_no_jobs_the_jobs_page_names_the_cron_file_and_a_sample(server: UIServer) -> None:
    server.cron_file.write_text("")

    page = fetch(f"{server.url()}/api/ui")[1]["data"]

    assert page["jobs"] == [] and page["cron_file"] == str(server.cron_file)
    assert page["sample_config"].startswith("[jobs.repo-status]\ntool = ")


def test_a_jobs_page_is_its_settings_latest_result_and_history(server: UIServer, tmp_path: Path) -> None:
    (tmp_path / "tools" / "kit" / "echo-x" / "view.py").write_text(
        "TITLE = 'Echo view'\ndef view(job, runs, now, query):\n    return ''\n"
    )
    server.run_jobs(force=True, only=["echo"])
    server.notices["echo"] = "a tick held the lock"

    status, answer, _ = fetch(f"{server.url()}/api/ui/jobs/echo")

    assert status == 200 and answer["kind"] == "data" and answer["title"] == "echo"
    page = answer["data"]
    assert page["job"] == {
        "name": "echo",
        "tool": "echo-x",
        "every": "1h",
        "keep": page["job"]["keep"],
        "cwd": "~",
        "enabled": True,
        "args": {"text": "hi", "upper": True},
    }
    assert (
        page["running"] is False and page["notice"] == "a tick held the lock" and page["view"] == "Echo view"
    )
    assert page["off_feature"] is None and page["runs"] == 1 and page["next_due"] is not None
    latest = page["latest"]
    assert latest["ok"] is True and latest["result"] == {"result": "HI"} and latest["text"] == "HI"
    assert latest["json"] == '{\n  "result": "HI"\n}'
    (run,) = page["history"]
    assert set(run) == {"id", "started", "duration_ms", "ok", "error", "summary"} and run["summary"] == "HI"
    assert page["cron_file"] == str(CRON_FILE)


def test_a_runs_page_is_its_record_with_its_text_and_json(server: UIServer) -> None:
    fenced = RunRecord(
        job="echo",
        tool="echo-x",
        args={"text": "hi"},
        started=NOW,
        finished=NOW,
        duration_ms=5,
        ok=False,
        error="it broke",
        rendered="```\n**QAT:** 3\n```\n",
        result=[1, 2],
        log=["one", "two"],
        version="1.4.0",
        tool_version="0.2.0",
    )
    server.store.save(fenced, keep=5)
    stem = server.store.entries("echo")[0][0]

    status, answer, _ = fetch(f"{server.url()}/api/ui/jobs/echo/runs/{stem}")

    assert status == 200 and answer["kind"] == "data" and answer["title"] == f"echo {stem}"
    page = answer["data"]
    assert page["job"] == "echo" and page["id"] == stem
    record = page["record"]
    assert (
        record["error"] == "it broke"
        and record["log"] == ["one", "two"]
        and record["tool_version"] == "0.2.0"
    )
    assert record["text"] == "QAT: 3" and record["json"] == "[\n  1,\n  2\n]"


def test_the_tools_page_is_each_features_tools_with_their_flags_and_examples(server: UIServer) -> None:
    status, answer, _ = fetch(f"{server.url()}/api/ui/tools")

    assert status == 200 and answer["kind"] == "data" and answer["title"] == "tools"
    page = answer["data"]
    assert page["count"] == 2 and page["switched_off"] == []
    (feature,) = page["features"]
    assert feature["name"] == "kit" and feature["server"] == "tool-shed-kit"
    summary = feature["tools"][0]
    assert [t["name"] for t in feature["tools"]] == ["echo-x", "zeta-x"]
    assert summary["summary"] and "." not in summary["summary"][:-1]
    tool = page["tools"][0]
    assert tool["name"] == "echo-x" and tool["examples"] and summary["example"] == tool["examples"][0]
    flags = {flag["option"]: flag for flag in tool["flags"]}
    assert flags["--text"]["default"] == "required" and flags["--text"]["kind"]
    assert flags["--upper"]["default"] == "no" and set(flags["--upper"]) == {
        "option",
        "kind",
        "default",
        "description",
        "choices",
    }


def test_the_tunnels_page_is_each_tunnel_with_its_times_said_as_the_page_says_them() -> None:
    from shed.tunnels import TunnelStatus
    from shed.ui_data import tunnels_page

    at = datetime(2026, 11, 6, 13, 1, 33)
    asleep = TunnelStatus(
        id="5a4f1bd6",
        target="http://localhost:8765",
        label="finance",
        state="unreachable",
        public_url="https://asia-hammer.trycloudflare.com",
        since=at,
        connections=0,
        last_error='Register tunnel error from server side error="Unauthorized"',
        slept_from=datetime(2026, 11, 6, 12, 47, 37),
        slept_until=datetime(2026, 11, 6, 13, 1, 27),
        asleep_s=830,
    )
    quiet = TunnelStatus(id="0b1c", target="http://localhost:3000", label=None, state="running", since=at)

    class Rows:
        def install_state(self) -> str:
            return "failed"

        def install_error(self) -> str:
            return "brew exited 1"

        def statuses(self) -> list[TunnelStatus]:
            return [asleep, quiet]

    page = tunnels_page(Rows(), 8765)  # type: ignore[arg-type]  # Rows answers what the page reads

    assert page["install"] == "failed" and page["install_error"] == "brew exited 1"
    first, second = page["tunnels"]
    assert first["self"] is True and second["self"] is False
    assert first["since"] == "2026-11-06 13:01:33" and first["slept"] == {
        "for": "14 min",
        "from": "12:47",
        "until": "13:01",
    }
    assert first["last_error"] == 'Register tunnel error from server side error="Unauthorized"'
    assert second["slept"] is None and second["health_unknown"] is True and second["label"] is None


def test_the_setup_tab_is_its_sections_feature_switches_strip_and_uninstall_pop_up(
    server: UIServer, tmp_path: Path, features_list: Path, monkeypatch: pytest.MonkeyPatch, feature_tree: Tree
) -> None:
    from shed import SetupRow, SetupSection, setup_report

    tools = tmp_path / "tools"
    feature_tree(tools, "sls", "sls-x", starter=False)
    feature_tree(tools, "lark", "lark-x", starter=False, needs=["sls"])
    feature_tree(tools, "late", "late-x", starter=False)
    features_list.write_text('on = ["kit", "lark"]\n')
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    late = {"command": "shed", "args": ["mcp", "--group", "late"]}
    (home / ".claude.json").write_text(json.dumps({"mcpServers": {"tool-shed-late": late}}))
    rows = [SetupRow("Global shed", "missing", "missing", {"detail": "run `shed update`"}, "shed update")]
    monkeypatch.setattr(
        setup_report, "setup_sections", lambda machine: [SetupSection("Shed", "a `note`", ("detail",), rows)]
    )

    status, answer, _ = fetch(f"{server.url()}/api/ui/settings/features?uninstall=late")

    assert status == 200 and answer["kind"] == "data" and answer["title"] == "settings"
    assert answer["strip"]["state"] == "fail" and answer["strip"]["headline"] == "1 thing is missing"
    assert answer["strip"]["stats"][0] == "4 of 5 checks pass" and answer["strip"]["stats"][1].startswith(
        "checked "
    )
    page = answer["data"]
    (section,) = fetch(f"{server.url()}/api/ui/settings/machine")[1]["data"]["sections"]
    assert section["title"] == "Shed" and section["note"] == "a `note`" and section["columns"] == ["detail"]
    assert section["rows"] == [
        {
            "name": "Global shed",
            "state": "missing",
            "label": "missing",
            "cells": {"detail": "run `shed update`"},
            "fix": "shed update",
        }
    ]
    features = {row["name"]: row for row in page["features"]["rows"]}
    assert page["features"]["on"] == 3 and sorted(features) == ["kit", "lark", "late", "sls"]
    assert features["sls"]["locked"] is True and features["sls"]["hints"][0] == "needed by lark"
    assert features["late"]["on"] is False and features["late"]["fix"] == "shed features on late"
    assert "still installed: MCP server · `shed features uninstall late`" in features["late"]["hints"]
    assert features["kit"]["fix"] == "" and features["kit"]["needs"] == []
    assert page["popup"]["name"] == "late"
    assert page["popup"]["boxes"] == [
        {
            "kind": "mcp",
            "label": "MCP server tool-shed-late",
            "detail": "its registration in Claude Code",
            "checked": True,
        }
    ]
    assert fetch(f"{server.url()}/api/ui/settings/features")[1]["data"]["popup"] is None


def test_an_action_whose_jobs_cannot_be_read_answers_its_error_as_json(server: UIServer) -> None:
    server.cron_file.write_text("[jobs.echo\n")

    status, answer = send(server, "/jobs/echo/run")

    assert status == 500 and "cron" in answer["error"].lower()
