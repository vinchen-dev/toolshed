"""The log trail of one PMS proposal from SLS: what went to and came from the merchant, and when.

Every record that names the proposal is pulled through the sls-logs tool (sign in first with
`shed sls-login`), unwrapped to the line the app wrote, tagged with a stage (request, query, callback,
token or other) and folded where it repeats, as a polled status query does. A trail longer than --limit
is read from both ends, so its start and its latest state are always there.
"""

from __future__ import annotations

import base64
import os
import re
from collections import Counter
from typing import Any, Literal
from urllib.parse import urlencode

from pydantic import BaseModel, Field, field_validator

from shed import Tool, ToolContext, ToolError
from shed.lib.manila import parse_manila
from shed.registry import load_tool, load_tool_module

from . import lines as records
from . import stages

Env = Literal["qat", "prod"]
Shown = Literal["request", "query", "callback", "token", "other", "all"]
# The shape PMS itself accepts as a log reference; anything else could not be quoted into a query.
_ID_RE = re.compile(r"[\w.:-]{1,64}")
_BREAK_RE = re.compile(r"\s*[\r\n\x00]+\s*")
REQUESTS_MAX = 20
ISSUES_MAX = 10
CONSOLE = "sls.console.alibabacloud.com"
"""The SLS console's host; `SLS_CONSOLE` in the environment names another site's."""
LINK_MARGIN_S = 60


class Input(BaseModel):
    proposal: str = Field(description="The PMS proposal id, e.g. 112088698876532 or TP1787720757926")
    env: Env = Field("qat", description="Environment whose logstore to search")
    stage: list[Shown] = Field(
        default_factory=list,
        description="Which lines to show; repeat for several: request, query, callback, token, other or "
        "all (default: the traffic with the merchant, which is request, query, callback and token)",
    )
    also: list[str] = Field(
        default_factory=list,
        description="Another id the same payment goes by, such as the merchant's transaction number: "
        "lines that name it are read too; repeat for several",
    )
    raw: bool = Field(
        False,
        description="Show each line as SLS stores it, with the scheduler's prefix or the API pod's JSON "
        "wrapper around it, in place of the line the app wrote",
    )
    hours: int = Field(
        720, ge=1, description="Look back this many hours from the end time (default: 30 days)"
    )
    start: str | None = Field(
        None, description="Start time, Manila 'YYYY-MM-DD HH:MM[:SS]'; overrides --hours"
    )
    end: str | None = Field(None, description="End time, Manila 'YYYY-MM-DD HH:MM[:SS]' (default: now)")
    width: int = Field(400, ge=80, le=4000, description="Characters of each line to show")
    rows: int = Field(
        60,
        ge=2,
        le=1000,
        description="Most rows to show; when there are more, the earliest and the latest are kept",
    )
    limit: int = Field(2000, ge=1, description="Maximum log records to pull")

    @field_validator("proposal")
    @classmethod
    def _check_proposal(cls, value: str) -> str:
        return _checked_id(value.strip())

    @field_validator("also")
    @classmethod
    def _check_also(cls, value: list[str]) -> list[str]:
        return [_checked_id(one.strip()) for one in value]

    @field_validator("start", "end")
    @classmethod
    def _check_time(cls, value: str | None) -> str | None:
        if value is not None:
            parse_manila(value)
        return value


class Entry(BaseModel):
    stage: str
    first_seen: str
    last_seen: str
    count: int
    """How many times the line was logged; a line repeats when only its ids and numbers differ."""
    container: str
    process: str
    """The scheduler process that wrote the line, when the record names one."""
    source: str
    """The PMS file that logged the line, when the record names one."""
    trace: str
    """The trace id of the request the latest of these lines belongs to, when it has one."""
    issue: bool
    """True when the line reports something going wrong, by the level PMS logged it with or its wording."""
    text: str
    """The latest of these lines, cut where it starts to mention credentials."""


class Named(BaseModel):
    name: str
    count: int


class Request(BaseModel):
    trace: str
    container: str
    first_seen: str
    lines: int


class Trail(BaseModel):
    env: Env
    proposal: str
    query: str
    start: str
    end: str
    lines: int
    """Log lines that name the proposal, whatever their stage."""
    truncated: bool
    """True when the trail is longer than two pulls of --limit, so lines in its middle are missing."""
    first_seen: str | None
    last_seen: str | None
    directions: list[str]
    gateways: list[str]
    stages: list[Named]
    containers: list[Named]
    shown: list[str]
    entries: list[Entry]
    hidden: int
    """Lines in the stages that are not shown."""
    issues: list[Entry]
    """The rows of any stage that report something going wrong, first seen first."""
    skipped: int
    """Rows left out of the middle because there were more than --rows."""
    requests: list[Request]
    """The API requests that named the proposal, by trace id, for following one with error-trace."""
    console: str
    """The same search in the SLS console, over the time the proposal's lines span."""
    notes: list[str]


def _checked_id(value: str) -> str:
    if not _ID_RE.fullmatch(value):
        raise ValueError(
            f"'{value}' is not an id PMS logs: use letters, digits and . : _ - only, at most 64 characters"
        )
    return value


def _sls() -> Any:
    """The sls-logs tool; a seam so tests can hand back recorded pulls."""
    return load_tool("sls-logs")


def _trace() -> Any:
    """The error-trace module: it owns the environments, the masking of ids and the credentials rule."""
    return load_tool_module("error-trace")


def _pull(env: Env, query: str, limit: int, ctx: ToolContext, **window: Any) -> Any:
    project, logstore = _trace().ENVS[env]
    sls = _sls()
    params = sls.input(project=project, logstore=logstore, query=query, limit=limit, **window)
    try:
        return sls.run(params, ctx)
    except ToolError as exc:
        raise ToolError(f"{env}: {exc}") from exc


def _joined(earliest: list[Any], latest: list[Any]) -> tuple[list[Any], tuple[str, str] | None]:
    """Two pulls of one query as one list without repeats, and the times between which lines are missing."""
    if not earliest or not latest:
        return [*earliest, *latest], None
    seen = {(item.time, item.container, item.content) for item in earliest}
    rest = [item for item in latest if (item.time, item.container, item.content) not in seen]
    # Each pull is unbroken in time, so the two hold every line once one starts before the other ends.
    meets = latest[0].time < earliest[-1].time
    return [*earliest, *rest], None if meets else (earliest[-1].time, latest[0].time)


def _naming(ids: list[str], pulled: list[Any]) -> list[records.Line]:
    """The lines of the pulled records that name one of the ids as a whole word, in time order."""
    whole = "|".join(rf"(?<![A-Za-z0-9]){re.escape(one)}(?![A-Za-z0-9])" for one in ids)
    names = re.compile(whole)
    read = (line for item in pulled for line in records.read(item.time, item.container, item.content))
    return sorted((line for line in read if names.search(line.text)), key=lambda line: line.time)


def _shown(asked: list[Shown]) -> list[str]:
    if not asked:
        return list(stages.MERCHANT)
    return [name for name in stages.STAGES if "all" in asked or name in asked]


def _folded(found: list[records.Line], proposal: str, width: int, raw: bool) -> list[Entry]:
    """One entry per distinct line, first seen first; a line that repeats keeps its count and latest text.

    With `raw` the text is the line as SLS stores it; lines are still told apart by what the app wrote.
    """
    rule = _trace()
    lead = f"{proposal} | "
    groups: dict[tuple[str, str, str, str], list[tuple[records.Line, str]]] = {}
    for line in found:
        said = stages.event_text(line.event) if line.event is not None else line.text.removeprefix(lead)
        key = (stages.stage(line), line.container, line.process, rule.masked(said))
        groups.setdefault(key, []).append((line, said))
    return [
        Entry(
            stage=stage,
            first_seen=hits[0][0].time,
            last_seen=hits[-1][0].time,
            count=len(hits),
            container=container,
            process=process,
            source=hits[-1][0].source,
            trace=hits[-1][0].trace,
            issue=any(stages.issue(line) for line, _ in hits),
            text=rule.safe(hits[-1][0].raw if raw else _BREAK_RE.sub(" ", hits[-1][1]).strip(), width),
        )
        for (stage, container, process, _), hits in groups.items()
    ]


def _console(env: Env, query: str, start: str, end: str, margin: int) -> str:
    """The SLS console's search for the query between two Manila times, widened by a margin of seconds."""
    project, logstore = _trace().ENVS[env]
    endpoint = os.environ.get("SLS_ENDPOINT") or load_tool_module("sls-logs").DEFAULT_ENDPOINT
    asked = {
        "slsRegion": endpoint.split(".")[0],
        "encode": "base64",
        "queryString": base64.b64encode(query.encode()).decode(),
        "queryTimeType": "99",
        "startTime": int(parse_manila(start[:19]).timestamp()) - margin,
        "endTime": int(parse_manila(end[:19]).timestamp()) + margin,
    }
    host = os.environ.get("SLS_CONSOLE") or CONSOLE
    return f"https://{host}/lognext/project/{project}/logsearch/{logstore}?{urlencode(asked)}"


def _bounded(entries: list[Entry], rows: int) -> tuple[list[Entry], int]:
    """At most `rows` entries, the earliest and the latest, and how many were left out between them."""
    if len(entries) <= rows:
        return entries, 0
    return [*entries[: (rows + 1) // 2], *entries[len(entries) - rows // 2 :]], len(entries) - rows


def _requests(found: list[records.Line]) -> list[Request]:
    by_trace: dict[str, list[records.Line]] = {}
    for line in found:
        if line.trace:
            by_trace.setdefault(line.trace, []).append(line)
    return [
        Request(trace=trace, container=hits[0].container, first_seen=hits[0].time, lines=len(hits))
        for trace, hits in by_trace.items()
    ]


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def _notes(
    params: Input,
    gap: tuple[str, str] | None,
    counts: Counter[str],
    skipped: int,
    issues: int,
    requests: int,
) -> list[str]:
    notes: list[str] = []
    if gap:
        notes.append(
            f"the proposal has more lines than --limit {params.limit} holds from each end: the earliest "
            f"and the latest were read, and lines between {gap[0]} and {gap[1]} are missing; narrow with "
            "--start and --end, or raise --limit"
        )
    if not counts:
        notes.append(
            f"no line names {params.proposal} in this window: check the id and the --env, or widen --hours"
        )
    elif not any(counts[name] for name in stages.MERCHANT):
        notes.append(
            "no line was read as traffic with a merchant: the proposal may never have reached one, or "
            "its lines use wording the stage rules do not know; --stage all shows every line"
        )
    if skipped:
        notes.append(
            f"{skipped} rows in the middle are not shown: narrow with --stage, --start and --end, "
            "or raise --rows"
        )
    if issues > ISSUES_MAX:
        notes.append(f"{issues - ISSUES_MAX} more rows report a failure; the first {ISSUES_MAX} are listed")
    if requests > REQUESTS_MAX:
        notes.append(f"{requests - REQUESTS_MAX} more requests named it; the first {REQUESTS_MAX} are listed")
    return notes


def run(params: Input, ctx: ToolContext) -> Trail:
    ids = [params.proposal, *params.also]
    query = " OR ".join(f'"{one}"' for one in ids)
    window: dict[str, Any] = {"minutes": params.hours * 60}
    if params.start:
        window["start"] = params.start
    if params.end:
        window["end"] = params.end
    ctx.log(f"# {params.env}: {query}")
    pulled = _pull(params.env, query, params.limit, ctx, **window)
    items, gap = list(pulled.lines), None
    if pulled.truncated:
        # SLS is read oldest first, so the cut lost the newest lines: those are read from the other end.
        newest = _pull(params.env, query, params.limit, ctx, newest_first=True, **window)
        items, gap = _joined(items, list(newest.lines)[::-1])

    found = _naming(ids, items)
    counts = Counter(stages.stage(line) for line in found)
    shown = _shown(params.stage)
    folded = _folded(found, params.proposal, params.width, params.raw)
    entries, skipped = _bounded([entry for entry in folded if entry.stage in shown], params.rows)
    issues = [entry for entry in folded if entry.issue]
    span = (found[0].time, found[-1].time, LINK_MARGIN_S) if found else (pulled.start, pulled.end, 0)
    requests = _requests(found)
    events = [line.event for line in found if line.event is not None]
    return Trail(
        env=params.env,
        proposal=params.proposal,
        query=query,
        start=pulled.start,
        end=pulled.end,
        lines=len(found),
        truncated=gap is not None,
        first_seen=found[0].time if found else None,
        last_seen=found[-1].time if found else None,
        directions=_unique([stages.direction(line) for line in found]),
        gateways=_unique([str(event.get("gateway") or "") for event in events]),
        stages=[Named(name=name, count=counts[name]) for name in stages.STAGES if counts[name]],
        containers=[
            Named(name=name, count=count)
            for name, count in Counter(line.container for line in found).most_common()
        ],
        shown=shown,
        entries=entries,
        hidden=sum(count for name, count in counts.items() if name not in shown),
        issues=issues[:ISSUES_MAX],
        skipped=skipped,
        requests=requests[:REQUESTS_MAX],
        console=_console(params.env, query, *span),
        notes=_notes(params, gap, counts, skipped, len(issues), len(requests)),
    )


def _row(entry: Entry) -> str:
    where = entry.container + (f"/{entry.process}" if entry.process else "")
    same_day = entry.last_seen[:10] == entry.first_seen[:10]
    until = entry.last_seen[11:] if same_day else entry.last_seen[5:]
    repeat = f"  x{entry.count} until {until}" if entry.count > 1 else ""
    source = f"[{entry.source}] " if entry.source else ""
    mark = "!" if entry.issue else " "
    return f"  {entry.stage:<8}{mark} {entry.first_seen[5:]}  {where}{repeat}  {source}{entry.text}"


def _issues_head(result: Trail) -> str:
    """How many rows report a failure, counting those past the ones listed."""
    more = next((int(note.split()[0]) for note in result.notes if "more rows report a failure" in note), 0)
    total = len(result.issues) + more
    if not total:
        return "issues: none reported"
    return f"issues: {total} {'row reports' if total == 1 else 'rows report'} a failure:"


def render(result: Trail) -> str:
    through = f" through {', '.join(result.gateways)}" if result.gateways else ""
    what = f"{' and '.join(result.directions)}{through}".strip()
    out = [f"# {result.env.upper()} proposal {result.proposal}" + (f": {what}" if what else "")]
    out.append(f"window {result.start} to {result.end} (Manila)")
    if not result.lines:
        out.append("0 lines name it")
    else:
        more = "+" if result.truncated else ""
        out.append(f"{result.lines}{more} lines name it, first {result.first_seen}, last {result.last_seen}")
        out.append("containers: " + ", ".join(f"{c.name} x{c.count}" for c in result.containers))
        out.append("stages: " + ", ".join(f"{s.name} x{s.count}" for s in result.stages))
        out.append(f"showing {', '.join(result.shown)}:")
        head = len(result.entries) - len(result.entries) // 2
        for index, entry in enumerate(result.entries):
            if result.skipped and index == head:
                out.append(f"  … {result.skipped} rows not shown …")
            out.append(_row(entry))
        if not result.entries:
            out.append("  (none)")
        if result.hidden:
            out.append(f"not shown: {result.hidden} lines of other stages (add --stage all)")
        out.append(_issues_head(result))
        out.extend(_row(entry) for entry in result.issues)
    if result.requests:
        out.append("requests that named it (trace ids):")
        out.extend(f"  {r.first_seen[5:]}  {r.container}  x{r.lines}  {r.trace}" for r in result.requests)
    out.append(f"console: {result.console}")
    out.extend(f"note: {note}" for note in result.notes)
    return "\n".join(out) + "\n"


TOOL = Tool(
    name="proposal-logs",
    description=(
        "The log trail of one PMS proposal from SLS: give a proposal id and get the lines PMS logged for "
        "it, with the traffic to and from the merchant (the cash-in or cash-out request, the status "
        "queries, the callbacks and the token calls) tagged by stage, in time order, and folded where a "
        "polled line repeats. Use it when asked to check the logs of a proposal or what was sent to a "
        "merchant for it, before reading raw lines with sls-logs. Read-only."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        "shed proposal-logs --proposal 112088698876532",
        "shed proposal-logs --proposal TP1787720757926 --env prod --stage query --hours 24",
        "shed proposal-logs --proposal 112088698876532 --stage all --width 1200 --json",
    ),
    version="0.1.0",
)
