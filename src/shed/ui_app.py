"""The dashboard app's built files: the build the server is serving, and its hashed scripts and styles."""

from __future__ import annotations

import json
import mimetypes
import re
from pathlib import Path

APP_DIR = Path(__file__).parent / "static" / "app"
ASSETS_PREFIX = "/static/app/assets/"
_ASSET_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}


def build_id(app_dir: Path = APP_DIR) -> str:
    """The id `pnpm build` wrote beside the app, or "" before the first build; read on each call."""
    try:
        return str(json.loads((app_dir / "build.json").read_text())["build"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def entry(app_dir: Path = APP_DIR) -> bytes:
    """The app's HTML, served for every page address."""
    return (app_dir / "index.html").read_bytes()


def asset(name: str, app_dir: Path = APP_DIR) -> tuple[bytes, str] | None:
    """One built file directly in assets/ and its content type; any other name is None."""
    if not _ASSET_NAME.fullmatch(name):
        return None
    path = app_dir / "assets" / name
    if not path.is_file():
        return None
    kind = _TYPES.get(path.suffix) or mimetypes.guess_type(name)[0] or "application/octet-stream"
    return path.read_bytes(), kind
