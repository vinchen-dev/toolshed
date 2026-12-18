"""The daily list's settings: the hours it is posted at and the days it is posted on.

The file is ~/.config/shed/lark-track.toml (SHED_LARK_TRACK_SETTINGS overrides it), one flat table that the
Daily list in Lark card on the Lark tab of the dashboard's Settings writes back whole; no file means the
defaults.
"""

from __future__ import annotations

import importlib
import os
import tomllib
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError

from shed import ToolError
from shed.registry import load_tool_module

SETTINGS_FILE = Path.home() / ".config" / "shed" / "lark-track.toml"
Days = Literal["weekdays", "every day"]


class Settings(BaseModel):
    list_hours: list[Annotated[int, Field(ge=0, le=23)]] = Field(
        default_factory=lambda: [9, 17], min_length=1, max_length=4
    )
    list_days: Days = "weekdays"


def settings_path() -> Path:
    override = os.environ.get("SHED_LARK_TRACK_SETTINGS")
    return Path(override).expanduser() if override else SETTINGS_FILE


def _unreadable(path: Path, why: object) -> ToolError:
    return ToolError(f"Cannot read the daily list settings in {path} ({why}); fix the file or remove it")


def save(config: Settings) -> None:
    """Write the settings back whole, through the TOML writer beside lark-send."""
    writer = importlib.import_module(f"{load_tool_module('lark-send').__package__}.settings")
    writer.write(settings_path(), config.model_dump(), "daily list settings")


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
