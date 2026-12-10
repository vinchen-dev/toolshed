"""How a tool's alerts become lark-send messages: up to three go one by one, more are combined into
messages of up to ten that stay within the text cap, and one run posts at most three messages."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Protocol

SINGLE_MAX = 3
PER_MESSAGE = 10
MESSAGES_PER_RUN = 3


class Postable(Protocol):
    """One alert: its own message (title and text), and its entry inside a combined message."""

    def title(self) -> str: ...

    def text(self) -> str: ...

    def entry(self) -> str: ...


def batches[P: Postable](alerts: Sequence[P], cap: int) -> list[list[P]]:
    """The alerts split into combined messages: at most PER_MESSAGE each, and never past the text cap."""
    out: list[list[P]] = []
    size = 0
    for one in alerts:
        length = len(one.entry()) + 2
        if not out or len(out[-1]) >= PER_MESSAGE or size + length > cap:
            out.append([])
            size = 0
        out[-1].append(one)
        size += length
    return out


def announce[P: Postable](
    alerts: Sequence[P],
    cap: int,
    post: Callable[[str, str], None],
    done: Callable[[list[P]], None],
    heading: Callable[[int], str],
) -> int:
    """Post this run's alerts and return how many messages that took; `heading` titles a combined one.

    `done` is told which alerts a message covered as soon as it is posted, so a run that stops midway
    has recorded exactly what the owner was told.
    """
    if len(alerts) <= SINGLE_MAX:
        for one in alerts:
            post(one.title(), one.text())
            done([one])
        return len(alerts)
    posted = 0
    for batch in batches(alerts, cap)[:MESSAGES_PER_RUN]:
        post(heading(len(batch)), "\n\n".join(one.entry() for one in batch))
        done(batch)
        posted += 1
    return posted
