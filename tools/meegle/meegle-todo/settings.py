"""The Meegle to-do settings: which messages are on, when the morning reminder is due, what counts as
untouched, which spaces are left out, and the weekly report the job checks.

The file is ~/.config/shed/meegle.toml (SHED_MEEGLE_SETTINGS overrides it), one flat table that the page
writes back whole; no file means the defaults.
"""

from __future__ import annotations

import importlib
import os
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from shed import ToolError
from shed.registry import load_tool_module

SETTINGS_FILE = Path.home() / ".config" / "shed" / "meegle.toml"


class Settings(BaseModel):
    alerts: bool = True
    reminder: bool = True
    reminder_hour: int = Field(default=9, ge=0, le=23)
    reminder_days: Literal["weekdays", "every day"] = "weekdays"
    untouched_days: int = Field(default=1, ge=1, le=30)
    left_out_spaces: list[str] = []
    weekly_report: str = Field(default="", pattern=r"^([^/]+/[^/]+)?$")
    """The weekly report's "<space key>/<type key>"; empty when the check is off."""

    def weekly(self) -> tuple[str, str] | None:
        """The weekly report's (space key, type key), or None when the check is off."""
        if not self.weekly_report:
            return None
        space, _, type_key = self.weekly_report.partition("/")
        return space, type_key


def settings_path() -> Path:
    override = os.environ.get("SHED_MEEGLE_SETTINGS")
    return Path(override).expanduser() if override else SETTINGS_FILE


def _unreadable(path: Path, why: object) -> ToolError:
    return ToolError(f"Cannot read the Meegle settings in {path} ({why}); fix the file or remove it")


def save(config: Settings) -> None:
    """Write the settings back whole, through the TOML writer beside lark-send."""
    writer = importlib.import_module(f"{load_tool_module('lark-send').__package__}.settings")
    writer.write(settings_path(), config.model_dump(), "Meegle settings")


def load() -> Settings:
    """The settings in the file, or the defaults when there is none."""
    path = settings_path()
    try:
        document = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Settings()
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise _unreadable(path, exc) from exc
    try:
        return Settings.model_validate(document)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise _unreadable(path, f"{where}: {first['msg']}") from exc
