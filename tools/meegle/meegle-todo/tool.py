"""List the owner's Meegle to-do and, with --notify, tell them in Lark when a work item is assigned to them or
taken off them, and once each morning which work items nobody has touched.

The to-do is read through the claude.ai Meegle connector, in a short read-only Claude Code session (see
connector.py and reading.py); messages go through lark-send to the default chat, so this tool holds no posting
code of its own.
"""

from __future__ import annotations

import dataclasses
import functools
import importlib
import time
from typing import Literal

from pydantic import BaseModel, Field

from shed import Tool, ToolContext, ToolError
from shed.lib.manila import format_manila
from shed.registry import load_tool, load_tool_module

from . import alerts, connector, reading, reminder, settings, weekly
from . import record as records
from .reading import Details, Found
from .settings import Settings

DAY_MS = 86_400_000
DAY_S = 86_400
HOUR_S = 3_600
WINDOW_S = 7 * 86400
NO_NOTIFY = "run without --notify"
STOPPED = "Meegle alerts have stopped"
FIX = (
    "Check that Claude Code is installed and signed in, and that the claude.ai Meegle connector is "
    "connected: run /mcp in Claude Code."
)


class Input(BaseModel):
    notify: bool = Field(
        False,
        description="Post an assignment alert to the default chat for each work item that joined the to-do "
        "or was taken off the owner, and the morning reminder when it is due. The scheduled job sets it; "
        "without it nothing is posted or recorded",
    )
    remind_now: bool = Field(
        False,
        description="With --notify, post the morning reminder now whatever the hour, day or setting, and "
        "count it as today's; for trying it by hand",
    )
    limit: int = Field(50, ge=1, le=500, description="How many to-do items to list, oldest change first")


class Item(BaseModel):
    id: int
    name: str
    space: str
    type: str
    step: str
    joined_at: str
    """When it joined the to-do, Manila time; empty for work items there before alerts began."""
    updated_at: str
    untouched: bool
    link: str


class Change(BaseModel):
    kind: Literal["assigned", "unassigned", "moved-on"]
    id: int
    name: str
    space: str
    step: str
    new_owner: str = ""
    announced: bool = False


class Todo(BaseModel):
    on_todo: int
    untouched: int
    joined: int = 0
    left: int = 0
    moved_on: int = 0
    already_there: int = 0
    posted: int = 0
    why_not: str = ""
    reminder: str = ""
    weekly_report: str = ""
    """Last week's report: done, not created or not done; empty when it was not checked this run."""
    items: list[Item] = []
    changes: list[Change] = []
    notes: list[str] = []


def now() -> float:
    """The clock, as a seam for tests."""
    return time.time()


def untouched(updated_at: int, config: Settings, at_now: int) -> bool:
    """Changed by nobody for the threshold; an unknown last-change time (0) is never untouched."""
    return updated_at > 0 and at_now * 1000 - updated_at >= config.untouched_days * DAY_MS


def _held(found: Found, joined_at: int | None) -> records.Held:
    return records.Held(**dataclasses.asdict(found), joined_at=joined_at)


def _item(held: records.Held, config: Settings, at_now: int) -> Item:
    return Item(
        id=held.id,
        name=held.name,
        space=held.space_name,
        type=held.type_name,
        step=held.step,
        joined_at=format_manila(held.joined_at) if held.joined_at else "",
        updated_at=format_manila(held.updated_at / 1000) if held.updated_at else "",
        untouched=untouched(held.updated_at, config, at_now),
        link=held.link,
    )


def _change(entry: records.Entry) -> Change:
    return Change(
        kind=entry.kind,
        id=entry.id,
        name=entry.name,
        space=entry.space_name,
        step=entry.step,
        new_owner=entry.new_owner,
        announced=entry.state == "announced",
    )


class _Check:
    """One run: what Meegle shows now, what changed since the record, and what was announced."""

    def __init__(self, params: Input, ctx: ToolContext, config: Settings, record: records.Record) -> None:
        self.params = params
        self.ctx = ctx
        self.config = config
        self.at_now = int(now())
        self.record = records.pruned(record, self.at_now - WINDOW_S) if params.notify else record
        spaces = {key: (space.name, space.simple_name) for key, space in self.record.spaces.items()}
        self.reader = reading.Reader(spaces, dict(self.record.types), records.folder(), ctx.log)
        self.first = record.began is None
        self.weekly = config.weekly()
        self.weekly_queries: dict[weekly.Week, str] = {}
        # The weekly report's space gives no alerts and no reminder entries; only its own check.
        self.left_out = set(config.left_out_spaces) | ({self.weekly[0]} if self.weekly else set())
        self.known_before = set(self.record.spaces)
        self.new: list[str] = []
        self.already = 0
        self.posted = 0

    def run(self) -> Todo:
        record = self.record
        times = {key: held.updated_at for key, held in record.held.items()}
        rows = self.reader.todo(times)
        for row in rows:
            known = record.spaces.get(row.space)
            if known is None:
                record.spaces[row.space] = records.Space(name=row.space_name, simple_name="")
            elif known.name != row.space_name:  # a rename keeps the short name and whether it is lost
                record.spaces[row.space] = known.model_copy(update={"name": row.space_name})
        found = [one for one in rows if one.space not in self.left_out]
        # Finished work leaves the to-do quietly: the to-do itself shows its step, so no lookup is needed.
        finished = {one.key for one in found if reading.finished(one.step)}
        found = [one for one in found if one.key not in finished]
        listed = {one.key for one in found}
        # A lost space keeps its items as they were, so losing it can't burst alerts.
        left = [
            held
            for key, held in record.held.items()
            if key not in listed | finished and held.space not in self.left_out and not self._lost(held.space)
        ]
        details = self._details(found, left if self.params.notify else [])
        found = [self._complete(one, details) for one in found]
        lost = sorted({one.space_name for one in record.held.values() if self._lost(one.space)})
        self.reader.notes.extend(
            f"Meegle no longer lists the space {name}; its work items are kept as they were" for name in lost
        )
        if not self.params.notify:
            joined = {key: held.joined_at for key, held in record.held.items()}
            return self._todo([_held(one, joined.get(one.key)) for one in found], NO_NOTIFY, NO_NOTIFY)
        self._take(found, details, finished)
        records.save(record)
        self._announce()
        said = self._weekly(details)
        why_not = self._why_not()
        return self._todo(list(record.held.values()), why_not, self._remind(), said)

    def _details(self, found: list[Found], left: list[records.Held]) -> Details:
        """Ask what is due in one more session, and keep the spaces, type names and times it gives."""
        record = self.record
        lookups = {one.space for one in found if record.spaces[one.space].checked_at is None}
        lookups |= {held.space for held in left}
        lookups |= {
            key
            for key, space in record.spaces.items()
            if space.lost_at is not None
            and key not in self.left_out
            and (space.checked_at is None or self.at_now - space.checked_at >= DAY_S)
        }
        type_spaces = {one.space for one in found if f"{one.space}/{one.type_key}" not in record.types}
        reminding = self.params.notify and (
            self.params.remind_now or not reminder.why_not_due(self.config, record, self.at_now)
        )
        all_times = record.times_at is None or self.at_now - record.times_at >= HOUR_S or reminding
        timed = found if all_times else [one for one in found if one.key not in record.held]
        searches: list[connector.Call] = []
        if reminding and self.weekly:
            space, type_key = self.weekly
            self.weekly_queries = self._weekly_queries()
            searches = [
                connector.Call("search_by_mql", {"project_key": space, "mql": query})
                for query in self.weekly_queries.values()
            ]
            # The weekly space is left out, so only its check asks its short name and type name.
            if searches and record.spaces[space].checked_at is None:
                lookups.add(space)
            if searches and f"{space}/{type_key}" not in record.types:
                type_spaces.add(space)
        details = self.reader.details(
            spaces=sorted(lookups), type_spaces=sorted(type_spaces), left=left, times=timed, weekly=searches
        )
        for key, answer in details.spaces.items():
            old = record.spaces.get(key) or records.Space(name=key, simple_name="")
            if answer is None:  # looked up by its key, Meegle has no such space for the owner: it is lost
                record.spaces[key] = old.model_copy(
                    update={"lost_at": old.lost_at or self.at_now, "checked_at": self.at_now}
                )
            else:
                name, simple = answer  # the to-do's name stays; the lookup's fills in only a missing one
                record.spaces[key] = records.Space(
                    name=old.name if old.name != key else name, simple_name=simple, checked_at=self.at_now
                )
        record.types.update(details.types)
        if all_times and found:
            record.times_at = self.at_now
        return details

    def _weekly_queries(self) -> dict[weekly.Week, str]:
        """Last week's and this week's searches, or none when the check is off or its space is not known."""
        if self.weekly is None:
            return {}
        space, type_key = self.weekly
        known = self.record.spaces.get(space)
        if known is None or "`" in known.name + type_key:
            self.reader.notes.append("The weekly report's space has not been read yet, so it was not checked")
            return {}
        return {week: weekly.query(known.name, type_key, week) for week in weekly.WEEKS}

    def _weekly(self, details: Details) -> str:
        """Post the weekly report when due and keep what was found for the page; '' when not checked."""
        if self.weekly is None or not self.weekly_queries:
            return ""
        space, type_key = self.weekly
        known = self.record.spaces[space]
        link = functools.partial(reading.link, known.simple_name or space, type_key)
        last, this = (
            weekly.reports(details.weekly.get(self.weekly_queries[week], []), link) for week in weekly.WEEKS
        )
        said = weekly.verdict(last)
        missing = weekly.friday(self.at_now) and not this
        post = weekly.message(said, last, this, known.name, this_missing=missing)
        if post is not None:
            send = load_tool("lark-send")
            send.run(send.input(text=post[1], title=post[0]), self.ctx)
            self.posted += 1
        record = self.record
        record.weekly_at, record.weekly_of = self.at_now, self.config.weekly_report
        record.weekly_last, record.weekly_this = last, this
        records.save(record)
        return f"{said}, this week's not created" if missing else said

    def _lost(self, space: str) -> bool:
        """Whether looking this space up by its key last found nothing."""
        known = self.record.spaces.get(space)
        return known is not None and known.lost_at is not None

    def _complete(self, one: Found, details: Details) -> Found:
        """The item with the type name, link and last-change time the record now knows."""
        space = self.record.spaces.get(one.space)
        simple = space.simple_name if space else ""
        return dataclasses.replace(
            one,
            type_name=self.record.types.get(f"{one.space}/{one.type_key}", one.type_name),
            link=reading.link(simple or one.space, one.type_key, one.id),
            updated_at=details.times.get(one.key, one.updated_at),
        )

    def _remind(self) -> str:
        """Post the morning reminder when it is due. A failed post fails the run; the next run tries again."""
        record = self.record
        if not self.params.remind_now:
            why = reminder.why_not_due(self.config, record, self.at_now)
            if why:
                return why
        items = list(record.held.values())
        stale = {held.key for held in items if untouched(held.updated_at, self.config, self.at_now)}
        record.reminder_day = reminder.today(self.at_now)
        if items:
            send = load_tool("lark-send")
            title, text, parts, listed = reminder.message(items, stale, self.at_now)
            send.run(send.input(text=text, title=title, card=True, part=parts), self.ctx)
            self.posted += 1
            record.reminder_at, record.reminder_count, record.reminder_total = self.at_now, listed, len(items)
        records.save(record)
        return "sent" if items else "nothing open"

    def _take(self, found: list[Found], details: Details, finished: set[str]) -> None:
        """Bring the record up to what Meegle shows now, noting each assignment change."""
        record = self.record
        # A lost space stays watched, so when it comes back its new work items are announced.
        watched = {key for key in record.spaces if key not in self.left_out}
        # Only a space the owner watches again takes stock silently; one first seen in the to-do is announced.
        fresh = (watched - set(record.watched)) & self.known_before
        for one in sorted(found, key=lambda item: (item.updated_at, item.key)):
            before = record.held.get(one.key)
            if before is not None:
                record.held[one.key] = _held(one, before.joined_at)
            elif self.first or one.space in fresh:
                record.held[one.key] = _held(one, None)
                self.already += 1
            else:
                record.held[one.key] = _held(one, self.at_now)
                self._note("assigned", record.held[one.key])
        for key, verdict in details.gone.items():
            held = record.held.get(key)
            if held is None or self._lost(held.space):
                continue
            del record.held[key]
            self._note(verdict.kind, held, new_owner=", ".join(verdict.owners), reason=verdict.reason)
        for key in sorted(finished & record.held.keys()):
            self._note("moved-on", record.held.pop(key))
        for key in [key for key, held in record.held.items() if held.space in self.left_out]:
            del record.held[key]
        record.watched = sorted(watched)
        if self.first:
            record.began = self.at_now
        record.read_at = self.at_now
        record.stopped_said = False

    def _note(self, kind: records.Kind, held: records.Held, new_owner: str = "", reason: str = "") -> None:
        state: records.State = "quiet" if kind == "moved-on" else "waiting" if self.config.alerts else "off"
        key = f"{self.at_now}:{kind}:{held.key}"
        self.record.entries[key] = records.Entry(
            found_at=self.at_now,
            kind=kind,
            state=state,
            item=held.key,
            id=held.id,
            name=held.name,
            space_name=held.space_name,
            type_name=held.type_name,
            step=held.step,
            link=held.link,
            updated_at=held.updated_at,
            new_owner=new_owner,
            reason=reason,
        )
        self.new.append(key)

    def _announce(self) -> None:
        """Post each waiting change, oldest first; each is recorded as announced once lark-send returns."""
        waiting = sorted(
            ((key, entry) for key, entry in self.record.entries.items() if entry.state == "waiting"),
            key=lambda pair: (pair[1].updated_at, pair[1].found_at, pair[0]),
        )
        if not waiting:
            return
        send = load_tool("lark-send")
        send_module = load_tool_module("lark-send")
        batching = importlib.import_module(f"{send_module.__package__}.batching")

        def post(title: str, text: str) -> None:
            send.run(send.input(text=text, title=title), self.ctx)

        def done(batch: list[alerts.Alert]) -> None:
            for alert in batch:
                self.record.entries[alert.key].state = "announced"
            records.save(self.record)

        told = [alerts.Alert.of(key, entry) for key, entry in waiting]
        if len(told) <= batching.SINGLE_MAX:
            # A few changes go out one by one, each with a button to its work item; a combined one stays text.
            for alert in told:
                send.run(send.input(**alert.card()), self.ctx)
                done([alert])
            self.posted = len(told)
        else:
            self.posted = batching.announce(told, send_module.TEXT_CAP, post, done, alerts.heading)
        left = sum(1 for entry in self.record.entries.values() if entry.state == "waiting")
        if left:
            more = "assignment change" if left == 1 else "assignment changes"
            self.reader.notes.append(f"The next run announces {left} more {more}")

    def _why_not(self) -> str:
        if self.posted:
            return ""
        if self.first:
            there = "work item" if self.already == 1 else "work items"
            return f"first run, {self.already} {there} already on the to-do and not announced"
        return "nothing new" if self.config.alerts else "assignment alerts are off"

    def _todo(self, held: list[records.Held], why_not: str, reminder: str, weekly_report: str = "") -> Todo:
        ordered = sorted(held, key=lambda one: (one.updated_at, one.key))
        items = [_item(one, self.config, self.at_now) for one in ordered]
        changes = [self.record.entries[key] for key in self.new]
        before = sum(1 for one in self.record.held.values() if one.joined_at is None)
        return Todo(
            on_todo=len(items),
            untouched=sum(1 for item in items if item.untouched),
            joined=sum(1 for entry in changes if entry.kind == "assigned"),
            left=sum(1 for entry in changes if entry.kind == "unassigned"),
            moved_on=sum(1 for entry in changes if entry.kind == "moved-on"),
            already_there=before if self.record.began is not None else 0,
            posted=self.posted,
            why_not=why_not,
            reminder=reminder,
            weekly_report=weekly_report,
            items=items[: self.params.limit],
            changes=[_change(entry) for entry in changes],
            notes=self.reader.notes,
        )


def _say_stopped(ctx: ToolContext, text: str) -> None:
    """Tell the owner, once, that alerts stopped; a run that reads Meegle resets it."""
    send = load_tool("lark-send")

    def post() -> None:
        send.run(send.input(text=text, title=STOPPED), ctx)

    records.say_stopped(records.load(), post, ctx.log, "Meegle alerts")


def _told(exc: connector.SignInNeeded) -> str:
    """What the owner is told when the connector can't be reached, fix included; the run fails with it too."""
    return f"{str(exc).rstrip('.')}. {FIX}"


def run(params: Input, ctx: ToolContext) -> Todo:
    config = settings.load()
    if not params.notify:
        try:
            return _Check(params, ctx, config, records.load()).run()
        except connector.SignInNeeded as exc:
            raise ToolError(_told(exc)) from exc
    with records.locked():
        try:
            return _Check(params, ctx, config, records.load()).run()
        except connector.SignInNeeded as exc:
            told = _told(exc)
            _say_stopped(ctx, told)
            raise ToolError(told) from exc


def render(todo: Todo) -> str:
    lines = [
        f"{todo.on_todo} on your Meegle to-do, {todo.untouched} untouched, {todo.joined} assigned, "
        f"{todo.left} no longer assigned"
    ]
    if todo.posted:
        lines.append(f"Posted {todo.posted} message{'' if todo.posted == 1 else 's'} to the default chat")
    else:
        lines.append(f"Nothing posted: {todo.why_not}")
    lines.append(f"Morning reminder: {todo.reminder}")
    if todo.weekly_report:
        lines.append(f"Weekly report: {todo.weekly_report}")
    for item in todo.items:
        mark = "  untouched" if item.untouched else ""
        lines.append(f"{item.updated_at}  {item.space}  {item.type} · {item.step}  {item.name}{mark}")
    lines.extend(f"note: {note}" for note in todo.notes)
    return "\n".join(lines) + "\n"


TOOL = Tool(
    name="meegle-todo",
    description=(
        "List the owner's Meegle to-do: the work items whose current node or state they own, space by space, "
        "with each item's step, last change and link, and which nobody has touched for a while. With "
        "--notify, which belongs to the scheduled job, it also posts an assignment alert to the default chat "
        "when a work item is assigned to the owner or taken off them, and the morning reminder."
    ),
    input=Input,
    run=run,
    render=render,
    examples=("shed meegle-todo", "shed meegle-todo --limit 20 --json", "shed meegle-todo --notify"),
    version="0.1.0",
)
