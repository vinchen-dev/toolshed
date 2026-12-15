from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("proposal-logs")
sls = load_tool_module("sls-logs")
TOOL = load_tool("proposal-logs")

PROPOSAL = "112088698870001"
TRACE = "aaaa1111bbbb2222cccc3333dddd4444"
API = "pay-fpmsapi"
SCHEDULER = "pay-scheduler-ec2"
QUERY_WORKER = "pulsarMerchantQueryWorker"
CREATE_URL = "https://api.example.test/gcash/acquiring/order/create.htm"
QUERY_URL = "https://api.example.test/gcash/acquiring/order/query.htm"


def epoch_ms(stamp: str) -> str:
    """Manila 'YYYY-MM-DD HH:MM:SS.mmm' as the epoch milliseconds a PMS log line carries."""
    moment = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=timezone(timedelta(hours=8)))
    return str(round(moment.timestamp() * 1000))


def api(stamp: str, message: str, trace: str = TRACE, container: str = API, level: str = "35") -> Any:
    """One record of an API pod: the app's line inside the container runtime's JSON envelope."""
    envelope = {
        "_time_": f"{stamp[:10]}T{stamp[11:]}861224+08:00",
        "_source_": "stdout",
        "level": level,
        "time": epoch_ms(stamp),
        "instance_id": "",
        "trace_id": trace,
        "span_id": "045e3b9307fb3a5c",
        "trace_flags": "1",
        "msg": message,
    }
    return sls.LogLine(time=stamp[:19], container=container, content=json.dumps(envelope))


def worker(stamp: str, message: str, process: str = QUERY_WORKER, container: str = SCHEDULER) -> Any:
    """One record of a scheduler: the app's line behind the process manager's prefix and a time stamp."""
    content = f"{stamp[11:19]} 4|{process}          | {stamp} +08:00: {message}"
    return sls.LogLine(time=stamp[:19], container=container, content=content)


def wrapped(source: str, text: str) -> str:
    """A line as PMS's console override writes it: the file that logged, then the text as a JSON string."""
    return f"{source} {json.dumps(text)}"


def event(proposal: str = PROPOSAL, **fields: Any) -> str:
    """The structured event PMS writes for each call to a merchant."""
    known = {"gateway": "gcash", "paymentDirection": "cashin", "boundaryDirection": "outbound"}
    body = {"level": 30, **known, **fields, "proposalId": proposal, "hasProposalId": True}
    return json.dumps({**body, "msg": "merchantPaymentEvent"}, separators=(",", ":"))


def result(lines: list[Any], truncated: bool = False) -> Any:
    return sls.LogResult(
        project="p",
        logstore="l",
        query="q",
        start="2026-12-03 17:00:00",
        end="2026-12-10 17:00:00",
        count=len(lines),
        truncated=truncated,
        lines=lines,
        console="",
    )


# A cash-in as PMS logs it: FPMS asks, a merchant is chosen and called, and a scheduler queries it later.
# The scheduler's records are out of order within their second, as SLS returns them.
CASH_IN = [
    api("2026-12-09 15:13:01.100", f'[request body From FPMS]: {{"proposalId":"{PROPOSAL}","amount":"20"}}'),
    api(
        "2026-12-09 15:13:01.150",
        wrapped("actions/createProposalV2.js", f'{PROPOSAL} | FPMS_SYNC_TAG received {{"route":"v2"}}'),
    ),
    api("2026-12-09 15:13:01.200", f'{PROPOSAL} | 选定商户: {{"_id":"6376dd082f2f530012a1561b"}}'),
    api("2026-12-09 15:13:01.247", f"{PROPOSAL} | GCash requestCashIn Url : {CREATE_URL}"),
    api("2026-12-09 15:13:01.434", event(stage="request", outcome="success", durationMs=187)),
    api(
        "2026-12-09 15:13:01.440",
        f'{PROPOSAL} | GCash response:  {{"resultInfo":{{"resultCode":"SUCCESS"}}}}',
    ),
    api("2026-12-09 15:13:01.500", f"{PROPOSAL} | Requesting Pulsar"),
    worker("2026-12-09 16:50:22.593", f"{PROPOSAL} | syncFpmsAllInOne type:proposalMerchant status:EXPIRED"),
    worker("2026-12-09 16:50:22.463", f"{PROPOSAL} | GCash requestQuery : {QUERY_URL}"),
    worker("2026-12-09 16:50:22.481", f"{PROPOSAL} | merchant-query: already in-flight, skipping"),
    worker("2026-12-09 16:50:22.505", f"{PROPOSAL} | merchant-query: already in-flight, skipping"),
    worker("2026-12-09 16:50:22.584", event(stage="query", outcome="success", durationMs=121)),
    worker(
        "2026-12-09 16:50:22.585",
        f'{PROPOSAL} | GCash requestQuery result : {{"acquirementStatus":"CLOSED"}}',
    ),
]


class FakeSls:
    def __init__(self, pulls: list[Any]) -> None:
        self.pulls = pulls
        self.calls: list[dict[str, Any]] = []

    def input(self, **kwargs: Any) -> dict[str, Any]:
        return kwargs

    def run(self, params: dict[str, Any], ctx: ToolContext) -> Any:
        self.calls.append(params)
        pull = self.pulls[len(self.calls) - 1]
        if isinstance(pull, Exception):
            raise pull
        return pull


@pytest.fixture(autouse=True)
def no_sls_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the console link away from an SLS endpoint or console set in the shell."""
    monkeypatch.delenv("SLS_CONSOLE", raising=False)
    monkeypatch.delenv("SLS_ENDPOINT", raising=False)


def ctx(tmp_path: Path) -> ToolContext:
    return ToolContext(cwd=tmp_path, log=lambda _: None)


def fake(monkeypatch: pytest.MonkeyPatch, *pulls: Any) -> FakeSls:
    stub = FakeSls(list(pulls))
    monkeypatch.setattr(module, "_sls", lambda: stub)
    return stub


def rows(trail: Any) -> list[tuple[str, str, int, str]]:
    return [(entry.stage, entry.first_seen, entry.count, entry.text) for entry in trail.entries]


def test_a_plain_run_shows_the_merchant_traffic_of_a_proposal_in_time_order(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stub = fake(monkeypatch, result(CASH_IN))
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL), ctx(tmp_path))
    call = stub.calls[0]
    assert (call["project"], call["logstore"]) == ("platform-qat-aliyun-logs", "platform-pms-qat")
    assert (call["query"], call["minutes"], call["limit"]) == (f'"{PROPOSAL}"', 30 * 24 * 60, 2000)
    assert (trail.lines, trail.first_seen, trail.last_seen) == (
        13,
        "2026-12-09 15:13:01.100",
        "2026-12-09 16:50:22.593",
    )
    assert (trail.directions, trail.gateways) == (["cash-in"], ["gcash"])
    assert [(s.name, s.count) for s in trail.stages] == [("request", 3), ("query", 5), ("other", 5)]
    assert [(c.name, c.count) for c in trail.containers] == [(API, 7), (SCHEDULER, 6)]
    assert rows(trail) == [
        ("request", "2026-12-09 15:13:01.247", 1, f"GCash requestCashIn Url : {CREATE_URL}"),
        ("request", "2026-12-09 15:13:01.434", 1, "event: gcash cashin request success, durationMs=187"),
        ("request", "2026-12-09 15:13:01.440", 1, 'GCash response:  {"resultInfo":{"resultCode":"SUCCESS"}}'),
        ("query", "2026-12-09 16:50:22.463", 1, f"GCash requestQuery : {QUERY_URL}"),
        ("query", "2026-12-09 16:50:22.481", 2, "merchant-query: already in-flight, skipping"),
        ("query", "2026-12-09 16:50:22.584", 1, "event: gcash cashin query success, durationMs=121"),
        ("query", "2026-12-09 16:50:22.585", 1, 'GCash requestQuery result : {"acquirementStatus":"CLOSED"}'),
    ]
    folded = trail.entries[4]
    assert (folded.last_seen, folded.container, folded.process) == (
        "2026-12-09 16:50:22.505",
        SCHEDULER,
        QUERY_WORKER,
    )
    assert (trail.entries[0].container, trail.entries[0].process, trail.entries[0].trace) == (API, "", TRACE)
    assert (trail.shown, trail.hidden) == (["request", "query", "callback", "token"], 5)
    assert not trail.truncated and not trail.notes
    text = TOOL.render(trail) if TOOL.render else ""
    assert text.splitlines()[:6] == [
        f"# QAT proposal {PROPOSAL}: cash-in through gcash",
        "window 2026-12-03 17:00:00 to 2026-12-10 17:00:00 (Manila)",
        "13 lines name it, first 2026-12-09 15:13:01.100, last 2026-12-09 16:50:22.593",
        f"containers: {API} x7, {SCHEDULER} x6",
        "stages: request x3, query x5, other x5",
        "showing request, query, callback, token:",
    ]
    assert f"  request   12-09 15:13:01.247  {API}  GCash requestCashIn Url : {CREATE_URL}" in text
    assert (
        f"  query     12-09 16:50:22.481  {SCHEDULER}/{QUERY_WORKER}  x2 until 16:50:22.505  "
        "merchant-query: already in-flight, skipping"
    ) in text
    assert "not shown: 5 lines of other stages (add --stage all)" in text


CASH_OUT = "TP1787720750001"
STATUS_WORKER = "pulsarStatusWorker"


def poll(stamp: str, status: str, attempt: int, duration: int) -> list[Any]:
    """One round of a scheduler asking the merchant how a cash-out stands."""
    out = event(CASH_OUT, gateway="arx-out", paymentDirection="cashout", stage="query", outcome="success")
    answer = f'{{"result":"true","orderId":"{CASH_OUT}","status":"{status}","attempt":{attempt}}}'
    return [
        worker(f"{stamp}.100", f'Message received:  {{"proposalID":"{CASH_OUT}"}}', STATUS_WORKER),
        worker(
            f"{stamp}.300",
            out.replace('"hasProposalId"', f'"durationMs":{duration},"hasProposalId"'),
            STATUS_WORKER,
        ),
        worker(f"{stamp}.310", f"{CASH_OUT} | ARX requestCashOutStatus response  {answer}", STATUS_WORKER),
    ]


def test_a_polled_line_folds_into_one_row_that_keeps_its_latest_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    polls = [
        *poll("2026-12-09 23:59:40", "PENDING", 1, 150),
        *poll("2026-12-10 00:00:00", "PENDING", 2, 163),
        *poll("2026-12-10 00:00:20", "SUCCESS", 3, 171),
    ]
    fake(monkeypatch, result(polls))
    trail = TOOL.run(TOOL.input(proposal=CASH_OUT), ctx(tmp_path))
    assert (trail.lines, trail.directions, trail.gateways) == (9, ["cash-out"], ["arx-out"])
    assert [(s.name, s.count) for s in trail.stages] == [("query", 6), ("other", 3)]
    assert rows(trail) == [
        ("query", "2026-12-09 23:59:40.300", 3, "event: arx-out cashout query success, durationMs=171"),
        (
            "query",
            "2026-12-09 23:59:40.310",
            2,
            f'ARX requestCashOutStatus response  {{"result":"true","orderId":"{CASH_OUT}",'
            '"status":"PENDING","attempt":2}',
        ),
        (
            "query",
            "2026-12-10 00:00:20.310",
            1,
            f'ARX requestCashOutStatus response  {{"result":"true","orderId":"{CASH_OUT}",'
            '"status":"SUCCESS","attempt":3}',
        ),
    ]
    assert [entry.last_seen for entry in trail.entries] == [
        "2026-12-10 00:00:20.300",
        "2026-12-10 00:00:00.310",
        "2026-12-10 00:00:20.310",
    ]
    text = TOOL.render(trail) if TOOL.render else ""
    assert f"# QAT proposal {CASH_OUT}: cash-out through arx-out" in text
    assert (
        f"  query     12-09 23:59:40.300  {SCHEDULER}/{STATUS_WORKER}  x3 until 12-10 00:00:20.300  "
        "event: arx-out cashout query success, durationMs=171"
    ) in text


def test_stage_picks_which_lines_are_shown(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake(monkeypatch, result(CASH_IN), result(CASH_IN), result(CASH_IN))
    everything = TOOL.run(TOOL.input(proposal=PROPOSAL, stage=["all"]), ctx(tmp_path))
    assert everything.shown == ["request", "query", "callback", "token", "other"]
    assert (len(everything.entries), everything.hidden) == (12, 0)
    assert [(entry.stage, entry.source, entry.text) for entry in everything.entries[:3]] == [
        ("other", "", f'[request body From FPMS]: {{"proposalId":"{PROPOSAL}","amount":"20"}}'),
        ("other", "actions/createProposalV2.js", 'FPMS_SYNC_TAG received {"route":"v2"}'),
        ("other", "", '选定商户: {"_id":"6376dd082f2f530012a1561b"}'),
    ]
    assert [entry.text for entry in everything.entries if entry.stage == "other"][3:] == [
        "Requesting Pulsar",
        "syncFpmsAllInOne type:proposalMerchant status:EXPIRED",
    ]
    text = TOOL.render(everything) if TOOL.render else ""
    assert (
        f"  other     12-09 15:13:01.150  {API}  [actions/createProposalV2.js] "
        'FPMS_SYNC_TAG received {"route":"v2"}'
    ) in text
    assert "not shown" not in text

    queries = TOOL.run(TOOL.input(proposal=PROPOSAL, stage=["query"]), ctx(tmp_path))
    assert (queries.shown, {entry.stage for entry in queries.entries}, queries.hidden) == (
        ["query"],
        {"query"},
        8,
    )
    two = TOOL.run(TOOL.input(proposal=PROPOSAL, stage=["other", "request"]), ctx(tmp_path))
    assert (two.shown, two.hidden) == (["request", "other"], 5)


def test_callbacks_tokens_and_failed_calls_are_tagged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failed = event(
        gateway="gcash-out",
        paymentDirection="cashout",
        stage="request",
        outcome="error",
        level=50,
        durationMs=202,
        errorSource="merchant_response",
        gwCode="401",
        errorName="HTTPError",
        errorCode="ERR_NON_2XX_3XX_RESPONSE",
    )
    declined = event(boundaryDirection="inbound", stage="callback", outcome="declined", level=40)
    lines = [
        api(
            "2026-12-09 15:00:00.100",
            f"{PROPOSAL} | UPay Request Online Token Url : https://upay.example.test/t",
        ),
        api("2026-12-09 15:00:00.200", f'{PROPOSAL} | Coinsph requestCashOut body {{"amount":"20"}}'),
        api("2026-12-09 15:00:00.300", failed),
        api("2026-12-09 15:00:00.400", event(stage="processing", outcome="success")),
        api(
            "2026-12-09 15:00:05.000", f'GCash Callback :  {{"merchantTransId":"{PROPOSAL}"}}', trace="b" * 32
        ),
        api("2026-12-09 15:00:05.100", declined, trace="b" * 32),
    ]
    fake(monkeypatch, result(lines))
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL, stage=["all"]), ctx(tmp_path))
    assert [(entry.stage, entry.text) for entry in trail.entries] == [
        ("token", "UPay Request Online Token Url : https://upay.example.test/t"),
        ("request", 'Coinsph requestCashOut body {"amount":"20"}'),
        (
            "request",
            "event: gcash-out cashout request error, durationMs=202, errorSource=merchant_response, "
            "gwCode=401, errorName=HTTPError, errorCode=ERR_NON_2XX_3XX_RESPONSE",
        ),
        ("other", "event: gcash cashin processing success"),
        ("callback", f'GCash Callback :  {{"merchantTransId":"{PROPOSAL}"}}'),
        ("callback", "event: gcash cashin callback declined"),
    ]
    assert trail.directions == ["cash-out", "cash-in"]
    assert [(s.name, s.count) for s in trail.stages] == [
        ("request", 2),
        ("callback", 2),
        ("token", 1),
        ("other", 1),
    ]


def test_a_record_that_joins_several_lines_is_read_line_by_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # As SLS held them in November 2026: lines joined with NUL, each after the first behind the
    # container runtime's own time and stream.
    def joined(*pieces: tuple[str, str]) -> Any:
        first, *rest = [
            f"{stamp[11:19]} 2|{STATUS_WORKER}                 | {stamp} +08:00: {said}"
            for stamp, said in pieces
        ]
        later = [
            f"{stamp[:10]}T{stamp[11:]}884859+08:00 stdout F {one}"
            for (stamp, _), one in zip(pieces[1:], rest, strict=True)
        ]
        return sls.LogLine(time=pieces[0][0][:19], container=SCHEDULER, content="\x00".join([first, *later]))

    out = event(CASH_OUT, gateway="arx-out", paymentDirection="cashout", stage="query", outcome="success")
    lines = [
        joined(
            ("2026-11-10 18:14:00.671", "Waiting for messages..."),
            ("2026-11-10 18:14:00.672", f'Message received:  {{"proposalID":"{CASH_OUT}"}}'),
        ),
        joined(
            ("2026-11-10 18:14:01.948", out),
            (
                "2026-11-10 18:14:01.949",
                f'{CASH_OUT} | ARX requestCashOutStatus response  {{"status":"PENDING"}}',
            ),
            ("2026-11-10 18:14:01.950", "Waiting for messages..."),
        ),
    ]
    fake(monkeypatch, result(lines))
    trail = TOOL.run(TOOL.input(proposal=CASH_OUT, stage=["all"]), ctx(tmp_path))
    assert [(e.stage, e.first_seen, e.process, e.text) for e in trail.entries] == [
        (
            "other",
            "2026-11-10 18:14:00.672",
            STATUS_WORKER,
            f'Message received:  {{"proposalID":"{CASH_OUT}"}}',
        ),
        ("query", "2026-11-10 18:14:01.948", STATUS_WORKER, "event: arx-out cashout query success"),
        (
            "query",
            "2026-11-10 18:14:01.949",
            STATUS_WORKER,
            'ARX requestCashOutStatus response  {"status":"PENDING"}',
        ),
    ]
    assert (trail.lines, trail.gateways) == (3, ["arx-out"])


EXCHANGE = [
    api("2026-12-09 15:13:01.240", f'{PROPOSAL} | GCash payload:  {{"body":{{"amount":"20"}}}}'),
    api("2026-12-09 15:13:01.247", f"{PROPOSAL} | GCash requestCashIn Url : {CREATE_URL}"),
    api("2026-12-09 15:13:01.434", event(stage="request", outcome="success", durationMs=187)),
    api(
        "2026-12-09 15:13:01.440",
        f'{PROPOSAL} | GCash response:  {{"resultInfo":{{"resultCode":"SUCCESS"}}}}',
    ),
    api("2026-12-09 15:13:01.445", f"{PROPOSAL} | returnLink https://pay.example.test/confirm"),
    api("2026-12-09 15:13:01.500", f'{PROPOSAL} | updateFpmsProposal {{"status":"PENDING"}}'),
    worker("2026-12-09 16:50:22.463", f"{PROPOSAL} | GCash requestQuery : {QUERY_URL}"),
    worker(
        "2026-12-09 16:50:22.585",
        f'{PROPOSAL} | GCash requestQuery result : {{"acquirementStatus":"PENDING"}}',
    ),
    worker(
        "2026-12-09 16:55:22.585",
        f'{PROPOSAL} | GCash requestQuery result : {{"acquirementStatus":"SUCCESS"}}',
    ),
    api("2026-12-09 16:55:30.000", f'GCash Callback :  {{"merchantTransId":"{PROPOSAL}"}}', trace="c" * 32),
    api("2026-12-09 16:55:30.100", event(boundaryDirection="inbound", stage="callback", outcome="success")),
]


def test_rows_that_report_a_failure_are_marked_and_listed_whatever_their_stage(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failed = event(stage="request", outcome="error", level=50, errorName="HTTPError", gwCode="500")
    lines = [
        api("2026-12-09 15:13:01.247", f"{PROPOSAL} | GCash requestCashIn Url : {CREATE_URL}"),
        api("2026-12-09 15:13:01.434", failed),
        api("2026-12-09 15:13:01.440", f'{PROPOSAL} | GCash Deposit Request Error: {{"status":500}}'),
        api("2026-12-09 15:13:01.500", f'{PROPOSAL} | updateFpmsProposal {{"status":"FAIL"}}', level="50"),
        worker("2026-12-09 16:50:22.500", f"{PROPOSAL} | Default/FailedInterval 300/400 FailedCountRate 1/9"),
        worker("2026-12-09 16:50:22.585", f'{PROPOSAL} | GCash requestQuery result : {{"error":"none"}}'),
        worker(
            "2026-12-09 16:50:22.593",
            f'{PROPOSAL} Invalid GCash requestQuery -  {{"merchantStatus":"CLOSED"}}',
        ),
        api("2026-12-09 16:50:23.000", f"GCash CLOSED — expiring proposal: {PROPOSAL} CLOSED", level="40"),
        api("2026-12-09 16:50:23.100", f"{PROPOSAL} | syncFpmsAllInOne status:EXPIRED"),
    ]
    fake(monkeypatch, result(lines))
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL), ctx(tmp_path))
    assert [(entry.first_seen[11:], entry.issue) for entry in trail.entries] == [
        ("15:13:01.247", False),
        ("15:13:01.434", True),
        ("15:13:01.440", True),
        ("16:50:22.500", False),
        ("16:50:22.585", False),
        ("16:50:22.593", True),
    ]
    assert [(entry.stage, entry.first_seen[11:]) for entry in trail.issues] == [
        ("request", "15:13:01.434"),
        ("request", "15:13:01.440"),
        ("other", "15:13:01.500"),
        ("query", "16:50:22.593"),
        ("other", "16:50:23.000"),
    ]
    assert trail.issues[3].text == f'{PROPOSAL} Invalid GCash requestQuery -  {{"merchantStatus":"CLOSED"}}'
    assert all(entry.issue for entry in trail.issues)
    text = (TOOL.render(trail) if TOOL.render else "").splitlines()
    assert f"  request   12-09 15:13:01.247  {API}  GCash requestCashIn Url : {CREATE_URL}" in text
    assert f'  request ! 12-09 15:13:01.440  {API}  GCash Deposit Request Error: {{"status":500}}' in text
    at = text.index("issues: 5 rows report a failure:")
    assert text[at + 3] == f'  other   ! 12-09 15:13:01.500  {API}  updateFpmsProposal {{"status":"FAIL"}}'
    assert text[at + 6].startswith("requests that named it")


def test_a_trail_with_no_failure_says_so_and_more_than_ten_are_counted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    steps = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet"]
    steps += ["kilo", "lima"]
    errors = [
        worker(f"2026-12-09 10:{minute:02d}:00.000", f"{PROPOSAL} | Maya requestQuery Error: {step} failed")
        for minute, step in enumerate(steps)
    ]
    fake(monkeypatch, result(CASH_IN), result(errors), result(errors[:1]))
    fine = TOOL.run(TOOL.input(proposal=PROPOSAL), ctx(tmp_path))
    assert fine.issues == [] and not any(entry.issue for entry in fine.entries)
    assert "issues: none reported" in (TOOL.render(fine) if TOOL.render else "").splitlines()
    many = TOOL.run(TOOL.input(proposal=PROPOSAL), ctx(tmp_path))
    assert [entry.text for entry in many.issues] == [
        f"Maya requestQuery Error: {step} failed" for step in steps[:10]
    ]
    assert many.notes == ["2 more rows report a failure; the first 10 are listed"]
    assert "issues: 12 rows report a failure:" in (TOOL.render(many) if TOOL.render else "").splitlines()
    one = TOOL.run(TOOL.input(proposal=PROPOSAL), ctx(tmp_path))
    assert "issues: 1 row reports a failure:" in (TOOL.render(one) if TOOL.render else "").splitlines()


def test_the_result_links_to_the_same_search_in_the_sls_console(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake(monkeypatch, result(EXCHANGE), result([]), result([]))
    asked = "encode=base64&queryString=IjExMjA4ODY5ODg3MDAwMSI%3D&queryTimeType=99"
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL), ctx(tmp_path))
    assert trail.console == (
        "https://sls.console.alibabacloud.com/lognext/project/platform-qat-aliyun-logs/logsearch/"
        f"platform-pms-qat?slsRegion=ap-southeast-1&{asked}&startTime=1796800321&endTime=1796806590"
    )
    assert f"console: {trail.console}" in (TOOL.render(trail) if TOOL.render else "").splitlines()
    empty = TOOL.run(TOOL.input(proposal=PROPOSAL, env="prod"), ctx(tmp_path))
    assert empty.console == (
        "https://sls.console.alibabacloud.com/lognext/project/platform-prod-aliyun-logs/logsearch/"
        f"platform-pms-prod?slsRegion=ap-southeast-1&{asked}&startTime=1796288400&endTime=1796893200"
    )
    monkeypatch.setenv("SLS_CONSOLE", "sls.console.aliyun.com")
    monkeypatch.setenv("SLS_ENDPOINT", "cn-hangzhou.log.aliyuncs.com")
    moved = TOOL.run(TOOL.input(proposal=PROPOSAL), ctx(tmp_path))
    assert moved.console.startswith(
        "https://sls.console.aliyun.com/lognext/project/platform-qat-aliyun-logs/logsearch/platform-pms-qat"
        "?slsRegion=cn-hangzhou&"
    )


def test_raw_shows_each_line_as_sls_stores_it_wrapper_and_all(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sent = api("2026-12-09 15:13:01.247", f"{PROPOSAL} | GCash requestCashIn Url : {CREATE_URL}")
    secret = api("2026-12-09 15:13:01.300", f'{PROPOSAL} | GCash payload:  {{"clientSecret":"s3"}}')
    done = worker("2026-12-09 16:50:22.584", event(stage="query", outcome="success", durationMs=121))
    skipped = [
        worker(f"2026-12-09 16:50:22.{ms}", f"{PROPOSAL} | merchant-query: already in-flight, skipping")
        for ms in ("481", "505")
    ]
    joined = sls.LogLine(
        time="2026-12-09 16:50:23",
        container=SCHEDULER,
        content="16:50:23 4|w | Waiting...\x002026-12-09T16:50:23.5+08:00 stdout F 16:50:23 4|w | "
        f"2026-12-09 16:50:23.500 +08:00: {PROPOSAL} | GCash requestQuery result : {{}}",
    )
    fake(monkeypatch, result([sent, secret, done, *skipped, joined]))
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL, raw=True), ctx(tmp_path))
    assert [(entry.count, entry.text) for entry in trail.entries] == [
        (1, sent.content),
        (1, secret.content[: secret.content.index("Secret")] + " …(rest withheld: it mentions credentials)"),
        (2, skipped[1].content),
        (1, done.content),
        (
            1,
            "2026-12-09T16:50:23.5+08:00 stdout F 16:50:23 4|w | 2026-12-09 16:50:23.500 +08:00: "
            f"{PROPOSAL} | GCash requestQuery result : {{}}",
        ),
    ]
    assert [entry.stage for entry in trail.entries] == ["request", "request", "query", "query", "query"]
    assert f"  request   12-09 15:13:01.247  {API}  {sent.content}" in (
        TOOL.render(trail) if TOOL.render else ""
    )


def test_requests_that_named_the_proposal_are_listed_by_trace_id(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    later = api("2026-12-09 15:20:00.000", f'GCash Callback :  {{"merchantTransId":"{PROPOSAL}"}}', "c" * 32)
    fake(monkeypatch, result([*CASH_IN, later]))
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL), ctx(tmp_path))
    assert [(r.trace, r.container, r.first_seen, r.lines) for r in trail.requests] == [
        (TRACE, API, "2026-12-09 15:13:01.100", 7),
        ("c" * 32, API, "2026-12-09 15:20:00.000", 1),
    ]
    text = TOOL.render(trail) if TOOL.render else ""
    assert "requests that named it (trace ids):" in text
    assert f"  12-09 15:13:01.100  {API}  x7  {TRACE}" in text


def test_requests_beyond_twenty_are_counted_not_listed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    lines = [
        api(
            f"2026-12-09 15:00:{n:02d}.000",
            f"{PROPOSAL} | GCash requestQuery : {QUERY_URL}",
            trace=f"{n:032x}",
        )
        for n in range(23)
    ]
    fake(monkeypatch, result(lines))
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL), ctx(tmp_path))
    assert [r.trace for r in trail.requests] == [f"{n:032x}" for n in range(20)]
    assert trail.notes == ["3 more requests named it; the first 20 are listed"]


def test_only_lines_that_name_the_id_as_a_whole_are_kept(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    lines = [
        api("2026-12-09 15:00:00.100", f"{PROPOSAL} | GCash requestCashIn Url : {CREATE_URL}"),
        api("2026-12-09 15:00:00.200", f"9{PROPOSAL} | GCash requestCashIn Url : {CREATE_URL}"),
        api("2026-12-09 15:00:00.300", f"{PROPOSAL}7 | GCash requestCashIn Url : {CREATE_URL}"),
        api("2026-12-09 15:00:00.400", f"{CASH_OUT} | ARX requestCashOut body {{}}", trace=PROPOSAL),
    ]
    fake(monkeypatch, result(lines))
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL), ctx(tmp_path))
    assert (trail.lines, rows(trail)) == (
        1,
        [("request", "2026-12-09 15:00:00.100", 1, f"GCash requestCashIn Url : {CREATE_URL}")],
    )


def test_also_reads_the_lines_of_another_id_of_the_same_payment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    lines = [
        api("2026-12-09 15:00:00.100", f"{PROPOSAL} | GCash requestCashIn Url : {CREATE_URL}"),
        api("2026-12-09 15:00:09.000", 'Arx CashOut Callback :  {"traceNo":"202612091513011141"}'),
    ]
    stub = fake(monkeypatch, result(lines))
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL, also=["202612091513011141"]), ctx(tmp_path))
    assert stub.calls[0]["query"] == f'"{PROPOSAL}" OR "202612091513011141"'
    assert [(entry.stage, entry.text) for entry in trail.entries] == [
        ("request", f"GCash requestCashIn Url : {CREATE_URL}"),
        ("callback", 'Arx CashOut Callback :  {"traceNo":"202612091513011141"}'),
    ]
    assert (trail.directions, trail.gateways) == (["cash-in", "cash-out"], [])


def test_a_line_that_mentions_credentials_is_cut_and_width_bounds_the_rest(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    lines = [
        api(
            "2026-12-09 15:00:00.100", f'{PROPOSAL} | GCash payload:  {{"headers":{{}},"clientSecret":"s3"}}'
        ),
        api("2026-12-09 15:00:00.200", f"{PROPOSAL} | password request sent"),
        api("2026-12-09 15:00:00.300", f"{PROPOSAL} | GCash response:  " + "ab" * 100),
    ]
    fake(monkeypatch, result(lines))
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL, width=80), ctx(tmp_path))
    assert [entry.text for entry in trail.entries] == [
        'GCash payload:  {"headers":{},"client …(rest withheld: it mentions credentials)',
        "(line withheld: it mentions credentials)",
        ("GCash response:  " + "ab" * 100)[:79] + "…",
    ]
    assert "s3" not in TOOL.render(trail) if TOOL.render else True


def test_a_line_is_timed_by_the_app_when_it_says_and_by_its_record_otherwise(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    real = json.dumps({"time": "1796800381247", "trace_id": "", "msg": f"{PROPOSAL} | Maya requestQuery : u"})
    no_time = json.dumps({"_time_": "2026-12-09T15:13:05.5+08:00", "msg": f"{PROPOSAL} | Maya response"})
    behind_a_prefix = "15:13:07 1|externalAPIServer  | " + json.dumps(
        {"level": 30, "time": 1796800386000, "trace_id": "", "msg": f"{PROPOSAL} | Sync requestQuery : u"}
    )
    answer = json.dumps({"code": "0", "msg": "success", "orderNo": PROPOSAL})
    in_seconds = json.dumps({"time": "1796800391", "trace_id": "", "msg": f"{PROPOSAL} | Maya payload"})
    in_utc = f"07:13:12 2|worker | 2026-12-09 07:13:12.500 +00:00: {PROPOSAL} | Maya requestCashIn Url : u"
    lines = [
        sls.LogLine(time="2026-12-09 15:13:02", container=API, content=real),
        sls.LogLine(time="2026-12-09 15:13:05", container=API, content=no_time),
        sls.LogLine(time="2026-12-09 15:13:07", container="pay-fpmsapi-ext", content=behind_a_prefix),
        sls.LogLine(time="2026-12-09 15:13:08", container=API, content=f"{PROPOSAL} | Maya Callback : ok"),
        sls.LogLine(time="2026-12-09 15:13:09", container=API, content=f'{{"broken": "{PROPOSAL} | response'),
        sls.LogLine(time="2026-12-09 15:13:10", container=API, content=answer),
        sls.LogLine(time="2026-12-09 15:13:13", container=SCHEDULER, content=in_utc),
        sls.LogLine(time="2026-12-09 15:13:11", container=API, content=in_seconds),
    ]
    fake(monkeypatch, result(lines))
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL), ctx(tmp_path))
    assert [(e.stage, e.first_seen, e.process, e.text) for e in trail.entries] == [
        ("query", "2026-12-09 15:13:01.247", "", "Maya requestQuery : u"),
        ("request", "2026-12-09 15:13:05", "", "Maya response"),
        ("query", "2026-12-09 15:13:06.000", "externalAPIServer", "Sync requestQuery : u"),
        ("callback", "2026-12-09 15:13:08", "", "Maya Callback : ok"),
        ("request", "2026-12-09 15:13:09", "", f'{{"broken": "{PROPOSAL} | response'),
        ("request", "2026-12-09 15:13:11", "", "Maya payload"),
        ("request", "2026-12-09 15:13:12.500", "worker", "Maya requestCashIn Url : u"),
    ]
    assert trail.lines == 8 and trail.hidden == 1


def test_a_message_of_several_lines_is_one_row_and_fpms_traffic_is_not_a_merchants(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    opening = "2026-12-09T07:13:02.148Z API request / response: {"
    summary = f"{opening}\n  requestBody: '{PROPOSAL}',\n  status: 200\n}}"
    lines = [
        api("2026-12-09 15:13:01.900", summary),
        api("2026-12-09 15:13:01.940", f'{PROPOSAL} | createProposal {{"callbackUrl":"u","response":"x"}}'),
        api("2026-12-09 15:13:01.945", f"{PROPOSAL} | Coinsph queryString before signature"),
        api("2026-12-09 15:13:01.947", f'actions/processDepositRequest.js {{"proposalId":"{PROPOSAL}"}}'),
        api("2026-12-09 15:13:01.950", f'{PROPOSAL} | updateFpmsProposal request: {{"status":"PENDING"}}'),
        api(
            "2026-12-09 15:13:01.960",
            f"{PROPOSAL} | Message sent to topic persistent://public/notify-payment",
        ),
    ]
    fake(monkeypatch, result(lines))
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL, stage=["all"]), ctx(tmp_path))
    assert [(entry.stage, entry.text) for entry in trail.entries] == [
        (
            "other",
            f"2026-12-09T07:13:02.148Z API request / response: {{ requestBody: '{PROPOSAL}', status: 200 }}",
        ),
        ("other", 'createProposal {"callbackUrl":"u","response":"x"}'),
        ("other", "Coinsph queryString before signature"),
        ("other", f'{{"proposalId":"{PROPOSAL}"}}'),
        ("other", 'updateFpmsProposal request: {"status":"PENDING"}'),
        ("other", "Message sent to topic persistent://public/notify-payment"),
    ]
    assert [entry.source for entry in trail.entries][3] == "actions/processDepositRequest.js"
    assert trail.notes == [
        "no line was read as traffic with a merchant: the proposal may never have reached one, or its "
        "lines use wording the stage rules do not know; --stage all shows every line"
    ]


def test_more_rows_than_asked_keep_the_earliest_and_the_latest(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake(monkeypatch, result(CASH_IN))
    trail = TOOL.run(TOOL.input(proposal=PROPOSAL, rows=5), ctx(tmp_path))
    assert [entry.first_seen[11:] for entry in trail.entries] == [
        "15:13:01.247",
        "15:13:01.434",
        "15:13:01.440",
        "16:50:22.584",
        "16:50:22.585",
    ]
    assert trail.skipped == 2
    assert trail.notes == [
        "2 rows in the middle are not shown: narrow with --stage, --start and --end, or raise --rows"
    ]
    shown = (TOOL.render(trail) if TOOL.render else "").splitlines()
    at = shown.index("  … 2 rows not shown …")
    assert "15:13:01.440" in shown[at - 1] and "16:50:22.584" in shown[at + 1]


def test_nothing_found_says_what_to_check(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    stub = fake(monkeypatch, result([]))
    params = TOOL.input(
        proposal=f" {PROPOSAL} ", env="prod", start="2026-12-01 09:00", end="2026-12-02 09:00"
    )
    trail = TOOL.run(params, ctx(tmp_path))
    call = stub.calls[0]
    assert (call["project"], call["logstore"]) == ("platform-prod-aliyun-logs", "platform-pms-prod")
    assert (call["query"], call["start"], call["end"]) == (
        f'"{PROPOSAL}"',
        "2026-12-01 09:00",
        "2026-12-02 09:00",
    )
    assert (trail.lines, trail.first_seen, trail.entries, trail.requests) == (0, None, [], [])
    assert trail.notes == [
        f"no line names {PROPOSAL} in this window: check the id and the --env, or widen --hours"
    ]
    assert (TOOL.render(trail) if TOOL.render else "") == (
        f"# PROD proposal {PROPOSAL}\n"
        "window 2026-12-03 17:00:00 to 2026-12-10 17:00:00 (Manila)\n"
        "0 lines name it\n"
        "console: https://sls.console.alibabacloud.com/lognext/project/platform-prod-aliyun-logs/logsearch/"
        "platform-pms-prod?slsRegion=ap-southeast-1&encode=base64&queryString=IjExMjA4ODY5ODg3MDAwMSI%3D"
        "&queryTimeType=99&startTime=1796288400&endTime=1796893200\n"
        f"note: no line names {PROPOSAL} in this window: check the id and the --env, or widen --hours\n"
    )


def test_a_proposal_with_more_lines_than_the_limit_is_read_from_both_ends(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    polls = [poll(f"2026-12-09 10:{minute:02d}:00", "PENDING", minute, 150) for minute in range(6)]
    done = poll("2026-12-09 10:06:00", "SUCCESS", 6, 150)
    earliest = [*polls[0], *polls[1]]
    latest = [*polls[5], *done]
    stub = fake(monkeypatch, result(earliest, truncated=True), result(latest[::-1], truncated=True))
    trail = TOOL.run(TOOL.input(proposal=CASH_OUT, limit=6, hours=2), ctx(tmp_path))
    assert [(call["limit"], call["minutes"], call.get("newest_first", False)) for call in stub.calls] == [
        (6, 120, False),
        (6, 120, True),
    ]
    assert (trail.lines, trail.truncated) == (12, True)
    assert (trail.first_seen, trail.last_seen) == ("2026-12-09 10:00:00.100", "2026-12-09 10:06:00.310")
    assert [(entry.count, entry.first_seen[11:], entry.last_seen[11:]) for entry in trail.entries] == [
        (4, "10:00:00.300", "10:06:00.300"),
        (3, "10:00:00.310", "10:05:00.310"),
        (1, "10:06:00.310", "10:06:00.310"),
    ]
    assert trail.entries[0].text == "event: arx-out cashout query success, durationMs=150"
    assert trail.entries[1].text.endswith('"status":"PENDING","attempt":5}')
    assert trail.entries[2].text.endswith('"status":"SUCCESS","attempt":6}')
    assert trail.notes == [
        "the proposal has more lines than --limit 6 holds from each end: the earliest and the latest "
        "were read, and lines between 2026-12-09 10:01:00 and 2026-12-09 10:05:00 are missing; narrow "
        "with --start and --end, or raise --limit"
    ]
    assert "12+ lines name it" in (TOOL.render(trail) if TOOL.render else "")


def test_two_pulls_that_meet_hold_every_line(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    polls = [poll(f"2026-12-09 10:{minute:02d}:00", "PENDING", minute, 150) for minute in range(3)]
    everything = [line for round_ in polls for line in round_]
    stub = fake(
        monkeypatch, result(everything[:6], truncated=True), result(everything[2:][::-1], truncated=True)
    )
    trail = TOOL.run(TOOL.input(proposal=CASH_OUT, limit=7), ctx(tmp_path))
    assert len(stub.calls) == 2
    assert (trail.lines, trail.truncated, trail.notes) == (9, False, [])
    assert [(s.name, s.count) for s in trail.stages] == [("query", 6), ("other", 3)]


def test_two_pulls_that_only_touch_in_one_second_may_miss_lines_of_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    polls = [poll(f"2026-12-09 10:{minute:02d}:00", "PENDING", minute, 150) for minute in range(3)]
    earliest = [*polls[0], polls[1][0]]
    latest = [polls[1][2], *polls[2]]
    fake(monkeypatch, result(earliest, truncated=True), result(latest[::-1], truncated=True))
    trail = TOOL.run(TOOL.input(proposal=CASH_OUT, limit=4), ctx(tmp_path))
    assert (trail.lines, trail.truncated) == (8, True)
    assert "lines between 2026-12-09 10:01:00 and 2026-12-09 10:01:00 are missing" in trail.notes[0]


def test_a_pull_that_fits_is_read_once(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    stub = fake(monkeypatch, result(CASH_IN))
    TOOL.run(TOOL.input(proposal=PROPOSAL), ctx(tmp_path))
    assert len(stub.calls) == 1 and "newest_first" not in stub.calls[0]


def test_an_id_that_could_not_be_quoted_into_a_query_is_refused() -> None:
    with pytest.raises(ValidationError, match="is not an id PMS logs"):
        TOOL.input(proposal='1" OR "x')
    with pytest.raises(ValidationError, match="is not an id PMS logs"):
        TOOL.input(proposal=PROPOSAL, also=["two words"])
    with pytest.raises(ValidationError, match="is not an id PMS logs"):
        TOOL.input(proposal="")
    with pytest.raises(ValidationError, match="bad time"):
        TOOL.input(proposal=PROPOSAL, start="yesterday")


def test_a_failed_pull_names_the_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake(monkeypatch, ToolError("the SLS sign-in is missing: run shed sls-login"))
    with pytest.raises(ToolError, match="prod: the SLS sign-in is missing"):
        TOOL.run(TOOL.input(proposal=PROPOSAL, env="prod"), ctx(tmp_path))
