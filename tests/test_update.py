from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from shed import ShResult, ToolError, update
from shed.cli import main
from shed.registry import SHED_ROOT

if TYPE_CHECKING:
    from conftest import PlanLines, Recorder

Tree = Callable[..., Path]
Watched = Callable[..., tuple[Path, Path]]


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


def test_update_reinstalls_links_skills_and_registers_every_group(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree
) -> None:
    tools = tools_tree(tmp_path, "git", "sls", "autorunner", "research")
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
        "git": "tool-shed-git",
        "sls": "tool-shed-sls",
        "autorunner": "tool-shed-autorunner",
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


def run_with_browser(tmp_path: Path, tools_tree: Tree) -> list[str]:
    said: list[str] = []
    update.run_update(
        tools_dir=tools_tree(tmp_path, "kit"),
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "s",
        browser=True,
        out=said.append,
    )
    return said


def test_update_installs_chromium_for_the_global_shed_with_its_own_playwright(
    recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tools_tree: Tree
) -> None:
    shim = global_shed(tmp_path, playwright=True)
    monkeypatch.setattr(update, "shed_executable", lambda: shim)
    said = run_with_browser(tmp_path, tools_tree)
    own_playwright = (tmp_path / "uv-tools" / "tool-shed" / "bin" / "playwright").resolve()
    lines = recorder.lines()
    assert f"{own_playwright} install chromium" in lines
    assert lines.index(f"{own_playwright} install chromium") > lines.index(
        f"uv tool install --editable {SHED_ROOT} --reinstall"
    )
    assert "install Chromium for the global shed: ok" in said


def test_update_says_so_when_there_is_no_global_shed_to_install_chromium_for(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree
) -> None:
    said = run_with_browser(tmp_path, tools_tree)
    assert any("install Chromium for the global shed: skipped" in line for line in said)
    assert [line for line in recorder.lines() if "install chromium" in line] == [
        "uv run playwright install chromium"
    ]


def test_update_skips_the_global_chromium_when_that_shed_has_no_playwright(
    recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tools_tree: Tree
) -> None:
    shim = global_shed(tmp_path, playwright=False)
    monkeypatch.setattr(update, "shed_executable", lambda: shim)
    said = run_with_browser(tmp_path, tools_tree)
    assert any("install Chromium for the global shed: skipped" in line for line in said)


def test_update_skips_claude_registration_when_the_cli_is_missing(
    recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tools_tree: Tree
) -> None:
    monkeypatch.setattr(update, "which", lambda name: None if name == "claude" else f"/usr/local/bin/{name}")
    tools = tools_tree(tmp_path, "kit")
    said: list[str] = []
    update.run_update(
        tools_dir=tools,
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "s",
        browser=False,
        out=said.append,
    )
    assert not any(cmd == "claude" for cmd, _, _ in recorder.calls)
    assert "codex mcp add tool-shed-kit -- shed mcp --group kit" in recorder.lines()
    assert not any("install chromium" in line for line in recorder.lines())
    assert not any("Chromium" in line for line in said)
    assert any("claude" in line and "not found" in line for line in said)


def test_update_skips_codex_when_its_cli_is_missing(
    recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tools_tree: Tree
) -> None:
    monkeypatch.setattr(update, "which", lambda name: None if name == "codex" else f"/usr/local/bin/{name}")
    said: list[str] = []
    update.run_update(
        tools_dir=tools_tree(tmp_path, "kit"),
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "s",
        browser=False,
        out=said.append,
    )
    assert not any(cmd == "codex" for cmd, _, _ in recorder.calls)
    assert "claude mcp add --scope user tool-shed-kit -- shed mcp --group kit" in recorder.lines()
    assert any("codex" in line and "not found" in line for line in said)


def test_a_failed_registration_is_reported_and_fails_the_run(
    recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tools_tree: Tree
) -> None:
    def failing(cmd: str, args: Any = (), **kwargs: Any) -> ShResult:
        recorder.calls.append((cmd, tuple(args), kwargs))
        if cmd == "codex" and tuple(args[:2]) == ("mcp", "add"):
            return ShResult(stdout="", stderr="config.toml is read-only", code=1)
        return ShResult(stdout="", stderr="", code=0)

    monkeypatch.setattr(update, "sh", failing)
    said: list[str] = []
    code = update.run_update(
        tools_dir=tools_tree(tmp_path, "kit"),
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "s",
        browser=False,
        out=said.append,
    )
    assert code == 1
    assert any("codex: failed to register tool-shed-kit" in line and "read-only" in line for line in said)


def test_each_group_is_served_as_tool_shed_and_its_name() -> None:
    assert update.server_names(["git", "sls", "autorunner", "jobs"]) == {
        "git": "tool-shed-git",
        "sls": "tool-shed-sls",
        "autorunner": "tool-shed-autorunner",
        "jobs": "tool-shed-jobs",
    }


def test_dry_run_prints_the_plan_without_running_anything(
    recorder: Recorder, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(update, "update_tools", lambda tools_dir=None: [])  # the real ones read the real home
    assert main(["update", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "uv tool install --editable" in out
    assert "claude mcp add --scope user tool-shed-git -- shed mcp --group git" in out
    assert "codex mcp add tool-shed-git -- shed mcp --group git" in out
    assert "would install Chromium for the global shed with its own Playwright" in out
    assert recorder.calls == []


def test_update_installs_cloudflared_only_when_missing_and_brew_is_present(
    recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tools_tree: Tree, watched: Watched
) -> None:
    monkeypatch.setattr(
        update, "which", lambda name: None if name == "cloudflared" else f"/opt/homebrew/bin/{name}"
    )
    update.run_update(
        tools_dir=tools_tree(tmp_path, "kit"),
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "s",
        browser=False,
        out=lambda _: None,
    )
    assert "brew install cloudflared" in recorder.lines()
    recorder.calls.clear()
    monkeypatch.setattr(update, "which", lambda name: f"/opt/homebrew/bin/{name}")
    update.run_update(
        tools_dir=tools_tree(tmp_path / "again", "kit"),
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "s",
        browser=False,
        out=lambda _: None,
    )
    assert "brew install cloudflared" not in recorder.lines()


# --- agent-event hooks ---------------------------------------------------------------------------


def event_tool(tools_dir: Path, name: str, events: tuple[str, ...]) -> None:
    """A loadable tool module that declares EVENT_HOOKS, as agent-watch does, in an existing kit feature."""
    folder = tools_dir / "kit" / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "tool.py").write_text(f"TOOL = None\nEVENT_HOOKS = {events!r}\n")


@pytest.fixture
def watched(feature_tree: Tree) -> Watched:
    """Builds a tools tree with a `watcher` tool and a cron file that schedules it: (cron_file, tools)."""

    def build(tmp_path: Path, *, every: str = "5m", enabled: bool = True) -> tuple[Path, Path]:
        tools = tmp_path / "tools"
        feature_tree(tools, "kit")
        event_tool(tools, "watcher", ("SessionStart", "Stop"))
        cron = tmp_path / "cron.toml"
        flag = "" if enabled else "enabled = false\n"
        cron.write_text(f'[jobs.watch]\ntool = "watcher"\nevery = "{every}"\n{flag}')
        return cron, tools

    return build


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


def test_wanted_event_hooks_reads_the_events_off_the_scheduled_tool(tmp_path: Path, watched: Watched) -> None:
    cron, tools = watched(tmp_path)
    assert update.wanted_event_hooks(cron, tools) == {
        "SessionStart": [url_for("watcher")],
        "Stop": [url_for("watcher")],
    }


def test_a_disabled_job_contributes_no_event_hooks(tmp_path: Path, watched: Watched) -> None:
    cron, tools = watched(tmp_path, enabled=False)
    assert update.wanted_event_hooks(cron, tools) == {}


def test_event_hooks_are_added_beside_other_hooks_and_keys(tmp_path: Path, watched: Watched) -> None:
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


def test_applying_event_hooks_twice_changes_nothing_the_second_time(tmp_path: Path, watched: Watched) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    apply(cron, tools, settings)
    first = settings.read_text()
    said = apply(cron, tools, settings)
    assert settings.read_text() == first  # not rewritten
    assert any("already current" in line for line in said)


def test_an_older_shed_hook_form_is_replaced(tmp_path: Path, watched: Watched) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    stale = {"hooks": {"Stop": [{"hooks": [{"type": "http", "url": url_for("watcher"), "timeout": 99}]}]}}
    settings.write_text(json.dumps(stale))
    apply(cron, tools, settings)
    groups = json.loads(settings.read_text())["hooks"]["Stop"]
    assert len(groups) == 1 and groups[0]["hooks"][0]["timeout"] == update.EVENT_TIMEOUT_S


def test_event_hooks_are_removed_when_nothing_schedules_the_tool(tmp_path: Path, watched: Watched) -> None:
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


def test_a_missing_settings_file_is_created_with_only_the_hooks(tmp_path: Path, watched: Watched) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "new" / "settings.json"
    apply(cron, tools, settings)
    assert set(json.loads(settings.read_text())) == {"hooks"}
    assert hook_urls(json.loads(settings.read_text()), "Stop") == [url_for("watcher")]


def test_a_settings_file_that_is_not_json_is_left_alone(tmp_path: Path, watched: Watched) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    settings.write_text("{ not json")
    said = apply(cron, tools, settings)
    assert settings.read_text() == "{ not json"  # untouched
    assert any("not valid JSON" in line for line in said)


def test_a_settings_file_whose_hooks_is_not_an_object_is_left_alone(tmp_path: Path, watched: Watched) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"hooks": [1, 2, 3]}))
    said = apply(cron, tools, settings)
    assert json.loads(settings.read_text()) == {"hooks": [1, 2, 3]}
    assert any("'hooks' is not an object" in line for line in said)


def test_the_previous_settings_are_kept_as_a_backup(tmp_path: Path, watched: Watched) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"theme": "dark"}))
    apply(cron, tools, settings)
    assert json.loads((tmp_path / "settings.json.bak").read_text()) == {"theme": "dark"}


def test_dry_run_plans_the_event_hooks_and_writes_nothing(tmp_path: Path, watched: Watched) -> None:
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
    """A real tool that declares ON_UPDATE, as vault-setup does, in an existing kit feature."""
    folder = tools_dir / "kit" / name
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
    recorder: Recorder, tmp_path: Path, tools_tree: Tree
) -> None:
    tools = tools_tree(tmp_path, "kit")  # tool0 is a plain tool: it must not run
    on_update_tool(tools, "setup-thing")
    code, said = run_tree(tmp_path, tools)
    assert code == 0
    assert said[-3:] == [
        "setup-thing: dry run False",
        "setup-thing: second line",
        "Next: run `shed start` so the dashboard and scheduler load the new code.",
    ]
    assert update.update_tools(tools) == ["setup-thing"]


def test_a_dry_run_update_runs_those_tools_as_a_dry_run(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree
) -> None:
    tools = tools_tree(tmp_path, "kit")
    on_update_tool(tools, "setup-thing")
    code, said = run_tree(tmp_path, tools, dry_run=True)
    assert code == 0
    assert "setup-thing: dry run True" in said
    assert recorder.calls == []


def test_a_tool_that_fails_on_update_is_reported_and_fails_the_update_after_the_rest_ran(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree
) -> None:
    tools = tools_tree(tmp_path, "kit")
    on_update_tool(tools, "setup-thing", raises=True)
    code, said = run_tree(tmp_path, tools)
    assert code == 1
    assert "setup-thing: failed: the docs folder is missing" in said
    assert "claude: registered tool-shed" in " ".join(said)
    assert said[-1] == "Next: run `shed start` so the dashboard and scheduler load the new code."


def test_a_tool_that_declares_on_update_but_cannot_load_is_reported_and_fails_the_update(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree
) -> None:
    tools = tools_tree(tmp_path, "kit")
    folder = tools / "kit" / "broken-setup"
    folder.mkdir(parents=True)
    (folder / "tool.py").write_text("import not_a_module_anywhere\nON_UPDATE = True\n")
    code, said = run_tree(tmp_path, tools)
    assert code == 1
    assert any(line.startswith("broken-setup: failed: ") for line in said)


def test_a_dry_run_update_fails_when_a_tool_that_runs_on_update_fails(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree
) -> None:
    tools = tools_tree(tmp_path, "kit")
    on_update_tool(tools, "setup-thing", raises=True)
    code, said = run_tree(tmp_path, tools, dry_run=True)
    assert code == 1
    assert "setup-thing: failed: the docs folder is missing" in said


def test_a_tool_on_update_without_a_dry_run_input_is_refused_rather_than_run(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree
) -> None:
    tools = tools_tree(tmp_path, "kit")
    folder = tools / "kit" / "no-dry-run"
    folder.mkdir(parents=True)
    (folder / "tool.py").write_text(
        "from pydantic import BaseModel\nfrom shed import Tool\n\n\nclass Input(BaseModel):\n    pass\n\n\n"
        "def run(params, ctx):\n    raise AssertionError('must not run')\n\n\n"
        "TOOL = Tool(name='no-dry-run', description='d', input=Input, run=run)\nON_UPDATE = True\n"
    )
    code, said = run_tree(tmp_path, tools, dry_run=True)
    assert code == 1
    assert "no-dry-run: failed: it declares ON_UPDATE but its Input has no dry_run field; add one" in said


def test_the_flag_counts_only_when_the_loaded_module_sets_it(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree
) -> None:
    tools = tools_tree(tmp_path, "kit")
    on_update_tool(tools, "annotated")
    path = tools / "kit" / "annotated" / "tool.py"
    path.write_text(path.read_text().replace("ON_UPDATE = True", "ON_UPDATE: bool = True"))
    on_update_tool(tools, "only-in-text")
    path = tools / "kit" / "only-in-text" / "tool.py"
    path.write_text('"""\nON_UPDATE = True\n"""\n' + path.read_text().replace("ON_UPDATE = True", ""))
    code, said = run_tree(tmp_path, tools)
    assert code == 0
    assert "annotated: dry run False" in said
    assert not any(line.startswith("only-in-text:") for line in said)


def test_a_tool_that_mentions_but_never_sets_the_flag_cannot_fail_the_update(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree
) -> None:
    tools = tools_tree(tmp_path, "kit")
    folder = tools / "kit" / "not-opted-in"
    folder.mkdir(parents=True)
    (folder / "tool.py").write_text("TOOL = None  # not a valid tool\nON_UPDATE = False\n")
    code, said = run_tree(tmp_path, tools)
    assert code == 0
    assert not any(line.startswith("not-opted-in:") for line in said)


# --- features ---------------------------------------------------------------------------------------


def test_update_registers_only_the_switched_on_features_and_the_jobs(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree, features_list: Path, plan_lines: PlanLines
) -> None:
    tools = tools_tree(tmp_path, "git", "lark")
    features_list.write_text('on = ["git"]\n')
    said = plan_lines(tmp_path, tools)
    assert "would run: claude mcp add --scope user tool-shed-git -- shed mcp --group git" in said
    assert "would run: codex mcp add tool-shed-jobs -- shed mcp --group jobs" in said
    assert not any("tool-shed-lark" in line for line in said)


def test_update_links_only_the_switched_on_features_skills_and_leaves_the_others_links(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree, features_list: Path, plan_lines: PlanLines
) -> None:
    tools = tools_tree(tmp_path, "git", "lark")
    features_list.write_text('on = ["git"]\n')
    for group, name in (("git", "git-skill"), ("lark", "lark-skill")):
        (tmp_path / "skills" / group / name).mkdir(parents=True)
        (tmp_path / "skills" / group / name / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: x\n---\n"
        )
    target = tmp_path / "claude-skills"
    target.mkdir()
    (target / "lark-skill").symlink_to(tmp_path / "skills" / "lark" / "lark-skill", target_is_directory=True)
    said = plan_lines(tmp_path, tools, dry_run=False)
    assert (target / "git-skill").is_symlink() and (target / "lark-skill").is_symlink()
    assert "skill git-skill: linked" in said and not any("lark-skill" in line for line in said)


def test_a_switched_off_features_event_hooks_are_kept_and_none_are_added_for_it(
    tmp_path: Path, watched: Watched, features_list: Path
) -> None:
    cron, tools = watched(tmp_path)
    settings = tmp_path / "settings.json"
    apply(cron, tools, settings)
    installed = json.loads(settings.read_text())
    features_list.write_text("on = []\n")
    assert update.wanted_event_hooks(cron, tools) == {}
    said = apply(cron, tools, settings)
    assert json.loads(settings.read_text()) == installed
    assert any("already current" in line for line in said)


def test_update_runs_the_update_step_only_of_switched_on_features(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree, features_list: Path
) -> None:
    tools = tools_tree(tmp_path, "kit")
    on_update_tool(tools, "setup-thing")
    features_list.write_text("on = []\n")
    assert update.update_tools(tools) == []
    code, said = run_tree(tmp_path, tools)
    assert code == 0 and not any(line.startswith("setup-thing:") for line in said)


def test_update_refuses_a_features_list_it_cannot_read_before_running_anything(
    recorder: Recorder, tmp_path: Path, tools_tree: Tree, features_list: Path
) -> None:
    features_list.write_text("on = [")
    with pytest.raises(ToolError) as refused:
        run_tree(tmp_path, tools_tree(tmp_path, "git"))
    assert str(refused.value).startswith(
        f"Can't read the features list {features_list}: it is not valid TOML"
    )
    assert recorder.calls == []


def test_hooks_are_added_for_a_switched_on_feature_while_an_off_ones_and_foreign_hooks_stay(
    tmp_path: Path, feature_tree: Tree, features_list: Path
) -> None:
    tools = tmp_path / "tools"
    feature_tree(tools, "kit")
    feature_tree(tools, "late", starter=False)
    for feature, name in (("kit", "kit-watcher"), ("late", "late-watcher")):
        folder = tools / feature / name
        folder.mkdir(parents=True)
        (folder / "tool.py").write_text("TOOL = None\nEVENT_HOOKS = ('Stop',)\n")
    cron = tmp_path / "cron.toml"
    cron.write_text(
        '[jobs.kit]\ntool = "kit-watcher"\nevery = "5m"\n[jobs.late]\ntool = "late-watcher"\nevery = "5m"\n'
    )
    own = {"hooks": [{"type": "command", "command": "echo hi"}]}
    late = {"hooks": [{"type": "http", "url": url_for("late-watcher"), "timeout": update.EVENT_TIMEOUT_S}]}
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"hooks": {"Stop": [own, late]}, "model": "x"}))
    apply(cron, tools, settings)
    after = json.loads(settings.read_text())
    assert hook_urls(after, "Stop") == [url_for("late-watcher"), url_for("kit-watcher")]
    assert own in after["hooks"]["Stop"] and after["model"] == "x"
