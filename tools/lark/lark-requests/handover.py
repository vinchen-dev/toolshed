"""A request that reaches the personal bot from another tool: a mention of the owner that needs looking into.

It joins the queue of the owner's own requests and is worked the same way, by the scheduled job.
"""

from __future__ import annotations

from shed import ToolError

from . import record as records
from .work import sign_in_module

NOT_RUNNING = "requests to the personal bot have never run on this machine"


def take(
    message_id: str,
    at: int,
    request: str,
    title: str,
    now: int,
    beside: dict[str, str] | None = None,
    *,
    direct: bool = False,
) -> str:
    """Queue one mention, or one run of private messages (`direct`), to be investigated; '' when it waits
    its turn, else why it does not.

    `request` is the file its session reads and `title` heads its findings; `beside` holds more files for
    the session, by name. A mention that is already there is left as it is.
    """
    with records.locked():
        record = records.load()
        if record.began is None:
            return NOT_RUNNING
        if message_id in record.entries:
            return ""
        home = records.home(message_id)
        write = sign_in_module().write_owner_only
        try:
            home.emptied()
            write(home.request, request)
            write(home.title, title)
            for name, text in (beside or {}).items():
                write(home.path / name, text)
        except OSError as exc:
            why = exc.strerror or type(exc).__name__
            raise ToolError(f"Could not write the mention's files in {home.path} ({why})") from exc
        record.entries[message_id] = records.Entry(
            found_at=now, at=at, state="waiting", words=True, material=1, mention=True, direct=direct
        )
        records.save(record)
    return ""
