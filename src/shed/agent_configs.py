"""The MCP servers registered in each agent's user config, read from the file rather than the agent's command.

Reading the file works where the agent CLI is not on PATH (the dashboard runs under launchd), and only each
server's command and arguments are read, never its environment values.
"""

from __future__ import annotations

import json
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class McpConfig:
    """Where an agent keeps its user-scope MCP servers."""

    file: str
    """Under the home folder."""

    parse: Callable[[str], Any]
    table: str


MCP_CONFIGS = {
    "claude": McpConfig(".claude.json", json.loads, "mcpServers"),
    "codex": McpConfig(".codex/config.toml", tomllib.loads, "mcp_servers"),
}


def registered(home: Path, config: McpConfig) -> dict[str, tuple[object, object]]:
    """Server name -> (command, args) from the agent's user config; nothing else in that file is read.

    Raises OSError or ValueError (bad JSON or TOML included) when the file can't be used."""
    path = home / config.file
    if not path.is_file():
        return {}
    data = config.parse(path.read_text(encoding="utf-8"))
    servers = data.get(config.table, {}) if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        raise ValueError("its MCP servers are not a table of servers")
    return {
        str(name): (entry.get("command"), entry.get("args")) if isinstance(entry, dict) else (None, None)
        for name, entry in servers.items()
    }
