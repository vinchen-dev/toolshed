"""The dashboard's Settings page as data: its tabs, what the tab on screen shows, and where a save goes.

A tool adds its settings with a `settings_page.py` beside its tool.py, and its switched-on feature then gets
a tab.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from shed import ui_data
from shed.features import choice, off_tools
from shed.lib.errors import ToolError
from shed.registry import load_tool_part, tool_dirs

if TYPE_CHECKING:
    from datetime import datetime
    from pathlib import Path

    from shed.setup_report import Machine
    from shed.ui import PageFn, SubmitFn, UIServer

FIXED_TABS = {"machine": "This machine", "features": "Features", "jobs": "Jobs", "appearance": "Appearance"}
_LEADING = 2  # the fixed tabs before the feature tabs: This machine and Features
SETTINGS_PART = "settings_page"


@dataclass(frozen=True, slots=True)
class ToolSettings:
    """A tool's settings_page.py: its card's title, its HTML for the page's query, and its save."""

    title: str
    section: PageFn
    submit: SubmitFn


@dataclass(frozen=True, slots=True)
class FeatureTab:
    """A switched-on feature's tab: its manifest title and the tools with settings, by name."""

    label: str
    tools: list[str]


def tool_settings(tool: str, tools_dir: Path) -> ToolSettings | None:
    """The tool's settings_page.py, or None when it has none; a file that fails to import raises."""
    found = load_tool_part(tool, SETTINGS_PART, tools_dir)
    if found is None:
        return None
    return ToolSettings(
        title=str(getattr(found, "TITLE", tool)),
        section=cast("PageFn", found.section),
        submit=cast("SubmitFn", found.submit),
    )


def feature_tabs(tools_dir: Path) -> dict[str, FeatureTab]:
    """Each switched-on feature with a tool that ships settings, in feature order; a fixed tab's name wins."""
    folders = tool_dirs(tools_dir)
    found: dict[str, FeatureTab] = {}
    for name, state in choice(tools_dir).states.items():
        tools = sorted(
            tool
            for tool in state.feature.tools
            if tool in folders and (folders[tool] / f"{SETTINGS_PART}.py").is_file()
        )
        if state.on and tools and name not in FIXED_TABS:
            found[name] = FeatureTab(state.feature.title, tools)
    return found


def settings_target(tools_dir: Path, feature: str, tool: str) -> ToolSettings | None:
    """What a save to /settings/<feature>/<tool> reaches: the settings of that tool when it belongs to that
    feature, else None. The one name from the address is both checked and loaded."""
    state = choice(tools_dir).states.get(feature)
    if state is None or tool not in state.feature.tools:
        return None
    return tool_settings(tool, tools_dir)


def tabs(features: dict[str, FeatureTab]) -> list[dict[str, str]]:
    """Every tab in order: This machine, Features, the feature tabs, then Jobs and Appearance."""
    fixed = [{"key": key, "label": label} for key, label in FIXED_TABS.items()]
    shown = [{"key": name, "label": tab.label} for name, tab in features.items()]
    return fixed[:_LEADING] + shown + fixed[_LEADING:]


def jobs_tab(srv: UIServer) -> dict[str, Any]:
    """Every job's schedule as cron.toml sets it, and that file's path; a broken file raises ToolError."""
    off = off_tools(srv.tools_dir)
    jobs = [
        {
            "name": job.name,
            "tool": job.tool,
            "every": job.every,
            "args": job.args,
            "enabled": job.enabled,
            "off_feature": off.get(job.tool),
        }
        for job in srv.jobs()
    ]
    return {"jobs": jobs, "cron_file": str(srv.cron_file)}


def _card(tool: str, tools_dir: Path, query: dict[str, str]) -> dict[str, str]:
    """One card of a feature tab: the tool's section, or the error that kept it from showing."""
    try:
        found = tool_settings(tool, tools_dir)
        if found is None:
            raise ToolError(f"{tool} has no {SETTINGS_PART}.py")
        return {"tool": tool, "title": found.title, "html": found.section(dict(query))}
    except Exception as exc:  # the isolation boundary: one broken tool never hides the others' settings
        return {"tool": tool, "title": tool, "error": f"{type(exc).__name__}: {exc}"}


def settings_page(
    srv: UIServer, machine: Machine, tab: str, query: dict[str, str], now: datetime
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """(data, strip) of one Settings tab, or None when no tab has that key."""
    features = feature_tabs(srv.tools_dir)
    if tab not in FIXED_TABS and tab not in features:
        return None
    data: dict[str, Any] = {"tab": tab, "tabs": tabs(features)}
    if tab == "jobs":
        data |= jobs_tab(srv)
    elif tab in features:
        data["tool_settings"] = [_card(tool, srv.tools_dir, query) for tool in features[tab].tools]
    uninstall = query.get("uninstall", "") if tab == "features" else ""
    setup, strip = ui_data.setup_page(machine, uninstall, now)
    if tab == "machine":
        data["sections"] = setup["sections"]
    elif tab == "features":
        data["features"], data["popup"] = setup["features"], setup["popup"]
    return data, strip
