"""The dashboard page for meegle-todo: the owner's Meegle to-do as of the last run, space by space, with the
untouched work items marked, then the settings (the weekly report among them) and the spaces the alerts cover.

It reads only what the job recorded and the settings, and never asks Meegle; the spaces are the ones the
job has seen in the to-do. The dashboard serves a tool's page to the machine it runs on and to nothing else.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Mapping

from shed import ToolError, cron
from shed.lib.manila import format_manila
from shed.ui import esc, pill

from . import record as records
from . import settings
from .settings import Settings
from .tool import untouched

TITLE = "Meegle to-do"
ICON = "square-check"
ROUTE = "/page/meegle-todo"
FORM = "meegle-settings"
UNKNOWN = "Unknown request; nothing was changed"
BAD_HOUR = "The reminder hour must be a whole hour from 0 to 23; nothing was changed"
BAD_DAYS = "Reminder days must be weekdays or every day; nothing was changed"
BAD_UNTOUCHED = "Untouched after must be from 1 to 30 days; nothing was changed"
BAD_WEEKLY = "Pick the weekly report from the list; nothing was changed"
WEEKLY_HELP = (
    "On each reminder morning, posts when last week's report here isn't created or set to done, and on "
    "Friday when this week's isn't created yet. That space is left out of alerts and the morning list."
)
NONE_LISTED = "Spaces appear here once the job has read a work item from them."
CRON = '[jobs.meegle-todo]\ntool = "meegle-todo"\nevery = "15m"\nargs = { notify = true }\nkeep = 300'
# The dashboard has no style for a select, so the page carries its own rather than change the host.
SELECT = (
    'style="font:inherit;font-size:13px;min-height:28px;padding:2px 8px;border:1px solid var(--line-strong);'
    'border-radius:6px;background:var(--surface);color:inherit"'
)
SWITCHES = {
    "alerts": (
        "Assignment alerts",
        "Post to your default chat when a work item joins your to-do or is taken off you.",
        (
            "Assignment alerts are on",
            "Assignment alerts are off; changes are still recorded and won't be announced later",
        ),
    ),
    "reminder": (
        "Morning reminder",
        "Post one message on each reminder day listing your open work items, the untouched ones marked.",
        ("The morning reminder is on", "The morning reminder is off"),
    ),
}


def now() -> float:
    """The wall clock, as a seam for tests: what counts as untouched depends on it."""
    return time.time()


def _days(count: int) -> str:
    return f"{count} day{'' if count == 1 else 's'}"


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _facts(record: records.Record, config: Settings, at: int) -> str:
    held = list(record.held.values())
    stale = sum(1 for one in held if untouched(one.updated_at, config, at))
    sent = (
        f"{format_manila(record.reminder_at)}, listed {record.reminder_count} of {record.reminder_total}"
        if record.reminder_at
        else "none sent yet"
    )
    facts = [
        ("On your to-do", str(len(held))),
        (
            "Untouched",
            f'{stale} <span class="muted">(no change for {_days(config.untouched_days)} or more)</span>',
        ),
        ("Meegle read", esc(format_manila(record.read_at or 0))),
        ("Last reminder", esc(sent)),
    ]
    cells = "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in facts)
    send = '<a href="/page/lark-send">send list</a>'
    return (
        f'<dl class="facts">{cells}</dl>'
        '<div class="meta"><span>The <b>meegle-todo</b> job posts assignment alerts '
        "and the reminder to your "
        f"default chat on the {send}.</span></div>"
    )


def _row(held: records.Held, config: Settings, at: int) -> str:
    joined = (
        esc(format_manila(held.joined_at)) if held.joined_at else '<span class="muted">before alerts</span>'
    )
    changed = esc(format_manila(held.updated_at / 1000)) if held.updated_at else ""
    mark = pill("warn", "untouched") if untouched(held.updated_at, config, at) else ""
    return (
        f'<tr><td><a href="{esc(held.link)}">{esc(held.name)}</a></td>'
        f"<td>{esc(held.type_name)} · {esc(held.step)}</td>"
        f'<td class="time">{joined}</td><td class="time">{changed}</td><td>{mark}</td></tr>'
    )


def _todo(record: records.Record, config: Settings, at: int) -> str:
    groups: dict[str, list[records.Held]] = {}
    for held in record.held.values():
        groups.setdefault(held.space_name, []).append(held)
    summary = (
        f"by space · {_plural(len(record.held), 'work item')} in {_plural(len(groups), 'space')} · "
        f"untouched means no change for {_days(config.untouched_days)} or more"
    )
    parts = [f"<h2>Your to-do <small>{esc(summary)}</small></h2>"]
    if not groups:
        parts.append('<div class="empty"><p>Nothing is on your to-do.</p></div>')
    head = "<tr><th>Work item</th><th>Type · step</th><th>Joined</th><th>Last change</th><th></th></tr>"
    for space in sorted(groups):
        ones = sorted(groups[space], key=lambda one: (one.updated_at, one.key))
        stale = sum(1 for one in ones if untouched(one.updated_at, config, at))
        count = f"{_plural(len(ones), 'work item')}, {stale} untouched"
        rows = "".join(_row(one, config, at) for one in ones)
        parts.append(
            f'<details class="tool" open><summary><b>{esc(space)}</b> '
            f'<span class="muted">{count}</span></summary>'
            f'<div class="scroll"><table class="data">{head}{rows}</table></div></details>'
        )
    return "\n".join(parts)


def _report_rows(week: str, reports: list[records.WeeklyReport]) -> str:
    if not reports:
        return f'<tr><td>{week}</td><td class="muted" colspan="2">not created</td></tr>'
    return "".join(
        f'<tr><td>{week}</td><td><a href="{esc(one.link)}">{esc(one.name)}</a></td>'
        f"<td>{esc(one.status)}</td></tr>"
        for one in reports
    )


def _weekly_status(config: Settings, record: records.Record) -> str:
    """Last week's and this week's reports as the last weekly check found them; '' when the check is off."""
    if not config.weekly_report:
        return ""
    label = dict(_weekly_choices(record)).get(config.weekly_report, config.weekly_report)
    head = f"<h2>Weekly report <small>{esc(label)}</small></h2>"
    if record.weekly_at is None or record.weekly_of != config.weekly_report:
        return f'{head}<p class="muted">Checked on the next reminder morning.</p>'
    rows = _report_rows("Last week", record.weekly_last) + _report_rows("This week", record.weekly_this)
    return (
        f'{head}<div class="scroll"><table class="data"><tr><th>Week</th><th>Report</th><th>Step</th></tr>'
        f"{rows}</table></div>"
        f'<div class="meta"><span>As of {esc(format_manila(record.weekly_at))}, the last reminder morning. '
        "Checked again on the next one.</span></div>"
    )


def _switch(name: str, on: bool) -> str:
    action = "off" if on else "on"
    return (
        f'<form method="post" action="{ROUTE}"><input type="hidden" name="action" value="{name}">'
        f'<button type="submit" class="switch" role="switch" aria-checked="{str(on).lower()}" '
        f'aria-label="Switch {esc(SWITCHES[name][0].lower())} {action}" '
        f'name="state" value="{action}"></button></form>'
    )


def _options(options: list[tuple[str, str]], chosen: str) -> str:
    return "".join(
        f'<option value="{esc(value)}"{" selected" if value == chosen else ""}>{esc(text)}</option>'
        for value, text in options
    )


def _select(name: str, label: str, options: list[tuple[str, str]], chosen: str) -> str:
    return (
        f'<select id="{name}" name="{name}" form="{FORM}" aria-label="{esc(label)}" {SELECT}>'
        f"{_options(options, chosen)}</select>"
    )


def _weekly_choices(record: records.Record) -> list[tuple[str, str]]:
    """Off, then each space and type the job has seen, as "<space key>/<type key>" and its label."""
    seen = []
    for key, type_name in record.types.items():
        space = record.spaces.get(key.partition("/")[0])
        if space is not None:
            seen.append((key, f"{space.name} · {type_name}"))
    return [("", "Off"), *sorted(seen, key=lambda pair: pair[1])]


def _weekly_row(config: Settings, record: records.Record) -> str:
    choices = _options(_weekly_choices(record), config.weekly_report)
    return (
        '<tr><td class="key">Weekly report</td><td>'
        f'<form method="post" action="{ROUTE}" style="display:flex;gap:8px;align-items:center">'
        '<input type="hidden" name="action" value="weekly">'
        f'<select name="weekly_report" aria-label="Weekly report" {SELECT}>{choices}</select>'
        '<button type="submit">Save</button></form></td>'
        f'<td class="muted">{esc(WEEKLY_HELP)}</td></tr>'
    )


def _settings(config: Settings, record: records.Record) -> str:
    rows = [
        f'<tr><td class="key">{SWITCHES[name][0]}</td><td>{_switch(name, getattr(config, name))}</td>'
        f'<td class="muted">{esc(SWITCHES[name][1])}</td></tr>'
        for name in SWITCHES
    ]
    hours = [(str(hour), f"{hour:02d}:00") for hour in range(24)]
    days = [("weekdays", "Weekdays"), ("every day", "Every day")]
    spans = [(str(n), _days(n)) for n in range(1, 31)]
    when = _select("reminder_hour", "Reminder hour", hours, str(config.reminder_hour))
    when += " " + _select("reminder_days", "Reminder days", days, config.reminder_days)
    rows.append(
        f'<tr><td class="key">Reminder time</td><td>{when}</td>'
        '<td class="muted">Manila time. A machine asleep '
        "at that hour sends it when it wakes, the same day only.</td></tr>"
    )
    rows.append(
        '<tr><td class="key">Untouched after</td>'
        f"<td>{_select('untouched_days', 'Untouched after', spans, str(config.untouched_days))}</td>"
        '<td class="muted">A work item nobody has changed for this long counts as untouched.</td></tr>'
    )
    rows.append(_weekly_row(config, record))
    head = "<tr><th>Setting</th><th>Value</th><th>What it does</th></tr>"
    return (
        "<h2>Settings <small>saved on this machine; the next run uses them</small></h2>"
        f'<div class="scroll"><table class="data">{head}{"".join(rows)}</table></div>'
        f'<form id="{FORM}" method="post" action="{ROUTE}" style="display:flex;gap:8px;align-items:center;'
        'margin-top:12px"><input type="hidden" name="action" value="settings">'
        '<button class="primary" type="submit">Save settings</button>'
        '<span class="muted">The two switches save the moment you press them; '
        "the weekly report has its own Save.</span></form>"
    )


def _watch(key: str, config: Settings) -> str:
    """A space's watch box; the weekly report's space has none, since its own setting leaves it out."""
    weekly = config.weekly()
    if weekly and key == weekly[0]:
        return '<span class="muted">weekly report</span>'
    checked = "" if key in config.left_out_spaces else " checked"
    return (
        f'<input type="checkbox" form="meegle-spaces" id="watch-{esc(key)}" name="watch-{esc(key)}"{checked} '
        'style="accent-color:var(--accent)">'
    )


def _spaces(config: Settings, record: records.Record) -> str:
    """The spaces the job last saw, each with a box to watch it."""
    parts = ["<h2>Spaces <small>alerts and the reminder cover the spaces you watch</small></h2>"]
    if not record.spaces:
        parts.append(f'<p class="muted">{esc(NONE_LISTED)}</p>')
        return "\n".join(parts)
    rows = "".join(
        f"<tr><td>{_watch(key, config)}</td>"
        f'<td><label for="watch-{esc(key)}">{esc(space.name)}</label></td>'
        f"<td><code>{esc(space.simple_name)}</code></td></tr>"
        for key, space in sorted(record.spaces.items(), key=lambda pair: pair[1].name)
    )
    parts.append(
        '<div class="scroll"><table class="data"><tr><th>Watch</th><th>Space</th><th>Key</th></tr>'
        f"{rows}</table></div>"
        f'<form id="meegle-spaces" method="post" action="{ROUTE}" '
        'style="display:flex;gap:8px;align-items:center;'
        'margin-top:12px"><input type="hidden" name="action" value="spaces">'
        '<button class="primary" type="submit">Save spaces</button>'
        '<span class="muted">Spaces come from the work items the job reads. '
        "A space you stop watching gives no alerts and no reminder entries.</span></form>"
    )
    return "\n".join(parts)


def _check_now() -> str:
    """A button that runs the meegle-todo job now, through the dashboard's Run now; '' without such a job."""
    try:
        jobs = cron.load_jobs(cron.CRON_FILE)
    except ToolError:
        return ""
    job = next((one for one in jobs if one.tool == "meegle-todo"), None)
    if job is None:
        return ""
    return (
        f'<div class="meta"><form method="post" action="/jobs/{esc(job.name)}/run">'
        '<button class="primary" type="submit">Check now</button></form>'
        f"<span>Runs the {esc(job.name)} job now; its page shows the result when it lands.</span></div>"
    )


def page(query: Mapping[str, str]) -> str:
    """The to-do from the record, then the settings and the spaces; Meegle is not asked."""
    config = settings.load()
    record = records.load()
    at = int(now())
    parts = [f"<h1>{TITLE} <small>work items waiting on you, as of the last run</small></h1>"]
    check = _check_now()
    if check:
        parts.append(check)
    if not records.path().exists():
        parts.append(
            '<div class="empty"><p>The job hasn\'t run yet. '
            "Add it to <code>~/.config/shed/cron.toml</code>:</p>"
            f"<pre>{esc(CRON)}</pre>"
            "<p>To check only when you press <b>Check now</b>, add <code>enabled = false</code> to it.</p>"
            "</div>"
        )
    elif record.read_at is None:
        parts.append(
            '<div class="empty"><p>The job has run but hasn\'t read Meegle yet. '
            'Its last run, with the reason, is on the <a href="/">Jobs</a> page.</p></div>'
        )
    else:
        parts += [_facts(record, config, at), _todo(record, config, at)]
        status = _weekly_status(config, record)
        if status:
            parts.append(status)
    parts += [_settings(config, record), _spaces(config, record)]
    return "\n".join(parts)


def _whole(text: str, low: int, high: int, refusal: str) -> int:
    """A whole number from a form, within its bounds; anything else is refused with `refusal`."""
    if not re.fullmatch(r"-?[0-9]{1,4}", text.strip()) or not low <= int(text) <= high:
        raise ToolError(refusal)
    return int(text)


def _set_switch(form: Mapping[str, str], name: str) -> str:
    state = form.get("state")
    if state not in ("on", "off"):
        raise ToolError(UNKNOWN)
    config = settings.load()
    settings.save(config.model_copy(update={name: state == "on"}))
    on_text, off_text = SWITCHES[name][2]
    return on_text if state == "on" else off_text


def _set_times(form: Mapping[str, str]) -> str:
    if any(field not in form for field in ("reminder_hour", "reminder_days", "untouched_days")):
        raise ToolError(UNKNOWN)
    hour = _whole(form["reminder_hour"], 0, 23, BAD_HOUR)
    days = form["reminder_days"]
    if days not in ("weekdays", "every day"):
        raise ToolError(BAD_DAYS)
    span = _whole(form["untouched_days"], 1, 30, BAD_UNTOUCHED)
    config = settings.load()
    changed = config.model_copy(update={"reminder_hour": hour, "reminder_days": days, "untouched_days": span})
    if changed == config:
        return "Nothing changed"
    settings.save(changed)
    return f"Saved: reminder at {hour:02d}:00 on {days}, untouched after {_days(span)}"


def _set_spaces(form: Mapping[str, str]) -> str:
    listed = set(records.load().spaces)
    watched = {field.removeprefix("watch-") for field in form if field.startswith("watch-")}
    unknown = sorted(watched - listed)
    if unknown:
        raise ToolError(f'"{unknown[0]}" is not a space Meegle listed; nothing was changed')
    config = settings.load()
    weekly = config.weekly()
    unlisted = [key for key in config.left_out_spaces if key not in listed]
    # The weekly report's space has no box; it is left out by its own setting, not this list.
    left_out = sorted(listed - watched - {weekly[0] if weekly else ""}) + unlisted
    settings.save(config.model_copy(update={"left_out_spaces": left_out}))
    return f"Watching {len(watched)} of {_plural(len(listed), 'space')}"


def _set_weekly(form: Mapping[str, str]) -> str:
    value = form.get("weekly_report")
    if value is None:
        raise ToolError(UNKNOWN)
    label = dict(_weekly_choices(records.load())).get(value)
    if label is None:
        raise ToolError(BAD_WEEKLY)
    settings.save(settings.load().model_copy(update={"weekly_report": value}))
    if not value:
        return "The weekly report check is off"
    return f"Weekly report: {label}. That space is left out of alerts and the morning list"


ACTIONS: dict[str, Callable[[Mapping[str, str]], str]] = {
    "alerts": lambda form: _set_switch(form, "alerts"),
    "reminder": lambda form: _set_switch(form, "reminder"),
    "settings": _set_times,
    "spaces": _set_spaces,
    "weekly": _set_weekly,
}


def submit(form: Mapping[str, str]) -> str:
    """Apply one button press and say what happened; every value is checked before anything is written."""
    action = ACTIONS.get(form.get("action", ""))
    if action is None:
        raise ToolError(UNKNOWN)
    return action(form)
