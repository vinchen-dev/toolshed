"""The real tools/ and skills/ trees: ten flat features with manifests, none reaching outside itself."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

import pytest

from shed import ShedError
from shed.registry import MANIFEST, SHED_ROOT, TOOLS_DIR, list_groups, tool_dirs
from shed.skills import list_skills

VAULT = [
    "add",
    "bump",
    "check",
    "hook",
    "hub",
    "init",
    "mark",
    "open",
    "projects",
    "recall",
    "scan",
    "setup",
    "status",
]
VAULT_TOOLS = ["graph-query", *(f"vault-{name}" for name in VAULT)]
LARK = [
    "app-access",
    "approval",
    "attachments",
    "attendance",
    "bitable",
    "doc",
    "files",
    "inbox",
    "login",
    "requests",
    "send",
    "track",
]
LARK_TOOLS = [f"lark-{name}" for name in LARK]
FEATURES: dict[str, tuple[list[str], bool, list[str]]] = {
    "agents": (["agent-watch", "session-stats", "transcript-digest"], True, []),
    "autorunner": (["bdo-incidents"], False, ["sls"]),
    "database": (["mongo-index-diff", "mongo-query", "redis-get"], True, []),
    "dev": (["api-call", "log-watch", "npm-deps-check"], True, []),
    "git": (["branch-diff", "git-context", "version-stamp"], True, []),
    "lark": (LARK_TOOLS, False, ["sls"]),
    "meegle": (["meegle-item", "meegle-search", "meegle-todo"], False, ["lark"]),
    "research": (["browser-fetch", "product-search", "social-search"], True, []),
    "sls": (
        ["deployed-version", "error-trace", "proposal-logs", "sls-csv", "sls-login", "sls-logs"],
        False,
        [],
    ),
    "vault": (sorted(VAULT_TOOLS), True, []),
}
SKILLS = {
    "agents": ["agent-status"],
    "autorunner": ["bdo-incident-report"],
    "research": ["product-research", "social-research"],
    "sls": ["pms-proposal-logs", "sn-investigate"],
    "vault": [
        "obsidian-audit",
        "obsidian-format-update",
        "obsidian-maintenance",
        "obsidian-migrate-projects",
        "obsidian-recall",
        "obsidian-setup",
    ],
}
LOADERS = {"load_tool", "load_tool_module", "load_tool_part"}


def manifest(feature: str) -> dict[str, object]:
    return tomllib.loads((TOOLS_DIR / feature / MANIFEST).read_text(encoding="utf-8"))


def test_the_tools_tree_is_the_ten_features_each_with_a_complete_manifest() -> None:
    assert list_groups() == {name: tools for name, (tools, _, _) in FEATURES.items()}
    for name, (_, starter, needs) in FEATURES.items():
        data = manifest(name)
        assert set(data) == {"title", "description", "starter", "needs"}, name
        assert isinstance(data["title"], str) and data["title"], name
        assert isinstance(data["description"], str) and data["description"], name
        assert data["starter"] is starter and data["needs"] == needs, name


def test_every_skills_folder_is_a_feature_and_each_skill_sits_with_its_tools() -> None:
    found: dict[str, list[str]] = {}
    for skill in list_skills(SHED_ROOT / "skills"):
        found.setdefault(skill.group, []).append(skill.name)
    assert found == SKILLS


def _loaded_names(source: str) -> list[str]:
    """Every tool name passed as a literal to the registry's loaders in one file."""
    names: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        func = node.func
        called = (
            func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
        )
        first = node.args[0]
        if called in LOADERS and isinstance(first, ast.Constant) and isinstance(first.value, str):
            names.append(first.value)
    return names


def test_no_tool_loads_a_tool_outside_its_feature_or_the_features_it_needs() -> None:
    feature_of = {tool: group for group, tools in list_groups().items() for tool in tools}
    reaches: list[str] = []
    for path in sorted(TOOLS_DIR.rglob("*.py")):
        own = path.relative_to(TOOLS_DIR).parts[0]
        if own.startswith(("_", ".")):
            continue
        allowed = {own, *FEATURES[own][2]}
        for name in _loaded_names(path.read_text(encoding="utf-8")):
            if feature_of.get(name) not in allowed:
                reaches.append(f"{path.relative_to(TOOLS_DIR)} loads {name} ({feature_of.get(name)})")
    assert reaches == []


def _tool(folder: Path) -> None:
    folder.mkdir(parents=True)
    (folder / "tool.py").write_text("TOOL = None\n", encoding="utf-8")


def test_a_tool_outside_a_feature_is_refused(tmp_path: Path) -> None:
    _tool(tmp_path / "loose")
    with pytest.raises(
        ShedError, match=r"tools/loose/tool.py sits outside a feature; move it into tools/<feature>/loose/"
    ):
        tool_dirs(tmp_path)


def test_a_tool_one_level_too_deep_is_refused(tmp_path: Path) -> None:
    (tmp_path / "kit").mkdir()
    (tmp_path / "kit" / MANIFEST).write_text("", encoding="utf-8")
    _tool(tmp_path / "kit" / "sub" / "deep")
    with pytest.raises(ShedError, match="tools/kit/sub holds a tool one level too deep"):
        tool_dirs(tmp_path)


def test_a_feature_without_its_manifest_is_refused(tmp_path: Path) -> None:
    _tool(tmp_path / "kit" / "echo")
    with pytest.raises(ShedError, match=r"tools/kit holds tools but no feature\.toml"):
        tool_dirs(tmp_path)
