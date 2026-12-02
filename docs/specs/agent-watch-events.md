# Agent watch events: sessions tell the shed when something changes, so the scan stops running every minute

Status: draft, 2026-11-26. Triage: needs Vince's go-ahead to build. Builds on `docs/specs/agent-watch.md`, which stays the spec of record for the tool itself; this file covers only how and when a snapshot is taken.

## Problem Statement

The Agents page is fed by one scan of the machine every minute: 1,440 scans a day, whether or not anything happened. Most of them find nothing new. And when something does happen (a session finishes its turn, asks for an approval, starts a subagent), the page still learns about it only at the next minute's scan.

On 2026-11-26 Vince asked whether the agents can let the shed know instead of being polled. Claude Code can: it has hooks that fire at the moment a session starts, takes a prompt, needs an approval, finishes a turn or ends. Nothing fires for a session that hangs or whose process dies, and Codex has no free hook to use, so a timed scan cannot go away entirely. It can become much rarer.

## Solution

Claude Code sessions report their lifecycle events to the dashboard. An event does one thing: it makes the dashboard take an `agent-watch` snapshot a moment later. The snapshot is the same scan as today and decides every state by the same rules. The open Agents page already picks up a new snapshot within about three seconds, so a change shows within seconds of happening.

Because events now carry the changes, the timed scan drops from every minute to every five minutes. It remains for what nobody reports: sessions that hang or crash, background commands, and Codex sessions.

`shed update` installs the hooks in the Claude Code user settings, beside the hooks already there, and removes them again when the machine no longer has an `agent-watch` job.

## User Stories

1. As a developer, I want the Agents page to change within seconds of a session finishing its turn, so that I do not wait for the next minute's scan.
2. As a developer, I want a session that asks for an approval or an answer to show as needing input within seconds, so that I notice a blocked session sooner.
3. As a developer, I want a new session, a new subagent and a finished subagent to appear on the page within seconds, so that the tree follows the work as it is delegated.
4. As a developer, I want a session that ends to move to the ended list within seconds, so that the live list is not out of date.
5. As a developer, I want the machine scanned far less often when nothing is happening, so that a quiet night is not 1,440 scans.
6. As a developer, I want a stuck or crashed session still flagged without any event, so that the tool keeps doing the one thing no session can report about itself.
7. As a developer, I want Codex sessions still listed, so that moving Claude Code to events does not cost me the other CLI.
8. As a developer, I want a burst of events (twenty subagents starting at once) to cause one snapshot, not twenty, so that events never scan more than polling did.
9. As a developer, I want a session never delayed or disturbed by reporting an event, even when the dashboard is stopped or slow, so that watching my agents cannot slow them down.
10. As a developer, I want the event to carry nothing into the shed's records, so that my prompts and replies are not copied anywhere new.
11. As a developer, I want `shed update` to add the hooks for me and leave my other hooks and settings exactly as they are, so that every machine is set up the same way by the command I already run.
12. As a developer, I want `shed update --dry-run` to say what it would add, so that I can see the change before it touches my Claude settings.
13. As a developer, I want the hooks removed when I remove the `agents` job, so that sessions do not keep posting to a dashboard that no longer listens for them.
14. As a developer, I want the states, the reasons and the layout of the page to stay exactly as they are, so that this change is about timing only.
15. As a developer, I want the page to keep saying how old its snapshot is, so that with a five-minute timer I never read an old snapshot as live.
16. As a maintainer, I want the event path tested without a live Claude Code session, a real clock or a real settings file, so that the gate stays offline and fast.
17. As a maintainer, I want the design record and README to say why the scan was kept and why events only trigger it, so that a later change does not reopen these decisions.

## Implementation Decisions

### What an event is and does

- An event is only a trigger. The dashboard reads nothing from it, stores nothing from it and decides no state from it. This was Vince's choice on 2026-11-26 ("take a snapshot at once") over also trusting what the event says.
- The snapshot an event causes is an ordinary run of the job: the same tool, the same arguments from the cron file, the same record saved with the job's `keep`. Nothing downstream can tell an event snapshot from a timed one, and nothing needs to.
- The tool's inputs, result and version do not change. Neither do the view, the skill or the state rules.

### Which events

- Reported: session start, session end, prompt submitted (a turn begins), turn finished, turn failed on an API error, permission request, notification (which covers a waiting approval or question), subagent start and subagent stop. In Claude Code's names: `SessionStart`, `SessionEnd`, `UserPromptSubmit`, `Stop`, `StopFailure`, `PermissionRequest`, `Notification`, `SubagentStart`, `SubagentStop`.
- Not reported: tool calls. A busy session makes them many times a minute, and each would ask for a scan. The cost is stated under Further Notes.
- The list of events belongs to the tool: a constant in the tool's folder, read by the host through the registry. The host owns the mechanics and does not name events itself.

### Transport

- Each hook is a Claude Code HTTP hook: Claude Code posts the event to the dashboard itself, with no process started per event. The address is the dashboard's default, `http://127.0.0.1:8765/events/agent-watch`.
- The dashboard answers at once with an empty success, before doing any work, and takes the snapshot on its own thread afterwards. The dashboard already serves each request on its own thread, so an event does not wait behind a page being drawn.
- Each hook has a two-second time limit. A stopped dashboard refuses the connection immediately, and Claude Code treats a refused or failed post as an error that does not block the session. A dashboard that hangs can cost a session at most two seconds per event.
- The body Claude Code posts includes prompt text and the last reply. The dashboard reads and discards it. Nothing from it is written to a file, a log or a run record.

### The endpoint

- `POST /events/<tool>` on the dashboard. It is a host feature that knows nothing about agents: an event for a tool asks for a run, soon, of every enabled job in the cron file that runs that tool. With one `agents` job that is one run.
- A tool with no job, or an unknown tool, is answered the same empty success and nothing runs. A hook must never see an error because of how a machine is configured.
- It uses the same path as the dashboard's "Run now" button and the same lock as the scheduler, so an event snapshot never overlaps a timed run of the same job.

### Coalescing

- The first event of a burst starts a short settle delay (two seconds to begin with). Events that arrive during the delay are absorbed. When it ends, one snapshot is taken. The delay also gives Claude Code time to write the registry record and transcript lines the scan reads.
- A snapshot does not start sooner than a minimum gap after the previous one started (ten seconds to begin with). An event that arrives inside the gap, or while a snapshot is running, is not lost: one more snapshot follows as soon as the gap allows.
- So the last event of any burst is always followed by a snapshot, and events can never cause more than six snapshots a minute however many sessions are busy. Both numbers are named constants to tune from recorded runs.

### The timer and the kept runs

- The `agents` job changes from every minute to every five minutes in Vince's cron file (his choice on 2026-11-26). The README's lines change with it.
- With a five-minute stall threshold, a session that hangs and sends nothing is flagged five to ten minutes after it went quiet, where it was five to six. Any other session's event also re-scans it, so on a busy machine it is usually sooner.
- `keep` stays at 1,440 runs. With 288 timed runs a day that still covers a day until events add more than about 1,150 snapshots in one day. The page was measured with 1,440 runs, so the number is not raised blind; see Further Notes.

### Installing the hooks

- `shed update` gains one step that merges the hooks into the Claude Code user settings file (`~/.claude/settings.json`), Vince's choice on 2026-11-26 over pasting lines from the README.
- One hook group per reported event, each holding the HTTP hook above. A group is recognised as the shed's by its address. Every other hook, and every other key in the file, is left exactly as it is.
- The step is idempotent. A second run changes nothing and does not rewrite the file. An entry of the shed's that differs from the current form is replaced by the current form.
- The hooks are installed only when the cron file has an enabled job that runs `agent-watch`. When it has none, the step removes the shed's hooks if they are there. `shed cron uninstall` removes them too.
- The file is written only when the merge changes it, in one atomic replace, and the previous content is kept beside it as a backup. If the file is not valid JSON, or its `hooks` value is not an object, the step changes nothing and says so; it never repairs a settings file.
- `shed update --dry-run` prints what the step would add or remove and writes nothing.
- The settings file location can be pointed elsewhere for tests, like the other folders `shed update` touches.
- Codex gets no hook. Its single notify slot is taken by the Computer Use app on this machine, and the timed scan already covers Codex sessions.

### Records

- The design record gains a section: why events only trigger the scan, why the scan stays, why tool calls are not reported, the coalescing rule, and that `shed update` now edits the Claude Code settings file. The original spec's "push alerts are out of scope" still stands: this is the watcher being told sooner, not the person.
- The README gains the event hooks under `shed update`, the five-minute cron lines, how to remove the hooks by hand, and the note that a tunnelled dashboard exposes the event address the same way it exposes "Run now".
- The changelog lists the change under Unreleased. No tool version changes.

## Testing Decisions

- A good test drives the dashboard through its HTTP surface and `shed update` through its run function, and asserts on what a caller can see: the answer to a post, which jobs ran and how many times, and the content of the settings file. It does not assert on how the coalescer keeps its state.
- Two seams, both existing shapes:
  - The dashboard seam: the UI server started on a temporary cron file, state folder and tools folder, as the existing UI tests do, with the job run replaced by a recorder and the coalescer's clock and timer replaced by a fake that the test advances. No test sleeps.
  - The update seam: `run_update` with the settings file, cron file and command runner pointed at temporary paths and a recorder, as the existing update tests do.
- Dashboard tests, one behaviour each:
  - a post to the event address is answered at once with an empty success, and no job has run yet;
  - after the settle delay one snapshot of the `agent-watch` job has run;
  - ten posts inside the settle delay cause one snapshot;
  - a post inside the minimum gap causes one more snapshot when the gap ends, and not before;
  - a post while a snapshot is running causes exactly one more after it;
  - two enabled jobs of the same tool both run; a disabled one does not;
  - a post for a tool with no job, and for an unknown tool, is answered with the same empty success and nothing runs;
  - the posted body is found in no file under the state folder and in no run record;
  - a job that fails on an event snapshot is recorded as a failed run and the next event still works.
- Update tests:
  - the hooks are added to a settings file that has other hooks and other keys, and those are byte-for-byte what they were;
  - a second run leaves the file untouched (same content, not rewritten);
  - an older form of the shed's entry is replaced by the current one;
  - with no `agent-watch` job the hooks are not added, and existing ones are removed while other hooks stay;
  - a file that is not valid JSON, and one whose `hooks` is not an object, is left as it is with a message, and the run goes on;
  - a missing settings file is created with only the hooks;
  - the previous content is kept as a backup when the file changes;
  - dry run prints the planned change and writes nothing.
- Checks that need a live Claude Code session, done by hand during the build:
  - each reported event reaches the dashboard from a terminal session;
  - what a session shows, if anything, when the dashboard is stopped and the post is refused;
  - whether a session started from the VS Code extension sends the same events;
  - the time from an event to the change on the open Agents page;
  - how many event snapshots one working day adds, to judge `keep`.
- Prior art: the UI tests that drive "Run now" and the tunnels page through the server, the update tests with a command recorder, and the `sls-login` tests that replace a clock seam.

## Out of Scope

- Deciding states from what an event says ("waiting for approval", "finished"). It would make those two exact, and was set aside on 2026-11-26 for the smaller change.
- Reporting tool calls, and any refresh of a long turn's activity line between snapshots.
- Codex events.
- Telling the person: desktop notifications, Lark messages, phone push. Mac notifications were set up and removed again on 2026-11-26 at Vince's request; they were not what he meant.
- A time-based `keep`, and marking a run record with what triggered it.
- Events from other machines, cloud sessions or a dashboard on a port other than the default.
- Any change to the stall rule, the states, the view or the tool's inputs and result.

## Further Notes

- Facts about hooks were read from the Claude Code documentation on 2026-11-25 and 2026-11-26 (hooks reference and guide), not tested on a live build: HTTP hooks post the event as JSON; a refused, failed or non-success answer is an error that does not block; the events above exist with the fields the docs list. The docs do not say which events fire in sessions started from the editor extensions or the desktop app, which is why that is a hand check.
- What gets staler: within one long turn, the activity line, the tool-call count and the "quiet for" figures are refreshed only at a snapshot, which is now an event or the five-minute timer, where it was every minute. The page says how old its snapshot is. If that proves too coarse, the follow-up is a throttled tool-call event, not a faster timer.
- What a refused post looks like in a session is not known. If Claude Code shows a visible error for it, the rule "hooks only while the job exists" keeps that to the case where the dashboard is stopped by hand, and the hand check decides whether more is needed.
- A tunnelled dashboard exposes the event address to whoever has the tunnel's URL, as it already exposes "Run now". The address can only cause an `agent-watch` snapshot, at most six a minute, and reads nothing from the request.
- Decisions taken with Vince on 2026-11-26: agents report to the watcher instead of being polled every minute, with a lighter scan kept for what nothing reports; an event only triggers a snapshot; the timed scan runs every five minutes; `shed update` installs the hooks.
- Suggested build order: the endpoint and the coalescer with their tests; the event list beside the tool; the `shed update` step with its tests; the cron and README lines; the hand checks; the design record.
