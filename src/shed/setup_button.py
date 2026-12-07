"""The Setup tab's one button: open Terminal on a script that sets this machine up.

It runs in Terminal, not in the dashboard: only the user's own shell has the PATH that finds `claude` and
`codex`, can ask for the sudo password the LaunchAgents step needs, and can restart the dashboard.
"""

from __future__ import annotations

import shlex
from pathlib import Path

from shed.lib.errors import ToolError
from shed.lib.setup_rows import UV_SCRIPT
from shed.lib.shell import sh

SCRIPT_NAME = "setup.command"  # the extension Terminal opens and runs
OPEN_TIMEOUT_S = 30
OPENED = "Opened Terminal to set up this machine. When it says Done, reload this page."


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
echo "Done. Reload the Setup tab to see what is set up."
"""


def open_in_terminal(path: Path) -> None:
    """Open the script in Terminal, which runs it in the user's own shell. Patched in tests."""
    sh("open", ["-a", "Terminal", str(path)], timeout=OPEN_TIMEOUT_S)


def run_setup(state_dir: Path, shed_root: Path, platform: str) -> str:
    """Write the script beside the dashboard's state and open it in Terminal; gives back the page's notice."""
    if platform != "darwin":
        raise ToolError(
            "The setup button opens Terminal, so it works on a Mac only; run `uv run shed update` and "
            "`shed start` in the tool-shed folder instead."
        )
    path = state_dir / SCRIPT_NAME
    try:
        state_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(script(shed_root), encoding="utf-8")
        path.chmod(0o700)
    except OSError as exc:
        raise ToolError(f"Could not write the setup script {path}: {exc.strerror or exc}") from exc
    open_in_terminal(path)
    return OPENED
