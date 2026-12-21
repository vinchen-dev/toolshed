"""Find the messages that mention the owner in their Lark groups and, with --notify, announce each new
one once through lark-send, with each run of private messages someone sent the owner and they have not
answered.

No message text is returned, logged or recorded: it travels only inside a mention alert.
"""

from __future__ import annotations

import importlib
import shutil
import time
from dataclasses import fields, replace
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

from . import alerts, direct, reading, summaries
from . import record as records
from .alerts import Alert, Found, Unreadable
from .snippet import WIDTH as PLAIN_WIDTH
from .snippet import snippet

WINDOW_S = 7 * 86400
MARGIN_S = 3600
READ_CAP = 30
NO_NOTIFY = "run without --notify"
STOPPED = "Mention alerts have stopped"
CARD_WIDTH = 600
"""How much of a message a card shows, where a plain alert shows the first 200 characters."""


class Input(BaseModel):
    notify: bool = Field(
        False,
        description="Post a mention alert to the default chat on the send list for each mention not yet "
        "announced, and for each run of private messages someone sent you that you have not answered. The "
        "scheduled job sets it; without it nothing is posted or recorded",
    )
    summary: bool = Field(
        False,
        description="With --notify: add to each mention alert two or three lines on what is being asked, "
        "written by a short Claude Code session that reads the message and what led to it. The alert then "
        "arrives a minute or two later",
    )
    model: str | None = Field(None, description="The model that writes the summaries (default haiku)")
    reply: bool = Field(
        False,
        description="With --summary: also draft the reply you could send to a message that asks you "
        "something or asks you to look into something, shown in a section of its own. It is written by the "
        "rules of the dev-reply skill when that skill is installed",
    )
    logs: bool = Field(
        False,
        description="With --summary: when a mention asks you to check a PMS proposal's logs, the session "
        "reads them with proposal-logs, the alert says what they show, and a drafted reply is based on them",
    )
    investigate: bool = Field(
        False,
        description="With --summary: a message that asks you to look into, check, investigate, debug or find "
        "out something, and that the messages and any logs read do not settle, is handed to the personal "
        "bot's investigations (lark-requests), whose findings and a reply based on them are posted when it "
        "ends; the alert says one has started",
    )
    card: bool = Field(
        False,
        description="With --notify: post each mention alert as a card, with the summary or the message as "
        "its body, the message set apart under a summary, and a button that opens the group at the message",
    )
    buzz: bool = Field(
        False,
        description="With --notify: also buzz the owner on each mention alert, which Lark keeps on their "
        "screen until they open it",
    )
    limit: int = Field(50, ge=1, le=500, description="How many mentions to list, newest first")
    env_file: str | None = Field(
        None,
        description="Env file holding the personal bot's LARK_APP_ID and LARK_APP_SECRET "
        "(default ~/.config/lark-personal.env)",
    )


class Mention(BaseModel):
    message_id: str
    group: str
    sender: str
    time: str
    in_thread: bool
    link: str
    announced: bool


class Inbox(BaseModel):
    known: int
    new: int
    announced: int
    not_announced: int
    already_there: int = 0
    """Mentions that were there before alerts began; they are never announced or listed."""
    posted: int = 0
    why_not: str = ""
    mentions: list[Mention] = []
    notes: list[str] = []


def now() -> float:
    """The clock, as a seam for tests."""
    return time.time()


def login_module() -> Any:
    """The lark-login tool module: the personal bot's env file and its credential reader."""
    return load_tool_module("lark-login")


def session_module() -> Any:
    return importlib.import_module(f"{login_module().__package__}.session")


def make_user_client(app_id: str, app_secret: str) -> Any:
    return session_module().user_client(app_id, app_secret)


def make_runner() -> Any:
    """The piece that starts Claude Code for a summary and reaches it later, as a seam for tests."""
    return summaries.sessions().Runner()


def default_chat() -> str | None:
    """The chat id mention alerts go to, by lark-send's own rule; None when it would refuse to send."""
    send = load_tool_module("lark-send")
    try:
        return send.default_chat().chat_id
    except ToolError:
        return None


def _left_out(message: reading.Message, owner_id: str, since: int, chat: str | None) -> str:
    """Why a message the search returned is not a mention to tell the owner about, or '' when it is one.

    The owner naming themself is left out, except in the default chat, where it is how they try an alert.
    """
    if message.recalled:
        return "recalled"
    if owner_id not in message.mentioned_ids:
        return "does not name the owner"
    if message.sender_id == owner_id and message.chat_id != chat:
        return "the owner's own message"
    return "older than seven days" if message.at < since else ""


_SHARED = tuple(name for name in records.Entry.model_fields if name in {f.name for f in fields(Found)})
"""What an alert and its saved entry both hold, copied whole each way so neither drops a field."""


def _entry(found: Found, state: records.State, at_now: int) -> records.Entry:
    return records.Entry(found_at=at_now, state=state, **{name: getattr(found, name) for name in _SHARED})


def _found(message_id: str, entry: records.Entry, **written: Any) -> Found:
    """The alert a saved entry stands for, with what its session wrote."""
    return Found(message_id=message_id, **{name: getattr(entry, name) for name in _SHARED}, **written)


def _mention(message_id: str, described: Found | records.Entry, announced: bool) -> Mention:
    return Mention(
        message_id=message_id,
        group=described.group,
        sender=described.sender,
        time=alerts.manila(described.at),
        in_thread=described.in_thread,
        link=alerts.link(described.chat_id, described.position),
        announced=announced,
    )


def _log_line(entry: Any) -> str:
    """One row of proposal-logs in an alert: the record as SLS stores it, which carries its own time; a
    repeated one is the latest, under how often it came and since when."""
    if entry.count == 1:
        return str(entry.text)
    return f"(x{entry.count}, first at {entry.first_seen[5:]}, latest below)\n{entry.text}"


class _Check:
    """One run: what the search found, what each new message turned out to be, and what was announced."""

    def __init__(self, params: Input, ctx: ToolContext, record: records.Record, owner_id: str) -> None:
        self.params = params
        self.ctx = ctx
        self.at_now = int(now())
        self.since = self.at_now - WINDOW_S
        self.record = records.pruned(record, self.since)
        self.owner_id = owner_id
        self.found: list[Found] = []
        self.unreadable: list[Unreadable] = []
        self.new = 0
        self.announced = 0
        self.posted = 0
        self.notes: list[str] = []
        self.read: dict[str, tuple[list[reading.Message], reading.Names]] = {}
        """Each new alert's messages and the names beside them, for the session that summarises it: a
        mention's one message, or the private messages of a burst."""

    def run(self, reader: reading.Reader) -> Inbox:
        record = self.record
        start = max(self.since, (record.searched_until or 0) - MARGIN_S)
        # The end lies ahead of now so a clock that runs a little behind Lark's still sees the newest.
        ids, complete = reader.search(self.owner_id, start, self.at_now + MARGIN_S)
        if not complete:
            self.notes.append(f"The search stopped at {len(ids)} messages; any beyond them are not reached")
        if record.stopped_said:
            record.stopped_said = False
            if self.params.notify:
                records.save(record)
        fresh = [m for m in ids if m not in record.entries or record.entries[m].state == "refused"]
        private, private_complete = ([], True)
        if self.params.notify:
            window = (start, self.at_now + MARGIN_S)
            private, private_complete = direct.search(reader, window, record.entries, self.notes)
        complete = complete and private_complete
        if self.params.notify and record.began is None:
            return self._begin([*fresh, *private], complete)
        self._read(reader, fresh[:READ_CAP])
        if len(fresh) > READ_CAP:
            left = len(fresh) - READ_CAP
            self.notes.append(f"The next run reads {left} more of the messages the search found")
        if self.params.notify:
            self._read_private(reader, private)
            if self.params.summary:
                self._summarise(reader, self._extras())
            self._collect()
            self._announce()
        read_all = len(fresh) <= READ_CAP and len(private) <= READ_CAP
        if complete and read_all and not self._unfinished():
            record.searched_until = self.at_now
        if self.params.notify:
            records.save(record)
        return self._inbox("" if self.posted else "nothing new" if self.params.notify else NO_NOTIFY)

    def _unfinished(self) -> bool:
        """Whether a later run still has to announce a mention or read a message again."""
        waiting = any(entry.state == "refused" for entry in self.record.entries.values())
        return bool(self.found or self.unreadable or waiting)

    def _begin(self, fresh: list[str], complete: bool) -> Inbox:
        """The first announcing run: everything already there is recorded and nothing is posted."""
        for message_id in fresh:
            self.record.entries[message_id] = records.Entry(found_at=self.at_now, state="before")
        self.record.began = self.at_now
        if complete:
            self.record.searched_until = self.at_now
        records.save(self.record)
        there = (
            "mention was already there and is" if len(fresh) == 1 else "mentions were already there and are"
        )
        return self._inbox(f"first run, {len(fresh)} {there} not announced")

    def _read(self, reader: reading.Reader, ids: list[str]) -> None:
        """Read each new message and sort it: left out, listed only, or a mention to announce."""
        if not ids:
            return
        names = reading.Names(reader)
        chat = default_chat()
        shown = {"width": CARD_WIDTH} if self.params.card else {}
        for message_id in ids:
            try:
                message = reader.message(message_id)
            except reading.Refused as exc:
                self._refused(message_id, exc)
                continue
            why = _left_out(message, self.owner_id, self.since, chat)
            if why:
                self._leave_out(message_id, why)
                continue
            self.new += 1
            found = Found(
                message_id=message_id,
                at=message.at,
                chat_id=message.chat_id,
                group=names.group(message.chat_id),
                sender=names.sender(message),
                in_thread=message.in_thread,
                snippet=snippet(message.kind, message.content, message.mentioned, **shown),
                position=reader.place(message),
                from_bot=message.from_bot,
            )
            if chat and message.chat_id == chat and message.sender_id != self.owner_id:
                self.record.entries[message_id] = _entry(found, "listed", self.at_now)
            else:
                self.found.append(found)
                self.read[message_id] = ([message], names)
        self.found.sort(key=lambda found: found.at)
        self.notes.extend(names.notes)

    def _read_private(self, reader: reading.Reader, ids: list[str]) -> None:
        """Sort the new private messages: each burst becomes an alert, keyed by its first message."""
        if not ids:
            return
        if len(ids) > READ_CAP:
            self.notes.append(f"The next run reads {len(ids) - READ_CAP} more private messages")
        sorted_out = direct.sort(reader, ids[:READ_CAP], self.owner_id, self.since, self.record.entries)
        for message_id, why in sorted_out.left_out.items():
            self._leave_out(message_id, why)
        for message_id, said in sorted_out.refused.items():
            self.record.entries[message_id] = records.Entry(found_at=self.at_now, state="refused", why=said)
        self.notes.extend(sorted_out.notes)
        width = CARD_WIDTH if self.params.card else PLAIN_WIDTH
        made, names = direct.alerts_for(reader, sorted_out.bursts, width)
        for alert, messages in made:
            self.new += 1
            self.found.append(alert)
            self.read[alert.message_id] = (messages, names)
        self.found.sort(key=lambda found: found.at)
        self.notes.extend(names.notes)

    def _refused(self, message_id: str, refusal: reading.Refused) -> None:
        """A recalled message is left out; any other refusal counts only when a second run meets it too."""
        if refusal.code == reading.RECALLED_CODE:
            self._leave_out(message_id, "recalled")
            return
        said = refusal.said
        before = self.record.entries.get(message_id)
        if before is not None and before.state == "refused":
            self.new += 1
            self.unreadable.append(Unreadable(message_id, said))
            self.notes.append(f"Lark would not show {message_id} ({said})")
            return
        # One refusal may be Lark throttling or failing for a moment, and that must not cost a mention.
        self.record.entries[message_id] = records.Entry(found_at=self.at_now, state="refused", why=said)
        self.notes.append(f"Lark would not show {message_id} ({said}); the next run reads it once more")

    def _leave_out(self, message_id: str, why: str) -> None:
        self.record.entries[message_id] = records.Entry(found_at=self.at_now, state="left-out", why=why)

    def _extras(self) -> summaries.Extras:
        """What this run's sessions write beside the summary, with a note for each thing that is missing."""
        rules = summaries.reply_rules() if self.params.reply else ""
        if self.params.reply and not rules:
            self.notes.append(summaries.NO_SKILL)
        served = load_tool_module("lark-requests").served_groups() if self.params.logs else {}
        tools = tuple(served.get(summaries.LOGS_GROUP, []))
        reads = summaries.LOGS_TOOL in tools
        if self.params.logs and not reads:
            self.notes.append(summaries.NO_LOGS_TOOL)
        skill = summaries.logs_skill() if reads else ""
        tools = tools if reads else ()
        return summaries.Extras(self.params.reply, rules, tools, skill, self.params.investigate)

    def _summarise(self, reader: reading.Reader, extras: summaries.Extras) -> None:
        """Start a summary for each new mention, unless so many are new that they go out combined at once."""
        batching = importlib.import_module(f"{load_tool_module('lark-send').__package__}.batching")
        if len(self.found) > batching.SINGLE_MAX:
            return
        runner = make_runner()
        started: list[tuple[int, Any]] = []
        for found in list(self.found):
            messages, names = self.read[found.message_id]
            try:
                before = [(names.sender(one), one) for one in reader.before(messages[0], summaries.BEFORE)]
            except reading.Refused:
                before = []
            given = replace(extras, reply=False, rules="", investigate=False) if found.from_bot else extras
            try:
                request = summaries.request_file(found, messages, before, given)
                pid = summaries.start(runner, found, request, self.params.model, given)
            except ToolError as exc:
                self.notes.append(f"No summary for {found.message_id} ({exc})")
                continue
            entry = _entry(found, "summarising", self.at_now)
            entry.pid, entry.started_at = pid, self.at_now
            self.record.entries[found.message_id] = entry
            self.found.remove(found)
            records.save(self.record)
            started.append((pid, summaries.home(found.message_id)))
        ends = time.monotonic() + summaries.WAIT_S
        for pid, target in started:
            runner.wait(pid, target, max(ends - time.monotonic(), 0))

    def _logs(self, message_id: str, wrote: summaries.Written) -> alerts.Logs | None:
        """Every line to and from the merchant for the proposal the session read about, pulled here so the
        lines are the tool's own, with the lines that report a failure and the session's reading of them."""
        if wrote.read is None:
            return None
        env, proposal = wrote.read
        tool = load_tool(summaries.LOGS_TOOL)
        size = {"width": summaries.LOG_CHARS, "rows": summaries.LOG_ROWS}
        asked = tool.input(proposal=proposal, env=env, raw=True, **size)
        try:
            trail = tool.run(asked, self.ctx)
        except ToolError as exc:
            self.notes.append(f"No log lines for {message_id} ({exc})")
            return None
        through = f" through {', '.join(trail.gateways)}" if trail.gateways else ""
        what = f"{' and '.join(trail.directions)}{through}".strip()
        left = f"{trail.skipped} rows in the middle not shown" if trail.skipped else ""
        said = (f"{env.upper()} {proposal}", what, f"{trail.lines} lines", left)
        lines = [_log_line(entry) for entry in trail.entries]
        return alerts.Logs(
            head=" · ".join(part for part in said if part),
            lines=alerts.fitted(lines, summaries.LOG_BLOCK, summaries.LOG_LEAST),
            issues=tuple(_log_line(entry) for entry in trail.issues),
            reading=wrote.issues,
            link=trail.console,
        )

    def _investigate(self, message_id: str, entry: records.Entry, wrote: summaries.Written) -> str:
        """Hand a mention that asks to be looked into to the personal bot's queue; what is to be found out."""
        if not (self.params.investigate and wrote.investigate):
            return ""
        rules = summaries.reply_rules()
        request = summaries.investigation(message_id, wrote.investigate, bool(rules), direct=entry.direct)
        title = alerts.cut(f"Findings: {wrote.investigate}", load_tool_module("lark-send").TITLE_CAP)
        handover = importlib.import_module(f"{load_tool_module('lark-requests').__package__}.handover")
        beside = {summaries.RULES_FILE: rules} if rules else {}
        why = handover.take(message_id, entry.at, request, title, self.at_now, beside, direct=entry.direct)
        if why:
            self.notes.append(f"No investigation for {message_id} ({why})")
            return ""
        return wrote.investigate

    def _collect(self) -> None:
        """Line up the mentions whose summary is written, has failed or is overdue, to be announced now."""
        waiting = [(key, entry) for key, entry in self.record.entries.items() if entry.state == "summarising"]
        if not waiting:
            return
        runner = make_runner()
        for message_id, entry in waiting:
            target = summaries.home(message_id)
            if entry.pid and runner.running(entry.pid, target):
                if self.at_now - entry.started_at < summaries.LIMIT_S:
                    continue
                runner.stop(entry.pid, target)
                wrote = summaries.Written(why=f"it took longer than {summaries.LIMIT_S // 60} minutes")
            else:
                wrote = summaries.collect(message_id)
            wrote = replace(wrote, reply="", investigate="") if entry.from_bot else wrote
            if wrote.why:
                self.notes.append(f"No summary for {message_id} ({wrote.why})")
            self.found.append(
                _found(
                    message_id,
                    entry,
                    snippet=summaries.snippet(message_id),
                    summary=wrote.summary,
                    logs=self._logs(message_id, wrote),
                    investigating=self._investigate(message_id, entry, wrote),
                    reply=wrote.reply,
                )
            )
        self.found.sort(key=lambda found: found.at)

    def _announce(self) -> None:
        send = load_tool("lark-send")
        unbuzzed: list[str] = []
        last_id = [""]

        def sent(result: Any) -> None:
            """Keep the posted message's id, and note, once per reason, an alert that was not buzzed."""
            last_id[0] = str(result.message_id or "")
            if self.params.buzz and not result.buzzed and result.note not in unbuzzed:
                unbuzzed.append(result.note)
                self.notes.append(f"A mention alert was posted without a buzz: {result.note}")

        def post(title: str, text: str) -> None:
            asked = send.input(text=text, title=title, env_file=self.params.env_file, buzz=self.params.buzz)
            sent(send.run(asked, self.ctx))

        def done(batch: list[Alert]) -> None:
            for alert in batch:
                if isinstance(alert, Found):
                    before = self.record.entries.get(alert.message_id)
                    if before is not None and before.state == "summarising":
                        shutil.rmtree(summaries.home(alert.message_id).path, ignore_errors=True)
                    entry = _entry(alert, "announced", self.at_now)
                    # Only an alert of its own lets a Done reaction on it mean this one mention.
                    entry.alert_id = last_id[0] if len(batch) == 1 else ""
                    self.record.entries[alert.message_id] = entry
                    self.found.remove(alert)
                else:
                    told = records.Entry(found_at=self.at_now, state="unreadable", why=alert.reason)
                    self.record.entries[alert.message_id] = told
                    self.unreadable.remove(alert)
            records.save(self.record)
            self.announced += len(batch)

        send_module = load_tool_module("lark-send")
        batching = importlib.import_module(f"{send_module.__package__}.batching")
        pending = [*self.found, *self.unreadable]
        if self.params.card and len(pending) <= batching.SINGLE_MAX:
            # A few alerts go out one by one, and one by one they can be cards; a combined one stays text.
            for alert in pending:
                if isinstance(alert, Found):
                    asked = send.input(env_file=self.params.env_file, buzz=self.params.buzz, **alert.card())
                    sent(send.run(asked, self.ctx))
                else:
                    post(alert.title(), alert.text())
                done([alert])
                self.posted += 1
            return
        self.posted = batching.announce(pending, send_module.TEXT_CAP, post, done, alerts.heading)

    def _inbox(self, why_not: str) -> Inbox:
        entries = self.record.entries
        timed = [
            (entry.at, _mention(message_id, entry, entry.state == "announced"))
            for message_id, entry in entries.items()
            if entry.state in ("announced", "listed", "summarising") and entry.at >= self.since
        ]
        ready = {found.message_id for found in self.found}
        timed = [(at, mention) for at, mention in timed if mention.message_id not in ready]
        timed += [(found.at, _mention(found.message_id, found, False)) for found in self.found]
        summarising = sum(
            1 for key, entry in entries.items() if entry.state == "summarising" and key not in ready
        )
        mentions = [mention for _, mention in sorted(timed, key=lambda pair: pair[0], reverse=True)]
        told_unreadable = sum(1 for entry in entries.values() if entry.state == "unreadable")
        return Inbox(
            known=len(mentions) + told_unreadable + len(self.unreadable),
            new=self.new,
            announced=self.announced,
            not_announced=len(self.found) + len(self.unreadable) + summarising,
            already_there=sum(1 for entry in entries.values() if entry.state == "before"),
            posted=self.posted,
            why_not=why_not,
            mentions=mentions[: self.params.limit],
            notes=self.notes,
        )


def check(params: Input, ctx: ToolContext, creds: dict[str, str], record: records.Record) -> Inbox:
    session = session_module()
    owner = session.signed_in()
    client = make_user_client(creds["LARK_APP_ID"], creds["LARK_APP_SECRET"])
    try:
        reader = reading.Reader(client, session.lark_client().LarkError)
        with reading.reported("mentions", "the mention search"):
            return _Check(params, ctx, record, owner.open_id).run(reader)
    finally:
        client.close()


def _say_stopped(params: Input, ctx: ToolContext, why: str) -> None:
    """Tell the owner, once, that alerts stopped for want of a sign-in; a run that reads Lark resets it."""
    send = load_tool("lark-send")

    def post() -> None:
        send.run(send.input(text=why, title=STOPPED, env_file=params.env_file), ctx)

    records.say_stopped(records.load(), post, ctx.log, "mention alerts")


def run(params: Input, ctx: ToolContext) -> Inbox:
    login = login_module()
    env_file = ctx.cwd / Path(params.env_file).expanduser() if params.env_file else login.ENV_FILE
    creds = login.credentials(env_file)
    if not params.notify:
        return check(params, ctx, creds, records.load())
    with records.locked():
        try:
            return check(params, ctx, creds, records.load())
        except session_module().SignInNeeded as exc:
            _say_stopped(params, ctx, str(exc))
            raise


def render(inbox: Inbox) -> str:
    plural = "mention" if inbox.known == 1 else "mentions"
    lines = [
        f"{inbox.known} {plural} in 7 days, {inbox.new} new, {inbox.announced} announced, "
        f"{inbox.not_announced} not yet announced"
    ]
    if inbox.posted:
        lines.append(f"Posted {inbox.posted} message{'' if inbox.posted == 1 else 's'} to the default chat")
    else:
        lines.append(f"Nothing posted: {inbox.why_not}")
    for mention in inbox.mentions:
        thread = "  in a thread" if mention.in_thread else ""
        state = "announced" if mention.announced else "not announced"
        lines.append(f"{mention.time}  {mention.group}  {mention.sender}{thread}  {state}")
    if inbox.already_there:
        were = "mention was" if inbox.already_there == 1 else "mentions were"
        lines.append(f"{inbox.already_there} earlier {were} there before alerts began, and not listed")
    lines.extend(f"note: {note}" for note in inbox.notes)
    return "\n".join(lines) + "\n"


TOOL = Tool(
    name="lark-inbox",
    description=(
        "List the messages that mention the owner in the Lark groups they are in: who, in which group and "
        "when, with a link that opens the group and no message text. Reads Lark as the signed-in owner. "
        "With --notify, which belongs to the scheduled job, it also posts a mention alert to the default "
        "chat for each mention not yet announced, and one for each run of private messages someone sent the "
        "owner that they have not answered; --summary adds two or three lines on what is being asked, "
        "and --buzz buzzes the owner on each alert."
    ),
    input=Input,
    run=run,
    render=render,
    examples=("shed lark-inbox", "shed lark-inbox --limit 10 --json", "shed lark-inbox --notify"),
    version="0.5.0",
)
