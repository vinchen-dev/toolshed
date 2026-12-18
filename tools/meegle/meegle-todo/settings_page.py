"""meegle-todo's settings, a card on the Meegle tab of the dashboard's Settings: the two switches, the
reminder time, the untouched threshold, the weekly report and the spaces the alerts cover. It reads only the
settings and what the job recorded, never Meegle, so its spaces are the ones the job has seen in the to-do.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping

from shed import ToolError
from shed.ui import esc

from . import record as records
from . import settings
from .settings import Settings

TITLE = "Meegle to-do"
ROUTE = "/settings/meegle/meegle-todo"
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
# The dashboard has no style for a select, so the section carries its own rather than change the host.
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


def days(count: int) -> str:
    return f"{count} day{'' if count == 1 else 's'}"


def plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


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


def weekly_choices(record: records.Record) -> list[tuple[str, str]]:
    """Off, then each space and type the job has seen, as "<space key>/<type key>" and its label."""
    seen = []
    for key, type_name in record.types.items():
        space = record.spaces.get(key.partition("/")[0])
        if space is not None:
            seen.append((key, f"{space.name} · {type_name}"))
    return [("", "Off"), *sorted(seen, key=lambda pair: pair[1])]


def _weekly_row(config: Settings, record: records.Record) -> str:
    choices = _options(weekly_choices(record), config.weekly_report)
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
    weekly = [("weekdays", "Weekdays"), ("every day", "Every day")]
    spans = [(str(n), days(n)) for n in range(1, 31)]
    when = _select("reminder_hour", "Reminder hour", hours, str(config.reminder_hour))
    when += " " + _select("reminder_days", "Reminder days", weekly, config.reminder_days)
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
        "<h3>Settings <small>saved on this machine; the next run uses them</small></h3>"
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
    parts = ["<h3>Spaces <small>alerts and the reminder cover the spaces you watch</small></h3>"]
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


def section(query: Mapping[str, str]) -> str:
    """The settings, then the spaces; Meegle is not asked."""
    config = settings.load()
    record = records.load()
    return "\n".join([_settings(config, record), _spaces(config, record)])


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
    on_days = form["reminder_days"]
    if on_days not in ("weekdays", "every day"):
        raise ToolError(BAD_DAYS)
    span = _whole(form["untouched_days"], 1, 30, BAD_UNTOUCHED)
    config = settings.load()
    update = {"reminder_hour": hour, "reminder_days": on_days, "untouched_days": span}
    changed = config.model_copy(update=update)
    if changed == config:
        return "Nothing changed"
    settings.save(changed)
    return f"Saved: reminder at {hour:02d}:00 on {on_days}, untouched after {days(span)}"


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
    return f"Watching {len(watched)} of {plural(len(listed), 'space')}"


def _set_weekly(form: Mapping[str, str]) -> str:
    value = form.get("weekly_report")
    if value is None:
        raise ToolError(UNKNOWN)
    label = dict(weekly_choices(records.load())).get(value)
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
