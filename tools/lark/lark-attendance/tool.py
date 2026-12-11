"""List the owner's Lark attendance and, with --notify, remind them to clock out.

The attendance is read as the personal bot (reading.py). With --notify, while Lark has no clock-out for today,
a reminder is posted through lark-send with a buzz at each reminder time around the shift's end; record.py
keeps what the last read found, so Lark is asked again only when something may be due.
"""

from __future__ import annotations

import importlib
import time
from datetime import date, datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext, ToolError
from shed.lib.manila import MANILA
from shed.registry import load_tool, load_tool_module

from . import reading
from . import record as records
from .reading import Shift

NO_NOTIFY = "run without --notify"
NOT_OWED = "no clock-out is owed"
NO_MORE = "no more reminders today"
NO_END = "Lark gives no end for the shift"
STOPPED = "Clock-out reminders have stopped"
NO_SIGN_IN = "No Lark sign-in is saved, so whose attendance to read is not known; run `shed lark-login`"
WAIT_S = 600
"""How long until Lark is asked again while no reminder is due."""
NO_CLOCK = "--:--"
NO_NEED = "NoNeedCheck"
MAX_MINUTES = 720
LAST = "This is the last one today."


class Input(BaseModel):
    days: int = Field(7, ge=1, le=31, description="How many days to list, today included")
    notify: bool = Field(
        False,
        description="Remind the owner to clock out, in the default chat with a buzz, at each reminder time "
        "around today's shift end while Lark has no clock-out for today. Only today is read. The scheduled "
        "job sets it; without it nothing is posted or recorded",
    )
    before: list[int] = Field(
        default_factory=lambda: [30, 5],
        description="With --notify: remind this many minutes before the shift ends; repeat the flag for "
        "several. A reminder also goes out when it ends",
    )
    after: list[int] = Field(
        default_factory=lambda: [5],
        description="With --notify: remind again this many minutes after the shift ended, if there is still "
        "no clock-out; repeat the flag for several",
    )


class Day(BaseModel):
    """One shift of one day, in Manila time; a day with two shifts is two of these."""

    date: str
    weekday: str
    clock_in: str
    clock_in_result: str
    """What Lark made of the clock-in: Normal, Late, Lack (none), NoNeedCheck (none needed), Todo…"""
    clock_in_supplement: str
    """What explains the result when something does: Travel, Leave, GoOut…"""
    clock_out: str
    clock_out_result: str
    clock_out_supplement: str
    shift_end: str
    worked: str


class Attendance(BaseModel):
    today: str
    days: list[Day] = []
    no_clock_out: list[str] = []
    """The days whose clock-out Lark marks as missing."""
    reminder: str = ""
    posted: int = 0
    buzzed: bool = False
    notes: list[str] = []


def now() -> float:
    """The clock, as a seam for tests."""
    return time.time()


def make_client(app_id: str, app_secret: str) -> Any:
    """The personal bot's client, as a seam for tests."""
    return load_tool_module("lark-approval").make_client(app_id, app_secret)


def _clock(at: int) -> str:
    return f"{datetime.fromtimestamp(at, MANILA):%H:%M}" if at else ""


def _worked(shift: Shift) -> str:
    if not shift.clock_in or shift.clock_out <= shift.clock_in:
        return ""
    minutes = (shift.clock_out - shift.clock_in) // 60
    return f"{minutes // 60}h{minutes % 60:02d}"


def _day(shift: Shift) -> Day:
    return Day(
        date=shift.day,
        weekday=f"{date.fromisoformat(shift.day):%a}",
        clock_in=_clock(shift.clock_in),
        clock_in_result=shift.clock_in_result,
        clock_in_supplement=shift.clock_in_supplement,
        clock_out=_clock(shift.clock_out),
        clock_out_result=shift.clock_out_result,
        clock_out_supplement=shift.clock_out_supplement,
        shift_end=_clock(shift.ends) if shift.clock_in else "",
        worked=_worked(shift),
    )


def _today(shifts: list[Shift], at: int) -> str:
    """Today in words: about the shift that owes a clock-out, else the last one clocked into."""
    clocked = [shift for shift in shifts if shift.clock_in]
    if not clocked:
        unneeded = bool(shifts) and all(shift.clock_in_result == NO_NEED for shift in shifts)
        return "no clock-in needed" if unneeded else "not clocked in"
    owing = next((shift for shift in clocked if shift.owes_clock_out()), None)
    shift = owing or clocked[-1]
    came = f"clocked in at {_clock(shift.clock_in)}"
    if shift.clock_out:
        return f"{came}, clocked out at {_clock(shift.clock_out)}"
    if owing is None and shift.clock_out_supplement:
        return f"{came}, clock-out covered ({shift.clock_out_supplement})"
    if owing is None:
        return f"{came}, no clock-out needed"
    if not shift.ends:
        return f"{came}, no clock-out"
    if at < shift.ends:
        return f"{came}, shift ends at {_clock(shift.ends)}"
    return f"{came}, shift ended at {_clock(shift.ends)}, no clock-out"


def _owner() -> str:
    """The open id of whoever last signed in, which is how the personal bot knows the owner."""
    login = load_tool_module("lark-login")
    saved = importlib.import_module(f"{login.__package__}.session").load()
    if saved is None:
        raise reading.Refused(NO_SIGN_IN)
    return saved.open_id


def _read(first: date, last: date, user_id: str = "") -> tuple[str, list[Shift]]:
    """(the owner's user id, their shifts from `first` to `last`), asked as the personal bot."""
    login = load_tool_module("lark-login")
    open_id = "" if user_id else _owner()
    creds = login.credentials(login.ENV_FILE)
    client = make_client(creds["LARK_APP_ID"], creds["LARK_APP_SECRET"])
    try:
        reader = reading.Reader(client)
        user_id = user_id or reader.user_id(open_id)
        return user_id, reader.shifts(user_id, first, last)
    finally:
        client.close()


def _attendance(shifts: list[Shift], today: date, at: int) -> Attendance:
    missing = {
        shift.day
        for shift in shifts
        if shift.clock_out_result == reading.MISSING and not shift.clock_out_supplement
    }
    return Attendance(
        today=_today([shift for shift in shifts if shift.day == today.isoformat()], at),
        days=[_day(shift) for shift in shifts],
        no_clock_out=sorted(missing),
    )


class _Check:
    """One run of the scheduled job: read today when something may be due, and remind when it is."""

    def __init__(self, params: Input, ctx: ToolContext) -> None:
        self.params = params
        self.ctx = ctx
        self.at = int(now())
        self.today = datetime.fromtimestamp(self.at, MANILA).date()
        record = records.load()
        if record.day != self.today.isoformat():
            record = records.Record(
                user_id=record.user_id, stopped_said=record.stopped_said, day=self.today.isoformat()
            )
        self.record = record

    def run(self) -> Attendance:
        record = self.record
        if self.at < record.next_read:
            return Attendance(today=record.today, reminder=record.waiting)
        try:
            record.user_id, shifts = _read(self.today, self.today, record.user_id)
        except reading.Refused as exc:
            self._say_stopped(str(exc))
            raise
        record.read_at, record.stopped_said = self.at, False
        result = _attendance(shifts, self.today, self.at)
        record.today, record.next_read = result.today, self.at + WAIT_S
        owing = next((shift for shift in shifts if shift.owes_clock_out()), None)
        if owing is None:
            record.waiting = NOT_OWED
        elif not owing.ends:
            record.waiting = NO_END
        else:
            times = self._times(owing.ends)
            latest = max((index for index, when in enumerate(times) if when <= self.at), default=-1)
            if latest >= record.reminded:
                self._remind(owing, times, latest, result)
            elif record.reminded < len(times):
                upcoming = times[record.reminded]
                record.waiting, record.next_read = f"next reminder at {_clock(upcoming)}", upcoming
            else:
                record.waiting = NO_MORE
        result.reminder = result.reminder or record.waiting
        records.save(record)
        return result

    def _times(self, ends: int) -> list[int]:
        """When today's reminders are due, earliest first: before the shift's end, at it, and after it."""
        offsets = {-minutes for minutes in self.params.before} | {0} | set(self.params.after)
        return [ends + offset * 60 for offset in sorted(offsets)]

    def _remind(self, owing: Shift, times: list[int], latest: int, result: Attendance) -> None:
        """Post the latest reminder that is due, with a buzz; ones a sleeping machine missed are skipped.

        A failed post fails the run, and the next run tries again.
        """
        record, count, total = self.record, latest + 1, len(times)
        came, ends = _clock(owing.clock_in), _clock(owing.ends)
        if self.at < owing.ends:
            left = -(-(owing.ends - self.at) // 60)
            title = f"Your shift ends in {left} minute{'' if left == 1 else 's'}, at {ends}"
            text = f"You clocked in at {came}. Remember to clock out when you leave."
        else:
            title = f"Clock out: your shift ended at {ends}"
            text = f"You clocked in at {came} and Lark has no clock-out for today."
        upcoming = times[count] if count < total else None
        then = f"The next one comes at {_clock(upcoming)} unless you clock out." if upcoming else LAST
        send = load_tool("lark-send")
        sent = send.run(
            send.input(
                title=title, text=text, part=[f"note: Reminder {count} of {total}. {then}"], buzz=True
            ),
            self.ctx,
        )
        record.reminded, record.reminded_at = count, self.at
        if upcoming is None:
            record.waiting = NO_MORE
        else:
            record.waiting, record.next_read = f"next reminder at {_clock(upcoming)}", upcoming
        result.posted, result.buzzed, result.reminder = 1, sent.buzzed, f"sent, {count} of {total}"
        if not sent.buzzed:
            result.notes.append(f"The reminder was posted without a buzz: {sent.note}")

    def _say_stopped(self, why: str) -> None:
        """Tell the owner, once, that the reminders stopped; a read of Lark resets it."""
        send = load_tool("lark-send")

        def post() -> None:
            send.run(send.input(text=why, title=STOPPED), self.ctx)

        records.say_stopped(self.record, post, self.ctx.log, "clock-out reminders")


def run(params: Input, ctx: ToolContext) -> Attendance:
    if any(not 1 <= minutes <= MAX_MINUTES for minutes in [*params.before, *params.after]):
        raise ToolError(f"--before and --after take minutes from 1 to {MAX_MINUTES}")
    if params.notify:
        with records.locked():
            return _Check(params, ctx).run()
    at = int(now())
    today = datetime.fromtimestamp(at, MANILA).date()
    _, shifts = _read(today - timedelta(days=params.days - 1), today)
    return _attendance(shifts, today, at).model_copy(update={"reminder": NO_NOTIFY})


def _side(clock: str, result: str, supplement: str) -> str:
    return f"{clock or NO_CLOCK} {result}" + (f" ({supplement})" if supplement else "")


def _line(day: Day) -> str:
    came = _side(day.clock_in, day.clock_in_result, day.clock_in_supplement)
    left = _side(day.clock_out, day.clock_out_result, day.clock_out_supplement)
    worked = f"  worked {day.worked}" if day.worked else ""
    end = f"  shift end {day.shift_end}" if day.shift_end else ""
    return f"{day.date} {day.weekday}  in {came}  out {left}{worked}{end}"


def render(result: Attendance) -> str:
    lines = [f"Today: {result.today}", *(_line(day) for day in result.days)]
    if result.no_clock_out:
        lines.append(f"No clock-out on: {', '.join(result.no_clock_out)}")
    how = f" (posted to the default chat, {'buzzed' if result.buzzed else 'not buzzed'})"
    lines.append(f"Reminder: {result.reminder}{how if result.posted else ''}")
    lines.extend(f"note: {note}" for note in result.notes)
    return "\n".join(lines) + "\n"


TOOL = Tool(
    name="lark-attendance",
    description=(
        "List the owner's Lark attendance: each day's clock-in and clock-out, what Lark made of each "
        "(Normal, Late, Lack, NoNeedCheck…), the shift's end, the time worked, and which days have no "
        "clock-out. With --notify, which belongs to the scheduled job, it also reminds the owner to clock "
        "out, in the default chat with a buzz: 30 and 5 minutes before today's shift ends, when it ends and "
        "5 minutes after, for as long as Lark has no clock-out."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        "shed lark-attendance",
        "shed lark-attendance --days 14 --json",
        "shed lark-attendance --notify",
    ),
    version="0.1.0",
)
