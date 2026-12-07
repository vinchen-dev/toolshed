"""The saved Lark sign-in: where it lives, how it is read and written, and what state it is in."""

from __future__ import annotations

import fcntl
import importlib
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from shed import ToolError
from shed.registry import load_tool_module

SESSION_FILE = Path.home() / ".config" / "lark-session.json"
TOKEN_URL = "https://open.larksuite.com/open-apis/authen/v2/oauth/token"
RENEW_MARGIN_S = 300
EXCHANGE_TIMEOUT_S = 30.0
RETRY_CODE = "20050"  # Lark's "server error, retry your request"
NO_SESSION = "No Lark sign-in yet; run `shed lark-login`"
ENDED = "Lark sign-in ended; run `shed lark-login`"


class SignInNeeded(ToolError):
    """There is no sign-in, or it has ended: only the owner running `shed lark-login` gets past this."""


class Refused(Exception):
    """Lark answered the token call with an error code."""

    def __init__(self, code: str, description: str) -> None:
        super().__init__(f"{code}: {description}")
        self.code = code
        self.description = description


class Unreachable(Exception):
    """Lark could not be reached, or asked for the call to be tried again."""


class Session(BaseModel):
    access_token: str
    refresh_token: str = ""
    access_expires_at: int
    refresh_expires_at: int = 0
    open_id: str
    name: str
    scopes: list[str] = []
    saved_at: int


def now() -> float:
    """The clock, as a seam for tests."""
    return time.time()


def session_path() -> Path:
    override = os.environ.get("SHED_LARK_SESSION")
    return Path(override).expanduser() if override else SESSION_FILE


def load() -> Session | None:
    """The saved session, or None when the owner has not signed in yet."""
    path = session_path()
    try:
        text = path.read_text()
    except FileNotFoundError:
        return None
    try:
        return Session.model_validate_json(text)
    except ValidationError as exc:
        raise ToolError(f"Cannot read the Lark sign-in in {path}; run `shed lark-login`") from exc


def _unsaved(path: Path, error: OSError) -> ToolError:
    why = error.strerror or type(error).__name__
    return ToolError(f"Could not save the Lark sign-in to {path} ({why}); run `shed lark-login` again")


def write_owner_only(path: Path, text: str) -> None:
    """Write a file owner-only and swap it in whole, so a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def save(session: Session) -> None:
    path = session_path()
    try:
        write_owner_only(path, session.model_dump_json())
    except OSError as exc:
        raise _unsaved(path, exc) from exc


def access_live(session: Session) -> bool:
    return session.access_expires_at > now()


def can_renew(session: Session) -> bool:
    return bool(session.refresh_token) and session.refresh_expires_at > now()


def exchange(payload: dict[str, str], *, transport: Any = None) -> dict[str, Any]:
    """POST one grant to Lark's token endpoint; its answer has a string code and no `data` envelope."""
    import httpx

    try:
        with httpx.Client(timeout=EXCHANGE_TIMEOUT_S, transport=transport) as http:
            response = http.post(TOKEN_URL, json=payload)
    except httpx.HTTPError as exc:
        raise Unreachable(type(exc).__name__) from exc
    return _grant_in(response.status_code, _json(response))


def _json(response: Any) -> dict[str, Any]:
    """The JSON object in a token answer; anything else is not Lark answering."""
    try:
        body = response.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise Unreachable(f"HTTP {response.status_code} with a non-JSON body")
    return body


def _seconds(value: Any) -> bool:
    """Whether a lifetime Lark sent is a whole number of seconds that int() will take."""
    if isinstance(value, bool):
        return False
    return (isinstance(value, int) and value >= 0) or (isinstance(value, str) and value.isdigit())


def _grant_in(status: int, body: dict[str, Any]) -> dict[str, Any]:
    """The grant in a token answer. Only an answer carrying Lark's own error code is a refusal."""
    if status >= 500 or status == 429:
        raise Unreachable(f"HTTP {status}")
    if "code" not in body:
        raise Unreachable(f"HTTP {status} without Lark's code")
    code = str(body["code"])
    if code == RETRY_CODE:
        raise Unreachable(f"Lark error {code}")
    if code != "0":
        raise Refused(code, str(body.get("error_description") or body.get("error") or ""))
    if not body.get("access_token"):
        raise Refused("0", "no access token in the answer")
    lifetimes = [body.get("expires_in"), body.get("refresh_token_expires_in", 0)]
    if not all(_seconds(value) for value in lifetimes):
        raise Refused("0", "no usable token lifetime in the answer")
    return body


def from_grant(grant: dict[str, Any], *, open_id: str, name: str) -> Session:
    """A session built from a token answer; the lifetimes are Lark's, never assumed."""
    at = int(now())
    refresh = str(grant.get("refresh_token") or "")
    return Session(
        access_token=str(grant["access_token"]),
        refresh_token=refresh,
        access_expires_at=at + int(grant["expires_in"]),
        refresh_expires_at=at + int(grant.get("refresh_token_expires_in") or 0) if refresh else 0,
        open_id=open_id,
        name=name,
        scopes=str(grant.get("scope") or "").split(),
        saved_at=at,
    )


def _renew(saved: Session, app_id: str, app_secret: str) -> Session:
    if not can_renew(saved):
        raise SignInNeeded(ENDED)
    try:
        grant = exchange(
            {
                "grant_type": "refresh_token",
                "client_id": app_id,
                "client_secret": app_secret,
                "refresh_token": saved.refresh_token,
            }
        )
    except Refused as exc:
        raise SignInNeeded(ENDED) from exc
    except Unreachable as exc:
        raise ToolError(
            f"Cannot reach Lark to renew the sign-in ({exc}); "
            "the saved sign-in is kept and the next run tries again"
        ) from exc
    renewed = from_grant(grant, open_id=saved.open_id, name=saved.name)
    save(renewed)  # a refresh token is single use: the new pair is on disk before anyone uses it
    return renewed


def signed_in() -> Session:
    """The owner's sign-in while it can still read Lark; SignInNeeded when there is none or it has ended."""
    owner = require()
    if not access_live(owner) and not can_renew(owner):
        raise SignInNeeded(ENDED)
    return owner


def require() -> Session:
    """The saved session, or the error that names the sign-in command."""
    saved = load()
    if saved is None:
        raise SignInNeeded(NO_SESSION)
    return saved


def _fresh(saved: Session) -> bool:
    return saved.access_expires_at - RENEW_MARGIN_S > now()


def token(app_id: str, app_secret: str) -> str:
    """The owner's access token, renewed first when it is about to expire."""
    saved = require()
    if _fresh(saved):
        return saved.access_token
    path = session_path()
    try:
        fd = os.open(path.with_name(path.name + ".lock"), os.O_WRONLY | os.O_CREAT, 0o600)
    except OSError as exc:
        raise _unsaved(path, exc) from exc
    with os.fdopen(fd, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        saved = require()  # a process that waited here finds the pair another one just saved
        if _fresh(saved):
            return saved.access_token
        return _renew(saved, app_id, app_secret).access_token


def lark_client() -> Any:
    """The client module beside lark-approval, which every Lark tool shares."""
    return importlib.import_module(f"{load_tool_module('lark-approval').__package__}.lark_client")


def _owner_token(app_id: str, app_secret: str) -> str:
    return token(app_id, app_secret)


def user_client(app_id: str, app_secret: str, token: str | None = None, **options: Any) -> Any:
    """The shared Lark client acting as the owner: every call carries their access token."""
    lark = lark_client()

    class UserClient(lark.LarkClient):
        def access_token(self) -> str:
            return token or _owner_token(app_id, app_secret)

    return UserClient(app_id, app_secret, **options)
