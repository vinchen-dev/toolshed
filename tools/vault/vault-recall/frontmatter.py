"""The frontmatter block of a note or hub: the YAML subset the vault uses, read and updated in place."""

from __future__ import annotations

import re
from typing import Any

from shed import ToolError

_KEY = re.compile(r"^([A-Za-z_][\w-]*):(.*)$")

Meta = dict[str, Any]


def split_frontmatter(text: str) -> tuple[list[str] | None, str]:
    """(frontmatter lines without the --- fences, body); the lines are None when there is no block."""
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return None, text
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return lines[1:i], "".join(lines[i + 1 :])
    return None, text


def _scalar(raw: str) -> str | None:
    raw = raw.strip()
    if raw[:1] in ("'", '"'):
        end = raw.find(raw[0], 1)
        if end > 0:
            return raw[1:end]
    raw = re.sub(r"(^|\s+)#.*$", "", raw).strip()
    return raw or None


def parse_frontmatter(lines: list[str] | None) -> Meta | None:
    """The YAML subset notes use: scalars, block lists and inline lists. None when there is no block."""
    if lines is None:
        return None
    data: Meta = {}
    key: str | None = None
    for raw in lines:
        line = raw.rstrip("\r\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        found = _KEY.match(line)
        if found:
            key = str(found.group(1))
            value = found.group(2).strip()
            if value.startswith("[") and "]" in value:
                inner = value[1 : value.index("]")]
                data[key] = [v.strip().strip("'\"") for v in inner.split(",") if v.strip()]
            else:
                data[key] = _scalar(value)
        elif line.lstrip().startswith("- ") and key:
            if not isinstance(data.get(key), list):
                data[key] = []
            item = _scalar(line.lstrip()[2:])
            if item:
                data[key].append(item)
    return data


def meta_of(text: str) -> tuple[Meta | None, str]:
    lines, body = split_frontmatter(text)
    return parse_frontmatter(lines), body


def set_frontmatter(text: str, updates: dict[str, str]) -> str:
    """Set top-level scalar keys, keeping every other line (and any trailing comment) as it was."""
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise ToolError("note has no frontmatter block to update")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ToolError("note frontmatter is not closed with ---")
    eol = "\r\n" if lines[0].endswith("\r\n") else "\n"
    for key, value in updates.items():
        fresh = f"{key}: {value}".rstrip()
        for i in range(1, end):
            found = _KEY.match(lines[i].rstrip("\r\n"))
            if found and found.group(1) == key:
                comment = re.search(r"\s+#.*$", found.group(2))
                lines[i] = fresh + (comment.group(0) if comment else "") + eol
                break
        else:
            at = next((i for i in range(1, end) if lines[i].startswith("format_version:")), end)
            lines.insert(at, fresh + eol)
            end += 1
    return "".join(lines)
