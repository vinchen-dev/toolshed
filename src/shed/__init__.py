"""tool-shed: define a tool once, expose it as a CLI command and as an MCP tool."""

from __future__ import annotations

from shed import version
from shed.define import SetupRow, SetupSection, SetupState, Tool, ToolContext
from shed.lib.errors import ShedError, ToolError, UsageError
from shed.lib.shell import ShResult, sh

__all__ = [
    "SetupRow",
    "SetupSection",
    "SetupState",
    "ShResult",
    "ShedError",
    "Tool",
    "ToolContext",
    "ToolError",
    "UsageError",
    "sh",
    "version",
]
