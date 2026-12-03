from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from shed import ShResult, ToolError, update
from shed.cli import main
from shed.registry import SHED_ROOT


def tools_tree(root: Path, *groups: str) -> Path:
    """A tools/ folder with one tool per group, enough for group discovery."""
    tools = root / "tools"
    for n, group in enumerate(groups):
        folder = tools / group / f"tool{n}"
        folder.mkdir(parents=True)
        (folder / "tool.py").write_text("TOOL = None\n")
    return tools


class Recorder:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[str, ...], dict[str, Any]]] = []

    def __call__(self, cmd: str, args: Any = (), **kwargs: Any) -> ShResult:
        self.calls.append((cmd, tuple(args), kwargs))
        return ShResult(stdout="", stderr="", code=0)

    def lines(self) -> list[str]:
        return [" ".join([cmd, *args]) for cmd, args, _ in self.calls]


def no_global_shed() -> Path:
    raise ToolError("the global `shed` is not on PATH")


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Recorder:
    """Record every command instead of running it, with no global shed and away from the real config files."""
    rec = Recorder()
    monkeypatch.setattr(update, "sh", rec)
    monkeypatch.setattr(update, "which", lambda name: f"/usr/local/bin/{name}")
    monkeypatch.setattr(update, "shed_executable", no_global_shed)
    monkeypatch.setattr(
        update, "CRON_FILE", tmp_path / "absent-cron.toml"
    )  # no real jobs or settings touched
    monkeypatch.setattr(update, "CLAUDE_SETTINGS", tmp_path / "absent-settings.json")
    return rec


def global_shed(root: Path, *, playwright: bool) -> Path:
    """A global shed as uv installs it: a shim on PATH that links into the tool's own environment."""
    env_bin = root / "uv-tools" / "tool-shed" / "bin"
    env_bin.mkdir(parents=True)
    (env_bin / "shed").write_text("#!/bin/sh\n")
    if playwright:
        (env_bin / "playwright").write_text("#!/bin/sh\n")
    shim = root / "local-bin" / "shed"
    shim.parent.mkdir()
    shim.symlink_to(env_bin / "shed")
    return shim


def test_update_reinstalls_links_skills_and_registers_every_group(recorder: Recorder, tmp_path: Path) -> None:
    tools = tools_tree(tmp_path, "core", "SN", "SN/autorunner", "research")
    skills = tmp_path / "skills" / "research" / "product-research"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text("---\nname: product-research\ndescription: x\n---\n")
    target = tmp_path / "claude-skills"
    said: list[str] = []

    code = update.run_update(
        tools_dir=tools, skills_dir=tmp_path / "skills", skills_target=target, browser=True, out=said.append
    )

    assert code == 0
    assert recorder.lines()[:3] == [
        "uv sync",
        f"uv tool install --editable {SHED_ROOT} --reinstall",
        "uv run playwright install chromium",
    ]
    assert all(call[2].get("cwd") == SHED_ROOT for call in recorder.calls[:3])
    assert (target / "product-research").is_symlink()
    expected = {
        "core": "tool-shed",
        "SN": "tool-shed-sn",
        "SN/autorunner": "tool-shed-autorunner",
        "research": "tool-shed-research",
        "jobs": "tool-shed-jobs",
    }
    for group, name in expected.items():
        assert f"claude mcp remove --scope user {name}" in recorder.lines()
        assert f"claude mcp add --scope user {name} -- shed mcp --group {group}" in recorder.lines()
        assert f"codex mcp remove {name}" in recorder.lines()
        assert f"codex mcp add {name} -- shed mcp --group {group}" in recorder.lines()
    removes = [c for c in recorder.calls if c[1][:2] == ("mcp", "remove")]
    assert removes and all(c[2].get("allow_failure") for c in removes)
    assert any("claude: registered tool-shed-research" in line for line in said)
    assert any("codex: registered tool-shed-research" in line for line in said)
    assert said[-1] == "Next: run `shed start` so the dashboard and scheduler load the new code."


def run_with_browser(tmp_path: Path) -> list[str]:
    said: list[str] = []
    update.run_update(
        tools_dir=tools_tree(tmp_path, "core"),
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "s",
        browser=True,
        out=said.append,
    )
    return said


def test_update_installs_chromium_for_the_global_shed_with_its_own_playwright(
    recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shim = global_shed(tmp_path, playwright=True)
    monkeypatch.setattr(update, "shed_executable", lambda: shim)
    said = run_with_browser(tmp_path)
    own_playwright = (tmp_path / "uv-tools" / "tool-shed" / "bin" / "playwright").resolve()
    lines = recorder.lines()
    assert f"{own_playwright} install chromium" in lines
    assert lines.index(f"{own_playwright} install chromium") > lines.index(
        f"uv tool install --editable {SHED_ROOT} --reinstall"
    )
    assert "install Chromium for the global shed: ok" in said


def test_update_says_so_when_there_is_no_global_shed_to_install_chromium_for(
    recorder: Recorder, tmp_path: Path
) -> None:
    said = run_with_browser(tmp_path)
    assert any("install Chromium for the global shed: skipped" in line for line in said)
    assert [line for line in recorder.lines() if "install chromium" in line] == [
        "uv run playwright install chromium"
    ]


def test_update_skips_the_global_chromium_when_that_shed_has_no_playwright(
    recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shim = global_shed(tmp_path, playwright=False)
    monkeypatch.setattr(update, "shed_executable", lambda: shim)
    said = run_with_browser(tmp_path)
    assert any("install Chromium for the global shed: skipped" in line for line in said)


def test_update_skips_claude_registration_when_the_cli_is_missing(
    recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(update, "which", lambda name: None if name == "claude" else f"/usr/local/bin/{name}")
    tools = tools_tree(tmp_path, "core")
    said: list[str] = []
    update.run_update(
        tools_dir=tools,
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "s",
        browser=False,
        out=said.append,
    )
    assert not any(cmd == "claude" for cmd, _, _ in recorder.calls)
    assert "codex mcp add tool-shed -- shed mcp --group core" in recorder.lines()
    assert not any("install chromium" in line for line in recorder.lines())
    assert not any("Chromium" in line for line in said)
    assert any("claude" in line and "not found" in line for line in said)


def test_update_skips_codex_when_its_cli_is_missing(
    recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(update, "which", lambda name: None if name == "codex" else f"/usr/local/bin/{name}")
    said: list[str] = []
    update.run_update(
        tools_dir=tools_tree(tmp_path, "core"),
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "s",
        browser=False,
        out=said.append,
    )
    assert not any(cmd == "codex" for cmd, _, _ in recorder.calls)
    assert "claude mcp add --scope user tool-shed -- shed mcp --group core" in recorder.lines()
    assert any("codex" in line and "not found" in line for line in said)


def test_a_failed_registration_is_reported_and_fails_the_run(
    recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(cmd: str, args: Any = (), **kwargs: Any) -> ShResult:
        recorder.calls.append((cmd, tuple(args), kwargs))
        if cmd == "codex" and tuple(args[:2]) == ("mcp", "add"):
            return ShResult(stdout="", stderr="config.toml is read-only", code=1)
        return ShResult(stdout="", stderr="", code=0)

    monkeypatch.setattr(update, "sh", failing)
    said: list[str] = []
    code = update.run_update(
        tools_dir=tools_tree(tmp_path, "core"),
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "s",
        browser=False,
        out=said.append,
    )
    assert code == 1
    assert any("codex: failed to register tool-shed" in line and "read-only" in line for line in said)


def test_server_names_use_the_last_folder_unless_two_groups_share_it(tmp_path: Path) -> None:
    assert update.server_names(["core", "SN", "SN/autorunner", "research", "jobs"]) == {
        "core": "tool-shed",
        "SN": "tool-shed-sn",
        "SN/autorunner": "tool-shed-autorunner",
        "research": "tool-shed-research",
        "jobs": "tool-shed-jobs",
    }
    assert update.server_names(["A/shared", "B/shared"]) == {
        "A/shared": "tool-shed-a-shared",
        "B/shared": "tool-shed-b-shared",
    }


def test_dry_run_prints_the_plan_without_running_anything(
    recorder: Recorder, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(update, "update_tools", lambda tools_dir=None: [])  # the real ones read the real home
    assert main(["update", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "uv tool install --editable" in out
    assert "claude mcp add --scope user tool-shed -- shed mcp --group core" in out
    assert "codex mcp add tool-shed -- shed mcp --group core" in out
    assert "would install Chromium for the global shed with its own Playwright" in out
    assert recorder.calls == []


def test_update_installs_cloudflared_only_when_missing_and_brew_is_present(
    recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        update, "which", lambda name: None if name == "cloudflared" else f"/opt/homebrew/bin/{name}"
    )
    update.run_update(
        tools_dir=tools_tree(tmp_path, "core"),
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "s",
        browser=False,
        out=lambda _: None,
    )
    assert "brew install cloudflared" in recorder.lines()
    recorder.calls.clear()
    monkeypatch.setattr(update, "which", lambda name: f"/opt/homebrew/bin/{name}")
    update.run_update(
        tools_dir=tools_tree(tmp_path / "again", "core"),
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "s",
        browser=False,
        out=lambda _: None,
    )
    assert "brew install cloudflared" not in recorder.lines()


# --- agent-event hooks ---------------------------------------------------------------------------


def event_tool(tools_dir: Path, name: str, events: tuple[str, ...]) -> None:
    """A loadable tool module that declares EVENT_HOOKS, as agent-watch does."""
    folder = tools_dir / "core" / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "tool.py").write_text(f"TOOL = None\nEVENT_HOOKS = {events!r}\n")


def watched(tmp_path: Path, *, every: str = "5m", enabled: bool = True) -> tuple[Path, Path]:
    """A tools tree with a `watcher` tool and a cron file that schedules it; gives back (cron_file, tools)."""
    tools = tmp_path / "tools"
    event_tool(tools, "watcher", ("SessionStart", "Stop"))
    cron = tmp_path / "cron.toml"
    flag = "" if enabled else "enabled = false\n"
    cron.write_text(f'[jobs.watch]\ntool = "watcher"\nevery = "{every}"\n{flag}')
    return cron, tools


def url_for(tool: str) -> str:
    return f"{update.EVENT_BASE}{tool}"


def hook_urls(settings: dict[str, Any], event: str) -> list[str]:
    return [
        h["url"]
        for group in settings.get("hooks", {}).get(event, [])
        for h in group.get("hooks", [])
        if h.get("type") == "http"
    ]


def apply(cron: Path, tools: Path, settings: Path, *, dry_run: bool = False) -> list[str]:
    said: list[str] = []
    update.apply_event_hooks(cron, tools, settings, dry_run=dry_run, out=said.append)
    return said


def test_wanted_event_hooks_reads_the_events_off_the_scheduled_tool(tmp_path: Path) -> None:
    cron, tools = watched(tmp_path)
    assert update.wanted_event_hooks(cron, tools) == {
        "SessionStart": [url_for("watcher")],
        "Stop": [url_for("watcher")],
    }


def test_a_disabled_job_contributes_no_event_hooks(tmp_path: Path) -> None:
    cron, tools = watched(tmp_path, enabled=False)
    assert update.wanted_event_hooks(cron, tools) == {}


def test_event_hooks_are_added_beside_other_hooks_and_keys(tmp_path: Path) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    other = {"type": "command", "command": "echo hi"}
    before = {
        "hooks": {"Stop": [{"hooks": [other]}], "PreToolUse": [{"matcher": "Bash", "hooks": [other]}]},
        "theme": "dark",
    }
    settings.write_text(json.dumps(before))
    apply(cron, tools, settings)
    after = json.loads(settings.read_text())
    assert after["theme"] == "dark"  # untouched key
    assert after["hooks"]["PreToolUse"] == before["hooks"]["PreToolUse"]  # untouched hook
    assert after["hooks"]["Stop"][0]["hooks"] == [other]  # the command hook is kept, first
    assert hook_urls(after, "Stop") == [url_for("watcher")]  # and the shed's http hook added
    assert hook_urls(after, "SessionStart") == [url_for("watcher")]


def test_applying_event_hooks_twice_changes_nothing_the_second_time(tmp_path: Path) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    apply(cron, tools, settings)
    first = settings.read_text()
    said = apply(cron, tools, settings)
    assert settings.read_text() == first  # not rewritten
    assert any("already current" in line for line in said)


def test_an_older_shed_hook_form_is_replaced(tmp_path: Path) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    stale = {"hooks": {"Stop": [{"hooks": [{"type": "http", "url": url_for("watcher"), "timeout": 99}]}]}}
    settings.write_text(json.dumps(stale))
    apply(cron, tools, settings)
    groups = json.loads(settings.read_text())["hooks"]["Stop"]
    assert len(groups) == 1 and groups[0]["hooks"][0]["timeout"] == update.EVENT_TIMEOUT_S


def test_event_hooks_are_removed_when_nothing_schedules_the_tool(tmp_path: Path) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    other = {"type": "command", "command": "echo hi"}
    apply(cron, tools, settings)
    (tmp_path / "settings.json").write_text(
        json.dumps(
            {
                "hooks": {
                    **json.loads(settings.read_text())["hooks"],
                    "Stop": [{"hooks": [other]}] + json.loads(settings.read_text())["hooks"]["Stop"],
                }
            }
        )
    )
    empty_cron, _ = watched(tmp_path / "off", enabled=False)
    apply(empty_cron, tools, settings)
    after = json.loads(settings.read_text())
    assert "SessionStart" not in after["hooks"]  # the shed's own event is gone
    assert after["hooks"]["Stop"] == [{"hooks": [other]}]  # the user's command hook stays


def test_a_missing_settings_file_is_created_with_only_the_hooks(tmp_path: Path) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "new" / "settings.json"
    apply(cron, tools, settings)
    assert set(json.loads(settings.read_text())) == {"hooks"}
    assert hook_urls(json.loads(settings.read_text()), "Stop") == [url_for("watcher")]


def test_a_settings_file_that_is_not_json_is_left_alone(tmp_path: Path) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    settings.write_text("{ not json")
    said = apply(cron, tools, settings)
    assert settings.read_text() == "{ not json"  # untouched
    assert any("not valid JSON" in line for line in said)


def test_a_settings_file_whose_hooks_is_not_an_object_is_left_alone(tmp_path: Path) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"hooks": [1, 2, 3]}))
    said = apply(cron, tools, settings)
    assert json.loads(settings.read_text()) == {"hooks": [1, 2, 3]}
    assert any("'hooks' is not an object" in line for line in said)


def test_the_previous_settings_are_kept_as_a_backup(tmp_path: Path) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"theme": "dark"}))
    apply(cron, tools, settings)
    assert json.loads((tmp_path / "settings.json.bak").read_text()) == {"theme": "dark"}


def test_dry_run_plans_the_event_hooks_and_writes_nothing(tmp_path: Path) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    said = apply(cron, tools, settings, dry_run=True)
    assert not settings.exists()
    assert any("would set 2 event hook(s)" in line and "SessionStart, Stop" in line for line in said)


# --- tools that run on update ----------------------------------------------------------------------

ON_UPDATE_TOOL = """
from pydantic import BaseModel, Field

from shed import Tool, ToolError


class Input(BaseModel):
    dry_run: bool = Field(False, description="Change nothing")


def run(params, ctx):
    if {raises!r}:
        raise ToolError("the docs folder is missing")
    return f"dry run {{params.dry_run}}"


TOOL = Tool(name="{name}", description="d", input=Input, run=run, render=lambda r: r + "\\nsecond line")
ON_UPDATE = True
"""


def on_update_tool(tools_dir: Path, name: str, *, raises: bool = False) -> None:
    """A real tool that declares ON_UPDATE, as vault-setup does."""
    folder = tools_dir / "core" / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "tool.py").write_text(ON_UPDATE_TOOL.format(name=name, raises=raises))


def run_tree(tmp_path: Path, tools: Path, *, dry_run: bool = False) -> tuple[int, list[str]]:
    said: list[str] = []
    code = update.run_update(
        tools_dir=tools,
        skills_dir=tmp_path / "no-skills",
        skills_target=tmp_path / "claude-skills",
        browser=False,
        cloudflared=False,
        dry_run=dry_run,
        out=said.append,
    )
    return code, said


def test_update_runs_each_tool_that_declares_on_update_and_prints_its_text_under_its_name(
    recorder: Recorder, tmp_path: Path
) -> None:
    tools = tools_tree(tmp_path, "core")  # tool0 is a plain tool: it must not run
    on_update_tool(tools, "setup-thing")
    code, said = run_tree(tmp_path, tools)
    assert code == 0
    assert said[-3:] == [
        "setup-thing: dry run False",
        "setup-thing: second line",
        "Next: run `shed start` so the dashboard and scheduler load the new code.",
    ]
    assert update.update_tools(tools) == ["setup-thing"]


def test_a_dry_run_update_runs_those_tools_as_a_dry_run(recorder: Recorder, tmp_path: Path) -> None:
    tools = tools_tree(tmp_path, "core")
    on_update_tool(tools, "setup-thing")
    code, said = run_tree(tmp_path, tools, dry_run=True)
    assert code == 0
    assert "setup-thing: dry run True" in said
    assert recorder.calls == []


def test_a_tool_that_fails_on_update_is_reported_and_fails_the_update_after_the_rest_ran(
    recorder: Recorder, tmp_path: Path
) -> None:
    tools = tools_tree(tmp_path, "core")
    on_update_tool(tools, "setup-thing", raises=True)
    code, said = run_tree(tmp_path, tools)
    assert code == 1
    assert "setup-thing: failed: the docs folder is missing" in said
    assert "claude: registered tool-shed" in " ".join(said)
    assert said[-1] == "Next: run `shed start` so the dashboard and scheduler load the new code."


def test_a_tool_that_declares_on_update_but_cannot_load_is_reported_and_fails_the_update(
    recorder: Recorder, tmp_path: Path
) -> None:
    tools = tools_tree(tmp_path, "core")
    folder = tools / "core" / "broken-setup"
    folder.mkdir(parents=True)
    (folder / "tool.py").write_text("import not_a_module_anywhere\nON_UPDATE = True\n")
    code, said = run_tree(tmp_path, tools)
    assert code == 1
    assert any(line.startswith("broken-setup: failed: ") for line in said)


def test_a_dry_run_update_fails_when_a_tool_that_runs_on_update_fails(
    recorder: Recorder, tmp_path: Path
) -> None:
    tools = tools_tree(tmp_path, "core")
    on_update_tool(tools, "setup-thing", raises=True)
    code, said = run_tree(tmp_path, tools, dry_run=True)
    assert code == 1
    assert "setup-thing: failed: the docs folder is missing" in said


def test_a_tool_on_update_without_a_dry_run_input_is_refused_rather_than_run(
    recorder: Recorder, tmp_path: Path
) -> None:
    tools = tools_tree(tmp_path, "core")
    folder = tools / "core" / "no-dry-run"
    folder.mkdir(parents=True)
    (folder / "tool.py").write_text(
        "from pydantic import BaseModel\nfrom shed import Tool\n\n\nclass Input(BaseModel):\n    pass\n\n\n"
        "def run(params, ctx):\n    raise AssertionError('must not run')\n\n\n"
        "TOOL = Tool(name='no-dry-run', description='d', input=Input, run=run)\nON_UPDATE = True\n"
    )
    code, said = run_tree(tmp_path, tools, dry_run=True)
    assert code == 1
    assert "no-dry-run: failed: it declares ON_UPDATE but its Input has no dry_run field; add one" in said


def test_the_flag_counts_only_when_the_loaded_module_sets_it(recorder: Recorder, tmp_path: Path) -> None:
    tools = tools_tree(tmp_path, "core")
    on_update_tool(tools, "annotated")
    path = tools / "core" / "annotated" / "tool.py"
    path.write_text(path.read_text().replace("ON_UPDATE = True", "ON_UPDATE: bool = True"))
    on_update_tool(tools, "only-in-text")
    path = tools / "core" / "only-in-text" / "tool.py"
    path.write_text('"""\nON_UPDATE = True\n"""\n' + path.read_text().replace("ON_UPDATE = True", ""))
    code, said = run_tree(tmp_path, tools)
    assert code == 0
    assert "annotated: dry run False" in said
    assert not any(line.startswith("only-in-text:") for line in said)


def test_a_tool_that_mentions_but_never_sets_the_flag_cannot_fail_the_update(
    recorder: Recorder, tmp_path: Path
) -> None:
    tools = tools_tree(tmp_path, "core")
    folder = tools / "core" / "not-opted-in"
    folder.mkdir(parents=True)
    (folder / "tool.py").write_text("TOOL = None  # not a valid tool\nON_UPDATE = False\n")
    code, said = run_tree(tmp_path, tools)
    assert code == 0
    assert not any(line.startswith("not-opted-in:") for line in said)
