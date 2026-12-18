"""The dashboard's Lark messages page, whose own tab is the send list: the chats the personal bot posts to.

It offers only the chats the personal bot is already in, so a chat is allowed by picking it and never by
typing an id. Lark is asked for those chats when Refresh is pressed, never by the page itself. The
dashboard serves a tool's page to the machine it runs on and to nothing else. It writes the page's h1 from
TITLE and SUBTITLE, and its tabs: the Lark tools whose pages set TAB_OF to this tool, then this one's.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import Any

from shed import ToolError
from shed.lib.manila import format_manila
from shed.ui import esc, pill

from . import settings
from .tool import client_module, login_module

TITLE = "Lark messages"
ICON = "message-square"
TAB = "Send list"
SUBTITLE = "what the personal bot posts, and what you are tracking"
ROUTE = "/page/lark-send"
LIST_PAGES = 5
PAGE_SIZE = 100
TIMEOUT_S = 10.0
INTRO = "The personal bot posts only to the chats on this list. With none listed, nothing is sent."
HINT = "To allow another chat, add the personal bot to it in Lark, then press Refresh."
NOT_ASKED = "Not asked yet. Press Refresh to ask Lark which chats the personal bot is in."
REFRESH = (
    f'<form method="post" action="{ROUTE}" style="display:inline">'
    '<input type="hidden" name="action" value="refresh"><button type="submit">Refresh</button></form>'
)

Chats = list[settings.SendChat]
# What Lark last answered: (when it was asked, the chats, whether the listing was cut short). One entry.
_fetched: list[tuple[float, Chats, bool]] = []


def now() -> float:
    """The wall clock, as a seam for tests: the page says when Lark was last asked."""
    return time.time()


def make_client(app_id: str, app_secret: str) -> Any:
    return client_module().LarkClient(app_id, app_secret, timeout_s=TIMEOUT_S)


def forget_listing() -> None:
    _fetched.clear()


def _list(client: Any) -> tuple[Chats, bool]:
    """The chats the personal bot is a member of, a few pages at most, and whether more were left unread."""
    chats: Chats = []
    token = ""
    for _ in range(LIST_PAGES):
        params: dict[str, Any] = {"page_size": PAGE_SIZE}
        if token:
            params["page_token"] = token
        body = client.get("/im/v1/chats", params)
        data = body.get("data") if isinstance(body, dict) else None
        data = data if isinstance(data, dict) else {}
        for item in data.get("items") or []:
            if isinstance(item, dict) and item.get("chat_id"):
                chat_id = str(item["chat_id"])
                name = str(item.get("name") or "").strip() or f"Unnamed chat {chat_id[-6:]}"
                chats.append(settings.SendChat(name=name, chat_id=chat_id))
        token = str(data.get("page_token") or "")
        if not data.get("has_more") or not token:
            return chats, False
    return chats, True


def ask_lark() -> tuple[Chats, bool]:
    """Ask Lark which chats the personal bot is in, and keep the answer for the page to show."""
    import httpx

    try:
        creds = login_module().credentials(login_module().ENV_FILE)
        client = make_client(creds["LARK_APP_ID"], creds["LARK_APP_SECRET"])
        try:
            chats, more = _list(client)
        finally:
            client.close()
    except (ToolError, client_module().LarkError) as exc:
        raise ToolError(f"Could not ask Lark which chats the personal bot is in: {exc}") from exc
    except httpx.HTTPError as exc:
        why = type(exc).__name__
        raise ToolError(f"Could not ask Lark which chats the personal bot is in: {why}") from exc
    _fetched[:] = [(now(), chats, more)]
    return chats, more


def _button(action: str, chat_id: str, label: str, *, primary: bool = False) -> str:
    css = ' class="primary"' if primary else ""
    return (
        f'<form method="post" action="{ROUTE}" style="display:inline">'
        f'<input type="hidden" name="action" value="{esc(action)}">'
        f'<input type="hidden" name="chat_id" value="{esc(chat_id)}">'
        f'<button{css} type="submit">{esc(label)}</button></form> '
    )


def _table(head: tuple[str, ...], rows: list[str]) -> str:
    titles = "".join(f"<th>{esc(title)}</th>" for title in head)
    return f'<div class="scroll"><table class="data"><tr>{titles}</tr>{"".join(rows)}</table></div>'


def _send_table(send: settings.SendList) -> str:
    if not send.chats:
        return '<div class="empty"><p>No chat is on the send list, so nothing can be sent.</p></div>'
    rows = []
    for chat in send.chats:
        is_default = chat.name == send.default
        mark = pill("ok", "default") if is_default else ""
        actions = "" if is_default else _button("default", chat.chat_id, "Make default")
        actions += _button("remove", chat.chat_id, "Remove")
        rows.append(
            f"<tr><td><b>{esc(chat.name)}</b> {mark}</td><td><code>{esc(chat.chat_id)}</code></td>"
            f"<td>{actions}</td></tr>"
        )
    return _table(("chat", "chat id", "actions"), rows)


def _bot_table(chats: Chats, send: settings.SendList, more: bool) -> str:
    if not chats:
        return '<div class="empty"><p>The personal bot is not in any chat yet.</p></div>'
    listed = {chat.chat_id for chat in send.chats}
    rows = []
    for chat in chats:
        action = (
            '<span class="muted">on the send list</span>'
            if chat.chat_id in listed
            else _button("allow", chat.chat_id, "Allow sending", primary=True)
        )
        rows.append(
            f"<tr><td>{esc(chat.name)}</td><td><code>{esc(chat.chat_id)}</code></td><td>{action}</td></tr>"
        )
    note = f'<p class="muted">Showing the first {LIST_PAGES * PAGE_SIZE} chats.</p>' if more else ""
    return _table(("chat", "chat id", "sending"), rows) + note


def page(query: Mapping[str, str]) -> str:
    """The send list, then the chats Lark last reported the personal bot in, with a button to allow each."""
    send = settings.send_list(settings.load())
    parts = [
        f'<p class="summary">{esc(INTRO)}</p>',
        "<h2>Send list</h2>",
        _send_table(send),
        "<h2>Chats the personal bot is in</h2>",
    ]
    if _fetched:
        asked, chats, more = _fetched[0]
        when = f"Asked Lark at {format_manila(asked)} (Manila time)."
        parts.append(f'<div class="meta">{REFRESH}<span>{esc(when)}</span></div>')
        parts.append(_bot_table(chats, send, more))
    else:
        parts.append(f'<div class="meta">{REFRESH}<span>{esc(NOT_ASKED)}</span></div>')
    parts.append(f'<p class="muted">{esc(HINT)}</p>')
    return "\n".join(parts)


def _refresh() -> str:
    """Fetch the personal bot's chats from Lark, which only happens when the owner asks for it."""
    chats, more = ask_lark()
    count = {0: "no chats", 1: "1 chat"}.get(len(chats), f"{len(chats)} chats")
    cut = f" (only the first {LIST_PAGES * PAGE_SIZE} were read)" if more else ""
    return f"Lark says the personal bot is in {count}{cut}"


def _listed(send: settings.SendList, chat_id: str) -> settings.SendChat:
    for chat in send.chats:
        if chat.chat_id == chat_id:
            return chat
    raise ToolError("That chat is not on the send list; nothing was changed")


def _allow(send: settings.SendList, chat_id: str) -> tuple[str, settings.SendList | None]:
    """Add a chat, but only one Lark says the personal bot is in right now."""
    chosen = next((chat for chat in ask_lark()[0] if chat.chat_id == chat_id), None)
    if chosen is None:
        raise ToolError("That chat is not one the personal bot is in, so it was not added")
    if any(chat.chat_id == chat_id for chat in send.chats):
        return f'"{chosen.name}" is already on the send list', None
    if any(chat.name.casefold() == chosen.name.casefold() for chat in send.chats):
        raise ToolError(
            f'A chat named "{chosen.name}" is already on the send list; rename one of them in Lark first'
        )
    first = not send.chats
    default = chosen.name if first else send.default
    notice = f'"{chosen.name}" can now be sent to' + (" and is the default" if first else "")
    return notice, settings.SendList(default=default, chats=[*send.chats, chosen])


def _remove(send: settings.SendList, chat_id: str) -> tuple[str, settings.SendList | None]:
    """Take a chat off the list; a removed default is not replaced, so a send never moves by itself."""
    gone = _listed(send, chat_id)
    was_default = gone.name == send.default
    left = [chat for chat in send.chats if chat.chat_id != chat_id]
    notice = f'"{gone.name}" was removed from the send list'
    if was_default:
        notice += ". No default is set now, so lark-send needs --to"
    return notice, settings.SendList(default=None if was_default else send.default, chats=left)


def _default(send: settings.SendList, chat_id: str) -> tuple[str, settings.SendList | None]:
    chosen = _listed(send, chat_id)
    return f'"{chosen.name}" is now the default', settings.SendList(default=chosen.name, chats=send.chats)


Action = Callable[[settings.SendList, str], tuple[str, settings.SendList | None]]
ACTIONS: dict[str, Action] = {"allow": _allow, "remove": _remove, "default": _default}


def submit(form: Mapping[str, str]) -> str:
    """Apply one button press to the send list and say what happened."""
    if form.get("action") == "refresh":
        return _refresh()
    chat_id = form.get("chat_id", "").strip()
    action = ACTIONS.get(form.get("action", ""))
    if action is None or not chat_id:
        raise ToolError("Unknown request; nothing was changed")
    document = settings.load()
    notice, changed = action(settings.send_list(document), chat_id)
    if changed is not None:
        settings.save(settings.with_send_list(document, changed))
    return notice
