"""One working run over the owner's requests: the session at work is seen to, new requests are taken from
the default chat, the next one is started, and the owner is told what they are owed."""

from __future__ import annotations

import importlib
import re
import shutil
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

from . import chat as chats
from . import material, posts, sessions
from . import record as records

WINDOW_S = 7 * 86400
DAY_S = 86400
STOPPED = "Requests have stopped"
REQUEST_PROMPT = "The owner's request is in the file {path}. Read it first, then investigate what it asks."
NOT_FOUND = "Claude Code was not found on the path or in its usual install places, so no session can start"
GONE_WHEN_TOLD = ("findings", "refused")
"""The messages after which a request is done with its files."""
TRACK = re.compile(r"^track\b", re.IGNORECASE)
"""A request whose words begin with this asks lark-track to track a message, not for an investigation."""


@dataclass(frozen=True, slots=True)
class Settings:
    """What a run was asked for, and what its seams gave it."""

    minutes: int
    budget: float
    model: str | None
    env_file: str | None
    daily_cap: int
    at_now: int
    groups: dict[str, list[str]]


def sign_in_module() -> Any:
    """The module beside lark-login that holds the owner's Lark sign-in and writes owner-only files."""
    return importlib.import_module(f"{load_tool_module('lark-login').__package__}.session")


def tracker() -> Any:
    """lark-track's handover, which keeps the messages the owner asks to track."""
    return importlib.import_module(f"{load_tool_module('lark-track').__package__}.handover")


def bot_id(creds: dict[str, str]) -> str:
    """The personal bot's own id, asked of Lark as the bot."""
    import httpx

    send = load_tool_module("lark-send")
    client = send.make_client(creds["LARK_APP_ID"], creds["LARK_APP_SECRET"])
    try:
        body = client.get("/bot/v3/info")
    except (send.client_module().LarkError, httpx.HTTPError) as exc:
        why = type(exc).__name__
        raise ToolError(
            f"Cannot ask Lark for the personal bot's id ({why}); the next run tries again"
        ) from exc
    finally:
        client.close()
    bot = body.get("bot") if isinstance(body, dict) else None
    return str(bot.get("open_id") or "") if isinstance(bot, dict) else ""


def start(
    runner: Any, home: sessions.Home, folder: Path, prompt: str, settings: Settings, session_id: str
) -> int:
    """Start one session whose own files are in `home`, and return its pid."""
    claude = runner.find()
    if not claude:
        raise ToolError(NOT_FOUND)
    args = sessions.command(
        claude,
        prompt,
        home=home,
        session_id=session_id,
        budget=settings.budget,
        model=settings.model,
        groups=settings.groups,
    )
    try:
        sign_in_module().write_owner_only(home.servers, sessions.mcp_config(settings.groups))
        return int(runner.start(args, folder, home))
    except OSError as exc:
        why = exc.strerror or type(exc).__name__
        raise ToolError(f"Claude Code could not be started ({why})") from exc


class Work:
    """One working run. Each step saves the record as soon as something changed, so a run that stops
    midway never does the same thing twice."""

    def __init__(
        self,
        settings: Settings,
        ctx: ToolContext,
        creds: dict[str, str],
        record: records.Record,
        folder: Path,
        runner: Any,
    ) -> None:
        self.settings = settings
        self.ctx = ctx
        self.creds = creds
        self.record = record
        self.folder = folder
        self.runner = runner
        self.at_now = settings.at_now
        self.posted = 0
        self.chat_id = ""
        self.names: Any = None
        self.bot_ids: frozenset[str] = frozenset()
        """Group and sender names, asked of Lark only for a track request that needs them."""

    def advance(self) -> None:
        """See how the session at work is doing: it answered, ended without an answer, or ran out of time."""
        for message_id, entry in self.record.entries.items():
            if entry.state != "investigating":
                continue
            home = records.home(message_id)
            # An entry with no pid was recorded just before a start that never happened.
            if entry.pid and self.runner.running(entry.pid, home):
                if self.at_now - entry.started_at < self.settings.minutes * 60:
                    continue
                if not self.runner.stop(entry.pid, home):
                    self.ctx.log("# the session past its time limit is still running; the next run stops it")
                    continue
                entry.state = "stopped"
            else:
                got = sessions.answer(home)
                entry.state, entry.why, entry.cost = ("done" if got.ok else "failed"), got.why, got.cost
            entry.finished_at = self.at_now
            records.save(self.record)

    def read(self, make_client: Callable[[str, str], Any], chat_id: str) -> None:
        """Take the new requests from the default chat, read as the owner."""
        sign_in = sign_in_module()
        owner = sign_in.signed_in()
        client = make_client(self.creds["LARK_APP_ID"], self.creds["LARK_APP_SECRET"])
        try:
            chat = chats.Chat(client, sign_in.lark_client().LarkError, chat_id)
            self.chat_id = chat_id
            self.names = chats.reading().Names(
                chats.reading().Reader(client, sign_in.lark_client().LarkError)
            )
            with chats.reading().reported("the default chat", "the read of the default chat"):
                self._take(chat, owner.open_id)
            for note in self.names.notes:
                self.ctx.log(f"# {note}")
        finally:
            client.close()

    def _bot_ids(self, newest: list[Any], owner_id: str) -> frozenset[str]:
        """The ids a mention of the personal bot may carry; its own id is asked for when first needed."""
        names_other = any(one.sender_id == owner_id and one.mentioned_ids - {owner_id} for one in newest)
        if names_other and not self.record.bot_id:
            self.record.bot_id = bot_id(self.creds)
        return frozenset({self.creds["LARK_APP_ID"], self.record.bot_id} - {""})

    def _take(self, chat: chats.Chat, owner_id: str) -> None:
        newest = chat.newest()
        record = self.record
        record.stopped_said = False
        bot_ids = self.bot_ids = self._bot_ids(newest, owner_id)
        made = [one for one in newest if one.sender_id == owner_id and one.mentioned_ids & bot_ids]
        for one in made:
            waits = record.entries.get(one.message_id)
            if one.recalled and waits is not None and waits.state == "waiting":
                del record.entries[one.message_id]
        # A request older than the record's own window is never taken, or it would return once forgotten.
        live = [one for one in made if not one.recalled and one.at >= self.at_now - WINDOW_S]
        for request in live:
            if request.message_id not in record.entries:
                entry = self._entry_for(request, newest, live, owner_id, bot_ids, chat)
                record.entries[request.message_id] = entry
        record.began = record.began or self.at_now
        records.save(record)

    def _entry_for(
        self,
        request: Any,
        newest: list[Any],
        live: list[Any],
        owner_id: str,
        bot_ids: frozenset[str],
        chat: chats.Chat,
    ) -> records.Entry:
        """What a newly seen request becomes: one to work on, with its files written, or one left alone."""
        entry = records.Entry(found_at=self.at_now, at=request.at, state="before")
        if self.record.began is None:
            return entry
        if request.at < self.at_now - DAY_S:
            entry.state = "too-old"
            return entry
        said = material.words(request, bot_ids)
        if TRACK.match(said):
            before = material.earlier(request, newest, live, owner_id)
            return self._track(entry, request, said, self._target(request, said, before, chat, owner_id))
        pieces = material.gather(request, newest, live, owner_id, chat)
        kept = material.fitting(pieces)
        readable = sum(1 for piece in kept if not piece.missing)
        if not said and not readable:
            entry.state = "empty"
            return entry
        if not readable and material.LINK.search(said):
            entry.state = "link-only"
            return entry
        home = records.home(request.message_id)
        write = sign_in_module().write_owner_only
        try:
            home.emptied()
            write(home.request, material.request_file(said, kept, len(pieces) - len(kept)))
            write(home.title, posts.findings_title(material.unlinked(said)))
        except OSError as exc:
            why = exc.strerror or type(exc).__name__
            raise ToolError(f"Could not write the request's files in {home.path} ({why})") from exc
        entry.state, entry.words, entry.material = "waiting", bool(said), readable
        return entry

    def _track(self, entry: records.Entry, request: Any, said: str, target: Any) -> records.Entry:
        """Hand a track request over to lark-track, with the owner's words after "track" as its note."""
        note = " ".join(material.unlinked(TRACK.sub("", said, count=1)).split())
        outcome, key = tracker().take(request.message_id, target, note, self.at_now)
        entry.tracked, entry.words = key, bool(note)
        if outcome == "added":
            entry.state = "tracked"
        elif outcome == "already":
            entry.state, entry.why = "tracked", f"already:{tracker().shown(key)[1]}"
        else:
            entry.state, entry.why = "untracked", outcome
        return entry

    def _target(self, request: Any, said: str, before: list[Any], chat: chats.Chat, owner_id: str) -> Any:
        """What a track request points at: the message it replies to, else the link in it, else what the
        owner sent before it; None when there is nothing."""
        handover, link = tracker(), chats.inbox("alerts").link
        if request.parent_id:
            try:
                found = chat.opened(request.parent_id)
            except chats.reading().Refused:
                found = []
            first = found[0] if found else None
            return handover.Target(
                key=request.parent_id,
                label="replied message",
                link=link(first.chat_id or self.chat_id, chat.place(first)) if first else link(self.chat_id),
                at=first.at if first else request.at,
                bot=bool(first and first.sender_id in self.bot_ids),
                **self._where(first, owner_id),
            )
        linked = material.LINK.search(said)
        if linked:
            return handover.Target(
                key=request.message_id, label="message link", link=linked[0], at=request.at
            )
        if not before:
            return None
        first, count = before[0], len(before)
        read = self._forwarded(chat, first.message_id) or first
        return handover.Target(
            key=first.message_id,
            label="forwarded message" if count == 1 else f"{count} forwarded messages",
            link=link(self.chat_id, first.position),
            at=read.at,
            forwarded=count,
            **self._where(read, owner_id),
        )

    def _forwarded(self, chat: chats.Chat, message_id: str) -> Any:
        """A forward read back by its id, a merged one as its first message; None when Lark hides it."""
        try:
            found = chat.opened(message_id)
        except chats.reading().Refused:
            return None
        if len(found) > 1 and found[0].kind == material.MERGED:
            return found[1]
        return found[0] if found else None

    def _where(self, message: Any, owner_id: str) -> dict[str, str]:
        """The group and sender of a tracked message, named only when not the default chat and the owner."""
        if message is None:
            return {}
        group = self.names.group(message.chat_id) if message.chat_id not in ("", self.chat_id) else ""
        who = self.names.sender(message) if message.sender_id != owner_id else ""
        return {"group": group, "who": who}

    def begin(self) -> None:
        """Start the oldest waiting request that can be started, when no session is at work."""
        entries = self.record.entries
        if any(entry.state == "investigating" for entry in entries.values()):
            return
        for _, message_id in sorted(
            (entry.at, key) for key, entry in entries.items() if entry.state == "waiting"
        ):
            entry = entries[message_id]
            started = sum(1 for one in entries.values() if one.started_at > self.at_now - DAY_S)
            if started >= self.settings.daily_cap:
                entry.state = "refused"
                records.save(self.record)
            elif self._start(message_id, entry):
                return

    def _start(self, message_id: str, entry: records.Entry) -> bool:
        """Start one request's session; whether it is now at work."""
        home = records.home(message_id)
        entry.state, entry.started_at, entry.session_id = "investigating", self.at_now, str(uuid.uuid4())
        # It is recorded before its process exists, so a run cut short right here never starts it twice.
        records.save(self.record)
        prompt = REQUEST_PROMPT.format(path=home.request)
        try:
            entry.pid = start(self.runner, home, self.folder, prompt, self.settings, entry.session_id)
        except ToolError as exc:
            entry.state, entry.why, entry.started_at = "failed", str(exc), 0
        records.save(self.record)
        return entry.state == "investigating"

    def tell(self) -> None:
        """Post every message the owner is owed, oldest request first; each is recorded once it is sent.

        A session at work is announced as a card, and what becomes of it replaces that card.
        """
        entries = self.record.entries
        for message_id in sorted(entries, key=lambda key: entries[key].at):
            entry = entries[message_id]
            owed = records.OWED.get(entry.state)
            ahead = ("waiting", "investigating")
            behind = sum(1 for one in entries.values() if one.state in ahead and one.at < entry.at)
            # A waiting request with nothing before it starts on the next run and says so then.
            if not owed or owed in entry.told or (owed == "waiting" and not behind):
                continue
            sent = self._send(owed, entry, self._message(owed, message_id, entry, behind))
            if owed == "investigating":
                entry.card = sent
            if owed == "tracked" and not entry.why:
                tracker().confirmed(message_id, sent, self.at_now)
            entry.told.append(owed)
            if owed in GONE_WHEN_TOLD:
                shutil.rmtree(records.home(message_id).path, ignore_errors=True)
            records.save(self.record)
            self.posted += 1

    def _send(self, owed: str, entry: records.Entry, said: dict[str, Any]) -> str:
        """Post one message, or put it in place of the card that said the session was at work; its id."""
        send = load_tool("lark-send")
        ends = owed in ("findings", "failed", "stopped")
        if ends and entry.card:
            try:
                asked = send.input(
                    **{**said, "card": True}, update=entry.card, env_file=self.settings.env_file
                )
                return str(send.run(asked, self.ctx).message_id or "")
            except ToolError as exc:
                self.ctx.log(f"# the card could not be replaced ({exc}); posting a new message")
        return str(send.run(send.input(**said, env_file=self.settings.env_file), self.ctx).message_id or "")

    def _message(self, owed: str, message_id: str, entry: records.Entry, behind: int) -> dict[str, Any]:
        """What lark-send is asked to post for one owed message."""
        home = records.home(message_id)
        if owed == "findings":
            try:
                title = home.title.read_text(encoding="utf-8").strip()
            except OSError:
                title = "Findings"
            return {"title": title, **posts.findings(sessions.answer(home).text, entry, self.folder)}
        if owed in ("tracked", "untracked"):
            shown = tracker().shown(entry.tracked)[0] if entry.tracked else ""
            title, text = posts.tracking(entry, shown or "a message")
            return {"title": title, "text": text}
        title, text = posts.about(
            owed,
            entry,
            folder=self.folder,
            minutes=self.settings.minutes,
            behind=behind,
            cap=self.settings.daily_cap,
        )
        if owed == "investigating":
            return {"title": title, "text": text, "card": True, "part": [f"note: {posts.REPLACED}"]}
        return {"title": title, "text": text}

    def say_stopped(self, why: str) -> None:
        """Tell the owner, once, that requests stopped for want of a sign-in; a read of Lark resets it."""
        send = load_tool("lark-send")

        def post() -> None:
            send.run(send.input(text=why, title=STOPPED, env_file=self.settings.env_file), self.ctx)

        records.say_stopped(self.record, post, self.ctx.log, "requests")
