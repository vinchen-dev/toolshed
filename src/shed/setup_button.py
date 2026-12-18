"""The Settings page's setup buttons: open Terminal on a script that sets this machine up, or uninstalls
a feature.

It runs in Terminal, not in the dashboard: only the user's own shell has the PATH that finds `claude` and
`codex`, can ask for the sudo password the LaunchAgents step needs, and can restart the dashboard.
"""

from __future__ import annotations

import shlex
from collections.abc import Sequence
from pathlib import Path

from shed.lib.errors import ToolError
from shed.lib.setup_rows import UV_SCRIPT
from shed.lib.shell import sh

SCRIPT_NAME = "setup.command"  # the extension Terminal opens and runs
UNINSTALL_SCRIPT_NAME = "uninstall.command"
OPEN_TIMEOUT_S = 30
OPENED = "Opened Terminal to set up this machine. When it says Done, reload this page."
UNINSTALL_OPENED = "Opened Terminal to uninstall {feature}. When it says Done, reload this page."


def script(shed_root: Path) -> str:
    """The setup script: uv if missing, `shed update`, the sudo step only when needed, then `shed start`."""
    root = shlex.quote(str(shed_root))
    return f"""#!/bin/zsh
# Written by the tool-shed dashboard's "Set up this machine" button; safe to delete.
cd {root} || exit 1
if ! command -v uv >/dev/null; then
  echo "== Installing uv"
  if command -v brew >/dev/null; then brew install uv; else {UV_SCRIPT}; fi
  export PATH="$HOME/.local/bin:$PATH"
fi
echo "== shed update"
uv run shed update
agents="$HOME/Library/LaunchAgents"
if [ -d "$agents" ] && [ ! -w "$agents" ]; then
  echo "== Making the dashboard agent permanent (sudo asks for your Mac password)"
  sudo chown "$(whoami)" "$agents"
fi
echo "== shed start"
uv run shed start
echo
echo "Done. Reload Settings › This machine to see what is set up."
"""


def open_in_terminal(path: Path) -> None:
    """Open the script in Terminal, which runs it in the user's own shell. Patched in tests."""
    sh("open", ["-a", "Terminal", str(path)], timeout=OPEN_TIMEOUT_S)


def uninstall_script(shed_root: Path, feature: str, pieces: Sequence[str]) -> str:
    """The uninstall script: `shed features uninstall` for one feature, removing the pieces named."""
    removes = " ".join(f"--remove {shlex.quote(piece)}" for piece in pieces)
    return f"""#!/bin/zsh
# Written by the tool-shed dashboard's uninstall button; safe to delete.
cd {shlex.quote(str(shed_root))} || exit 1
uv run shed features uninstall {shlex.quote(feature)} {removes}
echo
echo "Done. Reload Settings › Features to see what is left."
"""


def _open_script(state_dir: Path, name: str, text: str) -> None:
    """Write the script beside the dashboard's state, owner-only, and open it in Terminal."""
    path = state_dir / name
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(0o700)
    except OSError as exc:
        raise ToolError(f"Could not write the script {path}: {exc.strerror or exc}") from exc
    open_in_terminal(path)


def run_setup(state_dir: Path, shed_root: Path, platform: str) -> str:
    """Open the setup script in Terminal; gives back the page's notice."""
    if platform != "darwin":
        raise ToolError(
            "The setup button opens Terminal, so it works on a Mac only; run `uv run shed update` and "
            "`shed start` in the tool-shed folder instead."
        )
    _open_script(state_dir, SCRIPT_NAME, script(shed_root))
    return OPENED


def run_uninstall(
    state_dir: Path, shed_root: Path, platform: str, feature: str, pieces: Sequence[str]
) -> str:
    """Open the uninstall script for one feature in Terminal; gives back the page's notice."""
    if platform != "darwin":
        raise ToolError(
            "The uninstall button opens Terminal, so it works on a Mac only; run "
            f"`uv run shed features uninstall {feature}` in the tool-shed folder instead."
        )
    _open_script(state_dir, UNINSTALL_SCRIPT_NAME, uninstall_script(shed_root, feature, pieces))
    return UNINSTALL_OPENED.format(feature=feature)
