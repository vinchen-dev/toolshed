"""The Lark settings file and the send list in it: the only chats the personal bot may post to.

The file is ~/.config/shed/lark.toml. It is read with tomllib and written back whole by a small writer,
so other tables in it survive a save; comments do not.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import tomllib
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from shed import ToolError

SETTINGS_FILE = Path.home() / ".config" / "shed" / "lark.toml"
_BARE_KEY = re.compile(r"^[A-Za-z0-9_-]+$")


class SendChat(BaseModel):
    name: str = Field(min_length=1)
    chat_id: str = Field(min_length=1)


class SendList(BaseModel):
    default: str | None = None
    chats: list[SendChat] = []


class _Unwritable(Exception):
    """A value the writer has no TOML form for; the message is its dotted key."""


def settings_path() -> Path:
    override = os.environ.get("SHED_LARK_SETTINGS")
    return Path(override).expanduser() if override else SETTINGS_FILE


def _unreadable(path: Path, why: object) -> ToolError:
    return ToolError(f"Cannot read the Lark settings in {path} ({why}); fix the file or remove it")


def load() -> dict[str, Any]:
    """The whole settings document, or an empty one when the file does not exist."""
    path = settings_path()
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise _unreadable(path, exc) from exc


def send_list(document: dict[str, Any]) -> SendList:
    """The send list inside a settings document, checked for its shape."""
    try:
        return SendList.model_validate(document.get("send") or {})
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in ("send", *first["loc"]))
        raise _unreadable(settings_path(), f"{where}: {first['msg']}") from exc


def with_send_list(document: dict[str, Any], send: SendList) -> dict[str, Any]:
    """The document with its send table replaced; a missing default is left out, since TOML has no null."""
    table: dict[str, Any] = {"chats": [chat.model_dump() for chat in send.chats]}
    if send.default:
        table = {"default": send.default, **table}
    return {**document, "send": table}


def _text(value: str) -> str:
    """A TOML basic string: JSON's escapes are TOML's, plus DEL, which TOML wants escaped too."""
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def _key(key: str) -> str:
    return key if _BARE_KEY.match(key) else _text(key)


def _is_table_array(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(item, dict) for item in value)


def _value(value: Any, where: str) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return _text(value)
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, list) and not any(isinstance(item, dict) for item in value):
        return "[" + ", ".join(_value(item, where) for item in value) + "]"
    raise _Unwritable(where)


def _table(table: dict[str, Any], path: list[str], lines: list[str]) -> None:
    """Emit a table's own values first, then its sub-tables and arrays of tables under their headers."""
    nested = {k: v for k, v in table.items() if isinstance(v, dict) or _is_table_array(v)}
    for key, value in table.items():
        if key not in nested:
            lines.append(f"{_key(key)} = {_value(value, '.'.join([*path, key]))}")
    for key, value in nested.items():
        header = ".".join(_key(part) for part in [*path, key])
        if isinstance(value, dict):
            lines.extend(["", f"[{header}]"])
            _table(value, [*path, key], lines)
            continue
        for item in value:
            lines.extend(["", f"[[{header}]]"])
            _table(item, [*path, key], lines)


def dumps(document: dict[str, Any]) -> str:
    """The document as TOML: strings, numbers, booleans, lists of those, tables and arrays of tables."""
    lines: list[str] = []
    _table(document, [], lines)
    return "\n".join(lines).strip() + "\n"


def save(document: dict[str, Any]) -> None:
    """Write the whole Lark settings document, swapped in at once so a reader never sees half a file."""
    write(settings_path(), document, "Lark settings")


def write(path: Path, document: dict[str, Any], name: str) -> None:
    """Write a whole TOML settings document to `path`, swapped in at once; `name` names it in an error."""
    try:
        text = dumps(document)
    except _Unwritable as exc:
        raise ToolError(
            f"The {name} in {path} hold a value the page cannot write back ({exc}); edit the file by hand"
        ) from exc
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
    except OSError as exc:
        why = exc.strerror or type(exc).__name__
        raise ToolError(f"Could not save the {name} to {path} ({why})") from exc
