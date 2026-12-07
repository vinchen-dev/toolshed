"""What the personal bot tells the owner about a request: one message for each state it reaches."""

from __future__ import annotations

import shlex
from pathlib import Path

from shed.registry import load_tool_module

from . import chat as chats
from . import record as records

CUT_ROOM = 80
NOTHING = "Forward the message to this chat first, then mention me, with or without your own words."
LINK_ONLY = (
    "Only the Lark app can open a message link, so there is nothing for me to read. "
    "Forward the message to this chat instead, then mention me."
)
AGAIN = "To try again, make the request again: forward the message here and mention me."


def clock(at: int) -> str:
    """The time of day of a request, which tells the owner's requests apart."""
    return chats.manila(at)[-5:]


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def findings_title(said: str) -> str:
    """The title of a request's findings: the first of the owner's words, when there are any."""
    first = said.splitlines()[0] if said else "forwarded message"
    cap = load_tool_module("lark-send").TITLE_CAP
    title = f"Findings: {first}"
    return title if len(title) <= cap else title[: cap - 1] + "…"


def resume(folder: Path, session_id: str) -> str:
    """The line that continues a session in a terminal."""
    return f"cd {shlex.quote(str(folder))} && claude --resume {session_id}"


def findings(answer: str, entry: records.Entry, folder: Path) -> str:
    """A session's answer as posted: credential lines withheld, cut to one message, then how to go on."""
    footer = f"Took {entry.minutes() or 1} min. To continue: {resume(folder, entry.session_id)}"
    # error-trace owns the rule for free text that may carry credentials; it works a line at a time.
    rule = load_tool_module("error-trace")
    body = "\n".join(rule.safe(line, max(len(line), 1)) for line in answer.splitlines()).strip()
    room = load_tool_module("lark-send").TEXT_CAP - len(footer) - 2
    if len(body) > room:
        kept = body[: room - CUT_ROOM].rstrip()
        body = f"{kept}\n[cut: {len(body) - len(kept)} more characters; the whole answer is in the session]"
    return f"{body}\n\n{footer}"


def given(entry: records.Entry) -> str:
    """What a session was given to work from, as the owner is told."""
    parts = ["your words"] if entry.words else []
    if entry.material:
        parts.append(_count(entry.material, "message"))
    return " and ".join(parts)


def about(
    owed: str, entry: records.Entry, *, folder: Path, minutes: int, behind: int, cap: int
) -> tuple[str, str]:
    """(title, text) of every message but the findings, which carry the session's own answer."""
    at = clock(entry.at)
    if owed == "investigating":
        text = f"Taking {given(entry)}. Working in {folder.name}, for at most {minutes} minutes."
        return f"Investigating your {at} request", text
    if owed == "waiting":
        ahead = "request before it is" if behind == 1 else f"{behind} requests before it are"
        return f"Your {at} request is waiting", f"It starts when the {ahead} done."
    if owed == "failed":
        return f"Your {at} request failed", f"The session gave no findings: {entry.why}. {AGAIN}"
    if owed == "stopped":
        text = f"The session reached the limit of {minutes} minutes. To continue it: "
        return f"Your {at} request was stopped", text + resume(folder, entry.session_id)
    if owed == "refused":
        text = f"{cap} investigations were started in the last 24 hours, which is the limit. "
        return f"Your {at} request was refused", text + "Make the request again later."
    if owed == "link-only":
        return "I cannot open a message link", LINK_ONLY
    return "Nothing to investigate", NOTHING
