"""Take the owner's requests to the personal bot from the default chat and, with --work, start one read-only
Claude Code session for each and post its findings through lark-send.

No message text is returned, logged or recorded: it travels only in a request's own files and in a post.
"""

from __future__ import annotations

import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext, ToolError, UsageError
from shed.features import choice
from shed.registry import list_groups, load_tool_module

from . import chat as chats
from . import record as records
from . import sessions, work

DAILY_CAP = 20
CHECK_WAIT_S = 180
NO_WORK = "run without --work"
CHECK_PROMPT = (
    f"List the tools you can call whose names start with mcp__{sessions.SERVER}__, "
    "one name per line and nothing else."
)
_TOOL_NAME = re.compile(rf"mcp__{sessions.SERVER}__([\w-]+)")


class Input(BaseModel):
    work: bool = Field(
        False,
        description="Take new requests from the default chat, start and finish investigations, and post "
        "about them. The scheduled job sets it; without it nothing is started, posted or recorded",
    )
    check: bool = Field(
        False,
        description="Start one short session with the limits a real one gets and say whether it answered "
        "and which read-only tools it sees. Reads no Lark and posts nothing",
    )
    limit: int = Field(20, ge=1, le=200, description="How many requests to list, newest first")
    minutes: int = Field(20, ge=1, le=240, description="The time limit of one investigation, in minutes")
    budget: float = Field(
        10.0, gt=0, le=100, description="The most one session may spend, in US dollars as Claude Code counts"
    )
    model: str | None = Field(
        None, description="The model a session uses (default: the one Claude Code is set to)"
    )
    env_file: str | None = Field(
        None,
        description="Env file holding the personal bot's LARK_APP_ID and LARK_APP_SECRET "
        "(default ~/.config/lark-personal.env)",
    )


class Check(BaseModel):
    tools: int
    """How many read-only tools of the shed a session is meant to see."""
    missing: list[str] = []
    folder: str
    cost: float = 0.0


class Request(BaseModel):
    message_id: str
    time: str
    state: records.State
    material: int
    minutes: int | None = None
    session_id: str = ""
    cost: float = 0.0


class Requests(BaseModel):
    known: int = 0
    """Requests of the last seven days, those there before work began aside."""
    waiting: int = 0
    investigating: int = 0
    done: int = 0
    failed: int = 0
    already_there: int = 0
    """Requests that were there before work began; they are never started or listed."""
    posted: int = 0
    why_not: str = ""
    requests: list[Request] = []
    check: Check | None = None
    """What --check found; a check that fails raises instead."""


def now() -> float:
    """The clock, as a seam for tests."""
    return time.time()


def make_user_client(app_id: str, app_secret: str) -> Any:
    return work.sign_in_module().user_client(app_id, app_secret)


def make_runner() -> Any:
    """The piece that starts Claude Code and reaches it later, as a seam for tests."""
    return sessions.Runner()


def served_groups() -> dict[str, list[str]]:
    """The switched-on tool groups on this machine, as a seam for tests. An off group's tools are hidden by
    the shed's MCP server, so a session is never told it may use them."""
    on = set(choice().on())
    return {group: tools for group, tools in list_groups().items() if group in on}


def project_folder(ctx: ToolContext) -> Path:
    """The folder a session works in: the one the tool runs in, when it is a project a session may read."""
    folder = ctx.cwd.resolve()
    home = Path.home().resolve()
    if folder == home or folder in home.parents:
        raise ToolError(
            f"{ctx.cwd} is the home folder or holds it, and a session may not be given that: "
            "set `cwd` on the job in the cron file to a project folder"
        )
    try:
        os.listdir(folder)
    except OSError as exc:
        why = exc.strerror or type(exc).__name__
        raise ToolError(f"The project folder {folder} cannot be read from here ({why})") from exc
    return folder


def _settings(params: Input) -> work.Settings:
    return work.Settings(
        minutes=params.minutes,
        budget=params.budget,
        model=params.model,
        env_file=params.env_file,
        daily_cap=DAILY_CAP,
        at_now=int(now()),
        groups=served_groups(),
    )


def check_session(params: Input, ctx: ToolContext) -> Requests:
    """Start one short session where this run is, and say whether it answered and what it sees."""
    folder = project_folder(ctx)
    runner = make_runner()
    settings = _settings(params)
    home = records.check_home()
    try:
        home.emptied()
    except OSError as exc:
        why = exc.strerror or type(exc).__name__
        raise ToolError(f"Could not make the folder {home.path} for the session ({why})") from exc
    pid = work.start(runner, home, folder, CHECK_PROMPT, settings, str(uuid.uuid4()))
    if not runner.wait(pid, home, CHECK_WAIT_S):
        runner.stop(pid, home)
        raise ToolError(f"A session started from here did not answer within {CHECK_WAIT_S // 60} minutes")
    got = sessions.answer(home)
    if not got.ok:
        # Nothing but the fixed question went into this session, so its own words may be shown.
        said = got.text.splitlines()[0][: sessions.WHY_WIDTH] if got.text else got.why
        raise ToolError(f"A session started from here did not answer ({said})")
    may = sessions.allowed(settings.groups)
    seen = set(_TOOL_NAME.findall(got.text))
    missing = [name for name in may if name not in seen]
    return Requests(check=Check(tools=len(may), missing=missing, folder=str(folder), cost=got.cost))


def _result(record: records.Record, params: Input, posted: int, why_not: str) -> Requests:
    listed = sorted(
        ((key, entry) for key, entry in record.entries.items() if entry.state != "before"),
        key=lambda pair: pair[1].at,
        reverse=True,
    )
    states = [entry.state for _, entry in listed]
    return Requests(
        known=len(listed),
        waiting=states.count("waiting"),
        investigating=states.count("investigating"),
        done=states.count("done"),
        failed=states.count("failed") + states.count("stopped"),
        already_there=len(record.entries) - len(listed),
        posted=posted,
        why_not=why_not,
        requests=[
            Request(
                message_id=key,
                time=chats.manila(entry.at),
                state=entry.state,
                material=entry.material,
                minutes=entry.minutes(),
                session_id=entry.session_id,
                cost=entry.cost,
            )
            for key, entry in listed[: params.limit]
        ],
    )


def run(params: Input, ctx: ToolContext) -> Requests:
    if params.check and params.work:
        raise UsageError("--check and --work cannot be combined: pass one of them")
    if params.check:
        return check_session(params, ctx)
    if not params.work:
        since = int(now()) - work.WINDOW_S
        return _result(records.pruned(records.load(), since), params, 0, NO_WORK)
    settings = _settings(params)
    since = settings.at_now - work.WINDOW_S
    folder = project_folder(ctx)
    login = load_tool_module("lark-login")
    env_file = ctx.cwd / Path(params.env_file).expanduser() if params.env_file else login.ENV_FILE
    creds = login.credentials(env_file)
    # lark-send's own rule names the chat, and refuses as a send would when there is none.
    chat_id = str(load_tool_module("lark-send").default_chat().chat_id)
    with records.locked():
        record = records.pruned(records.load(), since)
        records.sweep(record)
        doing = work.Work(settings, ctx, creds, record, folder, make_runner())
        # The session at work is seen to before Lark is read, so its findings go out even when the read fails.
        doing.advance()
        doing.tell()
        try:
            doing.read(make_user_client, chat_id)
        except work.sign_in_module().SignInNeeded as exc:
            doing.say_stopped(str(exc))
            raise
        doing.begin()
        doing.tell()
        return _result(record, params, doing.posted, "nothing new")


def _render_check(check: Check) -> str:
    if check.missing:
        sees = (
            f"but it cannot see {len(check.missing)} of the shed's {check.tools} read-only tools: "
            f"{', '.join(check.missing)}"
        )
    else:
        sees = f"and it sees all {check.tools} of the shed's read-only tools"
    return f"A session started from here answered, {sees}\nProject folder: {check.folder}\n"


def render(result: Requests) -> str:
    if result.check is not None:
        return _render_check(result.check)
    lines = [
        f"{result.known} request{'' if result.known == 1 else 's'} in 7 days: {result.waiting} waiting, "
        f"{result.investigating} investigating, {result.done} done, {result.failed} failed"
    ]
    if result.posted:
        lines.append(f"Posted {result.posted} message{'' if result.posted == 1 else 's'} to the default chat")
    else:
        lines.append(f"Nothing posted: {result.why_not}")
    for request in result.requests:
        of = "message" if request.material == 1 else "messages"
        line = f"{request.time}  {request.state}  {request.material} {of} of material"
        if request.minutes is not None:
            line += f"  {request.minutes} min"
        lines.append(line + (f"  ${request.cost:.2f}" if request.cost else ""))
    if result.already_there:
        were = "request was" if result.already_there == 1 else "requests were"
        lines.append(f"{result.already_there} earlier {were} there before work began, and not listed")
    return "\n".join(lines) + "\n"


TOOL = Tool(
    name="lark-requests",
    description=(
        "List the requests the owner made to the personal bot in the default chat (a message there that "
        "mentions the bot, after forwarding what it is about): when, their state and no message text. With "
        "--work, which belongs to the scheduled job, it starts one read-only Claude Code session for each "
        "new request in the job's project folder and posts its findings to the default chat."
    ),
    input=Input,
    run=run,
    render=render,
    examples=("shed lark-requests", "shed lark-requests --check", "shed lark-requests --work --minutes 30"),
    version="0.2.0",
)
