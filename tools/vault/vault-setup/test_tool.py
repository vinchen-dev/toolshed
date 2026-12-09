from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import pytest

from shed import ShResult, ToolContext
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-setup")
pieces = importlib.import_module(f"{module.__package__}.pieces")
TOOL = load_tool("vault-setup")


class Commands:
    """Records each command instead of running it; `fail` names commands that exit 1."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.fail: set[str] = set()

    def __call__(self, cmd: str, args: Any = (), **kwargs: Any) -> ShResult:
        line = " ".join([Path(cmd).name, *args])
        self.calls.append(line)
        if line in self.fail:
            return ShResult(stdout="resolving\nerror: no network", stderr="", code=1)
        return ShResult(stdout="", stderr="", code=0)

    def acting(self) -> list[str]:
        return list(self.calls)


@pytest.fixture
def setup(vault: Any, monkeypatch: pytest.MonkeyPatch) -> Commands:
    """vault-setup with every command recorded, no graphify on PATH, not macOS, and the fixture's home."""
    commands = Commands()
    monkeypatch.setattr(pieces, "sh", commands)
    monkeypatch.setattr(pieces, "which", lambda name: None)
    monkeypatch.setattr(pieces, "on_macos", lambda: False)
    monkeypatch.setattr(pieces, "OBSIDIAN_APP", vault.tmp / "Applications" / "Obsidian.app")
    for name in ("UV_TOOL_BIN_DIR", "XDG_BIN_HOME", "XDG_DATA_HOME"):
        monkeypatch.delenv(name, raising=False)
    return commands


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def states(result: Any) -> dict[str, str]:
    return {p.name: p.state for p in result.pieces}


def details(result: Any) -> dict[str, str]:
    return {p.name: p.detail for p in result.pieces}


def graphify_on_path(monkeypatch: pytest.MonkeyPatch, vault: Any) -> Path:
    binary = vault.tmp / "bin" / "graphify"
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.write_text("#!/bin/sh\n")
    monkeypatch.setattr(pieces, "which", lambda name: str(binary) if name == "graphify" else None)
    return binary


# ---------------------------------------------------------------- the vault folder


def test_with_no_vault_at_the_resolved_path_it_creates_projects_and_a_home_page(
    vault: Any, setup: Commands
) -> None:
    fresh = vault.tmp / "new-vault"
    result = TOOL.run(TOOL.input(vault=str(fresh)), ctx(vault.tmp))
    assert states(result)["vault"] == "done"
    assert details(result)["vault"] == f"created {fresh} (Projects/, Home.md)"
    assert (fresh / "Projects").is_dir()
    assert (fresh / "Home.md").read_text(encoding="utf-8") == (vault.kit / "Home.md").read_text(
        encoding="utf-8"
    )


def test_an_existing_vault_is_left_as_it_is(vault: Any, setup: Commands) -> None:
    before = vault.snapshot()
    result = TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert (states(result)["vault"], details(result)["vault"]) == ("already", str(vault.root))
    assert vault.snapshot() == before


def test_a_vault_elsewhere_does_not_stop_one_being_made_at_the_resolved_path(
    vault: Any, setup: Commands
) -> None:
    fresh = vault.tmp / "default-place"
    assert (vault.root / "Projects").is_dir()  # a vault exists, just not here
    assert states(TOOL.run(TOOL.input(vault=str(fresh)), ctx(vault.tmp)))["vault"] == "done"
    assert (fresh / "Projects").is_dir()


# ---------------------------------------------------------------- graphify


def test_a_missing_graphify_is_installed_with_uv(vault: Any, setup: Commands) -> None:
    result = TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert setup.acting()[0] == "uv tool install graphifyy"
    assert states(result)["graphify"] == "done"


def test_graphify_on_path_is_left_alone(vault: Any, setup: Commands, monkeypatch: pytest.MonkeyPatch) -> None:
    graphify_on_path(monkeypatch, vault)
    result = TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert states(result)["graphify"] == "already"
    assert "uv tool install graphifyy" not in setup.acting()


def test_the_graphify_skill_is_installed_for_each_agent_present_and_missing_it(
    vault: Any, setup: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    graphify_on_path(monkeypatch, vault)
    assert not any(
        name.startswith("graphify skill") for name in states(TOOL.run(TOOL.input(), ctx(vault.tmp)))
    )
    (vault.home / ".claude").mkdir()
    (vault.home / ".codex" / "skills" / "graphify").mkdir(parents=True)
    (vault.home / ".codex" / "skills" / "graphify" / "SKILL.md").write_text("x", encoding="utf-8")
    result = TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert states(result)["graphify skill (claude)"] == "done"
    assert states(result)["graphify skill (codex)"] == "already"
    assert setup.acting() == ["graphify install --platform claude"]


def test_graphify_installed_off_path_in_uvs_tool_folder_counts_as_installed(
    vault: Any, setup: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    (vault.home / ".claude").mkdir()
    uv_bin = vault.home / ".local" / "bin"
    uv_bin.mkdir(parents=True)
    (uv_bin / "graphify").write_text("#!/bin/sh\n")
    result = TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert (states(result)["graphify"], details(result)["graphify"]) == (
        "already",
        f"installed at {uv_bin / 'graphify'}, not on PATH (run `uv tool update-shell`)",
    )
    assert states(result)["graphify skill (claude)"] == "done"
    assert setup.acting() == ["graphify install --platform claude"]
    assert all(not line.startswith("uv ") for line in setup.calls)


def test_uvs_tool_folder_follows_uv_tool_bin_dir(
    vault: Any, setup: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    custom = vault.tmp / "custom-bin"
    custom.mkdir()
    (custom / "graphify").write_text("#!/bin/sh\n")
    monkeypatch.setenv("UV_TOOL_BIN_DIR", str(custom))
    assert states(TOOL.run(TOOL.input(), ctx(vault.tmp)))["graphify"] == "already"


def test_without_any_graphify_the_skill_piece_is_skipped(vault: Any, setup: Commands) -> None:
    (vault.home / ".claude").mkdir()
    setup.fail.add("uv tool install graphifyy")
    result = TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert (states(result)["graphify"], details(result)["graphify"]) == ("failed", "error: no network")
    piece = "graphify skill (claude)"
    assert (states(result)[piece], details(result)[piece]) == ("skipped", "graphify is not installed")


def test_a_failed_install_is_reported_and_the_later_pieces_still_run(
    vault: Any, setup: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    graphify_on_path(monkeypatch, vault)
    (vault.home / ".claude").mkdir()
    setup.fail.add("graphify install --platform claude")
    result = TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert (states(result)["graphify skill (claude)"], details(result)["graphify skill (claude)"]) == (
        "failed",
        "error: no network",
    )
    assert [p.name for p in result.pieces][-1] == "obsidian app"


def test_a_dry_run_runs_nothing_and_writes_nothing(vault: Any, setup: Commands) -> None:
    (vault.home / ".claude").mkdir()
    fresh = vault.tmp / "new-vault"
    before = vault.snapshot()
    result = TOOL.run(TOOL.input(vault=str(fresh), dry_run=True), ctx(vault.tmp))
    assert setup.calls == []  # not even a query
    assert not fresh.exists()
    assert vault.snapshot() == before
    assert (states(result)["vault"], details(result)["vault"]) == (
        "would",
        f"would create {fresh} (Projects/, Home.md)",
    )
    assert states(result)["graphify"] == "would"
    assert states(result)["graphify skill (claude)"] == "would"


# ---------------------------------------------------------------- directives

directives = importlib.import_module(f"{module.__package__}.directives")
KG = "# Knowledge Graph (graph-first)\nConsult the graph first."
VR = '# Vault Recall (obsidian-recall)\nRun `shed vault-recall --query "<keywords>"` first.'


def instructions(vault: Any, text: str | None = None) -> Path:
    (vault.home / ".claude").mkdir(exist_ok=True)
    path = vault.home / ".claude" / "CLAUDE.md"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    return path


def test_missing_directives_are_appended_after_the_existing_text(vault: Any, setup: Commands) -> None:
    path = instructions(vault, "# Accuracy\nCheck everything.\n")
    result = TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert path.read_text(encoding="utf-8") == f"# Accuracy\nCheck everything.\n\n{KG}\n\n{VR}\n"
    piece = "directives (claude)"
    assert (states(result)[piece], details(result)[piece]) == (
        "done",
        "added Knowledge Graph and Vault Recall in ~/.claude/CLAUDE.md",
    )


def test_a_missing_instruction_file_is_created_with_both_directives(vault: Any, setup: Commands) -> None:
    path = instructions(vault)
    TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert path.read_text(encoding="utf-8") == f"{KG}\n\n{VR}\n"
    assert not path.with_name("CLAUDE.md.bak").exists()


def test_a_vault_recall_directive_naming_the_retired_command_is_replaced_in_place(
    vault: Any, setup: Commands
) -> None:
    old = (
        "# Rules\nBe exact.\n\n"
        + KG
        + "\n\n# Vault Recall (old)\nRun `ovault recall` first.\n\n# Git\nNever push.\n"
    )
    path = instructions(vault, old)
    result = TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert path.read_text(encoding="utf-8") == f"# Rules\nBe exact.\n\n{KG}\n\n{VR}\n\n# Git\nNever push.\n"
    assert details(result)["directives (claude)"] == "replaced Vault Recall in ~/.claude/CLAUDE.md"
    assert path.with_name("CLAUDE.md.bak").read_text(encoding="utf-8") == old


def test_directives_worded_by_hand_are_left_alone(vault: Any, setup: Commands) -> None:
    mine = "# Knowledge Graph\nMy own words.\n\n# Vault Recall\nAsk `shed vault-recall` my way.\n"
    path = instructions(vault, mine)
    result = TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert states(result)["directives (claude)"] == "already"
    assert path.read_text(encoding="utf-8") == mine
    assert not path.with_name("CLAUDE.md.bak").exists()


def test_codex_gets_its_directives_in_its_own_file(vault: Any, setup: Commands) -> None:
    (vault.home / ".codex").mkdir()
    TOOL.run(TOOL.input(), ctx(vault.tmp))
    assert (vault.home / ".codex" / "AGENTS.md").read_text(encoding="utf-8") == f"{KG}\n\n{VR}\n"


def test_a_runbook_without_the_blocks_fails_this_piece_only(vault: Any, setup: Commands) -> None:
    instructions(vault, "# Accuracy\n")
    (vault.kit / "graphify-obsidian-setup.md").write_text(
        '---\ndoc_version: "1.11.0"\n---\n# Runbook\n', encoding="utf-8"
    )
    result = TOOL.run(TOOL.input(), ctx(vault.tmp))
    piece = "directives (claude)"
    assert (states(result)[piece], details(result)[piece]) == (
        "failed",
        "cannot read the Knowledge Graph directive from docs/vault/graphify-obsidian-setup.md (Step 2)",
    )
    assert [p.name for p in result.pieces][-1] == "obsidian app"


def test_a_dry_run_says_what_it_would_change_and_leaves_the_file_alone(vault: Any, setup: Commands) -> None:
    path = instructions(vault, "# Accuracy\n")
    result = TOOL.run(TOOL.input(dry_run=True), ctx(vault.tmp))
    assert path.read_text(encoding="utf-8") == "# Accuracy\n"
    piece = "directives (claude)"
    assert (states(result)[piece], details(result)[piece]) == (
        "would",
        "would add Knowledge Graph and Vault Recall in ~/.claude/CLAUDE.md",
    )


# ---------------------------------------------------------------- the obsidian app


def test_the_obsidian_app_is_installed_only_on_a_mac_with_homebrew_when_missing(
    vault: Any, setup: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    def app() -> tuple[str, str]:
        piece = TOOL.run(TOOL.input(), ctx(vault.tmp)).pieces[-1]
        return piece.state, piece.detail

    assert app() == ("skipped", "install it from https://obsidian.md")
    monkeypatch.setattr(pieces, "on_macos", lambda: True)
    assert app() == ("skipped", "no Homebrew; install it from https://obsidian.md")
    monkeypatch.setattr(pieces, "which", lambda name: "/opt/homebrew/bin/brew" if name == "brew" else None)
    assert app() == ("done", "brew install --cask obsidian")
    assert "brew install --cask obsidian" in setup.acting()
    pieces.OBSIDIAN_APP.mkdir(parents=True)
    assert app() == ("already", str(pieces.OBSIDIAN_APP))


def test_a_dry_run_says_would_for_the_obsidian_app_and_installs_nothing(
    vault: Any, setup: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pieces, "on_macos", lambda: True)
    monkeypatch.setattr(pieces, "which", lambda name: "/opt/homebrew/bin/brew" if name == "brew" else None)
    piece = TOOL.run(TOOL.input(dry_run=True), ctx(vault.tmp)).pieces[-1]
    assert (piece.state, piece.detail) == ("would", "brew install --cask obsidian")
    assert setup.acting() == []


# ---------------------------------------------------------------- the whole run


def test_the_text_is_one_line_per_piece(vault: Any, setup: Commands, monkeypatch: pytest.MonkeyPatch) -> None:
    graphify_on_path(monkeypatch, vault)
    instructions(vault, f"{KG}\n\n{VR}\n")
    (vault.home / ".claude" / "skills" / "graphify").mkdir(parents=True)
    (vault.home / ".claude" / "skills" / "graphify" / "SKILL.md").write_text("x", encoding="utf-8")
    text = module.render(TOOL.run(TOOL.input(), ctx(vault.tmp)))
    assert text.splitlines() == [
        f"vault: already — {vault.root}",
        "graphify: already — graphify is on PATH",
        "graphify skill (claude): already — ~/.claude/skills/graphify/SKILL.md",
        "directives (claude): already — both directives present in ~/.claude/CLAUDE.md",
        "obsidian app: skipped — install it from https://obsidian.md",
    ]


def test_uvs_tool_folder_follows_the_xdg_folders_in_uvs_order(
    vault: Any, setup: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = vault.tmp / "xdg" / "data"
    data.mkdir(parents=True)
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    assert pieces.uv_tool_bin(vault.home) == (vault.tmp / "xdg" / "bin").resolve()
    monkeypatch.setenv("XDG_BIN_HOME", str(vault.tmp / "xdg-bin"))
    assert pieces.uv_tool_bin(vault.home) == vault.tmp / "xdg-bin"


def test_a_full_dry_run_leaves_vault_home_and_instruction_files_alone_and_says_would(
    vault: Any, setup: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pieces, "on_macos", lambda: True)
    monkeypatch.setattr(pieces, "which", lambda name: "/opt/homebrew/bin/brew" if name == "brew" else None)
    (vault.home / ".claude").mkdir()
    (vault.home / ".codex").mkdir()
    (vault.home / ".claude" / "CLAUDE.md").write_text("# Accuracy\n\n# Vault Recall\nRun `ovault`.\n")
    fresh = vault.tmp / "new-vault"

    def tree() -> dict[str, bytes]:
        return {
            str(p.relative_to(vault.tmp)): p.read_bytes() for p in sorted(vault.tmp.rglob("*")) if p.is_file()
        }

    before = tree()
    result = TOOL.run(TOOL.input(vault=str(fresh), dry_run=True), ctx(vault.tmp))
    assert tree() == before
    assert not fresh.exists()
    assert setup.calls == []
    assert {name: state for name, state in states(result).items()} == {
        "vault": "would",
        "graphify": "would",
        "graphify skill (claude)": "would",
        "graphify skill (codex)": "would",
        "directives (claude)": "would",
        "directives (codex)": "would",
        "obsidian app": "would",
    }
