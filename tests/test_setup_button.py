"""The Settings page's setup and uninstall buttons: the scripts they open in Terminal, run here against fake
commands."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from shed import ToolError, setup_button


def fake(folder: Path, name: str) -> None:
    """A command that only records how it was called, in the file $CALLS names."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(f'#!/bin/sh\necho "{name} $*" >> "$CALLS"\n', encoding="utf-8")
    path.chmod(0o755)


def run(tmp_path: Path, *commands: str, agents_writable: bool = True) -> list[str]:
    """Run the button's script with only these fake commands on PATH; gives back what it called, in order."""
    return run_script(tmp_path, *commands, agents_writable=agents_writable)[0]


def run_script(tmp_path: Path, *commands: str, agents_writable: bool = True) -> tuple[list[str], str]:
    """Run the button's script with only these fake commands on PATH: what it called, in order, and what
    it printed."""
    home, bin_dir, calls = tmp_path / "home", tmp_path / "bin", tmp_path / "calls.log"
    agents = home / "Library" / "LaunchAgents"
    agents.mkdir(parents=True)
    for name in commands:
        fake(bin_dir, name)
    script = tmp_path / "setup.command"
    script.write_text(setup_button.script(tmp_path / "tool shed"), encoding="utf-8")
    (tmp_path / "tool shed").mkdir()
    agents.chmod(0o755 if agents_writable else 0o555)
    try:
        env = {"HOME": str(home), "PATH": f"{bin_dir}:/usr/bin:/bin", "CALLS": str(calls)}
        done = subprocess.run(
            ["/bin/zsh", str(script)], env=env, capture_output=True, text=True, timeout=30, check=False
        )
    finally:
        agents.chmod(0o755)
    return (calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []), done.stdout


def test_the_script_updates_the_shed_then_restarts_the_dashboard_from_the_checkout(tmp_path: Path) -> None:
    assert run(tmp_path, "uv", "sudo") == ["uv run shed update", "uv run shed start"]


def test_the_script_asks_for_sudo_only_when_launch_agents_is_not_writable(tmp_path: Path) -> None:
    called = run(tmp_path, "uv", "sudo", agents_writable=False)
    assert called[0] == "uv run shed update" and called[-1] == "uv run shed start"
    assert called[1].startswith("sudo chown ") and called[1].endswith("/home/Library/LaunchAgents")


def test_the_script_ends_by_saying_where_to_see_what_is_set_up(tmp_path: Path) -> None:
    output = run_script(tmp_path, "uv", "sudo")[1]
    assert output.splitlines()[-1] == "Done. Reload Settings › This machine to see what is set up."


def test_the_script_installs_uv_with_homebrew_first_when_uv_is_missing(tmp_path: Path) -> None:
    assert run(tmp_path, "brew")[0] == "brew install uv"


def test_the_button_writes_the_script_to_the_state_folder_and_opens_it_in_terminal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[Path] = []
    monkeypatch.setattr(setup_button, "open_in_terminal", opened.append)
    notice = setup_button.run_setup(tmp_path / "state", tmp_path / "repo", "darwin")
    script = tmp_path / "state" / "setup.command"
    assert opened == [script]
    assert script.stat().st_mode & 0o777 == 0o700
    assert script.read_text(encoding="utf-8") == setup_button.script(tmp_path / "repo")
    assert notice == "Opened Terminal to set up this machine. When it says Done, reload this page."


def test_the_button_refuses_off_a_mac_and_says_what_to_run_instead(tmp_path: Path) -> None:
    with pytest.raises(ToolError, match="works on a Mac only; run `uv run shed update`"):
        setup_button.run_setup(tmp_path / "state", tmp_path / "repo", "linux")
    assert not (tmp_path / "state").exists()


def test_the_uninstall_script_runs_the_uninstall_for_the_ticked_pieces_from_the_checkout(
    tmp_path: Path,
) -> None:
    fake(tmp_path / "bin", "uv")
    (tmp_path / "tool shed").mkdir()
    script = tmp_path / "uninstall.command"
    script.write_text(setup_button.uninstall_script(tmp_path / "tool shed", "lark", ["mcp", "jobs"]))
    env = {"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin", "CALLS": str(tmp_path / "calls.log")}
    done = subprocess.run(
        ["/bin/zsh", str(script)], env=env, capture_output=True, text=True, timeout=30, check=False
    )
    calls = (tmp_path / "calls.log").read_text(encoding="utf-8").splitlines()
    assert calls == ["uv run shed features uninstall lark --remove mcp --remove jobs"]
    assert done.stdout.splitlines()[-1] == "Done. Reload Settings › Features to see what is left."


def test_the_uninstall_button_refuses_off_a_mac_and_says_what_to_run_instead(tmp_path: Path) -> None:
    with pytest.raises(ToolError) as refused:
        setup_button.run_uninstall(tmp_path / "state", tmp_path / "repo", "linux", "lark", ["mcp"])
    assert str(refused.value) == (
        "The uninstall button opens Terminal, so it works on a Mac only; "
        "run `uv run shed features uninstall lark` in the tool-shed folder instead."
    )
    assert not (tmp_path / "state").exists()
