"""The dashboard's Lark messages page: the tracked list as the job left it, each item with a button that
resolves or reopens it, then how to track a message from Lark; its settings are on the Lark tab of Settings.
It reads only the record, the settings and whether a sign-in is saved, never Lark, and writes its own h1.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta

from shed import ToolError
from shed.lib.manila import MANILA
from shed.ui import esc, pill

from . import daily, settings
from . import record as records
from .settings import Settings
from .tool import session_module

TITLE = "Lark messages"
ICON = "message-square"
ROUTE = "/page/lark-track"
UNKNOWN = "Unknown request; nothing was changed"
NOT_LISTED = "That item is not on the tracked list; nothing was changed"
UNCHANGED = "Nothing changed"
CRON = '[jobs.lark-track]\ntool = "lark-track"\nevery = "5m"\nargs = { work = true }\nkeep = 300'
HOW = {"reaction": "Done reaction", "dashboard": "Dashboard"}
HEADING = "<h1>Lark messages <small>what you are tracking, until you resolve it</small></h1>"
POINTER = '<p class="muted">Settings for this page are in <a href="/settings/lark">Settings › Lark</a>.</p>'
HELP_RESOLVE = (
    "To resolve one from your phone, give the bot's Tracking message, or a single mention alert, a Done "
    "reaction. Mentions, private messages and threads are added by themselves."
)


def now() -> float:
    """The wall clock, as a seam for tests."""
    return time.time()


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _when(at: int, today: datetime) -> str:
    """A Manila time as the page shows it: today and yesterday by name, an earlier day by its date."""
    when = datetime.fromtimestamp(at, MANILA)
    days = (today.date() - when.date()).days
    day = "today" if days == 0 else "yesterday" if days == 1 else f"{when.day} {when:%b}"
    return f"{day} {when:%H:%M}"


def _next_list(config: Settings, at: int) -> str:
    """The next list hour after now, today or later this week; '' when none is left this week."""
    when = datetime.fromtimestamp(at, MANILA)
    for ahead in range(7 - when.weekday()):
        day = when + timedelta(days=ahead)
        if config.list_days == "weekdays" and day.weekday() >= daily.SATURDAY:
            continue
        hours = [hour for hour in sorted(config.list_hours) if ahead or hour > when.hour]
        if hours:
            return f"{hours[0]:02d}:00" if not ahead else f"{day:%a} {hours[0]:02d}:00"
    return ""


def _sign_in() -> str:
    session = session_module()
    try:
        session.signed_in()
    except session.SignInNeeded as exc:
        return pill("fail", str(exc))
    return pill("ok", "Lark sign-in live")


def _facts(items: dict[str, records.Item], record: records.Record, config: Settings, at: int) -> str:
    ongoing = [one.kind for one in items.values() if one.state == "ongoing"]
    by_kind = (
        f"{_plural(ongoing.count('mention'), 'mention')}, {ongoing.count('direct')} private, "
        f"{_plural(ongoing.count('thread'), 'thread')}, {ongoing.count('added')} added"
    )
    today = datetime.fromtimestamp(at, MANILA)
    last = _when(record.worked_at, today) if record.worked_at else "none yet"
    facts = [
        ("Ongoing", f'{len(ongoing)} <span class="muted">({by_kind})</span>'),
        ("Resolved in 30 days", str(len(items) - len(ongoing))),
        ("Last run", esc(last.removeprefix("today "))),
    ]
    upcoming = _next_list(config, at)
    if upcoming:
        facts.append(("Next list", esc(upcoming)))
    cells = "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in facts)
    return f'<dl class="facts">{cells}</dl><div class="meta">{_sign_in()}</div>'


def _button(action: str, key: str) -> str:
    return (
        f'<form method="post" action="{ROUTE}"><input type="hidden" name="action" value="{action}">'
        f'<input type="hidden" name="key" value="{esc(key)}">'
        f'<button type="submit">{action.capitalize()}</button></form>'
    )


def _cells(one: records.Item) -> str:
    """The kind, group, who and about cells both tables share."""
    return (
        f"<td>{esc(one.kind.capitalize())}</td><td>{esc(one.group)}</td><td>{esc(one.who)}</td>"
        f"<td>{esc(records.about(one))}</td>"
    )


def _link(one: records.Item) -> str:
    if not one.link:
        return "<td></td>"
    return (
        f'<td><a class="button" href="{esc(one.link)}" target="_blank" rel="noopener">Open in Lark</a></td>'
    )


def _ongoing(items: dict[str, records.Item], at: int) -> str:
    ones = sorted(((one.at or one.tracked_at, key) for key, one in items.items() if one.state == "ongoing"))
    parts = ['<h2>Ongoing <small class="muted">oldest first</small></h2>']
    if not ones:
        return parts[0] + '<div class="empty"><p>Nothing is ongoing.</p></div>'
    head = (
        "<tr><th>Since</th><th>Kind</th><th>Group</th><th>Who</th><th>About</th><th>Link</th><th></th></tr>"
    )
    rows = "".join(
        f'<tr><td class="time">{daily.age(at - since)}</td>{_cells(items[key])}{_link(items[key])}'
        f"<td>{_button('resolve', key)}</td></tr>"
        for since, key in ones
    )
    return parts[0] + f'<div class="scroll"><table class="data">{head}{rows}</table></div>'


def _resolved(items: dict[str, records.Item], at: int) -> str:
    ones = sorted(
        ((one.resolved_at, key) for key, one in items.items() if one.state == "resolved"), reverse=True
    )
    heading = '<h2>Resolved in the last 30 days <small class="muted">newest first</small></h2>'
    if not ones:
        return heading + '<div class="empty"><p>Nothing was resolved in the last 30 days.</p></div>'
    today = datetime.fromtimestamp(at, MANILA)
    head = (
        "<tr><th>Resolved</th><th>Kind</th><th>Group</th><th>Who</th><th>About</th><th>How</th><th>Link</th>"
        "<th></th></tr>"
    )
    rows = "".join(
        f'<tr><td class="time">{esc(_when(when, today))}</td>{_cells(items[key])}'
        f"<td>{esc(HOW.get(items[key].resolved_by, ''))}</td>{_link(items[key])}"
        f"<td>{_button('reopen', key)}</td></tr>"
        for when, key in ones
    )
    return heading + f'<div class="scroll"><table class="data">{head}{rows}</table></div>'


def _help() -> str:
    return (
        "<h2>Track a message from Lark</h2>"
        "<p>In your default chat, mention the personal bot with <code>track</code> and a message link and a "
        "few words, reply to a message with it, or forward the messages first and then send it.</p>"
        f'<p class="muted">{esc(HELP_RESOLVE)}</p>'
    )


def page(query: Mapping[str, str]) -> str:
    """The tracked list from the record and how to track; Lark is not asked."""
    config = settings.load()
    record = records.load()
    at = int(now())
    items = records.pruned(record, at).items
    if record.began is None:
        parts = [
            HEADING,
            POINTER,
            '<div class="empty"><p>The job hasn\'t run yet. '
            "Add it to <code>~/.config/shed/cron.toml</code>:</p>"
            f"<pre>{esc(CRON)}</pre></div>",
        ]
    else:
        parts = [HEADING, POINTER, _facts(items, record, config, at)]
    parts += [_ongoing(items, at), _resolved(items, at), _help()]
    return "\n".join(parts)


def _flip(form: Mapping[str, str], to: records.State) -> str:
    """Resolve or reopen one item, under the record's lock so a run at work cannot undo it."""
    with records.locked():
        record = records.load()
        one = record.items.get(form.get("key", ""))
        if one is None:
            raise ToolError(NOT_LISTED)
        if one.state == to:
            return UNCHANGED
        if to == "resolved":
            one.state, one.resolved_at, one.resolved_by = "resolved", int(now()), "dashboard"
        else:
            one.state, one.resolved_at, one.resolved_by = "ongoing", 0, ""
        records.save(record)
    return f"{'Resolved' if to == 'resolved' else 'Reopened'}: {records.about(one)}"


ACTIONS: dict[str, Callable[[Mapping[str, str]], str]] = {
    "resolve": lambda form: _flip(form, "resolved"),
    "reopen": lambda form: _flip(form, "ongoing"),
}


def submit(form: Mapping[str, str]) -> str:
    """Apply one button press and say what happened; every value is checked before anything is written."""
    action = ACTIONS.get(form.get("action", ""))
    if action is None:
        raise ToolError(UNKNOWN)
    return action(form)
