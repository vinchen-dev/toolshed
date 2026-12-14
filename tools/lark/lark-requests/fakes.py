"""Test doubles for lark-requests: the default chat as the owner reads it, the personal bot, the piece that
starts Claude Code, and the world that holds them with the clock."""

from __future__ import annotations

import importlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from shed import ToolContext
from shed.registry import load_tool_module

from .tool import TOOL

# The owner's sign-in, the recording bot and the Lark error type are the ones lark-inbox's tests use.
shared = importlib.import_module(f"{load_tool_module('lark-inbox').__package__}.fakes")
login, lark, session = shared.login, shared.lark, shared.session
COLLEAGUE = {"id": "ou_colleague", "id_type": "open_id", "sender_type": "user"}
NOW, MINUTE, HOUR, DAY = shared.NOW, shared.MINUTE, shared.HOUR, shared.DAY
SEND_LIST = shared.SEND_LIST
CHAT = "oc_private"
GROUPS = {
    "autorunner": ["bdo-incidents"],
    "database": ["mongo-index-diff", "mongo-query", "redis-get"],
    "dev": ["api-call", "log-watch"],
    "git": ["branch-diff", "git-context"],
    "lark": ["lark-inbox", "lark-requests", "lark-send"],
    "meegle": ["meegle-item", "meegle-search"],
    "research": ["browser-fetch"],
    "sls": ["deployed-version", "error-trace", "proposal-logs", "sls-csv", "sls-login", "sls-logs"],
    "vault": ["graph-query", "vault-add", "vault-open", "vault-projects", "vault-recall"],
}
BOT = {"key": "@_user_1", "id": "ou_bot", "id_type": "open_id", "name": "Personal bot"}
OWNER = {"id": "ou_owner", "id_type": "open_id", "sender_type": "user"}


def message(message_id: str, words: str, *, at: int, kind: str = "text", **more: Any) -> dict[str, Any]:
    """One message in the default chat as Lark lists it; the owner sent it unless `sender` says otherwise."""
    body = words if kind != "text" else json.dumps({"text": words})
    return {
        "message_id": message_id,
        "msg_type": kind,
        "create_time": str(at * 1000),
        "chat_id": CHAT,
        "sender": OWNER,
        "body": {"content": body},
        **more,
    }


def ask(message_id: str, words: str = "", *, at: int, **more: Any) -> dict[str, Any]:
    """A request: the owner's message that mentions the personal bot, with or without words."""
    return message(message_id, f"@_user_1 {words}".strip(), at=at, mentions=[BOT], **more)


class FakeChat:
    """Lark as the owner sees the default chat: its newest messages, and one message with its parts by id,
    and the names of the owner's groups and of a group's members.

    `failure` is raised by every read; an id in `by_id` answers with that list, or raises it; `groups` and
    `members` (id to name) may be the error Lark answers instead.
    """

    def __init__(self) -> None:
        self.messages: dict[str, dict[str, Any]] = {}
        self.by_id: dict[str, Any] = {}
        self.failure: Exception | None = None
        self.calls: list[tuple[str, Any]] = []
        self.groups: Any = {"oc_ops": "Ops", CHAT: "Owner and bot"}
        self.members: Any = {"ou_colleague": "Colleague", "ou_owner": "Owner"}

    def add(self, *messages: dict[str, Any]) -> None:
        for one in messages:
            self.messages[one["message_id"]] = one

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        self.calls.append((path, params))
        if self.failure is not None:
            raise self.failure
        if path == "/im/v1/messages":
            asked = params or {}
            assert asked["container_id"] == CHAT, "only the default chat is read"
            newest = sorted(self.messages.values(), key=lambda m: int(m["create_time"]), reverse=True)
            return {"data": {"items": newest[: int(asked["page_size"])], "has_more": False}}
        if path == "/im/v1/chats" or path.endswith("/members"):
            names, key = (self.groups, "chat_id") if path == "/im/v1/chats" else (self.members, "member_id")
            if isinstance(names, Exception):
                raise names
            return {"data": {"items": [{key: one, "name": name} for one, name in names.items()]}}
        message_id = path.rsplit("/", 1)[1]
        answer = self.by_id.get(
            message_id, [self.messages[message_id]] if message_id in self.messages else []
        )
        if isinstance(answer, Exception):
            raise answer
        return {"data": {"items": answer}}

    def close(self) -> None:
        pass


class FakeBot(shared.FakeBot):
    """The recording bot of lark-inbox's tests, which also says who it is."""

    def __init__(self) -> None:
        super().__init__()
        self.asked = 0
        """How often the bot was asked who it is."""
        self.silent: Exception | None = None
        """Raised instead of saying who it is."""

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        assert path == "/bot/v3/info"
        self.asked += 1
        if self.silent is not None:
            raise self.silent
        return {"code": 0, "bot": {"open_id": "ou_bot", "app_name": "Personal bot"}}


@dataclass
class Started:
    args: list[str]
    cwd: Path
    home: Any
    pid: int

    def flag(self, name: str) -> list[str]:
        """The values that follow one flag on the command line, up to the next flag."""
        at = self.args.index(name) + 1
        values = []
        while at < len(self.args) and not self.args[at].startswith("--"):
            values.append(self.args[at])
            at += 1
        return values


class FakeRunner:
    """Stands in for the piece that starts Claude Code: records each start and lets a test end the session.

    With `answers` set, a session answers the moment it starts, as the check needs; a `stubborn` one
    survives being stopped.
    """

    def __init__(self) -> None:
        self.claude: str | None = "/fake/bin/claude"
        self.refuses: OSError | None = None
        self.started: list[Started] = []
        self.alive: set[int] = set()
        self.stopped: list[int] = []
        self.answers: str | None = None
        self.stubborn = False

    def find(self) -> str | None:
        return self.claude

    def start(self, args: list[str], cwd: Path, home: Any) -> int:
        if self.refuses is not None:
            raise self.refuses
        one = Started(list(args), cwd, home, 4000 + len(self.started))
        self.started.append(one)
        self.alive.add(one.pid)
        if self.answers is not None:
            self.finish(self.answers)
        return one.pid

    def running(self, pid: int, home: Any) -> bool:
        return pid in self.alive

    def wait(self, pid: int, home: Any, seconds: float) -> bool:
        return pid not in self.alive

    def stop(self, pid: int, home: Any) -> bool:
        self.stopped.append(pid)
        if not self.stubborn:
            self.alive.discard(pid)
        return pid not in self.alive

    def finish(self, text: str, cost: float = 0.42) -> None:
        """The newest session ends with this answer."""
        self._end({"type": "result", "subtype": "success", "is_error": False, "result": text}, cost)

    def fail(self, why: str = "", said: str | None = None, stderr: str = "") -> None:
        """The newest session ends in error: Claude Code's reason, the session's own words, its stderr."""
        self.started[-1].home.errors.write_text(stderr, encoding="utf-8")
        errors = [why] if why else []
        self._end(
            {"type": "result", "subtype": "error_run", "is_error": True, "result": said, "errors": errors}
        )

    def vanish(self) -> None:
        """The newest session's process is gone and it wrote nothing, as after a restart."""
        self.alive.discard(self.started[-1].pid)

    def _end(self, answer: dict[str, Any], cost: float = 0.0) -> None:
        one = self.started[-1]
        session_id = one.flag("--session-id")[0]
        one.home.answer.write_text(
            json.dumps({**answer, "session_id": session_id, "total_cost_usd": cost}), encoding="utf-8"
        )
        self.alive.discard(one.pid)


class World:
    """Everything outside the tool: the default chat, the personal bot, Claude Code, the clock, the files."""

    def __init__(self, folder: Path) -> None:
        self.lark = FakeChat()
        self.bot = FakeBot()
        self.runner = FakeRunner()
        self.now = NOW
        self.folder = folder
        self.project = folder / "pms"
        self.project.mkdir()
        (self.project / "README.md").write_text("a project\n", encoding="utf-8")
        self.logs: list[str] = []

    def run(self, **flags: Any) -> tuple[Any, str]:
        result = TOOL.run(TOOL.input(**flags), ToolContext(cwd=self.project, log=self.logs.append))
        assert TOOL.render is not None
        return result, TOOL.render(result)

    def work(self, later: int = 1, **flags: Any) -> tuple[Any, str]:
        """The scheduled job's next run, `later` minutes on."""
        self.now += later * MINUTE
        return self.run(work=True, **flags)

    def state_files(self) -> dict[str, bytes]:
        files = [file for file in (self.folder / "state").rglob("*") if file.is_file()]
        return {str(file.relative_to(self.folder)): file.read_bytes() for file in files}


sign_in = shared.sign_in
refusal = shared.refusal
failed = shared.failed


def begun(world: World) -> None:
    """Work began a minute ago, with no request there at the time."""
    world.work()


def investigating(world: World, words: str = "why is this failing?") -> Started:
    """The owner forwarded one message and asked about it, and its session is at work."""
    begun(world)
    world.lark.add(
        message("om_fwd", "PROD withdrawals fail with BlockedAccount", at=world.now + 10),
        ask("om_ask", words, at=world.now + 20),
    )
    world.work()
    return world.runner.started[-1]
