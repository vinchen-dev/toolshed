"""Which part of a proposal's dealings with a merchant a PMS log line belongs to, read from its wording.

The words are the ones PMS's own code logs around a call to a merchant: the function names of the
provider modules under `thirdpartyRequest/` (requestCashIn, requestCashOut, requestQuery,
requestCashOutStatus) and the labels of the handlers under `thirdPartyCallback/`. They were checked
against every log label in PMS2.0_PH on 2026-12-10. A tag is a reading aid, not a fact about the line.
"""

from __future__ import annotations

import re

from .lines import Line

MERCHANT: tuple[str, ...] = ("request", "query", "callback", "token")
"""The stages that are traffic with a merchant, in the order a payment goes through them."""
STAGES = (*MERCHANT, "other")
LABEL_WIDTH = 100

# FPMS and the message queue are talked to with the same words (request, body, response).
_NOT_MERCHANT_RE = re.compile(r"fpms|pulsar|topic|api request", re.IGNORECASE)
# The first rule that matches wins: a query's response is a query, a token's request is a token.
_RULES = (
    ("query", re.compile(r"query(?!string)|cashoutstatus|checktxn|inquir|interval", re.IGNORECASE)),
    ("token", re.compile(r"token|session ?id|auth code|oauth", re.IGNORECASE)),
    ("callback", re.compile(r"callback|webhook", re.IGNORECASE)),
    (
        "request",
        re.compile(
            r"request|cash ?(?:in|out)\b|payload|response|returnlink|跳转url|createpayment|attachpayment"
            r"|execute\w*|endpoint|header|transactionresult",
            re.IGNORECASE,
        ),
    ),
)
_EVENT_FIELDS = ("gateway", "paymentDirection", "stage", "outcome")
_EVENT_DETAILS = (
    "durationMs",
    "attemptNo",
    "errorSource",
    "gwCode",
    "gwMessage",
    "errorName",
    "errorCode",
)
_DIRECTIONS = {"cashin": "cash-in", "cashout": "cash-out"}
WARNING = 40
"""PMS's level for a warning; an error is 50, and plain lines are 30 or 35."""
# Whole words, so a setting's name such as FailedInterval is not read as a failure.
_ISSUE_RE = re.compile(
    r"\b(?:err|errors?|fail(?:ed|ure|s)?|invalid|time(?:d ?)?out|exception|refused|declined|rejected"
    r"|mismatch)\b|not found|not successful",
    re.IGNORECASE,
)
_CASH_IN_RE = re.compile(r"cash ?in\b", re.IGNORECASE)
_CASH_OUT_RE = re.compile(r"cash ?out", re.IGNORECASE)
_PAYLOAD_RE = re.compile(r"[{\[]|https?://")


def label(text: str) -> str:
    """The words a line opens with, before its payload: its reference and what the code called the step."""
    # A label may open with a bracket (`[request body From FPMS]`), so the payload is looked for after it.
    payload = _PAYLOAD_RE.search(text, 1)
    return text[: payload.start() if payload else LABEL_WIDTH][:LABEL_WIDTH]


def stage(line: Line) -> str:
    """The stage of one line: an event says its own, any other line is read by its label."""
    if line.event is not None:
        said = str(line.event.get("stage"))
        return said if said in MERCHANT else "other"
    words = label(line.text)
    if _NOT_MERCHANT_RE.search(words):
        return "other"
    return next((name for name, rule in _RULES if rule.search(words)), "other")


def issue(line: Line) -> bool:
    """Whether a line reports something going wrong: PMS logged it as a warning or an error (an event
    takes its level from its outcome), or its label says so."""
    return line.level >= WARNING or bool(_ISSUE_RE.search(label(line.text)))


def direction(line: Line) -> str:
    """`cash-in` or `cash-out` when the line says which way the money goes, else ''."""
    if line.event is not None:
        return _DIRECTIONS.get(str(line.event.get("paymentDirection")), "")
    words = label(line.text)
    if _CASH_OUT_RE.search(words):
        return "cash-out"
    return "cash-in" if _CASH_IN_RE.search(words) else ""


def event_text(event: dict[str, object]) -> str:
    """An event on one line: gateway, direction, stage and outcome, then what else it measured."""
    head = " ".join(str(event[key]) for key in _EVENT_FIELDS if event.get(key))
    details = ", ".join(f"{key}={event[key]}" for key in _EVENT_DETAILS if key in event)
    return f"event: {head}" + (f", {details}" if details else "")
