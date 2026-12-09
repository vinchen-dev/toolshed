"""The start of a Lark message as plain text, for a mention alert."""

from __future__ import annotations

import json
from typing import Any

from shed.registry import load_tool_module

WIDTH = 200
MARKERS = {
    "image": "[image]",
    "audio": "[audio]",
    "media": "[video]",
    "sticker": "[sticker]",
    "merge_forward": "[forwarded messages]",
    "share_chat": "[shared group]",
    "share_user": "[shared contact]",
}


def _named(text: str, mentioned: dict[str, str]) -> str:
    """The text with each mention placeholder replaced by @Name, longest placeholder first."""
    for key in sorted(mentioned, key=len, reverse=True):
        if key:
            text = text.replace(key, f"@{mentioned[key] or 'someone'}")
    return text


def _element(element: Any, mentioned: dict[str, str]) -> str:
    """One piece of a rich-text line as the words it shows."""
    if not isinstance(element, dict):
        return ""
    tag = element.get("tag")
    if tag == "at":
        name = element.get("user_name") or mentioned.get(str(element.get("user_id") or ""))
        return f"@{name or 'someone'}"
    if tag == "img":
        return "[image]"
    if tag == "media":
        return "[video]"
    return str(element.get("text") or "")


def _rich(body: dict[str, Any], mentioned: dict[str, str]) -> str:
    lines = [str(body.get("title") or "")]
    for line in body.get("content") or []:
        if isinstance(line, list):
            lines.append("".join(_element(element, mentioned) for element in line))
    return " ".join(lines)


def _shown(kind: str, content: str, mentioned: dict[str, str]) -> str:
    try:
        body = json.loads(content)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        body = {}
    if kind == "text":
        return _named(str(body.get("text") or ""), mentioned)
    if kind == "post":
        return _named(_rich(body, mentioned), mentioned)
    if kind == "file":
        return f"[file: {body.get('file_name')}]" if body.get("file_name") else "[file]"
    if kind == "interactive":
        title = body.get("title")
        return f"[card] {title}" if isinstance(title, str) and title else "[card]"
    return MARKERS.get(kind, f"[{kind or 'message'}]")


def snippet(kind: str, content: str, mentioned: dict[str, str]) -> str:
    """One line of at most WIDTH characters, cut where it starts to mention credentials."""
    text = " ".join(_shown(kind, content, mentioned).split())
    # error-trace owns the SN group's rule for free text that may carry credentials.
    rule = load_tool_module("error-trace")
    shown = rule.safe(text, WIDTH)
    # The rule adds its marker after the cut, so a late mention of credentials needs a shorter cut.
    return shown if len(shown) <= WIDTH else rule.safe(text, WIDTH - len(rule.CUT))
