---
name: pms-proposal-logs
description: Use when the user asks to check, pull or explain the logs of one PMS proposal (a deposit or a withdrawal) — e.g. "check logs of proposal 112088698876532", "what did we send to the merchant for this proposal", "show the cash-in request", "cash-out request logs for TP1787720757926", "query logs of this proposal", "did the merchant call back", "why is this proposal still pending". Runs the shed proposal-logs tool, which returns the proposal's SLS log lines tagged by stage (request, query, callback, token) in time order, and reports what PMS sent to the merchant, what came back and when. Read-only. For an error message or stack trace without a proposal id use sn-investigate instead.
---

# The logs of one PMS proposal

`shed proposal-logs` pulls every SLS log line that names one proposal and sorts out the traffic with the merchant: the cash-in or cash-out request, the status queries, the callbacks and the token calls. This skill is the judgment around it: which flags to use, how to read the result and how to report. Read-only: nothing here resends a request, repairs a proposal or writes to a database.

## Run it

```bash
shed proposal-logs --proposal 112088698876532                       # QAT, the last 30 days, merchant traffic
shed proposal-logs --proposal TP1787720757926 --env prod            # PROD
shed proposal-logs --proposal <id> --stage query                    # only the status queries
shed proposal-logs --proposal <id> --stage all --width 1200         # every line, with more of each payload
shed proposal-logs --proposal <id> --start "2026-12-09 15:00" --end "2026-12-09 17:00"
shed proposal-logs --help                                           # every flag with its default
```

- **The id.** Ids in the logs are all digits (`112088698876532`) or letters then digits (`TP1787720757926`). Use it exactly as given. When the user gives a player name or an amount instead, ask for the proposal id.
- **`--env qat|uat|prod`.** QAT is the default; UAT is its own logstore, so a UAT proposal has no lines in QAT. If the user did not say which environment, ask; never answer a production question from QAT.
- **The window.** The default looks back 30 days (`--hours 720`). For an older proposal raise `--hours` or pass `--start` and `--end` in Manila time.
- **`--stage`.** A plain run shows the merchant traffic and only counts the rest. `--stage all` adds the lines around it: the request from FPMS, the choice of merchant, and the sync back to FPMS. Repeat the flag to pick several stages.
- **`--raw`.** Shows each line as SLS stores it, with the scheduler's prefix or the API pod's JSON wrapper around it. A plain run shows the line the app wrote, with the proposal-id lead dropped and PMS's event lines in a short form, which is easier to read but not word for word. Use `--raw` when someone needs the actual log line, for example to quote it.
- **`--width N`.** Each line is cut at 400 characters. Raise it when the answer sits deep in a payload, such as a merchant's result code.
- **`--also <id>`.** Reads the lines of a second id too. Use it when the merchant's callback names its own transaction number instead of the proposal id; that number is in the request rows or in the `createProposal` line under `--stage all`.
- **`--json`** returns the same trail as data when you need to compute on it.

## How to read it

- The header says which way the money goes and through which gateway, when the logs say so.
- **request** is what PMS sent to the merchant for the cash-in or cash-out, and the merchant's answer to it. **query** is PMS asking the merchant how the payment stands; a scheduler repeats it, so those rows carry a count and the time of the last one. **callback** is the merchant calling PMS back. **token** is a sign-in call to the merchant made before a request.
- Rows that start with `event:` are PMS's own record of one call to the merchant: gateway, direction, stage, outcome and duration, plus the error source and the gateway's code when it failed. Read these first. An outcome of `error` with `merchant_transport` means the merchant could not be reached; `merchant_response` means it answered with an error.
- A row is the latest of the lines it folds. When a polled answer changes wording, for example from pending to success, it becomes a new row, so the time a status changed is the first time of that row.
- A stage is read from the wording of the line, so it is a reading aid. A line under `other` can still be merchant traffic written with words the tool does not know. When the tool notes that no line was read as merchant traffic, or a stage you expect is empty, rerun with `--stage all` and read the lines themselves before saying nothing was sent.
- A row marked `!`, and the "issues" list under the rows, is a line that reports a failure: PMS logged it as a warning or an error, or its label says so. The list covers every stage. A failure that shows only inside a payload, such as a result code in a merchant's answer, is not marked, so read the answers too before saying nothing went wrong.
- The last line of the result is a link to the same search in the SLS console, over the minutes the proposal's lines span. Pass it on when someone wants to read the logs themselves; it opens only for someone signed in to that console.
- A note about missing lines in the middle means the trail is longer than the tool pulls from each end. The first request and the latest state are still there. Narrow the window with `--start` and `--end` to read the middle.

## When the trail is not enough

1. **The rest of one request.** The tool lists the API requests that named the proposal, each with a trace id. `shed error-trace --match <trace id> --env <env>` shows everything that request logged, including errors and stack traces that do not name the proposal.
2. **A line you cannot place, or a stage with no lines.** Check the code for the wording. PMS logs these lines with `consoleLog(proposalId, label, payload)`, so the label in a row is the text to search for. Outbound calls live in `server/src/components/thirdpartyRequest/<gateway>/` (`cashIn.js`, `cashOut.js`) of `~/Desktop/Projects/PMS2.0_PH`, the shared dispatch in `thirdparty.js` beside them, and callbacks in `server/src/components/thirdPartyCallback/<gateway>Callback/`. The repo has a graph, so start with `shed graph-query --repo ~/Desktop/Projects/PMS2.0_PH --question "<what the gateway does on cash-in>"` and open files only where it points.
3. **Wording the logs use but the proposal's lines do not carry.** Some lines, mostly in callback handlers, are logged without the proposal id. Find their label in the code, then `shed error-trace --match "<label>" --env <env>` inside the minutes around the proposal's own lines.
4. **Why it failed, not only what was sent.** Hand over to `sn-investigate`, which adds the deployed version, the data and recent commits.

## How to report

1. Summary first, 2–3 lines: what was sent to which merchant and when, what the merchant answered, and where the proposal stands now.
2. Then the timeline, each step with its Manila time and the row it comes from: request, answer, queries (how many, over what period, what they returned), callback.
3. Say what is verified (you read the row) and what is a guess, and what would confirm the guess.
4. Say what you did not check: the other environment, a window you did not pull, lines the tool withheld.

## Gotchas

- The tool needs the SLS sign-in. When it says the sign-in is missing or expired, ask the user to run `shed sls-login` (a browser window opens for them to sign in), then rerun.
- Lines that mention passwords, OTPs, secrets or tokens are cut or withheld. Never work around that with raw `sls-logs` output, and never print account numbers, OTP digits or credentials in a report.
- "0 lines name it" proves little until the id, the environment and the window are right. Check all three before reporting that a proposal has no logs.
- Times are Manila time everywhere. Pass `--start` and `--end` as `"YYYY-MM-DD HH:MM"`.
- The stage wording was checked against PMS2.0_PH. PMS_TS and other services may log differently; there, read `--stage all`.
