"""The app's page answers over HTTP: their common fields, their refresh cadence and their embedded bodies."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from shed.tunnels import TunnelStatus
from shed.ui import UIServer

Tree = Callable[..., Path]  # the feature_tree fixture
NOW = datetime(2026, 12, 17, 9, 30, tzinfo=UTC)
VIEW = (
    "TITLE = 'Echo view'\ndef view(job, runs, now, query):\n"
    '    return f\'<p>{job} {len(runs)} runs at {now:%H:%M} window {query.get("hours", "-")}</p>\'\n'
)
TAB_PAGE = (
    "TITLE = 'Echo tab'\nTAB_OF = 'zeta-x'\n"
    "def page(query):\n    return '<p>tab ' + query.get('q', '-') + '</p>'\n"
    "def submit(form):\n    return 'saved'\n"
)
HUB_PAGE = (
    "TITLE = 'Zeta hub'\nTAB = 'Own'\n"
    "def page(query):\n    return '<p>hub</p>'\n"
    "def submit(form):\n    return 'saved'\n"
)


@pytest.fixture
def server(tmp_path: Path, feature_tree: Tree, monkeypatch: pytest.MonkeyPatch) -> Iterator[UIServer]:
    """A dashboard with one job (echo), a view, a tab page and a hub, on one frozen clock."""
    from shed import setup_report

    monkeypatch.setattr("shed.cron.local_now", lambda: NOW)
    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: [])
    tools = feature_tree(tmp_path / "tools", "kit", "echo-x", "zeta-x").parent
    kit = tools / "kit"
    (kit / "echo-x" / "view.py").write_text(VIEW)
    (kit / "echo-x" / "page.py").write_text(TAB_PAGE)
    (kit / "zeta-x" / "page.py").write_text(HUB_PAGE)
    cron = tmp_path / "cron.toml"
    cron.write_text('[jobs.echo]\ntool = "echo-x"\nevery = "1h"\nargs = { text = "hi" }\n')
    srv = UIServer(
        ("127.0.0.1", 0),
        cron_file=cron,
        state_dir=tmp_path / "state",
        tools_dir=tools,
        home=tmp_path / "home",
    )
    monkeypatch.setattr(srv.tunnels, "install_state", lambda: "installed")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.stop()


def fetch(url: str) -> tuple[int, Any]:
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_every_page_answer_has_a_title_a_stamp_a_kind_and_the_idle_thirty_second_refresh(
    server: UIServer,
) -> None:
    server.run_jobs(force=True, only=["echo"])
    stem = server.store.entries("echo")[0][0]
    base = f"{server.url()}/api/ui"

    for address, kind in (
        ("/", "data"),
        ("/tools", "data"),
        ("/tunnels", "data"),
        ("/settings", "data"),
        ("/settings/features", "data"),
        ("/jobs/echo", "data"),
        (f"/jobs/echo/runs/{stem}", "data"),
        ("/view/echo", "html"),
        ("/page/echo-x", "html"),
    ):
        status, answer = fetch(f"{base}{address}")
        assert status == 200, address
        assert answer["kind"] == kind and answer["title"], address
        assert answer["stamp"] == server.store.stamp(), address
        assert answer["refresh_s"] == 30, address
        assert ("html" in answer) == (kind == "html") and ("data" in answer) == (kind == "data"), address


@pytest.mark.parametrize(
    ("state", "refresh_s"),
    [("starting", 3), ("unreachable", 3), ("running", 30), ("stopped", 30)],
)
def test_the_tunnels_page_asks_for_three_seconds_while_a_tunnel_is_starting_or_unreachable(
    server: UIServer, monkeypatch: pytest.MonkeyPatch, state: str, refresh_s: int
) -> None:
    row = TunnelStatus(id="0a1b2c3d", target="http://localhost:3000", label=None, state=state)  # type: ignore[arg-type]
    monkeypatch.setattr(server.tunnels, "statuses", lambda: [row])

    assert fetch(f"{server.url()}/api/ui/tunnels")[1]["refresh_s"] == refresh_s


def test_an_embedded_body_is_what_the_pages_own_builder_gives_for_the_same_state(server: UIServer) -> None:
    server.run_jobs(force=True, only=["echo"])
    server.running.add("echo")  # a job that is running while its view is read
    job = server.jobs()[0]
    title, view = server.view_for("echo-x") or ("", lambda *a: "")
    runs = [record for _, record in server.store.entries(job.name, job.keep)]
    found = server.page_for("echo-x")
    assert found is not None
    head, tab_title, current = server.tab_head("echo-x", found)

    _, shown = fetch(f"{server.url()}/api/ui/view/echo?hours=3")
    _, tab = fetch(f"{server.url()}/api/ui/page/echo-x?q=x")

    assert shown["html"] == view("echo", runs, NOW, {"hours": "3"}) and shown["title"] == title
    assert runs and "1 runs" in shown["html"]
    assert tab["html"] == found.render({"q": "x"}) == "<p>tab x</p>"
    assert tab["head"] == head and tab["title"] == tab_title and tab["current"] == current


def test_a_post_to_an_app_address_that_names_no_action_is_a_json_not_found(server: UIServer) -> None:
    host, port = server.server_address[0], server.server_address[1]
    for address in ("/api/ui/bogus", "/api/ui/jobs/echo", "/api/ui/settings/machine"):
        req = urllib.request.Request(f"http://{host}:{port}{address}", data=b"", method="POST")
        req.add_header("Origin", f"http://{host}:{port}")
        with pytest.raises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(req, timeout=5)
        assert caught.value.code == 404, address
        assert json.loads(caught.value.read()) == {"error": address.removeprefix("/api/ui")}


def test_a_request_from_a_peer_that_is_not_loopback_is_refused_before_anything_is_built(
    server: UIServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    from shed import setup_report, ui

    built: list[str] = []
    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: built.append("setup") or [])

    class Stranger(ui.Handler):
        def __init__(self, request: Any, client_address: Any, srv: Any) -> None:
            super().__init__(request, ("203.0.113.9", 4000), srv)

    monkeypatch.setattr(server, "RequestHandlerClass", Stranger)
    port = server.server_address[1]

    for address in ("/api/ui/settings/machine", "/api/ui/page/echo-x"):
        status, answer = fetch(f"{server.url()}{address}")
        assert (
            status == 403
            and answer["local_url"] == f"http://localhost:{port}{address.removeprefix('/api/ui')}"
        )
    req = urllib.request.Request(f"{server.url()}/api/ui/setup/run", data=b"", method="POST")
    req.add_header("Origin", server.url())
    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(req, timeout=5)
    assert caught.value.code == 403
    assert built == []


def page_with(icon: str) -> str:
    """A page.py whose ICON line is `icon` verbatim, or none when it is empty."""
    return (
        f"TITLE = 'Some page'\n{icon}\n"
        "def page(query):\n    return '<p>page</p>'\n"
        "def submit(form):\n    return 'saved'\n"
    )


def test_the_shell_carries_each_view_and_page_links_declared_icon_and_none_for_the_rest(
    server: UIServer, feature_tree: Tree
) -> None:
    kit, tools = server.tools_dir / "kit", server.tools_dir
    (kit / "echo-x" / "view.py").write_text("ICON = 3\n" + VIEW)  # not a string: left out
    (kit / "echo-x" / "page.py").write_text("ICON = 'tag'\n" + TAB_PAGE)  # a tab: its link is the hub's
    (kit / "zeta-x" / "page.py").write_text("ICON = 'activity'\n" + HUB_PAGE)
    feature_tree(tools, "more", "plain-x", "blank-x", "bare-x", "seen-x")
    (tools / "more" / "plain-x" / "page.py").write_text(page_with("ICON = 'nonsense'"))  # the app falls back
    (tools / "more" / "blank-x" / "page.py").write_text(page_with("ICON = ''"))
    (tools / "more" / "bare-x" / "page.py").write_text(page_with(""))
    (tools / "more" / "seen-x" / "view.py").write_text("ICON = 'bot'\n" + VIEW)
    feature_tree(tools, "spare", "off-x", starter=False)  # switched off on this machine
    (tools / "spare" / "off-x" / "page.py").write_text(page_with("ICON = 'tag'"))
    (tools / "spare" / "off-x" / "view.py").write_text("ICON = 'bot'\n" + VIEW)
    server.cron_file.write_text(
        '[jobs.echo]\ntool = "echo-x"\nevery = "1h"\n'
        '[jobs.seen]\ntool = "seen-x"\nevery = "1h"\n'
        '[jobs.gone]\ntool = "off-x"\nevery = "1h"\n'
    )

    status, shell = fetch(f"{server.url()}/api/ui/shell")

    assert status == 200
    assert shell["icons"] == {"/view/seen": "bot", "/page/echo-x": "activity", "/page/plain-x": "nonsense"}
    assert set(shell["views"]) == {"echo", "seen"} and "off-x" not in shell["pages"]


def save_runs(server: UIServer, oks: list[bool]) -> None:
    """One run of echo per entry, a minute apart, oldest first."""
    from datetime import timedelta

    from shed.cron import RunRecord

    for i, ok in enumerate(oks):
        at = NOW - timedelta(minutes=len(oks) - i)
        server.store.save(
            RunRecord(job="echo", tool="echo-x", args={}, started=at, finished=at, duration_ms=5, ok=ok),
            keep=50,
        )


@pytest.mark.parametrize(("kept", "shown"), [(30, 24), (3, 3), (0, 0)])
def test_the_jobs_data_gives_each_job_its_last_24_runs_oldest_first(
    server: UIServer, kept: int, shown: int
) -> None:
    oks = [i % 5 != 2 for i in range(kept)]
    save_runs(server, oks)

    status, answer = fetch(f"{server.url()}/api/ui/")

    assert status == 200
    recent = answer["data"]["jobs"][0]["recent"]
    newest = [f"2026-12-17T09:{30 - n:02d}:00Z" for n in range(shown, 0, -1)]  # a minute apart up to 09:29
    assert [r["started"] for r in recent] == newest
    assert [r["ok"] for r in recent] == oks[kept - shown :]
    assert all(set(r) == {"started", "ok"} for r in recent)


def test_an_unreadable_run_among_a_jobs_last_24_is_the_error_the_jobs_page_answers(server: UIServer) -> None:
    save_runs(server, [True, True, True])
    stem = server.store.entries("echo")[1][0]  # not the newest, which the job's state reads anyway
    broken = server.store.job_dir("echo") / f"{stem}.json"
    broken.write_text("{not json")

    status, answer = fetch(f"{server.url()}/api/ui/")

    assert status == 500
    assert answer["error"].startswith(f"cannot read run record {broken}: ")
