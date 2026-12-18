"""The Settings page over HTTP on a running dashboard: its tabs, its saves, its checks and its refusals."""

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

from shed.ui import UIServer

Tree = Callable[..., Path]  # the feature_tree fixture
NOW = datetime(2026, 12, 18, 9, 30, tzinfo=UTC)
SETTINGS_PAGE = """from pathlib import Path
from shed import ToolError
TITLE = 'Echo settings'
SAVED = Path(__file__).with_name('saved.txt')
def section(query):
    saved = SAVED.read_text() if SAVED.exists() else 'nothing'
    return f'<p class="saved">saved: {saved}, q {query.get("q", "-")}</p>'
def submit(form):
    if form.get('value') == 'bad':
        raise ToolError('that value is refused')
    SAVED.write_text(form.get('value', ''))
    return 'saved ' + form.get('value', '')
"""
"""A tool's settings section that shows and saves one value, and refuses "bad"."""


@pytest.fixture
def server(tmp_path: Path, feature_tree: Tree, monkeypatch: pytest.MonkeyPatch) -> Iterator[UIServer]:
    """A dashboard with one job (echo) on a fake home, one frozen clock and no machine checks to run."""
    from shed import setup_report

    monkeypatch.setattr("shed.cron.local_now", lambda: NOW)
    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: [])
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


def with_settings(server: UIServer, tool: str, text: str = SETTINGS_PAGE) -> Path:
    """Give a tool of the tree a settings_page.py; the path of the value its section saves."""
    (folder,) = server.tools_dir.glob(f"*/{tool}")
    (folder / "settings_page.py").write_text(text)
    return folder / "saved.txt"


def send(server: UIServer, address: str, form: dict[str, str], **headers: str) -> tuple[int, Any]:
    """POST a form to `/api/ui` + address as the app does, with the dashboard's own Origin unless given."""
    host, port = server.server_address[0], server.server_address[1]
    body = urllib.parse.urlencode(form).encode()
    sent = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Content-Length": str(len(body)),
        "Origin": f"http://{host}:{port}",
    }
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


def fetch(url: str, **headers: str) -> tuple[int, Any]:
    """GET one address: (status, parsed JSON body)."""
    req = urllib.request.Request(url)
    for name, value in headers.items():
        req.add_header(name.replace("_", "-"), value)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_settings_opens_on_this_machine_with_its_tabs_and_the_setup_strip(server: UIServer) -> None:
    status, answer = fetch(f"{server.url()}/api/ui/settings")

    assert status == 200 and answer["kind"] == "data" and answer["title"] == "settings"
    assert answer["refresh_s"] == 30 and answer["stamp"] == server.store.stamp()
    assert answer["strip"]["state"] == "ok" and answer["strip"]["headline"] == "Everything is set up"
    data = answer["data"]
    assert data["tab"] == "machine"
    assert [(t["key"], t["label"]) for t in data["tabs"]][:2] == [
        ("machine", "This machine"),
        ("features", "Features"),
    ]
    assert data["sections"] == []


def test_the_features_tab_holds_the_switches_and_no_machine_sections(server: UIServer) -> None:
    status, answer = fetch(f"{server.url()}/api/ui/settings/features")

    data = answer["data"]
    assert status == 200 and data["tab"] == "features"
    assert [row["name"] for row in data["features"]["rows"]] == ["kit"] and data["popup"] is None
    assert "sections" not in data and answer["strip"]["headline"] == "Everything is set up"


def test_the_tabs_end_with_jobs_and_appearance(server: UIServer) -> None:
    tabs = fetch(f"{server.url()}/api/ui/settings/appearance")[1]["data"]["tabs"]

    assert tabs == [
        {"key": "machine", "label": "This machine"},
        {"key": "features", "label": "Features"},
        {"key": "jobs", "label": "Jobs"},
        {"key": "appearance", "label": "Appearance"},
    ]


def test_the_jobs_tab_lists_every_job_with_its_schedule_and_names_the_cron_file(
    server: UIServer, features_list: Path, feature_tree: Tree
) -> None:
    feature_tree(server.tools_dir, "late", "late-x", starter=False)
    server.cron_file.write_text(
        server.cron_file.read_text()
        + '[jobs.later]\ntool = "late-x"\nevery = "1d"\n'
        + '[jobs.paused]\ntool = "zeta-x"\nenabled = false\n'
    )

    status, answer = fetch(f"{server.url()}/api/ui/settings/jobs")

    data = answer["data"]
    assert status == 200 and data["tab"] == "jobs" and answer["strip"]["headline"] == "Everything is set up"
    assert data["cron_file"] == str(server.cron_file)
    assert data["jobs"] == [
        {
            "name": "echo",
            "tool": "echo-x",
            "every": "1h",
            "args": {"text": "hi", "upper": True},
            "enabled": True,
            "off_feature": None,
        },
        {
            "name": "later",
            "tool": "late-x",
            "every": "1d",
            "args": {},
            "enabled": True,
            "off_feature": "late",
        },
        {
            "name": "paused",
            "tool": "zeta-x",
            "every": "10m",
            "args": {},
            "enabled": False,
            "off_feature": None,
        },
    ]


def test_the_jobs_tab_with_a_broken_cron_file_says_what_is_wrong(server: UIServer) -> None:
    server.cron_file.write_text("[jobs.echo\n")

    status, answer = fetch(f"{server.url()}/api/ui/settings/jobs")

    assert status == 500 and "cron.toml" in answer["error"]


@pytest.mark.parametrize(
    ("address", "error"),
    [
        ("/settings/nosuch", "settings tab nosuch"),
        ("/settings/LARK", "/settings/LARK"),
        ("/settings/kit/echo-x", "/settings/kit/echo-x"),
        ("/settings/kit/x/y", "/settings/kit/x/y"),
        ("/setup", "/setup"),
    ],
)
def test_an_address_that_names_no_settings_tab_is_not_found(
    server: UIServer, address: str, error: str
) -> None:
    assert fetch(f"{server.url()}/api/ui{address}") == (404, {"error": error})


@pytest.mark.parametrize(
    "headers",
    [{"X_Forwarded_For": "203.0.113.9"}, {"Host": "shed.example.com"}],
)
def test_settings_answers_this_machine_only_before_any_check_runs(
    server: UIServer, monkeypatch: pytest.MonkeyPatch, headers: dict[str, str]
) -> None:
    from shed import setup_report

    def no_checks(machine: object) -> list[object]:
        raise AssertionError("the checks ran for a request from elsewhere")

    monkeypatch.setattr(setup_report, "setup_sections", no_checks)
    port = server.server_address[1]

    status, answer = fetch(f"{server.url()}/api/ui/settings/features", **headers)

    assert status == 403
    assert answer["error"] == (
        "This page shows how this machine is set up, so it only answers this machine. "
        f"Open it at http://localhost:{port}/settings/features."
    )


# --- feature tabs and the settings_page.py hook ----------------------------------------------------------


def test_each_switched_on_feature_whose_tools_have_settings_gets_a_tab_before_jobs(
    server: UIServer, feature_tree: Tree
) -> None:
    tools = server.tools_dir
    (tools / "kit" / "feature.toml").write_text(
        'title = "Kit tools"\ndescription = "The kit"\nstarter = true\nneeds = []\n'
    )
    feature_tree(tools, "abc", "abc-x")
    feature_tree(tools, "plain", "plain-x")
    feature_tree(tools, "late", "late-x", starter=False)
    feature_tree(tools, "appearance", "look-x")
    for tool in ("echo-x", "abc-x", "late-x", "look-x"):
        with_settings(server, tool)

    tabs = fetch(f"{server.url()}/api/ui/settings")[1]["data"]["tabs"]

    assert [(tab["key"], tab["label"]) for tab in tabs] == [
        ("machine", "This machine"),
        ("features", "Features"),
        ("abc", "abc"),
        ("kit", "Kit tools"),
        ("jobs", "Jobs"),
        ("appearance", "Appearance"),
    ]


def test_a_feature_tab_holds_each_tools_section_in_tool_name_order_with_the_page_query(
    server: UIServer, feature_tree: Tree
) -> None:
    feature_tree(server.tools_dir, "kit", "alpha-x")
    with_settings(server, "zeta-x", SETTINGS_PAGE.replace("Echo settings", "Zeta settings"))
    with_settings(server, "echo-x", SETTINGS_PAGE.replace("TITLE = 'Echo settings'\n", ""))

    status, answer = fetch(f"{server.url()}/api/ui/settings/kit?q=find")

    data = answer["data"]
    assert status == 200 and data["tab"] == "kit" and answer["strip"]["headline"] == "Everything is set up"
    assert data["tool_settings"] == [
        {"tool": "echo-x", "title": "echo-x", "html": '<p class="saved">saved: nothing, q find</p>'},
        {"tool": "zeta-x", "title": "Zeta settings", "html": '<p class="saved">saved: nothing, q find</p>'},
    ]


def test_a_broken_settings_section_shows_its_error_and_the_others_still_show(server: UIServer) -> None:
    with_settings(server, "echo-x", "raise RuntimeError('the import broke')\n")
    with_settings(
        server, "zeta-x", SETTINGS_PAGE.replace("def section(query):\n", "def section(query):\n    1 / 0\n")
    )

    data = fetch(f"{server.url()}/api/ui/settings/kit")[1]["data"]

    assert data["tool_settings"] == [
        {"tool": "echo-x", "title": "echo-x", "error": "RuntimeError: the import broke"},
        {"tool": "zeta-x", "title": "zeta-x", "error": "ZeroDivisionError: division by zero"},
    ]


def test_a_feature_without_a_tab_is_not_found(server: UIServer, feature_tree: Tree) -> None:
    feature_tree(server.tools_dir, "late", "late-x", starter=False)
    with_settings(server, "late-x")

    assert fetch(f"{server.url()}/api/ui/settings/late") == (404, {"error": "settings tab late"})
    assert fetch(f"{server.url()}/api/ui/settings/kit") == (404, {"error": "settings tab kit"})


def test_a_save_hands_the_form_to_the_tool_and_answers_its_notice_or_error(server: UIServer) -> None:
    saved = with_settings(server, "echo-x")

    assert send(server, "/settings/kit/echo-x", {"value": "x"}) == (200, {"notice": "saved x"})
    assert saved.read_text() == "x"
    assert send(server, "/settings/kit/echo-x", {"value": "bad"}) == (400, {"error": "that value is refused"})
    assert saved.read_text() == "x"


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"Origin": "http://attacker.example"}, 403),
        ({"X_Forwarded_For": "203.0.113.9"}, 403),
        ({"Host": "shed.example.com"}, 403),
        ({"Content_Length": "lots"}, 413),
    ],
)
def test_a_save_from_elsewhere_or_too_large_is_refused_and_writes_nothing(
    server: UIServer, headers: dict[str, str], status: int
) -> None:
    saved = with_settings(server, "echo-x")

    assert send(server, "/settings/kit/echo-x", {"value": "x"}, **headers)[0] == status
    assert not saved.exists()


def test_a_save_over_64_kib_is_refused_before_it_is_read(server: UIServer) -> None:
    saved = with_settings(server, "echo-x")

    too_large = (413, {"error": "That form is too large."})
    assert send(server, "/settings/kit/echo-x", {"value": "x" * (64 * 1024)}) == too_large
    assert not saved.exists()


def test_a_save_refused_by_its_origin_says_where_to_open_the_tab(server: UIServer) -> None:
    with_settings(server, "echo-x")
    port = server.server_address[1]

    status, answer = send(server, "/settings/kit/echo-x", {"value": "x"}, X_Forwarded_For="203.0.113.9")

    assert status == 403 and answer["local_url"] == f"http://localhost:{port}/settings/kit"
    assert answer["error"].startswith("This page changes settings, so it only answers this machine.")


@pytest.mark.parametrize(
    ("address", "error"),
    [
        ("/settings/kit/nosuch", "nosuch has no settings in kit"),
        ("/settings/kit/zeta-x", "zeta-x has no settings in kit"),
        ("/settings/kit/abc-x", "abc-x has no settings in kit"),
        ("/settings/abc/echo-x", "echo-x has no settings in abc"),
        ("/settings/nosuch/echo-x", "echo-x has no settings in nosuch"),
        (
            "/settings/late/late-x",
            "late-x is in the late feature, which is off on this machine. "
            "Switch it on with `shed features on late`.",
        ),
        ("/settings/kit", "/settings/kit"),
        ("/settings/KIT/echo-x", "/settings/KIT/echo-x"),
        ("/settings/kit/echo-x/more", "/settings/kit/echo-x/more"),
    ],
)
def test_a_save_to_a_tool_without_settings_there_is_not_found_and_writes_nothing(
    server: UIServer, feature_tree: Tree, address: str, error: str
) -> None:
    feature_tree(server.tools_dir, "abc", "abc-x")
    feature_tree(server.tools_dir, "late", "late-x", starter=False)
    written = [with_settings(server, tool) for tool in ("echo-x", "abc-x", "late-x")]

    assert send(server, address, {"value": "x"}) == (404, {"error": error})
    assert not any(path.exists() for path in written)
