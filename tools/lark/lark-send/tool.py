"""Post a message to a chat on the send list, as the personal bot.

The send list in ~/.config/shed/lark.toml names the only chats that may be posted to; with nothing on it,
nothing is sent. A destination is given by its name on the list and never by a chat id. The message is
rich text with one text element whose text is escaped, so it shows as typed and cannot tag anyone.
"""

from __future__ import annotations

import html
import importlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from shed import Tool, ToolContext, ToolError
from shed.registry import load_tool_module

from . import settings

TEXT_CAP = 4000
TITLE_CAP = 100
SEND_PATH = "/im/v1/messages?receive_id_type=chat_id"
SEND_PERMISSION = "im:message:send_as_bot"
PAGE = 'the dashboard\'s "Lark sending" page'


class Input(BaseModel):
    text: str = Field(description="The message text. It is sent as plain characters and cannot tag anyone")
    title: str | None = Field(None, description="Optional title shown above the text")
    to: str | None = Field(
        None, description="Name of a chat on the send list (default: the list's default chat)"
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


def run(params: Input, ctx: ToolContext) -> SendResult:
    chat = destination(settings.send_list(settings.load()), params.to)
    text, characters, cut = prepared(params.text)
    result = SendResult(
        sent=False,
        to=chat.name,
        chat_id=chat.chat_id,
        characters=characters,
        cut=cut,
        dry_run=params.dry_run,
        title=(params.title or "").strip()[:TITLE_CAP],
        text=text,
    )
    if params.dry_run:
        return result
    env_file = ctx.cwd / Path(params.env_file).expanduser() if params.env_file else login_module().ENV_FILE
    creds = login_module().credentials(env_file)
    result.message_id = post(creds, chat, result.title, text)
    result.sent = True
    ctx.log(f"# sent to {chat.name}")
    return result


def post(creds: dict[str, str], chat: settings.SendChat, title: str, text: str) -> str | None:
    """Send one rich-text message of a single text element; the id Lark gave it, when it gave one."""
    import httpx

    # Lark turns `<at ...>` inside a text element into a real mention (seen live, 2026-12-01).
    # Escaped text with un_escape is stored and shown as the characters typed, and tags nobody.
    element = {"tag": "text", "text": html.escape(text, quote=False), "un_escape": True}
    content = {"en_us": {"title": title, "content": [[element]]}}
    body = {
        "receive_id": chat.chat_id,
        "msg_type": "post",
        "content": json.dumps(content, ensure_ascii=False),
    }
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
    return f"Sent to {result.to}: {result.characters} characters.{cut}\n"


TOOL = Tool(
    name="lark-send",
    description=(
        "Post a text message, with an optional title, to the owner's Lark as the personal bot. It can only "
        "reach a chat on the send list the owner keeps on the dashboard's Lark sending page: with no --to it "
        "posts to the list's default chat, and a chat id, a person or any chat not on the list is refused. "
        "Use it to tell the owner something, for example that a long task has finished. It never tags anyone."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        'shed lark-send --text "The nightly import finished: 12,430 rows, no errors"',
        'shed lark-send --title "Build failed" --text "pms-qat #2368 failed on finance-ai" --dry-run',
        'shed lark-send --to "Team Alpha" --text "Deployed release-2.0.12 to QAT"',
    ),
    version="0.1.0",
)
