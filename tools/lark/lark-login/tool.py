"""Sign the owner in to Lark through their own browser and report the saved sign-in.

An authorization-code sign-in with PKCE: the browser is sent to Lark, Lark redirects to a listener on
localhost, and the code is exchanged for tokens. The session is written owner-only to
~/.config/lark-session.json and renews itself when a Lark tool finds the access token expired.
`--status` reads that file and never calls Lark.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import webbrowser
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlencode

from pydantic import BaseModel, Field

from shed import Tool, ToolContext, ToolError
from shed.lib.env import load_env_file
from shed.lib.manila import format_manila

from . import session as sessions
from .callback import receive

ENV_FILE = Path.home() / ".config" / "lark-personal.env"
AUTHORIZE_URL = "https://accounts.larksuite.com/open-apis/authen/v1/authorize"
CALLBACK_PORT = 8766
# What the probes in lark-app-access use, and the private messages lark-inbox reads; asking for one the
# personal bot lacks fails the sign-in. im:chat.members:read is where lark-inbox finds a sender's name.
USER_SCOPES = (
    "offline_access",
    "im:chat:read",
    "im:message:readonly",
    "im:message.group_msg:get_as_user",
    "im:message.p2p_msg:get_as_user",
    "im:message.reactions:read",
    "search:message",
    "im:chat.members:read",
)
AGAIN = "run `shed lark-login` again"
State = Literal["none", "live", "renewable", "ended"]


class Input(BaseModel):
    status: bool = Field(False, description="Report who is signed in and until when, without calling Lark")
    scopes: list[str] | None = Field(
        None,
        description="Permissions to ask for instead of the built-in list; repeat the flag for several. "
        "Leave one out when the personal bot does not have it enabled",
    )
    timeout: int = Field(300, ge=30, le=1800, description="Seconds to wait for the sign-in in the browser")
    env_file: str | None = Field(
        None,
        description="Env file holding the personal bot's LARK_APP_ID and LARK_APP_SECRET "
        "(default ~/.config/lark-personal.env)",
    )


class LoginResult(BaseModel):
    state: State
    name: str | None = None
    open_id: str | None = None
    access_until: str | None = None
    renewable_until: str | None = None
    scopes: list[str] = []
    renews: bool = False
    note: str = ""


class SignedIn(LoginResult):
    """The result of a sign-in just made: the same fields, rendered as a confirmation."""


def open_browser(url: str) -> None:
    """Open the owner's default browser; a seam for tests."""
    webbrowser.open(url)


def make_user_client(app_id: str, app_secret: str, token: str | None = None) -> Any:
    return sessions.user_client(app_id, app_secret, token)


def credentials(env_file: Path) -> dict[str, str]:
    """The personal bot's app id and secret, read from its file and never through the process environment.

    Every Lark tool in one MCP or scheduler process shares os.environ, where the first env file loaded wins.
    """
    values: dict[str, str] = {}
    load_env_file(env_file, values)
    if not values.get("LARK_APP_ID") or not values.get("LARK_APP_SECRET"):
        raise ToolError(
            f"Missing LARK_APP_ID or LARK_APP_SECRET in {env_file}; "
            "put the personal bot's app id and secret there"
        )
    return values


def callback_port() -> int:
    raw = os.environ.get("SHED_LARK_LOGIN_PORT")
    if raw is None:
        return CALLBACK_PORT
    if not raw.isdigit() or not 0 < int(raw) < 65536:
        raise ToolError(f"SHED_LARK_LOGIN_PORT must be a port number, got {raw!r}")
    return int(raw)


def describe(saved: sessions.Session | None) -> LoginResult:
    """What a saved session says about itself, with no call to Lark and no token."""
    if saved is None:
        return LoginResult(state="none")
    renews = sessions.can_renew(saved)
    state: State = "live" if sessions.access_live(saved) else "renewable" if renews else "ended"
    return LoginResult(
        state=state,
        name=saved.name,
        open_id=saved.open_id,
        access_until=format_manila(saved.access_expires_at),
        renewable_until=format_manila(saved.refresh_expires_at) if renews else None,
        scopes=saved.scopes,
        renews=renews,
    )


def _code(answer: dict[str, str] | None, state: str, timeout: int, port: int) -> str:
    """The code in Lark's redirect, once the answer is known to belong to this run."""
    if answer is None:
        raise ToolError(
            f"No Lark sign-in arrived within {timeout}s. If Lark showed error 20029, add "
            f"http://localhost:{port}/callback to the personal bot's redirect URLs; if 20027, enable the "
            f"permission it names or pass --scopes. Then {AGAIN}"
        )
    if not hmac.compare_digest(answer.get("state", "").encode(), state.encode()):
        raise ToolError(
            "The Lark sign-in answer did not belong to this run (state mismatch) and nothing was saved; "
            + AGAIN
        )
    reason = answer.get("error") or ("" if answer.get("code") else "no code in the answer")
    if reason:
        raise ToolError(f"Lark did not grant the sign-in ({reason[:80]}); {AGAIN}")
    return answer["code"]


def _grant(creds: dict[str, str], code: str, redirect: str, verifier: str) -> dict[str, Any]:
    try:
        return sessions.exchange(
            {
                "grant_type": "authorization_code",
                "client_id": creds["LARK_APP_ID"],
                "client_secret": creds["LARK_APP_SECRET"],
                "code": code,
                "redirect_uri": redirect,
                "code_verifier": verifier,
            }
        )
    except sessions.Refused as exc:
        raise ToolError(f"Lark refused the sign-in code ({exc.code}: {exc.description}); {AGAIN}") from exc
    except sessions.Unreachable as exc:
        raise ToolError(f"Cannot reach Lark to finish the sign-in ({exc}); {AGAIN}") from exc


def _owner(creds: dict[str, str], token: str) -> tuple[str, str]:
    """(open_id, name) of whoever just signed in, asked with the token Lark just granted."""
    import httpx

    lark = sessions.lark_client()
    client = make_user_client(creds["LARK_APP_ID"], creds["LARK_APP_SECRET"], token)
    why = "no open_id in the answer"
    data: dict[str, Any] = {}
    try:
        data = client.get("/authen/v1/user_info").get("data") or {}
    except (lark.LarkError, httpx.HTTPError) as exc:
        why = str(exc) if isinstance(exc, lark.LarkError) else type(exc).__name__
    finally:
        client.close()
    if not data.get("open_id"):
        raise ToolError(f"Lark signed you in but did not say who you are ({why}); nothing was saved, {AGAIN}")
    return str(data["open_id"]), str(data.get("name") or data.get("en_name") or data["open_id"])


def sign_in(params: Input, ctx: ToolContext) -> SignedIn:
    env_file = ctx.cwd / Path(params.env_file).expanduser() if params.env_file else ENV_FILE
    creds = credentials(env_file)
    port = callback_port()
    redirect = f"http://localhost:{port}/callback"
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    address = f"{AUTHORIZE_URL}?" + urlencode(
        {
            "client_id": creds["LARK_APP_ID"],
            "redirect_uri": redirect,
            "scope": " ".join(params.scopes or USER_SCOPES),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )

    def ready(_bound: int) -> None:
        ctx.log(f"# opening the browser for the Lark sign-in; if it does not open, go to {address}")
        open_browser(address)

    code = _code(receive(port, params.timeout, ready), state, params.timeout, port)
    grant = _grant(creds, code, redirect, verifier)
    open_id, name = _owner(creds, str(grant["access_token"]))
    saved = sessions.from_grant(grant, open_id=open_id, name=name)
    sessions.save(saved)
    result = SignedIn(**describe(saved).model_dump())
    if not result.renews:
        result.note = (
            f"Lark returned no refresh token, so this sign-in ends at {result.access_until}: enable "
            f"offline_access and the token refresh switch on the personal bot, then {AGAIN}"
        )
    ctx.log(f"# signed in to Lark as {name}")
    return result


def run(params: Input, ctx: ToolContext) -> LoginResult:
    if params.status:
        return describe(sessions.load())
    return sign_in(params, ctx)


def render(result: LoginResult) -> str:
    if result.state == "none":
        return sessions.NO_SESSION + "\n"
    if result.state == "ended":
        return sessions.ENDED + "\n"
    if isinstance(result, SignedIn):
        renewal = f"; renews itself until {result.renewable_until}" if result.renews else ""
        note = f"\n{result.note}" if result.note else ""
        access = f"Access until {result.access_until}{renewal} (Manila time)."
        return f"Signed in to Lark as {result.name}. {access}{note}\n"
    renewal = f"; renewable until {result.renewable_until}" if result.renewable_until else ""
    return (
        f"Lark sign-in: {result.name}, {result.state}. Access until {result.access_until}{renewal} "
        f"(Manila time). Permissions: {' '.join(result.scopes)}\n"
    )


TOOL = Tool(
    name="lark-login",
    description=(
        "Sign the owner in to Lark in their own browser and save a session the Lark message tools read "
        "with. Run it when a Lark tool says the sign-in is missing or has ended; `--status` shows who is "
        "signed in and until when. Needs a person at the browser: never schedule it."
    ),
    input=Input,
    run=run,
    render=render,
    examples=(
        "shed lark-login",
        "shed lark-login --status",
        "shed lark-login --scopes offline_access --scopes im:chat:read --scopes search:message",
    ),
    version="0.1.0",
)
