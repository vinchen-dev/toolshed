"""The dashboard page for meegle-todo: the owner's Meegle to-do as of the last run, space by space with the
untouched work items marked, and the weekly report's status; its settings are on the Meegle tab of Settings.
It reads only what the job recorded and the settings, never Meegle.
"""

from __future__ import annotations

import time
from collections.abc import Mapping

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
UNKNOWN = "Unknown request; nothing was changed"
CRON = '[jobs.meegle-todo]\ntool = "meegle-todo"\nevery = "15m"\nargs = { notify = true }\nkeep = 300'
POINTER = (
    '<p class="muted">Settings for this page are in <a href="/settings/meegle">Settings › Meegle</a>.</p>'
)


def now() -> float:
    """The wall clock, as a seam for tests: what counts as untouched depends on it."""
    return time.time()


def days(count: int) -> str:
    return f"{count} day{'' if count == 1 else 's'}"


def plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def weekly_choices(record: records.Record) -> list[tuple[str, str]]:
    """Off, then each space and type the job has seen, as "<space key>/<type key>" and its label."""
    seen = []
    for key, type_name in record.types.items():
        space = record.spaces.get(key.partition("/")[0])
        if space is not None:
            seen.append((key, f"{space.name} · {type_name}"))
    return [("", "Off"), *sorted(seen, key=lambda pair: pair[1])]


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
            f'{stale} <span class="muted">(no change for {days(config.untouched_days)} or more)</span>',
        ),
        ("Meegle read", esc(format_manila(record.read_at or 0))),
        ("Last reminder", esc(sent)),
    ]
    cells = "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in facts)
    send = '<a href="/settings/lark">send list</a>'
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
        f"by space · {plural(len(record.held), 'work item')} in {plural(len(groups), 'space')} · "
        f"untouched means no change for {days(config.untouched_days)} or more"
    )
    parts = [f"<h2>Your to-do <small>{esc(summary)}</small></h2>"]
    if not groups:
        parts.append('<div class="empty"><p>Nothing is on your to-do.</p></div>')
    head = "<tr><th>Work item</th><th>Type · step</th><th>Joined</th><th>Last change</th><th></th></tr>"
    for space in sorted(groups):
        ones = sorted(groups[space], key=lambda one: (one.updated_at, one.key))
        stale = sum(1 for one in ones if untouched(one.updated_at, config, at))
        count = f"{plural(len(ones), 'work item')}, {stale} untouched"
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
    label = dict(weekly_choices(record)).get(config.weekly_report, config.weekly_report)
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
    """The to-do from the record and the weekly report's status; Meegle is not asked."""
    config = settings.load()
    record = records.load()
    at = int(now())
    parts = [f"<h1>{TITLE} <small>work items waiting on you, as of the last run</small></h1>", POINTER]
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
    return "\n".join(parts)


def submit(form: Mapping[str, str]) -> str:
    """Nothing is saved on this page; its settings are on the Settings page."""
    raise ToolError(UNKNOWN)
