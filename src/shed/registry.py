from __future__ import annotations

import importlib
import importlib.machinery
import importlib.util
import re
import sys
from hashlib import sha1
from pathlib import Path
from types import ModuleType
from typing import Any

from shed.define import Tool
from shed.lib.errors import ShedError, UsageError

SHED_ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = SHED_ROOT / "tools"
TEMPLATE_DIR = TOOLS_DIR / "_template"
MANIFEST = "feature.toml"  # marks a top-level tools/ folder as a feature

_NAME_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
_PACKAGE = "shed_tools"


def assert_valid_name(name: str) -> None:
    if not _NAME_RE.fullmatch(name):
        raise UsageError(
            f'Invalid tool name "{name}": use kebab-case letters, digits and dashes (e.g. git-context)'
        )


def _hidden(folder: Path) -> bool:
    return not folder.is_dir() or folder.name.startswith(("_", "."))


def _relative(folder: Path, root: Path) -> str:
    rel = folder.relative_to(root)
    return "" if rel == Path(".") else rel.as_posix()


def _feature_tools(feature: Path) -> list[Path]:
    """The tool folders directly inside one feature folder; a tool nested deeper is refused."""
    tools: list[Path] = []
    for child in sorted(feature.iterdir()):
        if _hidden(child):
            continue
        if (child / "tool.py").is_file():
            tools.append(child)
        elif any(child.rglob("tool.py")):
            raise ShedError(
                f"tools/{feature.name}/{child.name} holds a tool one level too deep; "
                "tools sit directly inside a feature folder"
            )
    if tools and not (feature / MANIFEST).is_file():
        raise ShedError(f"tools/{feature.name} holds tools but no {MANIFEST}")
    return tools


def tool_dirs(tools_dir: Path = TOOLS_DIR) -> dict[str, Path]:
    """Tool name to folder for every tools/<feature>/<tool>/ that holds a tool.py.

    A feature is a top-level folder with a feature.toml; its tools sit directly inside it. ``_``-prefixed
    folders (like _template) are skipped. Tool names must be unique across the tree.
    """
    found: dict[str, Path] = {}
    if not tools_dir.is_dir():
        return found
    for feature in sorted(tools_dir.iterdir()):
        if _hidden(feature):
            continue
        if (feature / "tool.py").is_file():
            raise ShedError(
                f"tools/{feature.name}/tool.py sits outside a feature; "
                f"move it into tools/<feature>/{feature.name}/"
            )
        for child in _feature_tools(feature):
            if child.name in found:
                raise ShedError(
                    f'Tool "{child.name}" exists twice: tools/{_relative(found[child.name], tools_dir)} '
                    f"and tools/{_relative(child, tools_dir)}"
                )
            found[child.name] = child
    return dict(sorted(found.items()))


def feature_names(tools_dir: Path = TOOLS_DIR) -> list[str]:
    """The top-level folders of tools/ that hold a feature.toml, in name order."""
    if not tools_dir.is_dir():
        return []
    return sorted(f.name for f in tools_dir.iterdir() if not _hidden(f) and (f / MANIFEST).is_file())


def list_tool_names(tools_dir: Path = TOOLS_DIR) -> list[str]:
    return list(tool_dirs(tools_dir))


def list_groups(tools_dir: Path = TOOLS_DIR) -> dict[str, list[str]]:
    """Group (feature) name to the tools inside it, both in name order."""
    groups: dict[str, list[str]] = {}
    for name, folder in tool_dirs(tools_dir).items():
        groups.setdefault(_relative(folder.parent, tools_dir), []).append(name)
    return dict(sorted(groups.items()))


def tool_group(name: str, tools_dir: Path = TOOLS_DIR) -> str:
    """The feature a tool sits in, e.g. "lark" for tools/lark/lark-send."""
    return _relative(_tool_dir(name, tools_dir).parent, tools_dir)


def _tool_dir(name: str, tools_dir: Path) -> Path:
    assert_valid_name(name)
    folder = tool_dirs(tools_dir).get(name)
    if folder is None:
        raise UsageError(f'Unknown tool "{name}". Run `shed list` to see what is available.')
    return folder


def _ensure_package(name: str, search_path: list[str]) -> ModuleType:
    """Register an in-memory namespace package so tool folders import like real packages."""
    module = sys.modules.get(name)
    if module is None:
        spec = importlib.machinery.ModuleSpec(name, None, is_package=True)
        spec.submodule_search_locations = search_path
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
    return module


def load_tool_module(name: str, tools_dir: Path = TOOLS_DIR) -> ModuleType:
    """Import the tool's tool.py as ``shed_tools.<name>.tool`` so it can use relative imports."""
    tool_dir = _tool_dir(name, tools_dir)
    root = _PACKAGE
    if tools_dir != TOOLS_DIR:
        root = f"{_PACKAGE}_{sha1(str(tools_dir).encode()).hexdigest()[:8]}"
    _ensure_package(root, [])
    package = f"{root}.{name.replace('-', '_')}"
    _ensure_package(package, [str(tool_dir)])
    return importlib.import_module(f"{package}.tool")


def load_tool_part(name: str, part: str, tools_dir: Path = TOOLS_DIR) -> ModuleType | None:
    """The module tools/<name>/<part>.py (a view, page or setup), or None when the tool or file is absent.

    An import error raised inside that file is not swallowed: it means the file is broken, not missing.
    """
    try:
        package = load_tool_module(name, tools_dir).__package__
    except UsageError:
        return None
    module = f"{package}.{part}"
    try:
        return importlib.import_module(module)
    except ModuleNotFoundError as exc:
        if exc.name == module:
            return None
        raise


def load_tool(name: str, tools_dir: Path = TOOLS_DIR) -> Tool[Any, Any]:
    module = load_tool_module(name, tools_dir)
    where = f"tools/{_relative(_tool_dir(name, tools_dir), tools_dir)}/tool.py"
    tool = getattr(module, "TOOL", None)
    if not isinstance(tool, Tool):
        raise ShedError(f"{where} must assign TOOL = Tool(...)")
    if tool.name != name:
        raise ShedError(f'{where} declares name "{tool.name}" but the folder is "{name}"; they must match')
    return tool


def load_all_tools(tools_dir: Path = TOOLS_DIR) -> list[Tool[Any, Any]]:
    return [load_tool(name, tools_dir) for name in list_tool_names(tools_dir)]
