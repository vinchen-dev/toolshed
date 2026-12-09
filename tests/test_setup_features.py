"""The dashboard with a feature switched off, and the Setup tab's Features section, on a test dashboard."""

from __future__ import annotations

import html
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from shed import SetupRow, SetupSection, update
from shed.setup_report import Machine, setup_sections
from shed.ui import UIServer

Tree = Callable[..., Path]
VIEW = "TITLE = '{title} view'\ndef view(job, runs, now, query):\n    return '<p>{title} view</p>'\n"
PAGE = (
    "TITLE = '{title} settings'\ndef page(query):\n    return '<h1>{title}</h1>'\n"
    "def submit(form):\n    return 'saved'\n"
)
JOBS = (
    '[jobs.echo]\ntool = "echo-x"\nevery = "1h"\nargs = { text = "hi" }\n'
    '[jobs.late]\ntool = "late-x"\nevery = "1h"\nargs = { text = "hi" }\n'
)
LATE_OFF = (
    "late-x is in the late feature, which is off on this machine. Switch it on with `shed features on late`."
)


@pytest.fixture
def board(tmp_path: Path, feature_tree: Tree) -> Iterator[UIServer]:
    """A dashboard whose kit feature (echo-x) is on and whose late feature (late-x) is off, each with a job,
    a view and a page."""
    tools = tmp_path / "tools"
    for feature, tool, starter in (("kit", "echo-x", True), ("late", "late-x", False)):
        folder = feature_tree(tools, feature, tool, starter=starter) / tool
        (folder / "view.py").write_text(VIEW.format(title=tool), encoding="utf-8")
        (folder / "page.py").write_text(PAGE.format(title=tool), encoding="utf-8")
    cron = tmp_path / "cron.toml"
    cron.write_text(JOBS, encoding="utf-8")
    srv = UIServer(("127.0.0.1", 0), cron_file=cron, state_dir=tmp_path / "state", tools_dir=tools)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.stop()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def fetch(
    url: str, data: dict[str, Any] | None = None, *, origin: bool = True, **headers: str
) -> tuple[int, str, str]:
    """GET, or a form POST with the dashboard's own Origin unless told not to: (status, body, Location)."""
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method="POST" if data is not None else "GET")
    if data is not None and origin:
        parts = urllib.parse.urlsplit(url)
        req.add_header("Origin", f"{parts.scheme}://{parts.netloc}")
    for name, value in headers.items():
        req.add_header(name.replace("_", "-"), value)
    try:
        with urllib.request.build_opener(_NoRedirect()).open(req, timeout=5) as resp:
            return resp.status, resp.read().decode(), resp.headers.get("Location", "")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode(), exc.headers.get("Location", "")


def test_the_nav_leaves_out_a_switched_off_features_view_and_page_and_their_addresses_say_why(
    board: UIServer,
) -> None:
    base = board.url()
    home = fetch(f"{base}/")[1]
    assert 'href="/view/echo"' in home and 'href="/page/echo-x"' in home
    assert 'href="/view/late"' not in home and 'href="/page/late-x"' not in home
    for path in ("/view/late", "/page/late-x"):
        status, body, _ = fetch(f"{base}{path}")
        assert status == 404 and LATE_OFF in body


def test_the_tools_page_and_api_list_only_the_switched_on_features(board: UIServer) -> None:
    base = board.url()
    page = fetch(f"{base}/tools")[1]
    assert 'id="group-kit"' in page and 'id="group-late"' not in page and 'id="tool-late-x"' not in page
    assert (
        'Switched off on this machine: late. Switch them on from the <a href="/setup">Setup tab</a>.' in page
    )
    assert [tool["name"] for tool in json.loads(fetch(f"{base}/api/tools")[1])] == ["echo-x"]


def test_run_now_on_a_switched_off_features_job_runs_nothing_and_the_job_page_says_why(
    board: UIServer,
) -> None:
    base = board.url()
    status, _, location = fetch(f"{base}/jobs/late/run", data={})
    assert (status, location) == (303, "/jobs/late")
    page = fetch(f"{base}/jobs/late")[1]
    assert LATE_OFF in page
    assert "off: feature late is off" in page and "shed features on late" in page
    assert board.store.latest("late") is None and "late" not in board.running


def test_an_agent_event_for_a_switched_off_tool_is_answered_and_schedules_nothing(board: UIServer) -> None:
    scheduled: list[str] = []
    board.events.event = lambda name: scheduled.append(name)  # type: ignore[method-assign]
    assert fetch(f"{board.url()}/events/late-x", data={})[0] == 204
    board.on_event("echo-x")
    assert scheduled == ["echo"]


SETUP = (
    "from shed import SetupRow, SetupSection\n"
    "def sections():\n"
    '    piece = SetupRow("Piece", "ok", "set up", {{"detail": "x"}})\n'
    '    return [SetupSection("{title}", "a note", ("detail",), [piece])]\n'
)


def report_machine(tmp_path: Path, feature_tree: Tree) -> Machine:
    """A machine with Claude Code, a kit feature that is on and a late one that is off, each with a skill."""
    tools, skills, home = tmp_path / "tools", tmp_path / "skills", tmp_path / "home"
    for feature, starter in (("kit", True), ("late", False)):
        feature_tree(tools, feature, f"{feature}-x", starter=starter)
        (skills / feature / f"{feature}-skill").mkdir(parents=True)
        (skills / feature / f"{feature}-skill" / "SKILL.md").write_text("---\nname: x\ndescription: x\n---\n")
    (home / ".claude" / "skills").mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    return Machine(
        home=home,
        path=str(tmp_path / "bin"),
        shed_root=tmp_path,
        tools_dir=tools,
        skills_dir=skills,
        state_dir=tmp_path / "state",
        cron_file=tmp_path / "cron.toml",
        platform="darwin",
        env={},
    )


def shed_row(machine: Machine, name: str) -> SetupRow:
    return next(row for row in setup_sections(machine)[0].rows if row.name == name)


def test_setup_sections_from_a_switched_off_features_tools_are_left_out(
    tmp_path: Path, feature_tree: Tree
) -> None:
    machine = report_machine(tmp_path, feature_tree)
    for feature in ("kit", "late"):
        (machine.tools_dir / feature / f"{feature}-x" / "setup.py").write_text(SETUP.format(title=feature))
    sections: list[SetupSection] = setup_sections(machine)
    assert [section.title for section in sections] == ["Shed", "kit"]


def test_mcp_rows_name_switched_off_registrations_and_flag_those_of_groups_that_no_longer_exist(
    tmp_path: Path, feature_tree: Tree
) -> None:
    machine = report_machine(tmp_path, feature_tree)
    servers = {"tool-shed-kit": "kit", "tool-shed-jobs": "jobs", "tool-shed-late": "late"}

    def register(more: dict[str, str]) -> None:
        line = {n: {"command": "shed", "args": ["mcp", "--group", g]} for n, g in {**servers, **more}.items()}
        (machine.home / ".claude.json").write_text(json.dumps({"mcpServers": line}))

    register({})
    paused = shed_row(machine, "MCP servers in Claude Code")
    assert (paused.state, paused.label, paused.fix) == ("ok", "2 of 2", "")
    assert paused.cells["detail"] == (
        "tool-shed-kit, tool-shed-jobs in `~/.claude.json`; also registered, switched off: tool-shed-late"
    )
    register({"tool-shed-sn": "SN"})
    retired = shed_row(machine, "MCP servers in Claude Code")
    assert (retired.state, retired.label, retired.fix) == ("attention", "2 of 2", "shed update")
    assert retired.cells["detail"] == (
        "registered for groups that no longer exist: tool-shed-sn (SN); "
        "also registered, switched off: tool-shed-late"
    )


def test_the_skills_row_expects_only_switched_on_features_skills_and_names_the_others(
    tmp_path: Path, feature_tree: Tree
) -> None:
    machine = report_machine(tmp_path, feature_tree)
    linked = machine.home / ".claude" / "skills"
    for feature in ("kit", "late"):
        skill = machine.skills_dir / feature / f"{feature}-skill"
        (linked / f"{feature}-skill").symlink_to(skill, target_is_directory=True)
    both = shed_row(machine, "Skills in Claude Code")
    assert (both.state, both.label) == ("ok", "1 of 1")
    assert both.cells["detail"] == "linked in `~/.claude/skills`; also linked, switched off: late-skill"
    (linked / "kit-skill").unlink()
    missing = shed_row(machine, "Skills in Claude Code")
    assert (missing.state, missing.label, missing.fix) == ("missing", "0 of 1", "shed update")


def test_a_switched_off_features_event_hooks_still_count_as_current(
    tmp_path: Path, feature_tree: Tree
) -> None:
    machine = report_machine(tmp_path, feature_tree)
    (machine.tools_dir / "late" / "late-x" / "tool.py").write_text(
        (machine.tools_dir / "late" / "late-x" / "tool.py").read_text() + "\nEVENT_HOOKS = ('Stop',)\n"
    )
    machine.cron_file.write_text('[jobs.late]\ntool = "late-x"\nevery = "5m"\n')
    hook = {"type": "http", "url": f"{update.EVENT_BASE}late-x", "timeout": update.EVENT_TIMEOUT_S}
    (machine.home / ".claude" / "settings.json").write_text(
        json.dumps({"hooks": {"Stop": [{"hooks": [hook]}]}})
    )
    row = shed_row(machine, "Agent event hooks")
    assert (row.state, row.label) == ("ok", "current")


@pytest.fixture
def setup_board(
    tmp_path: Path, feature_tree: Tree, features_list: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[UIServer]:
    """A dashboard on a fake home: kit and lark are chosen (so sls is on for lark), and late is off but still
    registered in Claude Code."""
    tools, home = tmp_path / "tools", tmp_path / "home"
    feature_tree(tools, "kit", "kit-x")
    feature_tree(tools, "late", "late-x", starter=False)
    feature_tree(tools, "sls", "sls-x", starter=False)
    feature_tree(tools, "lark", "lark-x", starter=False, needs=["sls"])
    features_list.write_text('on = ["kit", "lark"]\n')
    (home / ".claude").mkdir(parents=True)
    late = {"command": "shed", "args": ["mcp", "--group", "late"]}
    (home / ".claude.json").write_text(json.dumps({"mcpServers": {"tool-shed-late": late}}))
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    srv = UIServer(
        ("127.0.0.1", 0),
        cron_file=tmp_path / "cron.toml",
        state_dir=tmp_path / "state",
        tools_dir=tools,
        home=home,
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.stop()


def switch(name: str, checked: bool, *, locked: bool = False) -> str:
    action = "off" if checked else "on"
    return (
        f'<button type="submit" class="switch" role="switch" aria-checked="{str(checked).lower()}" '
        f'aria-label="Switch {name} {action}" name="state" value="{action}"{" disabled" if locked else ""}>'
    )


def test_the_features_section_has_a_switch_per_feature_with_its_state_and_hints(
    setup_board: UIServer, features_list: Path
) -> None:
    body = fetch(f"{setup_board.url()}/setup")[1]
    assert (
        "<h2>Features <small>3 of 4 on · a switch takes effect as you flip it; "
        "Claude Code and Codex pick it up when you press Set up this machine</small></h2>"
    ) in body
    assert switch("kit", True) in body and switch("late", False) in body
    assert switch("sls", True, locked=True) in body and "needed by lark" in body
    assert "Claude Code and Codex get it at Set up this machine" in body
    assert "still installed: MCP server" in body and "<code>shed features uninstall late</code>" in body
    assert "<code>shed features on late</code>" in body
    assert "so Claude Code and Codex pick up the switches below" in body, (
        "the setup button's note says it applies the switches"
    )
    features_list.write_text('on = ["kit", "gone"]\n')
    assert "the features list names gone, which is not a feature" in fetch(f"{setup_board.url()}/setup")[1]


def test_flipping_a_switch_takes_effect_at_once_and_only_from_this_machine(
    setup_board: UIServer, features_list: Path
) -> None:
    base = setup_board.url()
    before = features_list.read_text()
    assert fetch(f"{base}/setup/feature", {"name": "kit", "state": "off"}, Cf_Ray="x")[0] == 403
    assert (
        fetch(f"{base}/setup/feature", {"name": "kit", "state": "off"}, Origin="http://evil.example")[0]
        == 403
    )
    assert fetch(f"{base}/setup/feature", {"name": "kit", "state": "off"}, origin=False)[0] == 403
    assert features_list.read_text() == before
    assert fetch(f"{base}/setup/feature", {"name": "kit", "state": "off"})[:3:2] == (303, "/setup")
    assert switch("kit", False) in fetch(f"{base}/setup")[1]
    assert fetch(f"{base}/setup/feature", {"name": "late", "state": "on"})[2] == "/setup"
    assert fetch(f"{base}/setup/feature", {"name": "late", "state": "off"})[2] == "/setup?uninstall=late"
    for form, notice in (
        ({"name": "nope", "state": "on"}, 'Unknown feature "nope" (features: kit, lark, late, sls)'),
        ({"name": "sls", "state": "off"}, "sls is needed by lark, which is on."),
        ({"name": "kit", "state": "sideways"}, 'Unknown state "sideways" (on or off)'),
        ({"state": "on"}, 'Unknown feature "" (features: kit, lark, late, sls)'),
    ):
        assert fetch(f"{base}/setup/feature", form)[2] == "/setup"
        assert html.escape(notice) in fetch(f"{base}/setup")[1]


def test_the_uninstall_pop_up_shows_only_for_a_switched_off_feature_that_is_still_installed(
    setup_board: UIServer,
) -> None:
    base = setup_board.url()
    body = fetch(f"{base}/setup?uninstall=late")[1]
    assert '<dialog open class="popup"' in body and "late is off. Uninstall it too?" in body
    assert '<input type="checkbox" name="remove" value="mcp" checked>' in body
    assert "<b>MCP server tool-shed-late</b><small>its registration in Claude Code</small>" in body
    assert 'value="skills"' not in body and 'value="jobs"' not in body
    assert '<a class="button" href="/setup">Keep it installed</a>' in body
    for other in ("kit", "nope", "sls", ""):
        assert "<dialog" not in fetch(f"{base}/setup?uninstall={other}")[1]


def test_the_uninstall_button_opens_terminal_on_the_command_for_the_ticked_pieces(
    setup_board: UIServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    from shed import setup_button

    opened: list[Path] = []
    monkeypatch.setattr(setup_button, "open_in_terminal", opened.append)
    base = setup_board.url()
    form = {"name": "late", "remove": ["mcp", "jobs"]}
    assert fetch(f"{base}/setup/uninstall", form, origin=False)[0] == 403 and opened == []
    assert fetch(f"{base}/setup/uninstall", form)[:3:2] == (303, "/setup")
    script = opened[0].read_text()
    assert (
        opened[0].name == "uninstall.command"
        and "uv run shed features uninstall late --remove mcp --remove jobs" in script
    )
    assert (
        "Opened Terminal to uninstall late. When it says Done, reload this page." in fetch(f"{base}/setup")[1]
    )
    for bad, notice in (
        ({"name": "nope", "remove": ["mcp"]}, 'Unknown feature "nope"'),
        ({"name": "late", "remove": ["notes"]}, 'Unknown piece "notes" (pieces: mcp, skills, hooks, jobs)'),
        ({"name": "late"}, "Nothing was ticked, so nothing was removed."),
    ):
        assert fetch(f"{base}/setup/uninstall", bad)[2] == "/setup"
        assert html.escape(notice) in fetch(f"{base}/setup")[1]
    assert len(opened) == 1


@pytest.fixture
def full_board(
    tmp_path: Path, feature_tree: Tree, features_list: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[UIServer]:
    """A dashboard whose late feature is off with all four pieces installed (server, skill, hook, job) and
    whose fresh feature is off with nothing installed."""
    tools, skills, home = tmp_path / "tools", tmp_path / "skills", tmp_path / "home"
    feature_tree(tools, "kit", "kit-x")
    feature_tree(tools, "late", "late-x", starter=False)
    feature_tree(tools, "fresh", "fresh-x", starter=False)
    (skills / "late" / "late-skill").mkdir(parents=True)
    (skills / "late" / "late-skill" / "SKILL.md").write_text("---\nname: late-skill\ndescription: x\n---\n")
    (home / ".claude" / "skills").mkdir(parents=True)
    (home / ".claude" / "skills" / "late-skill").symlink_to(skills / "late" / "late-skill")
    late = {"command": "shed", "args": ["mcp", "--group", "late"]}
    (home / ".claude.json").write_text(json.dumps({"mcpServers": {"tool-shed-late": late}}))
    hook = {"type": "http", "url": f"{update.EVENT_BASE}late-x", "timeout": update.EVENT_TIMEOUT_S}
    (home / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [hook]}]}}))
    cron = tmp_path / "cron.toml"
    cron.write_text('[jobs.late-job]\ntool = "late-x"\nevery = "5m"\n')
    features_list.write_text('on = ["kit"]\n')
    monkeypatch.setenv("SHED_SKILLS_DIR", str(skills))
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    srv = UIServer(("127.0.0.1", 0), cron_file=cron, state_dir=tmp_path / "state", tools_dir=tools, home=home)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.stop()


def test_the_pop_up_lists_every_piece_present_with_the_server_skills_and_hooks_ticked_and_jobs_not(
    full_board: UIServer,
) -> None:
    base = full_board.url()
    body = fetch(f"{base}/setup?uninstall=late")[1]
    for kind, label, ticked in (
        ("mcp", "MCP server tool-shed-late", " checked"),
        ("skills", "Skill late-skill", " checked"),
        ("hooks", "Event hooks", " checked"),
        ("jobs", "Scheduled job late-job", ""),
    ):
        assert f'<input type="checkbox" name="remove" value="{kind}"{ticked}>' in body
        assert f"<b>{label}</b>" in body
    assert "<small>its registration in Claude Code</small>" in body
    assert "<small>its link in <code>~/.claude/skills</code></small>" in body
    assert "<small>1 hook in <code>~/.claude/settings.json</code> that post" in body
    assert "its run history stays" in body
    assert "<dialog" not in fetch(f"{base}/setup?uninstall=fresh")[1]
    assert "<dialog" not in fetch(f"{base}/setup?uninstall=kit")[1]


def test_switching_off_a_feature_with_nothing_installed_goes_straight_back_to_the_tab(
    full_board: UIServer,
) -> None:
    base = full_board.url()
    assert fetch(f"{base}/setup/feature", {"name": "fresh", "state": "on"})[2] == "/setup"
    assert fetch(f"{base}/setup/feature", {"name": "fresh", "state": "off"})[2] == "/setup"
    assert fetch(f"{base}/setup/feature", {"name": "late", "state": "on"})[2] == "/setup"
    assert fetch(f"{base}/setup/feature", {"name": "late", "state": "off"})[2] == "/setup?uninstall=late"


def test_the_strip_counts_a_switched_off_feature_as_fine_and_a_bad_list_as_attention(
    full_board: UIServer, features_list: Path
) -> None:
    from shed.setup_report import feature_rows
    from shed.ui import setup_strip

    machine = Machine.here(
        full_board.tools_dir, full_board.state_dir, full_board.cron_file, home=full_board.home
    )
    report = feature_rows(machine)
    states = {row.name: row.state for row in report.checks()}
    assert states == {"fresh": "absent", "kit": "ok", "late": "absent"}
    now = datetime(2026, 12, 7, 9, 0, 0)
    assert "Everything is set up" in setup_strip([SetupSection("Features", "", (), report.checks())], now)
    features_list.write_text('on = ["kit", "gone"]\n')
    bad = feature_rows(machine)
    assert [(row.name, row.state) for row in bad.problems] == [("features list", "attention")]
    assert "1 thing needs attention" in setup_strip([SetupSection("Features", "", (), bad.checks())], now)


def test_the_uninstall_route_off_a_mac_says_what_to_run_instead_and_opens_nothing(
    full_board: UIServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys

    from shed import setup_button

    opened: list[Path] = []
    monkeypatch.setattr(setup_button, "open_in_terminal", opened.append)
    monkeypatch.setattr(sys, "platform", "linux")
    base = full_board.url()
    assert fetch(f"{base}/setup/uninstall", {"name": "late", "remove": ["mcp"]})[2] == "/setup"
    notice = (
        "The uninstall button opens Terminal, so it works on a Mac only; "
        "run `uv run shed features uninstall late` in the tool-shed folder instead."
    )
    assert html.escape(notice) in fetch(f"{base}/setup")[1] and opened == []


def test_switching_off_a_listed_name_that_is_not_a_feature_goes_back_to_the_tab(
    setup_board: UIServer, features_list: Path
) -> None:
    features_list.write_text('on = ["kit", "lark", "gone"]\n')
    assert fetch(f"{setup_board.url()}/setup/feature", {"name": "gone", "state": "off"})[:3:2] == (
        303,
        "/setup",
    )
    assert "gone" not in features_list.read_text()


def test_the_page_does_not_redraw_itself_while_the_uninstall_pop_up_is_open(setup_board: UIServer) -> None:
    body = fetch(f"{setup_board.url()}/setup?uninstall=late")[1]
    assert "document.querySelector('dialog[open]')" in body  # the refresh keeps the boxes as ticked
