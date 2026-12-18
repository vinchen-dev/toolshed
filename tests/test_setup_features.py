"""The dashboard with a feature switched off, and the Features tab of Settings, on a test dashboard."""

from __future__ import annotations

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


def fetch(
    url: str, data: dict[str, Any] | None = None, *, origin: bool = True, **headers: str
) -> tuple[int, str, str]:
    """A page's `/api/ui` answer, or a form POSTed there with the dashboard's own Origin unless told not to:
    (status, text, location). The text is the page's HTML, or the action's notice or error; addresses under
    /api/ and /events/ are fetched as they are."""
    parts = urllib.parse.urlsplit(url)
    direct = parts.path.startswith(("/api/", "/events/"))
    query = f"?{parts.query}" if parts.query else ""
    target = url if direct else f"{parts.scheme}://{parts.netloc}/api/ui{parts.path}{query}"
    body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
    req = urllib.request.Request(target, data=body, method="POST" if data is not None else "GET")
    if data is not None and origin:
        req.add_header("Origin", f"{parts.scheme}://{parts.netloc}")
    for name, value in headers.items():
        req.add_header(name.replace("_", "-"), value)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            status, text = resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        status, text = exc.code, exc.read().decode()
    if direct or not text:
        return status, text, ""
    answer = json.loads(text)
    shown = answer.get("head", "") + answer["html"] if "html" in answer else ""
    return status, shown or answer.get("notice") or answer.get("error") or "", answer.get("location", "")


def setup_data(base: str, query: str = "") -> dict[str, Any]:
    """The Features tab's `/api/ui` answer: its data and, under "strip", its strip."""
    answer = json.loads(urllib.request.urlopen(f"{base}/api/ui/settings/features{query}", timeout=5).read())
    return {**answer["data"], "strip": answer["strip"]}


def features(base: str) -> dict[str, dict[str, Any]]:
    return {row["name"]: row for row in setup_data(base)["features"]["rows"]}


def test_the_nav_leaves_out_a_switched_off_features_view_and_page_and_their_addresses_say_why(
    board: UIServer,
) -> None:
    base = board.url()
    shell = json.loads(fetch(f"{base}/api/ui/shell")[1])
    assert shell["views"] == {"echo": "echo-x view"} and shell["pages"] == {"echo-x": "echo-x settings"}
    for path in ("/view/late", "/page/late-x"):
        status, body, _ = fetch(f"{base}{path}")
        assert status == 404 and LATE_OFF in body


def test_the_tools_page_and_api_list_only_the_switched_on_features(board: UIServer) -> None:
    base = board.url()
    page = json.loads(fetch(f"{base}/api/ui/tools")[1])["data"]
    assert [feature["name"] for feature in page["features"]] == ["kit"]
    assert [tool["name"] for tool in page["tools"]] == ["echo-x"] and page["switched_off"] == ["late"]
    assert [tool["name"] for tool in json.loads(fetch(f"{base}/api/tools")[1])] == ["echo-x"]


def test_run_now_on_a_switched_off_features_job_runs_nothing_and_the_job_page_says_why(
    board: UIServer,
) -> None:
    base = board.url()
    assert fetch(f"{base}/jobs/late/run", data={}) == (200, "", "")
    page = json.loads(urllib.request.urlopen(f"{base}/api/ui/jobs/late", timeout=5).read())["data"]
    assert page["notice"] == LATE_OFF and page["off_feature"] == "late"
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


def test_the_features_section_has_a_switch_per_feature_with_its_state_and_hints(
    setup_board: UIServer, features_list: Path
) -> None:
    page = setup_data(setup_board.url())
    rows = {row["name"]: row for row in page["features"]["rows"]}
    assert page["features"]["on"] == 3 and len(rows) == 4
    assert rows["kit"]["on"] is True and rows["late"]["on"] is False and rows["sls"]["locked"] is True
    assert "needed by lark" in rows["sls"]["hints"]
    assert "Claude Code and Codex get it at Set up this machine" in rows["lark"]["hints"]
    assert "still installed: MCP server · `shed features uninstall late`" in rows["late"]["hints"]
    assert rows["late"]["fix"] == "shed features on late" and rows["kit"]["fix"] == ""
    features_list.write_text('on = ["kit", "gone"]\n')
    problems = setup_data(setup_board.url())["features"]["problems"]
    assert any("the features list names gone, which is not a feature" in p["detail"] for p in problems)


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
    assert fetch(f"{base}/setup/feature", {"name": "kit", "state": "off"}) == (200, "", "")
    assert features(base)["kit"]["on"] is False
    assert fetch(f"{base}/setup/feature", {"name": "late", "state": "on"})[2] == ""
    assert (
        fetch(f"{base}/setup/feature", {"name": "late", "state": "off"})[2]
        == "/settings/features?uninstall=late"
    )
    for form, error in (
        ({"name": "nope", "state": "on"}, 'Unknown feature "nope" (features: kit, lark, late, sls)'),
        ({"name": "sls", "state": "off"}, "sls is needed by lark, which is on."),
        ({"name": "kit", "state": "sideways"}, 'Unknown state "sideways" (on or off)'),
        ({"state": "on"}, 'Unknown feature "" (features: kit, lark, late, sls)'),
    ):
        status, text, location = fetch(f"{base}/setup/feature", form)
        assert (status, location) == (400, "") and error in text


def test_the_uninstall_pop_up_shows_only_for_a_switched_off_feature_that_is_still_installed(
    setup_board: UIServer,
) -> None:
    base = setup_board.url()
    popup = setup_data(base, "?uninstall=late")["popup"]
    assert popup == {
        "name": "late",
        "boxes": [
            {
                "kind": "mcp",
                "label": "MCP server tool-shed-late",
                "detail": "its registration in Claude Code",
                "checked": True,
            }
        ],
    }
    for other in ("kit", "nope", "sls", ""):
        assert setup_data(base, f"?uninstall={other}")["popup"] is None


def test_the_uninstall_button_opens_terminal_on_the_command_for_the_ticked_pieces(
    setup_board: UIServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    from shed import setup_button

    opened: list[Path] = []
    monkeypatch.setattr(setup_button, "open_in_terminal", opened.append)
    base = setup_board.url()
    form = {"name": "late", "remove": ["mcp", "jobs"]}
    assert fetch(f"{base}/setup/uninstall", form, origin=False)[0] == 403 and opened == []
    status, notice, _ = fetch(f"{base}/setup/uninstall", form)
    assert (status, notice) == (
        200,
        "Opened Terminal to uninstall late. When it says Done, reload this page.",
    )
    script = opened[0].read_text()
    assert (
        opened[0].name == "uninstall.command"
        and "uv run shed features uninstall late --remove mcp --remove jobs" in script
    )
    for bad, notice in (
        ({"name": "nope", "remove": ["mcp"]}, 'Unknown feature "nope"'),
        ({"name": "late", "remove": ["notes"]}, 'Unknown piece "notes" (pieces: mcp, skills, hooks, jobs)'),
        ({"name": "late"}, "Nothing was ticked, so nothing was removed."),
    ):
        assert notice in fetch(f"{base}/setup/uninstall", bad)[1]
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
    boxes = {box["kind"]: box for box in setup_data(base, "?uninstall=late")["popup"]["boxes"]}
    assert [(kind, box["label"], box["checked"]) for kind, box in boxes.items()] == [
        ("mcp", "MCP server tool-shed-late", True),
        ("skills", "Skill late-skill", True),
        ("hooks", "Event hooks", True),
        ("jobs", "Scheduled job late-job", False),
    ]
    assert boxes["mcp"]["detail"] == "its registration in Claude Code"
    assert boxes["skills"]["detail"] == "its link in `~/.claude/skills`"
    assert boxes["hooks"]["detail"].startswith("1 hook in `~/.claude/settings.json` that post")
    assert "its run history stays" in boxes["jobs"]["detail"]
    assert setup_data(base, "?uninstall=fresh")["popup"] is None
    assert setup_data(base, "?uninstall=kit")["popup"] is None


def test_switching_off_a_feature_with_nothing_installed_goes_straight_back_to_the_tab(
    full_board: UIServer,
) -> None:
    base = full_board.url()
    assert fetch(f"{base}/setup/feature", {"name": "fresh", "state": "on"})[2] == ""
    assert fetch(f"{base}/setup/feature", {"name": "fresh", "state": "off"})[2] == ""
    assert fetch(f"{base}/setup/feature", {"name": "late", "state": "on"})[2] == ""
    assert (
        fetch(f"{base}/setup/feature", {"name": "late", "state": "off"})[2]
        == "/settings/features?uninstall=late"
    )


def test_the_strip_counts_a_switched_off_feature_as_fine_and_a_bad_list_as_attention(
    full_board: UIServer, features_list: Path
) -> None:
    from shed.setup_report import feature_rows
    from shed.ui_data import setup_strip

    machine = Machine.here(
        full_board.tools_dir, full_board.state_dir, full_board.cron_file, home=full_board.home
    )
    report = feature_rows(machine)
    states = {row.name: row.state for row in report.checks()}
    assert states == {"fresh": "absent", "kit": "ok", "late": "absent"}
    now = datetime(2026, 12, 7, 9, 0, 0)
    assert setup_strip([SetupSection("Features", "", (), report.checks())], now)["headline"] == (
        "Everything is set up"
    )
    features_list.write_text('on = ["kit", "gone"]\n')
    bad = feature_rows(machine)
    assert [(row.name, row.state) for row in bad.problems] == [("features list", "attention")]
    assert setup_strip([SetupSection("Features", "", (), bad.checks())], now)["headline"] == (
        "1 thing needs attention"
    )


def test_the_uninstall_route_off_a_mac_says_what_to_run_instead_and_opens_nothing(
    full_board: UIServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys

    from shed import setup_button

    opened: list[Path] = []
    monkeypatch.setattr(setup_button, "open_in_terminal", opened.append)
    monkeypatch.setattr(sys, "platform", "linux")
    base = full_board.url()
    status, error, _ = fetch(f"{base}/setup/uninstall", {"name": "late", "remove": ["mcp"]})
    notice = (
        "The uninstall button opens Terminal, so it works on a Mac only; "
        "run `uv run shed features uninstall late` in the tool-shed folder instead."
    )
    assert (status, error) == (400, notice) and opened == []


def test_switching_off_a_listed_name_that_is_not_a_feature_goes_back_to_the_tab(
    setup_board: UIServer, features_list: Path
) -> None:
    features_list.write_text('on = ["kit", "lark", "gone"]\n')
    assert fetch(f"{setup_board.url()}/setup/feature", {"name": "gone", "state": "off"}) == (200, "", "")
    assert "gone" not in features_list.read_text()
