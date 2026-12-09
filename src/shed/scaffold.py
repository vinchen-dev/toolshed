from __future__ import annotations

import shutil
from pathlib import Path

from shed.lib.errors import UsageError
from shed.registry import MANIFEST, TEMPLATE_DIR, TOOLS_DIR, assert_valid_name, feature_names, tool_dirs


def scaffold_tool(name: str, tools_dir: Path = TOOLS_DIR, template_dir: Path = TEMPLATE_DIR) -> Path:
    """Copy tools/_template to tools/<feature>/<name>, inside a feature that already exists."""
    feature, _, tool = name.strip("/").rpartition("/")
    assert_valid_name(tool)
    features = feature_names(tools_dir)
    listing = ", ".join(features) or "none"
    if not feature:
        raise UsageError(f"Put the tool in a feature: `shed new <feature>/{tool}` (features: {listing})")
    if "/" in feature:
        raise UsageError(
            f"Tools sit directly inside a feature: `shed new <feature>/{tool}` (features: {listing})"
        )
    if feature not in features:
        raise UsageError(
            f'Unknown feature "{feature}" (features: {listing}); '
            f"a new feature needs its folder and a {MANIFEST}"
        )
    existing = tool_dirs(tools_dir)
    if tool in existing:
        raise UsageError(f"tools/{existing[tool].relative_to(tools_dir).as_posix()} already exists")
    dest = tools_dir / feature / tool
    if dest.exists():
        raise UsageError(f"tools/{feature}/{tool} already exists")
    shutil.copytree(template_dir, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for file in dest.rglob("*"):
        if file.is_file():
            file.write_text(file.read_text(encoding="utf-8").replace("__NAME__", tool), encoding="utf-8")
    return dest
