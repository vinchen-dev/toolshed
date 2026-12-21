"""List the owner's tracked Lark messages and, with --work, keep the list: mentions taken from lark-inbox's
record, threads where someone posted after the owner, and what the owner added with a track request.

Each one stays ongoing until the owner resolves it, with a Done reaction on the personal bot's message about
it or on the dashboard's Lark messages page. record.py keeps the list and sources.py finds what to add.
"""

from __future__ import annotations

import importlib
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext
from shed.registry import load_tool, load_tool_module

from . import daily, settings, sources
from . import record as records

STOPPED = "Tracking has stopped"
BEGAN = "tracking began"


def now() -> float:
    """The clock, as a seam for tests."""
    return time.time()


def login_module() -> Any:
    """The lark-login tool module: the personal bot's env file and its credential reader."""
    return load_tool_module("lark-login")


def session_module() -> Any:
    return importlib.import_module(f"{login_module().__package__}.session")


def make_user_client(app_id: str, app_secret: str) -> Any:
    """A client that reads Lark as the owner, as a seam for tests."""
    return session_module().user_client(app_id, app_secret)


class Input(BaseModel):
    work: bool = Field(
        False,
        description="Keep the list: track new mentions, private messages and threads, resolve on the "
        "owner's Done reaction and post the daily list. The scheduled job sets it; without it nothing is "
        "asked of Lark or changed",
    )
    limit: int = Field(50, ge=1, le=500, description="How many tracked messages to list, ongoing first")
    env_file: str | None = Field(
        None,
        description="Env file holding the personal bot's LARK_APP_ID and LARK_APP_SECRET "
        "(default ~/.config/lark-personal.env)",
    )


class Entry(BaseModel):
    """One tracked message as listed: no text written by anyone but the owner."""

    key: str
    kind: records.Kind
    state: records.State
    sent: str
    """When the message was sent, in Manila time."""
    group: str
    who: str
    about: str
    link: str
    resolved: str = ""
    """When it was resolved, in Manila time."""
    resolved_by: records.How = ""


class Tracked(BaseModel):
    ongoing: int
    mentions: int
    direct: int
    """Ongoing runs of private messages sent to the owner."""
    threads: int
    added: int
    resolved_30d: int
    items: list[Entry]
    worked: bool = False
    """Whether this run kept the list (--work)."""
    tracked: list[str] = []
    """Keys tracked by this run."""
    resolved: list[str] = []
    """Keys resolved by this run."""
    listed: bool = False
    """Whether this run posted the daily list."""
    why_not: str = ""
    """Why this run posted no daily list."""
    notes: list[str] = []


def _entry(key: str, item: records.Item) -> Entry:
    manila = sources.inbox("alerts").manila
    return Entry(
        key=key,
        kind=item.kind,
        state=item.state,
        sent=manila(item.at) if item.at else "",
        group=item.group,
        who=item.who,
        about=records.about(item),
        link=item.link,
        resolved=manila(item.resolved_at) if item.resolved_at else "",
        resolved_by=item.resolved_by,
    )


def listed(record: records.Record, limit: int, at: int) -> Tracked:
    """The record as listed: ongoing oldest first, then resolved newest first, up to `limit`."""
    kept = records.pruned(record, at).items
    ongoing = sorted((item.at, key) for key, item in kept.items() if item.state == "ongoing")
    resolved = sorted((item.resolved_at, key) for key, item in kept.items() if item.state == "resolved")
    order = [key for _, key in ongoing] + [key for _, key in reversed(resolved)]
    kinds = [kept[key].kind for _, key in ongoing]
    return Tracked(
        ongoing=len(ongoing),
        mentions=kinds.count("mention"),
        direct=kinds.count("direct"),
        threads=kinds.count("thread"),
        added=kinds.count("added"),
        resolved_30d=len(resolved),
        items=[_entry(key, kept[key]) for key in order[:limit]],
    )


def _keep(params: Input, ctx: ToolContext, creds: dict[str, str]) -> Tracked:
    """One --work run, under the record's lock: take stock the first time, then track what is new."""
    session = session_module()
    owner = session.signed_in()
    at = int(now())
    record = records.pruned(records.load(), at)
    if record.began is None:
        record.began = record.searched_until = record.worked_at = at
        records.save(record)
        return listed(record, params.limit, at).model_copy(update={"worked": True, "why_not": BEGAN})
    notes: list[str] = []
    client = make_user_client(creds["LARK_APP_ID"], creds["LARK_APP_SECRET"])
    try:
        reading = sources.inbox("reading")
        reader = reading.Reader(client, session.lark_client().LarkError)
        names = reading.Names(reader)
        tracked = sources.mentions(record, reader, at)
        # Before the reactions are read, so a Done on the newest alert resolves the folded item at once.
        folded = sources.fold(record)
        notes += [folded] if folded else []
        records.save(record)
        with sources.noted(notes, "your own messages and their threads", "the search for your own messages"):
            tracked += sources.threads(record, reader, names, owner.open_id, at, notes)
        records.save(record)
        resolved: list[str] = []

        def ask(path: str, params: dict[str, Any]) -> dict[str, Any]:
            return reader.ask(lambda: client.get(path, params))

        with sources.noted(notes, "the reactions on the personal bot's messages", "those reactions"):
            resolved = sources.reactions(record, ask, owner.open_id, at, notes)
        records.save(record)
    finally:
        client.close()
    posted, why_not = _list(params, ctx, record, at)
    # Lark was read without a sign-in refusal, so a later one is said again.
    record.stopped_said = False
    record.worked_at = at
    records.save(record)
    update = {
        "worked": True,
        "tracked": tracked,
        "resolved": resolved,
        "listed": posted,
        "why_not": why_not,
        "notes": [*notes, *names.notes],
    }
    return listed(record, params.limit, at).model_copy(update=update)


def _list(params: Input, ctx: ToolContext, record: records.Record, at: int) -> tuple[bool, str]:
    """Post the daily list when a list hour is due: whether it was posted, or why not. The hour is marked
    before the post and saved after it, so a failed post fails the run and the next run posts it."""
    due, why = daily.slot(settings.load(), record, at)
    if not due:
        return False, why
    record.listed = due
    ongoing = [item for item in record.items.values() if item.state == "ongoing"]
    if not ongoing:
        return False, daily.NOTHING
    send = load_tool("lark-send")
    title, text, parts = daily.message(ongoing, at)
    send.run(send.input(text=text, title=title, card=True, part=parts, env_file=params.env_file), ctx)
    return True, ""


def _say_stopped(params: Input, ctx: ToolContext, why: str) -> None:
    """Tell the owner, once, that tracking stopped for want of a sign-in; a run that reads Lark resets it."""
    send = load_tool("lark-send")

    def post() -> None:
        send.run(send.input(text=why, title=STOPPED, env_file=params.env_file), ctx)

    records.say_stopped(records.load(), post, ctx.log, "tracking")


def run(params: Input, ctx: ToolContext) -> Tracked:
    if not params.work:
        return listed(records.load(), params.limit, int(now()))
    login = login_module()
    env_file = ctx.cwd / Path(params.env_file).expanduser() if params.env_file else login.ENV_FILE
    creds = login.credentials(env_file)
    with records.locked():
        try:
            return _keep(params, ctx, creds)
        except session_module().SignInNeeded as exc:
            _say_stopped(params, ctx, str(exc))
            raise


def _counted(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def render(tracked: Tracked) -> str:
    lines = [
        f"{tracked.ongoing} ongoing ({_counted(tracked.mentions, 'mention')}, {tracked.direct} private, "
        f"{_counted(tracked.threads, 'thread')}, {tracked.added} added), "
        f"{tracked.resolved_30d} resolved in 30 days"
    ]
    if tracked.worked:
        daily = "posted the daily list" if tracked.listed else f"posted no daily list ({tracked.why_not})"
        lines.append(f"This run tracked {len(tracked.tracked)} and resolved {len(tracked.resolved)}; {daily}")
    for one in tracked.items:
        parts = [one.sent, one.kind, one.group, one.who, one.about, one.link]
        if one.state == "resolved":
            parts.append(f"resolved {one.resolved} by {one.resolved_by}")
        lines.append("  ".join(part for part in parts if part))
    lines.extend(f"Note: {note}" for note in tracked.notes)
    return "\n".join(lines)


TOOL = Tool(
    name="lark-track",
    description=(
        "List the owner's tracked Lark messages, each ongoing until the owner resolves it: alerted mentions "
        "and private messages, threads where someone posted after the owner, and messages "
        "the owner added from the default chat with '@personal bot track'. Shows who, in which group and "
        "when, with a link, and no message text. With --work, which belongs to the scheduled job, it also "
        "keeps the list and posts the daily list."
    ),
    input=Input,
    run=run,
    render=render,
    examples=("shed lark-track", "shed lark-track --limit 10 --json"),
    version="0.2.0",
)
