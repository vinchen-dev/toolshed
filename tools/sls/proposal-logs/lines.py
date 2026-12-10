"""One SLS record of a PMS container as the line the app wrote, with what its wrappers say about it.

An API pod's record is the container runtime's JSON envelope (the line in `msg`, the app's time in
`time`, the request in `trace_id`). A scheduler's record is plain text behind the process manager's
prefix and a time stamp. A record may join several lines with NUL.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from shed.lib.manila import MANILA
from shed.registry import load_tool_module

EVENT = "merchantPaymentEvent"
"""The `msg` of the structured event PMS writes for each call to a merchant."""
_ENVELOPE_KEYS = ("time", "_time_", "trace_id")
_PM2_RE = re.compile(r"^\d\d:\d\d:\d\d \d+\|(?P<process>[^|]*?)\s*\| ")
_STAMP_RE = re.compile(
    r"^(?P<second>\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?:\.(?P<ms>\d{3})\d*)? (?P<zone>[+-]\d\d:\d\d): "
)
# PMS's console override names the file that logged, then the text as a JSON string or an object.
_SOURCE_RE = re.compile(r'^(?P<source>[\w./-]+\.(?:js|ts)) (?P<said>["{\[].*)$', re.DOTALL)
_MS_DIGITS = 13


@dataclass(frozen=True)
class Line:
    time: str
    """Manila time, to the millisecond when the record carries the app's own time."""
    container: str
    process: str
    trace: str
    source: str
    text: str
    event: dict[str, Any] | None
    level: int = 0
    """The severity the app logged the line with (30 info, 40 warning, 50 error), when the record says."""
    raw: str = ""
    """The line as SLS stores it, wrappers and all."""


def _object(text: str) -> dict[str, Any] | None:
    if not text.startswith("{"):
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _manila(value: object) -> str:
    """Epoch milliseconds as Manila time, or '' when the value is not a millisecond time."""
    digits = str(value)
    if not (digits.isdigit() and len(digits) == _MS_DIGITS):
        return ""
    seconds, ms = divmod(int(digits), 1000)
    return f"{datetime.fromtimestamp(seconds, MANILA):%Y-%m-%d %H:%M:%S}.{ms:03d}"


def _stamped(second: str, zone: str, ms: str | None) -> str:
    """A scheduler's time stamp, written in the scheduler's own time zone, as Manila time."""
    moment = datetime.strptime(f"{second}{zone}", "%Y-%m-%d %H:%M:%S%z").astimezone(MANILA)
    return f"{moment:%Y-%m-%d %H:%M:%S}" + (f".{ms}" if ms else "")


def _level(value: object) -> int:
    digits = str(value)
    return int(digits) if digits.isdigit() else 0


def _unquoted(quoted: str) -> str | None:
    try:
        inner = json.loads(quoted)
    except ValueError:
        return None
    return inner if isinstance(inner, str) else None


def read(time: str, container: str, content: str) -> list[Line]:
    """The app's lines inside one record, each without the wrappers its container put around it."""
    # error-trace knows the prefix the container runtime puts before each joined line.
    unprefixed = load_tool_module("error-trace").unprefixed
    pieces = [piece.strip() for piece in content.split("\x00") if piece.strip()]
    return [replace(_line(time, container, unprefixed(piece)), raw=piece) for piece in pieces]


def _line(time: str, container: str, text: str) -> Line:
    process = trace = source = ""
    level = 0
    found = _PM2_RE.match(text)
    if found:
        process, text = found["process"], text[found.end() :]
    found = _STAMP_RE.match(text)
    if found:
        time, text = _stamped(found["second"], found["zone"], found["ms"]), text[found.end() :]
    envelope = _object(text)
    wraps = envelope is not None and any(key in envelope for key in _ENVELOPE_KEYS)
    if envelope is not None and wraps and isinstance(envelope.get("msg"), str):
        text = envelope["msg"]
        trace = str(envelope.get("trace_id") or "")
        level = _level(envelope.get("level"))
        time = _manila(envelope.get("time")) or time
    found = _SOURCE_RE.match(text)
    if found:
        said = found["said"]
        inner = _unquoted(said) if said.startswith('"') else said
        if inner is not None:
            source, text = found["source"], inner
    event = _object(text)
    is_event = event is not None and event.get("msg") == EVENT
    if event is not None and is_event:
        return Line(time, container, process, trace, source, text, event, _level(event.get("level")))
    return Line(time, container, process, trace, source, text, None, level)
