from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from shed import ShedError, ToolContext, UsageError
from shed.registry import list_tool_names, load_tool, tool_group
from shed.scaffold import scaffold_tool

FeatureTree = Callable[..., Path]


def test_scaffold_creates_a_runnable_tool_inside_a_feature(tmp_path: Path, feature_tree: FeatureTree) -> None:
    feature_tree(tmp_path, "kit")
    dest = scaffold_tool("kit/probe-tool", tools_dir=tmp_path)
    assert dest == tmp_path / "kit" / "probe-tool"
    assert "__NAME__" not in (dest / "tool.py").read_text(encoding="utf-8")
    assert list_tool_names(tmp_path) == ["probe-tool"] and tool_group("probe-tool", tmp_path) == "kit"

    tool = load_tool("probe-tool", tools_dir=tmp_path)
    ctx = ToolContext(cwd=tmp_path, log=lambda _: None)
    assert tool.run(tool.input(text="hi", upper=True), ctx).result == "HI"


def test_scaffold_rejects_bad_names_and_duplicates(tmp_path: Path, feature_tree: FeatureTree) -> None:
    feature_tree(tmp_path, "kit")
    feature_tree(tmp_path, "other")
    with pytest.raises(UsageError, match="kebab-case"):
        scaffold_tool("kit/Bad_Name", tools_dir=tmp_path)
    scaffold_tool("kit/dup", tools_dir=tmp_path)
    with pytest.raises(UsageError, match="tools/kit/dup already exists"):
        scaffold_tool("other/dup", tools_dir=tmp_path)
    shutil.copytree(tmp_path / "kit" / "dup", tmp_path / "other" / "dup")
    with pytest.raises(ShedError, match="exists twice: tools/kit/dup and tools/other/dup"):
        list_tool_names(tmp_path)


def test_shed_new_needs_an_existing_feature_and_puts_the_tool_directly_inside_it(
    tmp_path: Path, feature_tree: FeatureTree
) -> None:
    feature_tree(tmp_path, "kit")
    with pytest.raises(UsageError) as no_feature:
        scaffold_tool("probe", tools_dir=tmp_path)
    assert str(no_feature.value) == "Put the tool in a feature: `shed new <feature>/probe` (features: kit)"
    with pytest.raises(UsageError) as unknown:
        scaffold_tool("nope/probe", tools_dir=tmp_path)
    assert str(unknown.value) == (
        'Unknown feature "nope" (features: kit); a new feature needs its folder and a feature.toml'
    )
    with pytest.raises(UsageError) as deeper:
        scaffold_tool("kit/sub/probe", tools_dir=tmp_path)
    assert (
        str(deeper.value) == "Tools sit directly inside a feature: `shed new <feature>/probe` (features: kit)"
    )
    with pytest.raises(UsageError, match='Unknown feature "_template"'):
        scaffold_tool("_template/probe", tools_dir=tmp_path)
    assert list_tool_names(tmp_path) == []
