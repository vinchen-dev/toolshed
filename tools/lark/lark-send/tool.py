"""Post a message to a chat on the send list, as the personal bot.

The send list in ~/.config/shed/lark.toml names the only chats that may be posted to; with nothing on it,
nothing is sent. A destination is given by its name on the list and never by a chat id. The message is
rich text with one text element whose text is escaped, so it shows as typed and cannot tag anyone.
"""

from __future__ import annotations

import html
import importlib
import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext, ToolError
from shed.registry import load_tool_module

from . import settings

TEXT_CAP = 4000
TITLE_CAP = 100
PLAIN_CAP = 1500
BLOCK_CAP = 12000
"""A code block may hold a log, so it gets more room than the other parts."""
NOTE_CAP = 200
PART_KINDS = (
    'A card part is "text: …", "plain: …", "quote: …", "block: …", "note: …", "rule", '
    '"button: words | https://…" or "table: {…}"'
)
BUTTON = 'A card button is "button: words | https://…": it needs words and an https link'
TABLE = (
    'A card table is "table: " and then JSON: {"columns": [{"title": "…", "kind": "text", "link" or '
    '"tag", "width": "auto", "120px" or "40%", "color" of its tags: "blue", "green", "orange" or "red"}], '
    '"rows": [[one cell per column, a link cell as "words | https://…"]]}'
)
TABLE_CAP = 5
"""Lark shows at most five tables in one card."""
TABLE_PAGE = 10
"""The rows a table shows at once; Lark pages through the rest."""
CELL_CAP = 200
TAG_CAP = 40
# A link column is Lark markdown, so its words go by number as a card's body does.
TABLE_KINDS = {"text": "text", "link": "markdown", "tag": "options"}
TAG_COLORS = ("blue", "green", "orange", "red")
_WIDTH_RE = re.compile(r"auto|(?:100|[1-9]\d?)%|(?:[89]\d|[1-5]\d\d|600)px")
_HTTPS_RE = re.compile(r"https://[^\s<>\"'\[\]]+")
# In a card's body Lark reads tags, links and code marks; each is swapped for a look-alike that it does not.
_HARMLESS = str.maketrans({"<": "(", ">": ")", "[": "(", "]": ")", "`": "'", "~": "-", "\\": "/"})
_BY_NUMBER = {ord(mark): f"&#{ord(mark)};" for mark in "&<>[]*_`~\\#|"}
SEND_PATH = "/im/v1/messages?receive_id_type=chat_id"
_MESSAGE_ID_RE = re.compile(r"om_[A-Za-z0-9_]+")
SEND_PERMISSION = "im:message:send_as_bot"
PAGE = 'the dashboard\'s "Lark messages" page'


class Input(BaseModel):
    text: str = Field(description="The message text. It is sent as plain characters and cannot tag anyone")
    title: str | None = Field(None, description="Optional title shown above the text")
    to: str | None = Field(
        None, description="Name of a chat on the send list (default: the list's default chat)"
    )
    card: bool = Field(
        False,
        description="Send a card instead of a plain message: the title is its header and the text its body, "
        "where **double asterisks** make bold and nothing else is markup",
    )
    part: list[str] = Field(
        default_factory=list,
        description="With --card: what follows the body, in the order given. Each is `text: …` (bold marks "
        "work), `plain: …` (shown exactly as typed), `quote: …` (a quoted passage, as typed), `block: …` "
        "(a code block), `note: …` (small and grey), `rule` (a dividing line), `button: words | https://…` "
        "or `table: {…}` (a table given as JSON; a wrong one is refused with the form it takes)",
    )
    update: str | None = Field(
        None,
        description="With --card: the id of a card the personal bot sent earlier. That card is replaced in "
        "place and no new message is posted",
    )
    dry_run: bool = Field(False, description="Show what would be sent and where, without sending")
    env_file: str | None = Field(
        None,
        description="Env file holding the personal bot's LARK_APP_ID and LARK_APP_SECRET "
        "(default ~/.config/lark-personal.env)",
    )


class SendResult(BaseModel):
    sent: bool
    to: str
    chat_id: str
    message_id: str | None = None
    characters: int
    cut: int = 0
    dry_run: bool = False
    card: bool = False
    updated: bool = False
    """True when an earlier card was replaced in place instead of a new message being posted."""
    title: str = ""
    text: str


def login_module() -> Any:
    """The lark-login tool module: the personal bot's env file and its credential reader."""
    return load_tool_module("lark-login")


def client_module() -> Any:
    return importlib.import_module(f"{load_tool_module('lark-approval').__package__}.lark_client")


def make_client(app_id: str, app_secret: str) -> Any:
    return load_tool_module("lark-approval").make_client(app_id, app_secret)


def destination(send: settings.SendList, to: str | None) -> settings.SendChat:
    """The one chat this message goes to: a name on the send list, or the list's default."""
    if not send.chats:
        raise ToolError(f"Nothing is configured to send to, so Lark is read-only. Allow a chat on {PAGE}")
    names = ", ".join(chat.name for chat in send.chats)
    if to is None:
        chosen = [chat for chat in send.chats if chat.name == send.default]
        if not chosen:
            raise ToolError(
                f"No default send chat is set. Pass --to with one of: {names}, or pick a default on {PAGE}"
            )
        return chosen[0]
    matches = [chat for chat in send.chats if chat.name.casefold() == to.casefold()]
    if len(matches) != 1:
        raise ToolError(f'"{to}" is not on the send list, so nothing was sent. The send list has: {names}')
    return matches[0]


def default_chat() -> settings.SendChat:
    """The chat a message without a destination goes to, refused as a send would be when there is none."""
    return destination(settings.send_list(settings.load()), None)


def prepared(text: str) -> tuple[str, int, int]:
    """(text to send, characters kept, characters cut) once the text is trimmed and capped."""
    text = text.strip()
    if not text:
        raise ToolError("Nothing to send: the text is empty")
    cut = max(len(text) - TEXT_CAP, 0)
    if cut:
        return f"{text[:TEXT_CAP]}\n[cut: {cut} more characters]", TEXT_CAP, cut
    return text, len(text), 0


def _cut(text: str, cap: int) -> str:
    text = text.strip()
    return text if len(text) <= cap else text[: cap - 1] + "…"


def bold_only(text: str) -> str:
    """The text as a card's body, where `**pairs**` make bold and nothing else is markup."""
    parts = [part.replace("*", "") for part in text.translate(_HARMLESS).split("**")]
    if len(parts) % 2 == 0:  # a mark without its pair makes nothing bold
        return "".join(parts)
    marked = (f"**{part.strip()}**" if at % 2 and part.strip() else part for at, part in enumerate(parts))
    return "".join(marked)


def _column(at: int, spec: Any) -> tuple[dict[str, Any], str, str]:
    """One column in Lark's form, with its kind and its tags' colour, from a table part's JSON."""
    if not isinstance(spec, dict):
        raise ToolError(TABLE)
    title, kind = spec.get("title"), spec.get("kind", "text")
    width, color = spec.get("width", "auto"), spec.get("color", "blue")
    if not isinstance(title, str) or kind not in TABLE_KINDS or color not in TAG_COLORS:
        raise ToolError(TABLE)
    if not isinstance(width, str) or not _WIDTH_RE.fullmatch(width):
        raise ToolError(TABLE)
    shape = {"name": f"c{at}", "display_name": _cut(title, NOTE_CAP), "data_type": TABLE_KINDS[kind]}
    return {**shape, "width": width, "vertical_align": "top"}, kind, color


def _cell(kind: str, color: str, value: str) -> Any:
    """One cell: text as typed, a link from `words | https://…` (else the cell as typed) or one tag."""
    if kind == "tag":
        return [{"text": _cut(value, TAG_CAP), "color": color}] if value.strip() else []
    if kind == "text":
        return _cut(value, CELL_CAP)
    words, _, url = (piece.strip() for piece in value.rpartition(" | "))
    if words and _HTTPS_RE.fullmatch(url):
        label = _cut(words, CELL_CAP).translate(_BY_NUMBER)
        return f"[{label}]({url.replace('(', '%28').replace(')', '%29')})"
    return _cut(value, CELL_CAP).translate(_BY_NUMBER)


def _table(content: str) -> dict[str, Any]:
    """A table from its JSON form, with rows that grow to fit their cells."""
    try:
        spec = json.loads(content)
    except ValueError as exc:
        raise ToolError(TABLE) from exc
    columns = spec.get("columns") if isinstance(spec, dict) else None
    rows = spec.get("rows") if isinstance(spec, dict) else None
    if not isinstance(columns, list) or not columns or not isinstance(rows, list) or not rows:
        raise ToolError(TABLE)
    shaped = [_column(at, one) for at, one in enumerate(columns)]
    filled: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, list) or len(row) != len(shaped) or not all(isinstance(c, str) for c in row):
            raise ToolError(TABLE)
        cells = zip(shaped, row, strict=True)
        filled.append({column["name"]: _cell(kind, color, cell) for (column, kind, color), cell in cells})
    return {
        "tag": "table",
        "page_size": min(len(filled), TABLE_PAGE),
        "row_height": "auto",
        "header_style": {"background_style": "grey", "bold": True},
        "columns": [column for column, _, _ in shaped],
        "rows": filled,
    }


def _part(spec: str) -> dict[str, Any]:
    """One part of a card from its `kind: content` form; only a `text` part is read for bold."""
    kind, _, content = (piece.strip() for piece in spec.partition(":"))
    if kind == "rule" and not content:
        return {"tag": "hr"}
    if kind == "text" and content:
        return {"tag": "markdown", "content": bold_only(content)}
    if kind == "plain" and content:
        return {"tag": "div", "text": {"tag": "plain_text", "content": _cut(content, PLAIN_CAP)}}
    if kind == "quote" and content:
        # Each character that Lark's markdown would read is sent by its number, so the passage shows as typed.
        typed = _cut(content, PLAIN_CAP).translate(_BY_NUMBER)
        return {"tag": "markdown", "content": "\n".join(f"> {line}" for line in typed.splitlines())}
    if kind == "block" and content:
        # Inside a code block nothing is read as markup; three backticks would end it, so they are swapped.
        fenced = _cut(content, BLOCK_CAP).replace("```", "'''")
        return {"tag": "markdown", "content": f"```\n{fenced}\n```"}
    if kind == "note" and content:
        small = {"tag": "plain_text", "content": _cut(content, NOTE_CAP), "text_size": "notation"}
        return {"tag": "div", "text": {**small, "text_color": "grey"}}
    if kind == "button":
        words, _, url = (piece.strip() for piece in content.rpartition(" | "))
        if not words or not url.startswith("https://"):
            raise ToolError(BUTTON)
        label = {"tag": "plain_text", "content": words}
        opens = [{"type": "open_url", "default_url": url}]
        return {"tag": "button", "type": "default", "text": label, "behaviors": opens}
    if kind == "table" and content:
        return _table(content)
    raise ToolError(f'{PART_KINDS}, not "{spec}"')


def card(parts: list[str], title: str, text: str) -> str:
    """The card in Lark's 2.0 form, which has the quoted passage: the text as its body, then each part."""
    if sum(spec.partition(":")[0].strip() == "table" for spec in parts) > TABLE_CAP:
        raise ToolError(f"A card holds at most {TABLE_CAP} tables")
    head = {"header": {"template": "blue", "title": {"tag": "plain_text", "content": title}}} if title else {}
    elements = [{"tag": "markdown", "content": bold_only(text)}, *(_part(spec) for spec in parts)]
    whole = {"schema": "2.0", "config": {"update_multi": True}, **head, "body": {"elements": elements}}
    return json.dumps(whole, ensure_ascii=False)


def rich_text(title: str, text: str) -> str:
    """One rich-text message of a single text element."""
    # Lark turns `<at ...>` inside a text element into a real mention (seen live, 2026-12-01).
    # Escaped text with un_escape is stored and shown as the characters typed, and tags nobody.
    element = {"tag": "text", "text": html.escape(text, quote=False), "un_escape": True}
    return json.dumps({"en_us": {"title": title, "content": [[element]]}}, ensure_ascii=False)


def run(params: Input, ctx: ToolContext) -> SendResult:
    if params.part and not params.card:
        raise ToolError("--part belongs to a card: add --card")
    if params.update and not params.card:
        raise ToolError("--update replaces a card: add --card")
    if params.update and not _MESSAGE_ID_RE.fullmatch(params.update):
        raise ToolError(
            f"--update takes the id of a message the personal bot sent (om_…), not '{params.update}'"
        )
    chat = destination(settings.send_list(settings.load()), params.to)
    text, characters, cut = prepared(params.text)
    title = (params.title or "").strip()[:TITLE_CAP]
    # A card is built before anything is sent, so a part that is not understood stops the run here.
    content = card(params.part, title, text) if params.card else rich_text(title, text)
    result = SendResult(
        sent=False,
        to=chat.name,
        chat_id=chat.chat_id,
        characters=characters,
        cut=cut,
        dry_run=params.dry_run,
        card=params.card,
        title=title,
        text=text,
    )
    if params.dry_run:
        return result
    env_file = ctx.cwd / Path(params.env_file).expanduser() if params.env_file else login_module().ENV_FILE
    creds = login_module().credentials(env_file)
    if params.update:
        replace(creds, chat, params.update, content)
        result.message_id, result.updated = params.update, True
    else:
        result.message_id = post(creds, chat, "interactive" if params.card else "post", content)
    result.sent = True
    ctx.log(f"# {'replaced a card in' if params.update else 'sent to'} {chat.name}")
    return result


def replace(creds: dict[str, str], chat: settings.SendChat, message_id: str, content: str) -> None:
    """Replace a card the personal bot sent; Lark lets an app change only a card of its own."""
    import httpx

    client = make_client(creds["LARK_APP_ID"], creds["LARK_APP_SECRET"])
    try:
        client.patch(f"/im/v1/messages/{message_id}", {"content": content})
    except client_module().LarkError as exc:
        _, detail = load_tool_module("lark-app-access").classify(exc)
        raise ToolError(f"Lark refused to replace the card in {chat.name} ({detail})") from exc
    except httpx.HTTPError as exc:
        raise ToolError(
            f"Cannot reach Lark to replace the card ({type(exc).__name__}); it may or may not have changed"
        ) from exc
    finally:
        client.close()


def post(creds: dict[str, str], chat: settings.SendChat, kind: str, content: str) -> str | None:
    """Send one message of the given kind; the id Lark gave it, when it gave one."""
    import httpx

    body = {"receive_id": chat.chat_id, "msg_type": kind, "content": content}
    client = make_client(creds["LARK_APP_ID"], creds["LARK_APP_SECRET"])
    try:
        answer = client.post(SEND_PATH, body)
    except client_module().LarkError as exc:
        status, detail = load_tool_module("lark-app-access").classify(exc)
        hint = f"; enable {SEND_PERMISSION} on the personal bot and publish a version"
        raise ToolError(
            f"Lark refused the message to {chat.name} ({detail}){hint if status == 'scope-missing' else ''}"
        ) from exc
    except httpx.HTTPError as exc:
        raise ToolError(
            f"Cannot reach Lark to send the message ({type(exc).__name__}); "
            "it may or may not have been delivered"
        ) from exc
    finally:
        client.close()
    data = answer.get("data") if isinstance(answer, dict) else None
    return str(data["message_id"]) if isinstance(data, dict) and data.get("message_id") else None


def render(result: SendResult) -> str:
    if result.dry_run:
        would = f"Would send {result.characters} characters to {result.to}"
        title = f"Title: {result.title}\n" if result.title else ""
        return f"Dry run, nothing sent. {would}:\n{title}{result.text}\n"
    cut = f" {result.cut} more were cut." if result.cut else ""
    did = "Replaced the card in" if result.updated else "Sent to"
    return f"{did} {result.to}: {result.characters} characters.{cut}\n"


TOOL = Tool(
    name="lark-send",
    description=(
        "Post a text message, with an optional title, to the owner's Lark as the personal bot. It can only "
        "reach a chat on the send list the owner keeps on the dashboard's Lark messages page: with no --to "
        "it posts to the list's default chat, and a chat id, a person or any chat not on the list is "
        "refused. Use it to tell the owner something, for example that a long task has finished. It never "
        "tags anyone."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        'shed lark-send --text "The nightly import finished: 12,430 rows, no errors"',
        'shed lark-send --title "Build failed" --text "pms-qat #2368 failed on finance-ai" --dry-run',
        'shed lark-send --to "Team Alpha" --text "Deployed release-2.0.12 to QAT"',
    ),
    version="0.4.0",
)
