"""Which features are on: the manifests in tools/<feature>/ and this machine's list, through shed.features."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from shed import ShedError, ToolError, UsageError
from shed.features import choice, switch_off, switch_on

Tree = Callable[..., Path]


@pytest.fixture
def tools(tmp_path: Path, feature_tree: Tree) -> Path:
    """Two starter features (git, vault), sls, and lark and autorunner, which both need sls."""
    folder = tmp_path / "tools"
    feature_tree(folder, "git", "git-x")
    feature_tree(folder, "vault", "vault-x")
    feature_tree(folder, "sls", "sls-x", starter=False)
    feature_tree(folder, "lark", "lark-x", starter=False, needs=["sls"])
    feature_tree(folder, "autorunner", "bdo-x", starter=False, needs=["sls"])
    return folder


def on(tools: Path, path: Path) -> list[str]:
    return sorted(name for name, state in choice(tools, path).states.items() if state.on)


def test_with_no_list_the_starter_features_are_on(tools: Path, tmp_path: Path) -> None:
    now = choice(tools, tmp_path / "features.toml")
    assert not now.saved and now.problems == [] and now.broken is None
    assert on(tools, tmp_path / "features.toml") == ["git", "vault"]
    assert now.states["git"].reason == "starter" and now.states["sls"].reason is None
    assert now.states["lark"].feature.needs == ("sls",) and now.states["lark"].feature.tools == ("lark-x",)


def test_a_list_switches_on_exactly_the_chosen_features_and_what_they_need(
    tools: Path, tmp_path: Path
) -> None:
    path = tmp_path / "features.toml"
    path.write_text('on = ["git", "lark"]\n', encoding="utf-8")
    now = choice(tools, path)
    assert now.saved and on(tools, path) == ["git", "lark", "sls"]
    assert (now.states["sls"].reason, now.states["sls"].needed_by) == ("needed", ("lark",))
    assert now.states["lark"].reason == "chosen" and now.states["vault"].on is False


def test_switching_lark_on_stores_lark_and_brings_sls_along(tools: Path, tmp_path: Path) -> None:
    path = tmp_path / "features.toml"
    switch_on(["lark"], tools, path)
    assert 'on = ["git", "lark", "vault"]' in path.read_text(encoding="utf-8")
    assert on(tools, path) == ["git", "lark", "sls", "vault"]
    assert choice(tools, path).states["sls"].reason == "needed"


def test_switching_off_a_feature_another_needs_is_refused_and_both_at_once_works(
    tools: Path, tmp_path: Path
) -> None:
    path = tmp_path / "features.toml"
    path.write_text('on = ["git", "lark", "sls"]\n', encoding="utf-8")
    with pytest.raises(UsageError) as refused:
        switch_off(["sls"], tools, path)
    assert str(refused.value) == (
        "sls is needed by lark, which is on. Switch lark off first, "
        "or both at once: `shed features off lark sls`."
    )
    assert path.read_text(encoding="utf-8") == 'on = ["git", "lark", "sls"]\n'
    switch_on(["autorunner"], tools, path)
    with pytest.raises(UsageError) as twice:
        switch_off(["sls"], tools, path)
    assert str(twice.value) == (
        "sls is needed by autorunner and lark, which are on. Switch autorunner and lark off first, "
        "or all at once: `shed features off autorunner lark sls`."
    )
    switch_off(["autorunner", "lark", "sls"], tools, path)
    assert on(tools, path) == ["git"]


def test_a_feature_on_only_for_another_goes_off_with_it_and_a_chosen_one_stays(
    tools: Path, tmp_path: Path
) -> None:
    path = tmp_path / "features.toml"
    switch_on(["lark"], tools, path)
    switch_off(["lark"], tools, path)
    assert on(tools, path) == ["git", "vault"]
    switch_on(["sls", "lark"], tools, path)
    switch_off(["lark"], tools, path)
    assert on(tools, path) == ["git", "sls", "vault"]


def test_an_unknown_feature_is_refused_and_the_list_is_left_alone(tools: Path, tmp_path: Path) -> None:
    path = tmp_path / "features.toml"
    for switch in (switch_on, switch_off):
        with pytest.raises(UsageError) as refused:
            switch(["nope"], tools, path)
        assert str(refused.value) == 'Unknown feature "nope" (features: autorunner, git, lark, sls, vault)'
    assert not path.exists()


def test_an_unknown_name_in_the_list_is_reported_and_ignored_until_switched_off(
    tools: Path, tmp_path: Path
) -> None:
    path = tmp_path / "features.toml"
    path.write_text('on = ["git", "gone"]\n', encoding="utf-8")
    now = choice(tools, path)
    assert on(tools, path) == ["git"] and now.broken is None
    assert now.problems == [
        "the features list names gone, which is not a feature; `shed features off gone` removes it"
    ]
    switch_on(["vault"], tools, path)
    assert 'on = ["git", "gone", "vault"]' in path.read_text(encoding="utf-8")
    switch_off(["gone"], tools, path)
    assert choice(tools, path).problems == [] and on(tools, path) == ["git", "vault"]


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("on = [", "it is not valid TOML"),
        ('on = "git"\n', "its `on` is not a list of feature names"),
        ("on = [1, 2]\n", "its `on` is not a list of feature names"),
        ("off = []\n", "its `on` is not a list of feature names"),
    ],
)
def test_a_list_that_cannot_be_read_leaves_the_starter_set_on_and_refuses_changes(
    tools: Path, tmp_path: Path, text: str, why: str
) -> None:
    path = tmp_path / "features.toml"
    path.write_text(text, encoding="utf-8")
    now = choice(tools, path)
    assert on(tools, path) == ["git", "vault"] and now.broken is not None and why in now.broken
    assert now.problems == [
        f"the features list `{path}` can't be read: {now.broken}; the starter set is on until it is fixed"
    ]
    for switch in (switch_on, switch_off):
        with pytest.raises(ToolError) as refused:
            switch(["git"], tools, path)
        assert (
            str(refused.value)
            == f"Can't read the features list {path}: {now.broken}. Fix or delete it, then rerun."
        )
    assert path.read_text(encoding="utf-8") == text


def test_the_first_change_saves_an_explicit_list_so_a_later_starter_feature_stays_off(
    tools: Path, tmp_path: Path, feature_tree: Tree
) -> None:
    path = tmp_path / "features.toml"
    switch_off(["vault"], tools, path)
    assert choice(tools, path).saved and on(tools, path) == ["git"]
    feature_tree(tools, "newer", "newer-x")
    assert on(tools, path) == ["git"]
    assert on(tools, tmp_path / "none.toml") == ["git", "newer", "vault"]


def test_a_list_that_is_not_utf8_text_leaves_the_starter_set_on_and_a_bad_manifest_is_an_error(
    tools: Path, tmp_path: Path
) -> None:
    path = tmp_path / "features.toml"
    path.write_bytes(b"on = [\xff\xfe]\n")
    now = choice(tools, path)
    assert on(tools, path) == ["git", "vault"] and now.broken == "it is not UTF-8 text"
    (tools / "git" / "feature.toml").write_bytes(b'title = "\xff"\n')
    with pytest.raises(ShedError, match=r"tools/git/feature\.toml can't be read"):
        choice(tools, path)
