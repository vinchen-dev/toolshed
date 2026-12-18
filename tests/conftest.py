from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from shed import ShResult, ToolError, update
from shed.registry import MANIFEST
from shed.scaffold import scaffold_tool

FeatureTree = Callable[..., Path]
AgentConfigs = Callable[[Path, dict[str, str]], None]
PlanLines = Callable[..., list[str]]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def features_list(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Points this machine's features list at a temp file, absent until a test writes it."""
    path = tmp_path / "features.toml"
    monkeypatch.setenv("SHED_FEATURES_FILE", str(path))
    return path


def add_feature(
    tools_dir: Path, name: str, *tools: str, starter: bool = True, needs: Sequence[str] = ()
) -> Path:
    """tools/<name>/ with its feature.toml, plus each named tool scaffolded from the template inside it."""
    folder = tools_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    listed = ", ".join(f'"{need}"' for need in needs)
    (folder / MANIFEST).write_text(
        f'title = "{name}"\ndescription = "The {name} feature, for tests"\n'
        f"starter = {str(starter).lower()}\nneeds = [{listed}]\n",
        encoding="utf-8",
    )
    for tool in tools:
        scaffold_tool(f"{name}/{tool}", tools_dir=tools_dir)
    return folder


@pytest.fixture
def feature_tree() -> FeatureTree:
    """Adds a feature, and tools scaffolded inside it, to a tools/ folder: feature_tree(tools, "kit", "x")."""
    return add_feature


# --- `shed update`, shared by its test files ------------------------------------------------------


class Recorder:
    """Stands in for `sh` in `shed update`: records each command and answers it with success."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[str, ...], dict[str, Any]]] = []

    def __call__(self, cmd: str, args: Any = (), **kwargs: Any) -> ShResult:
        self.calls.append((cmd, tuple(args), kwargs))
        return ShResult(stdout="", stderr="", code=0)

    def lines(self) -> list[str]:
        return [" ".join([cmd, *args]) for cmd, args, _ in self.calls]


def _no_global_shed() -> Path:
    raise ToolError("the global `shed` is not on PATH")


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Recorder:
    """Record every command instead of running it, with no global shed and away from the real config files."""
    rec = Recorder()
    monkeypatch.setattr(update, "sh", rec)
    monkeypatch.setattr(update, "which", lambda name: f"/usr/local/bin/{name}")
    monkeypatch.setattr(update, "shed_executable", _no_global_shed)
    monkeypatch.setattr(
        update, "CRON_FILE", tmp_path / "absent-cron.toml"
    )  # no real jobs or settings touched
    monkeypatch.setattr(update, "CLAUDE_SETTINGS", tmp_path / "absent-settings.json")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # the agents' configs are read from here
    return rec


@pytest.fixture
def tools_tree(feature_tree: FeatureTree) -> FeatureTree:
    """Builds a tools/ folder with one tool per feature, enough to find the groups."""

    def build(root: Path, *groups: str) -> Path:
        tools = root / "tools"
        for n, group in enumerate(groups):
            folder = feature_tree(tools, group) / f"tool{n}"
            folder.mkdir()
            (folder / "tool.py").write_text("TOOL = None\n")
        return tools

    return build


def _agent_configs(home: Path, servers: dict[str, str]) -> None:
    """Both agents' user configs holding shed registrations: server name -> the group it serves."""
    (home / ".codex").mkdir(parents=True, exist_ok=True)
    line = {
        name: {"type": "stdio", "command": "shed", "args": ["mcp", "--group", g]}
        for name, g in servers.items()
    }
    (home / ".claude.json").write_text(json.dumps({"mcpServers": line}))
    (home / ".codex" / "config.toml").write_text(
        "".join(
            f'[mcp_servers.{n}]\ncommand = "shed"\nargs = ["mcp", "--group", "{g}"]\n\n'
            for n, g in servers.items()
        )
    )


@pytest.fixture
def agent_configs() -> AgentConfigs:
    """Writes both agents' user configs holding shed registrations: agent_configs(home, {name: group})."""
    return _agent_configs


def _plan_lines(tmp_path: Path, tools: Path, *, dry_run: bool = True, **kwargs: Any) -> list[str]:
    """`shed update` on a tools tree in a temp folder, with a fake home; gives back what it said."""
    said: list[str] = []
    update.run_update(
        tools_dir=tools,
        skills_dir=tmp_path / "skills",
        skills_target=tmp_path / "claude-skills",
        browser=False,
        cloudflared=False,
        home=tmp_path / "home",
        dry_run=dry_run,
        out=said.append,
        **kwargs,
    )
    return said


@pytest.fixture
def plan_lines() -> PlanLines:
    """Runs `shed update` on a tools tree with a fake home: plan_lines(tmp_path, tools, dry_run=True)."""
    return _plan_lines


# --- the dashboard app in a headless browser (the only tests allowed a browser: docs/standards.md) -------

NO_CHROMIUM = "Chromium is missing: run `uv run playwright install chromium`"


def launch_chromium(playwright: Any) -> Any:
    """Headless Chromium, or a failed test naming the command that installs it; never a skip."""
    from playwright.sync_api import Error

    try:
        return playwright.chromium.launch()
    except Error as exc:
        pytest.fail(f"{NO_CHROMIUM} ({str(exc).splitlines()[0]})")


@pytest.fixture
def chromium_launcher() -> Callable[[Any], Any]:
    """The launch the `chromium` fixture uses, to test what a machine without Chromium is told."""
    return launch_chromium


@pytest.fixture(scope="module")
def chromium() -> Iterator[Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = launch_chromium(playwright)
        yield browser
        browser.close()


@pytest.fixture
def browser_page(chromium: Any) -> Iterator[Any]:
    """A fresh page that may only reach this machine: anything else it asks for fails the test."""
    context = chromium.new_context()
    outside: list[str] = []
    context.on("request", lambda req: req.url.startswith("http://127.0.0.1:") or outside.append(req.url))
    page = context.new_page()
    yield page
    context.close()
    assert outside == [], "the dashboard fetched something from the network"


@pytest.fixture
def app_server(tmp_path: Path, feature_tree: FeatureTree) -> Iterator[Any]:
    """A dashboard with one job (echo, running kit/echo-x), its Settings page on a fake home."""
    from shed.ui import UIServer

    tools = feature_tree(tmp_path / "tools", "kit", "echo-x", "zeta-x").parent
    cron = tmp_path / "cron.toml"
    cron.write_text('[jobs.echo]\ntool = "echo-x"\nevery = "1h"\nargs = { text = "hi", upper = true }\n')
    state, home = tmp_path / "state", tmp_path / "home"
    srv = UIServer(("127.0.0.1", 0), cron_file=cron, state_dir=state, tools_dir=tools, home=home)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.stop()


# --- the Settings page's tool cards, shared by its API and browser tests ---------------------------------

SETTINGS_SECTION = """from pathlib import Path
from shed import ToolError
TITLE = 'Echo settings'
SAVED = Path(__file__).with_name('saved.txt')
ROUTE = '/settings/' + SAVED.parent.parent.name + '/' + SAVED.parent.name
def section(query):
    saved = SAVED.read_text() if SAVED.exists() else 'nothing'
    return (f'<p class="saved">saved: {saved}</p><p class="query">q {query.get("q", "-")}</p>'
            f'<form method="post" action="{ROUTE}"><label>Value <input name="value"></label>'
            '<button>Save</button></form>')
def submit(form):
    if form.get('value') == 'bad':
        raise ToolError('that value is refused')
    SAVED.write_text(form.get('value', ''))
    return 'saved ' + form.get('value', '')
"""
"""A tool's settings section: it shows its saved value and the query, saves one value, refuses "bad"."""
WithSettings = Callable[..., Path]


def _with_settings(server: Any, tool: str, title: str | None = "Echo settings", *, text: str = "") -> Path:
    """Give a tool of the server's tree a settings_page.py: the fake one under `title` (None: no TITLE), or
    `text`. Gives back the path of the value it saves."""
    (folder,) = server.tools_dir.glob(f"*/{tool}")
    named = f"TITLE = {title!r}\n" if title else ""
    (folder / "settings_page.py").write_text(
        text or SETTINGS_SECTION.replace("TITLE = 'Echo settings'\n", named)
    )
    return folder / "saved.txt"


@pytest.fixture
def with_settings() -> WithSettings:
    """Gives a tool a settings card: with_settings(server, "echo-x", "Echo settings")."""
    return _with_settings


@pytest.fixture
def no_setup_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    """No machine checks to run, so the Settings page's strip says everything is set up."""
    from shed import setup_report

    monkeypatch.setattr(setup_report, "setup_sections", lambda machine: [])
