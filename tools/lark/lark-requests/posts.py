"""What the personal bot tells the owner about a request: one message for each state it reaches."""

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any

from shed.registry import load_tool_module

from . import chat as chats
from . import record as records

CUT_ROOM = 80
DETAILS_CAP = 6000
NO_SUMMARY = "(The session wrote no summary.)"
REPLACED = "This card is replaced by the findings when the investigation ends."
_DETAILS = re.compile(r"(?mi)^\s*DETAILS:\s*")
_REPLY = re.compile(r"(?mi)^\s*(?:REPLY|Suggested reply):\s*")
_FENCE = re.compile(r"(?ms)^```[^\n]*\n(.*?)\n?^```[ \t]*$")
_SLS = re.compile(r"(?mi)^[ \t]*SLS:[ \t]*[<`]?(\S*?)[>`]?[ \t]*(?:\n|$)")
SLS_BUTTON = "Open the logs in SLS"
NOTHING = "Forward the message to this chat first, then mention me, with or without your own words."
LINK_ONLY = (
    "Only the Lark app can open a message link, so there is nothing for me to read. "
    "Forward the message to this chat instead, then mention me."
)
AGAIN = "To try again, make the request again: forward the message here and mention me."
TRACKING = (
    "It stays on your tracked list until you resolve it. Give this message a Done reaction (✅) when it is "
    "resolved, or press Resolve on the Tracked tab of the dashboard's "
    "Lark messages page."
)
ALREADY = "It is {state} on the Tracked tab of the dashboard's Lark messages page; nothing new was added."
NOTHING_TO_TRACK = (
    "Mention me with track and a message link, reply to a message with it, or forward the messages here "
    "first and then send it."
)
OWN = (
    "That is one of my own messages. The mentions I alert you to are tracked by themselves, within five "
    "minutes; to track another message, reply to that message itself."
)
NOT_TRACKING = (
    "The lark-track job has not run on this machine yet, so nothing was tracked. Send it again once the "
    "job has run."
)


def clock(at: int) -> str:
    """The time of day of a request, which tells the owner's requests apart."""
    return chats.manila(at)[-5:]


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _title(title: str) -> str:
    """A title cut to what lark-send takes."""
    cap = load_tool_module("lark-send").TITLE_CAP
    return title if len(title) <= cap else title[: cap - 1] + "…"


def findings_title(said: str) -> str:
    """The title of a request's findings: the first of the owner's words, when there are any."""
    first = said.splitlines()[0] if said else "forwarded message"
    return _title(f"Findings: {first}")


def tracking(entry: records.Entry, label: str) -> tuple[str, str]:
    """(title, text) of what became of a track request; `label` is what lark-track shows of the message."""
    if entry.state == "untracked":
        if entry.why == "not-running":
            return "Tracking is not running", NOT_TRACKING
        if entry.why == "own":
            return "Nothing new to track", OWN
        return "Nothing to track", NOTHING_TO_TRACK
    if entry.why.startswith("already:"):
        return _title(f"Already tracked: {label}"), ALREADY.format(state=entry.why.partition(":")[2])
    return _title(f"Tracking: {label}"), TRACKING


def resume(folder: Path, session_id: str) -> str:
    """The line that continues a session in a terminal."""
    return f"cd {shlex.quote(str(folder))} && claude --resume {session_id}"


def _fitted(body: str, footer: str) -> str:
    """The opening of an answer, cut to what one message holds beside its footer."""
    room = load_tool_module("lark-send").TEXT_CAP - len(footer) - 2
    if len(body) <= room:
        return body
    kept = body[: room - CUT_ROOM].rstrip()
    return f"{kept}\n[cut: {len(body) - len(kept)} more characters; the whole answer is in the session]"


def _detailed(details: str) -> list[str]:
    """The details as parts of a card: prose as text, and what stands between fences as code blocks."""
    parts: list[str] = []
    at = 0
    for fenced in _FENCE.finditer(details):
        parts += [f"text: {details[at : fenced.start()].strip()}", f"block: {fenced[1].strip()}"]
        at = fenced.end()
    parts.append(f"text: {details[at:].strip()}")
    return [part for part in parts if part.partition(":")[2].strip()]


def _sls_link(answer: str) -> tuple[str, str]:
    """The answer without its SLS: lines, and the first of their links that opens a search in the SLS
    console; a link of any other shape is dropped."""
    sls = load_tool_module("sls-logs")
    link = next((found[1] for found in _SLS.finditer(answer) if sls.is_console(found[1])), "")
    return _SLS.sub("", answer), link


def findings(answer: str, entry: records.Entry, folder: Path) -> dict[str, Any]:
    """A session's answer as a card for lark-send: its summary, the reply it suggests as a quoted passage,
    the details with the lines it quotes in code blocks, a button to the logs in SLS, then how to go on.
    Credential lines are withheld."""
    footer = f"Took {entry.minutes() or 1} min. To continue: {resume(folder, entry.session_id)}"
    answer, link = _sls_link(answer)
    # error-trace owns the rule for free text that may carry credentials; it works a line at a time.
    rule = load_tool_module("error-trace")
    body = "\n".join(rule.safe(line, max(len(line), 1)) for line in answer.splitlines()).strip()
    top, *below = _DETAILS.split(body, maxsplit=1)
    summary, *reply = _REPLY.split(top, maxsplit=1)
    parts: list[str] = []
    if reply and reply[0].strip():
        parts += ["rule", "text: **Suggested reply**", f"quote: {reply[0].strip()}"]
    details = below[0].strip()[:DETAILS_CAP] if below else ""
    if details:
        parts += ["rule", "text: **Details**", *_detailed(details), "rule"]
    if link:
        if parts[-1:] != ["rule"]:
            parts.append("rule")
        parts += [f"button: {SLS_BUTTON} | {link}", "rule"]
    text = _fitted(summary.strip(), footer) or NO_SUMMARY
    return {"text": text, "card": True, "part": [*parts, f"plain: {footer}"]}


def given(entry: records.Entry) -> str:
    """What a session was given to work from, as the owner is told."""
    if entry.mention and entry.direct:
        return "the messages and what was said before them"
    if entry.mention:
        return "the mention and what was said before it"
    parts = ["your words"] if entry.words else []
    if entry.material:
        parts.append(_count(entry.material, "message"))
    return " and ".join(parts)


def about(
    owed: str, entry: records.Entry, *, folder: Path, minutes: int, behind: int, cap: int
) -> tuple[str, str]:
    """(title, text) of every message but the findings, which carry the session's own answer."""
    at = clock(entry.at)
    handed = "message" if entry.direct else "mention"
    named = f"The {at} {handed}'s investigation" if entry.mention else f"Your {at} request"
    if owed == "investigating":
        text = f"Taking {given(entry)}. Working in {folder.name}, for at most {minutes} minutes."
        whose = f"the {at} {handed}" if entry.mention else f"your {at} request"
        return f"Investigating {whose}", text
    if owed == "waiting":
        ahead = "request before it is" if behind == 1 else f"{behind} requests before it are"
        return f"{named} is waiting", f"It starts when the {ahead} done."
    if owed == "failed":
        return f"{named} failed", f"The session gave no findings: {entry.why}. {AGAIN}"
    if owed == "stopped":
        text = f"The session reached the limit of {minutes} minutes. To continue it: "
        return f"{named} was stopped", text + resume(folder, entry.session_id)
    if owed == "refused":
        text = f"{cap} investigations were started in the last 24 hours, which is the limit. "
        return f"{named} was refused", text + "Make the request again later."
    if owed == "link-only":
        return "I cannot open a message link", LINK_ONLY
    return "Nothing to investigate", NOTHING
