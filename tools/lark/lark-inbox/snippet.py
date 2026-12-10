"""The start of a Lark message as plain text, for a mention alert."""

from __future__ import annotations

import importlib

from shed.registry import load_tool_module

WIDTH = 200


def snippet(kind: str, content: str, mentioned: dict[str, str], width: int = WIDTH) -> str:
    """One line of at most `width` characters, cut where it starts to mention credentials."""
    plain = importlib.import_module(f"{load_tool_module('lark-login').__package__}.plain")
    text = " ".join(plain.shown(kind, content, mentioned).split())
    # error-trace owns the rule for free text that may carry credentials.
    rule = load_tool_module("error-trace")
    shown = rule.safe(text, width)
    # The rule adds its marker after the cut, so a late mention of credentials needs a shorter cut.
    return shown if len(shown) <= width else rule.safe(text, width - len(rule.CUT))
