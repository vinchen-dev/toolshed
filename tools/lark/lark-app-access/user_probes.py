"""Probes for the Lark message tools: what the owner's sign-in can read, and one image download as the
personal bot.

Each probe is one cheap read, and a later probe reuses what an earlier one found. Counts and Lark's own
error text are kept; message text never is.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from .tool import Probe, classify

READ_HINT = "im:message:readonly + im:message.group_msg:get_as_user"
# Scope names are hints taken from Lark's docs and were not verified against a live app.
USER_HINTS = {
    "user-groups": "im:chat:read",
    "user-read-group": READ_HINT,
    "user-search-mentions": "search:message",
    "user-read-message": READ_HINT,
    "user-reactions": "im:message.reactions:read",
    "user-thread": READ_HINT,
    "user-members": "im:chat.members:read",
    "bot-file-download": (
        "im:message:readonly on the personal bot (im:message.group_msg if it cannot list the group)"
    ),
}
USER_CAPABILITIES = tuple(USER_HINTS)
GROUP_PAGES = 10
GROUP_PAGE_SIZE = 100
SAMPLE = 20
MESSAGES = "/im/v1/messages"
# What lark-inbox needs from one message to describe a mention; body is left out so no text is kept.
MESSAGE_FIELDS = ("chat_id", "sender", "create_time", "mentions")
SEARCH = f"/search/v2/message?user_id_type=open_id&page_size={SAMPLE}"


class _Skip(Exception):
    """A probe that could not be tried; the message is shown as its detail."""


def _data(body: Any) -> dict[str, Any]:
    data = body.get("data") if isinstance(body, dict) else None
    return data if isinstance(data, dict) else {}


def _items(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in data.get("items") or [] if isinstance(item, dict)]


def _image_key(message: dict[str, Any]) -> str | None:
    """The key of an image message's picture, or None for any other message."""
    if message.get("msg_type") != "image" or not message.get("message_id"):
        return None
    try:
        content = json.loads((message.get("body") or {}).get("content") or "")
    except ValueError:
        return None
    key = content.get("image_key") if isinstance(content, dict) else None
    return str(key) if key else None


def skipped(capability: str, target: str | None, detail: str) -> Probe:
    return Probe(
        capability=capability,
        target=target,
        status="not-probed",
        scope_hint=USER_HINTS[capability],
        detail=detail,
    )


class _Probes:
    """One run of the probes: the two clients, and what earlier probes found for later ones."""

    def __init__(self, user: Any, bot: Any, lark_error: type[Exception]) -> None:
        import httpx

        self.user = user
        self.bot = bot
        self.lark_error = lark_error
        self.failures = (lark_error, httpx.HTTPError)
        self.groups: list[dict[str, Any]] = []
        self.listed = False
        self.messages: list[dict[str, Any]] = []
        self.read_group_label: str | None = None
        self.read_failed = False
        self.found: list[str] = []
        self.searched = False

    def attempt(self, capability: str, target: str | None, call: Callable[[], str]) -> Probe:
        """Run one probe: its detail when Lark answers, or the classified refusal."""
        hint = USER_HINTS[capability]
        try:
            detail = call()
        except _Skip as skip:
            return skipped(capability, target, str(skip))
        except self.failures as exc:
            status, detail = (
                classify(exc) if isinstance(exc, self.lark_error) else ("error", type(exc).__name__)
            )
            return Probe(capability=capability, target=target, status=status, scope_hint=hint, detail=detail)
        return Probe(capability=capability, target=target, status="ok", scope_hint=hint, detail=detail)

    def list_groups(self) -> str:
        token = ""
        for _ in range(GROUP_PAGES):
            params: dict[str, Any] = {"page_size": GROUP_PAGE_SIZE, "sort_type": "ByActiveTimeDesc"}
            if token:
                params["page_token"] = token
            data = _data(self.user.get("/im/v1/chats", params))
            self.groups.extend(group for group in _items(data) if group.get("chat_id"))
            token = str(data.get("page_token") or "")
            if not data.get("has_more") or not token:
                self.listed = True
                return f"{len(self.groups)} groups"
        self.listed = True
        return f"{len(self.groups)} groups, stopped at {GROUP_PAGES * GROUP_PAGE_SIZE}"

    def resolve(self, value: str | None, flag: str) -> tuple[str, str]:
        """(chat id, label) of a group given by chat id or by name, or the most recently active one."""
        if value and value.startswith("oc_"):
            return value, value
        if not self.listed:
            raise _Skip(f"no group to read: the group list failed, pass {flag} <chat id>")
        if value is None:
            if not self.groups:
                raise _Skip("no group to read: the group list is empty")
            matches = self.groups[:1]
        else:
            matches = [g for g in self.groups if str(g.get("name") or "").casefold() == value.casefold()]
        if not matches:
            raise _Skip(f"no group named {value!r}")
        if len(matches) > 1:
            some = ", ".join(f"{g.get('name')} {g['chat_id']}" for g in matches[:5])
            raise _Skip(f"{value!r} matches {len(matches)} groups ({some}); pass the chat id")
        return str(matches[0]["chat_id"]), str(matches[0].get("name") or matches[0]["chat_id"])

    def _last_messages(self, client: Any, chat_id: str) -> list[dict[str, Any]]:
        params = {
            "container_id_type": "chat",
            "container_id": chat_id,
            "sort_type": "ByCreateTimeDesc",
            "page_size": SAMPLE,
        }
        return _items(_data(client.get(MESSAGES, params)))

    def read_group(self, value: str | None) -> Probe:
        capability = "user-read-group"
        try:
            chat_id, label = self.resolve(value, "--group")
        except _Skip as skip:
            return skipped(capability, value, str(skip))

        def call() -> str:
            self.read_failed = True
            self.messages = self._last_messages(self.user, chat_id)
            self.read_failed = False
            self.read_group_label = label
            return f"{len(self.messages)} messages"

        return self.attempt(capability, label, call)

    def search(self, open_id: str) -> Probe:
        def call() -> str:
            body = {"query": "", "at_chatter_ids": [open_id], "chat_type": "group_chat"}
            self.found = [str(item) for item in _data(self.user.post(SEARCH, body)).get("items") or []]
            self.searched = True
            return f"{len(self.found)} message ids"

        return self.attempt("user-search-mentions", open_id, call)

    def _read_ids(self) -> list[str]:
        return [str(m["message_id"]) for m in self.messages if m.get("message_id")]

    def _no_message(self) -> str:
        answered = self.read_group_label is not None or self.searched
        why = (
            "the group and the search gave none"
            if answered
            else "reading the group and the search both failed"
        )
        return f"no message to use: {why}"

    def read_message(self) -> Probe:
        """One message by its id, preferring one the mention search found: it may sit in any group."""
        capability = "user-read-message"
        ids = self.found + self._read_ids()
        if not ids:
            return skipped(capability, None, self._no_message())

        def call() -> str:
            path = f"{MESSAGES}/{quote(ids[0], safe='')}"
            items = _items(_data(self.user.get(path)))
            if not items:
                raise self.lark_error(f"GET {path}: no message in the answer")
            return f"{len(items)} message with {', '.join(f for f in MESSAGE_FIELDS if items[0].get(f))}"

        return self.attempt(capability, ids[0], call)

    def reactions(self) -> Probe:
        capability = "user-reactions"
        ids = self._read_ids() + self.found
        if not ids:
            return skipped(capability, None, self._no_message())

        def call() -> str:
            path = f"{MESSAGES}/{quote(ids[0], safe='')}/reactions"
            return f"{len(_items(_data(self.user.get(path, {'page_size': SAMPLE}))))} reactions"

        return self.attempt(capability, ids[0], call)

    def thread(self) -> Probe:
        capability = "user-thread"
        if self.read_group_label is None:
            why = "reading the group failed" if self.read_failed else "no group was read"
            return skipped(capability, None, f"no thread to open: {why}")
        thread_id = next((str(m["thread_id"]) for m in self.messages if m.get("thread_id")), None)
        if thread_id is None:
            return skipped(
                capability,
                None,
                f"no thread among the last {len(self.messages)} messages of {self.read_group_label}; "
                "pass --group <one with a thread>",
            )

        def call() -> str:
            params = {"container_id_type": "thread", "container_id": thread_id, "page_size": SAMPLE}
            return f"{len(_items(_data(self.user.get(MESSAGES, params))))} messages in the thread"

        return self.attempt(capability, thread_id, call)

    def members(self, value: str | None) -> Probe:
        """The member list of the group that was read, which is where lark-inbox finds a sender's name."""
        capability = "user-members"
        try:
            chat_id, label = self.resolve(value, "--group")
        except _Skip as skip:
            return skipped(capability, value, str(skip))

        def call() -> str:
            path = f"/im/v1/chats/{quote(chat_id, safe='')}/members"
            params = {"member_id_type": "open_id", "page_size": SAMPLE}
            return f"{len(_items(_data(self.user.get(path, params))))} members"

        return self.attempt(capability, label, call)

    def download(self, value: str | None) -> Probe:
        capability = "bot-file-download"
        if value is None:
            return skipped(capability, None, "pass --private-group <name or chat id>")
        try:
            chat_id, label = self.resolve(value, "--private-group")
        except _Skip as skip:
            return skipped(capability, value, str(skip))

        def call() -> str:
            messages, lister = self._private_messages(chat_id)
            image = next(((m, key) for m in messages if (key := _image_key(m))), None)
            if image is None:
                raise _Skip(
                    f"no image among the last {len(messages)} messages of the private group; "
                    "forward a screenshot there and rerun"
                )
            message_id, key = quote(str(image[0]["message_id"]), safe=""), quote(image[1], safe="")
            content = self.bot.download(f"{MESSAGES}/{message_id}/resources/{key}?type=image")[0]
            return f"{len(content)} bytes (image), listed as {lister}"

        return self.attempt(capability, label, call)

    def _private_messages(self, chat_id: str) -> tuple[list[dict[str, Any]], str]:
        """The private group's last messages and who listed them: the owner, else the personal bot.

        The download is the personal bot's either way; a bot needs a sensitive permission to list a group.
        """
        try:
            return self._last_messages(self.user, chat_id), "the owner"
        except self.failures:
            # Not silent: the probe's detail then says the personal bot listed, or carries its refusal.
            try:
                return self._last_messages(self.bot, chat_id), "the personal bot"
            except self.lark_error as exc:
                raise self.lark_error(f"listing the private group as the personal bot: {exc}") from exc


def run(
    user: Any, bot: Any, lark_error: type[Exception], owner: Any, group: str | None, private_group: str | None
) -> list[Probe]:
    """The eight probes in order: seven as the owner, then one image download as the personal bot."""
    probes = _Probes(user, bot, lark_error)
    return [
        probes.attempt("user-groups", owner.name, probes.list_groups),
        probes.read_group(group),
        probes.search(owner.open_id),
        probes.read_message(),
        probes.reactions(),
        probes.thread(),
        probes.members(group),
        probes.download(private_group),
    ]


def unprobed(detail: str) -> list[Probe]:
    """Every user probe as not-probed, for a run whose bot credentials were refused."""
    return [skipped(capability, None, detail) for capability in USER_CAPABILITIES]
