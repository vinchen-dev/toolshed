# Meegle to-do stops at development: a work item whose development is done is not tracked, and each node-flow step is read from Meegle

Status: draft, written on 2026-12-18. Triage: ready-for-agent. The scope (stop tracking once development is done, so a Story waiting in Code Review is not tracked) and the test seam (the tool's `run()` through the fake Claude Code session) were approved by Vince on 2026-12-18 (both recommended options). No issue tracker is configured for this repo, so this file is the spec. Words in this spec (owner, personal bot, default chat, Meegle to-do, step, assignment alert, untouched, morning reminder) are defined in `GLOSSARY.md`. "Finished work" is new, and the build adds it there. It extends `docs/specs/meegle-todo-alerts.md`, whose rules stand except where this file says otherwise.

## Problem Statement

Vince asked: "in meegle no need to track if its dev done or code review done check meegle". `meegle-todo` already drops any step whose name says Done (Dev Done, Testing Done, Done). A Master Story, though, has no Done step between development and review. Its node flow is Story Planning → In Development → Code Review → Done, and the owner, as Tech Lead, owns both In Development and Code Review. Development finishing never reads as finished to the tool, so the Story stays on the to-do through Code Review and shows in the morning reminder.

Meegle, checked on 2026-12-18, shows the tool also gets node-flow steps wrong. Meegle's to-do answers only with the scope `all` (the narrower scopes answer nothing, as found on 2026-12-09). That scope lists every node the owner owns that is not finished, including nodes not reached yet, and it lists them before the current one. The tool keeps the first listed node that is not Done, so:

- Story 16795363 ("Report download: Make the pms-report-prod OSS bucket private…") has been listed at "Code Review" in every successful run since 2026-12-15. In Meegle its current node is In Development (doing), and Code Review has not started.
- Story 16727704 ("Transaction page: mirror the withdrawal totals fix…") was already listed at "Code Review" in the 15:23 run on 2026-12-15, though its development finished only at 15:30 that day. Its code review finished at 10:04 on 2026-12-18, and the item is now Done. The 09:47 run failed (connector not available), so the record still holds it at Code Review. The next good run drops it as moved on, as today's rules already do.

So the owner is reminded about work they consider over, and the step the tool shows can't be trusted to say whether development is done.

## Solution

A work item stops being tracked once its development is done. A step whose name says Done is finished work, as it is now, and so is a step named Code Review: by then development is over. Work items at finished work are left out everywhere: they are not listed, alerted, reminded or shown on the page. One that reaches such a step drops off quietly, as moved on. One sent back to development is announced again as assigned.

The tool decides this from Meegle, not from the to-do's labels. For a node-flow work item, its step is the node Meegle reports as current, provided the owner owns it, never just the first node the to-do lists. A work item whose current node the owner does not own is not on the to-do, as the glossary and the alerts spec already define it. Story 16795363 is listed at In Development until its development is done, and then it drops off. State-flow work items (the Finance AI tasks, the weekly reports) are unchanged: the to-do already shows their one current state.

## User Stories

1. As the owner, I want a Story whose development is done to leave my Meegle to-do, so that I only track work I still have to build.
2. As the owner, I want a Story waiting in Code Review left out of the morning reminder, so that the reminder lists only open development work.
3. As the owner, I want no assignment alert when a Story reaches Code Review, so that my own progress doesn't post to the default chat.
4. As the owner, I want a Story whose code review is done (it reached Done) to stay left out, so that finished Stories never come back.
5. As the owner, I want Dev Done, Testing Done and Done steps still left out, so that the change only adds to what is hidden.
6. As the owner, I want a Story that is still in development listed at In Development, not at Code Review, so that the step I see is the one Meegle shows.
7. As the owner, I want the step of a node-flow work item read from Meegle's current node, so that a node not reached yet is never shown as where the work stands.
8. As the owner, I want a Story whose current node someone else owns left out, even when I own a later node of it, so that I'm not told about work that isn't mine yet.
9. As the owner, I want an assignment alert when a Story's current node becomes one I own (for example In Development after Story Planning), so that I hear about work when it actually reaches me.
10. As the owner, I want an assignment alert when a Story is sent back from Code Review to In Development, so that I know development is mine again.
11. As the owner, I want a Story that moves from In Development to Code Review counted as moved on, so that the run's counts show it left because the work progressed.
12. As the owner, I want a Story I held whose current node now belongs to someone else announced as "No longer assigned to you", naming that node's owners, so that it reads the same as when a work item leaves the to-do.
13. As the owner, I want a held Story whose step was shown wrongly corrected without a message, so that the fix itself doesn't post anything.
14. As the owner, I want a held Story already past development when this change first runs to drop off quietly, so that the upgrade doesn't post a burst of messages.
15. As the owner, I want the plain run (`shed meegle-todo`, without `--notify`) to list the same items and steps as the scheduled job, so that what I check by hand matches what the job tracks.
16. As the owner, I want the dashboard page to show the same items and steps, so that the page, the reminder and the alerts agree.
17. As the owner, I want untouched to count only work items still in development, so that the untouched count means something.
18. As the owner, I want a run with nothing new to cost no more than it does now, so that the hourly job stays cheap.
19. As the owner, I want a Story looked up again only when its nodes on the to-do change, or once an hour with the last-change times, so that Meegle isn't asked about every Story on every run.
20. As the owner, I want a Story the to-do lists only under Code Review or Done left out without any lookup, so that finished work costs nothing to skip.
21. As the owner, I want a Story that is left out because its development is done kept out on the next runs without asking Meegle again, so that it isn't looked up on every run while it sits in review.
22. As the owner, I want a note in the run when more Stories need a lookup than one run asks, saying the next run looks at the rest, so that a delay is visible rather than silent.
23. As the owner, I want a new Story that hasn't been looked up yet left out until it is looked up, so that it isn't announced at the wrong step.
24. As the owner, I want a Story whose details Meegle refuses to show kept at the to-do's step, with a note, so that work isn't dropped silently because one read failed.
25. As the owner, I want the weekly report check left as it is, so that "not done" still means none of last week's reports is in a Done step.
26. As an agent running `shed meegle-todo --json`, I want the result's shape unchanged, so that callers of the tool keep working.
27. As an agent, I want the README and the design record to say that Code Review counts as finished work and that node steps come from Meegle's current node, so that I can explain why a Story is missing from the list.

## Implementation Decisions

- **Finished work** is a step whose name contains "Done" (unchanged) or "Code Review", matched without regard to case, in either flow. The one rule that already says whether a step is finished gains Code Review, so the alerts, the morning reminder, the page and the plain run all follow it. Matching on a name is the existing design ("Done steps are finished work", 2026-12-09), and Vince named code review on 2026-12-18.
- **A node-flow work item's step is its current node**, as Meegle reports it, provided the to-do also lists that node for the item (the to-do lists only nodes the owner owns, so that confirms the owner owns it). If several current nodes qualify, the first that is not finished work is the step. If none qualifies, the item is not on the to-do.
- **Where the current node comes from.** The current nodes come from the same work item brief the tool already reads for items that left the to-do: its list of current nodes with their owners. On 2026-12-18 it named In Development for 16795363 and no node for 16727704, whose status is Done. These lookups join the existing second (details) session, so no third session is added.
- **Which work items are looked up.** A node-flow item is looked up only when the to-do lists it under at least one node that is not finished work. Items listed only under Code Review or Done steps are left out with no lookup, as Done steps are today. State-flow items are never looked up: the to-do already shows their current state.
- **When they are looked up.** An item is looked up when the record has no answer for it yet, when the set of nodes the to-do lists for it differs from the set at its last lookup, and on the hourly read that also asks last-change times. Between those, the record's last answer stands. A run with nothing due still starts only the one session that reads the to-do.
- **A cap per run.** At most 20 items are looked up in one run, sharing the cap with the items that left (both use the same brief). When more are waiting, the run notes how many the next run looks at. A new item still waiting for its lookup is left out until then. A held item waiting for its lookup keeps its recorded step.
- **What a lookup decides, for an item on the to-do:**
  - The current node is one the owner owns and is not finished work: the item is on the to-do at that step. If it is new, it is announced as assigned (the first-run and watched-again rules are unchanged). If it is held, its step is updated silently.
  - The current node is one the owner owns but is finished work (Code Review): the item is off. If it is held, it is noted as moved on, which posts nothing.
  - No current node is one the owner owns (a later node isn't reached yet, or the current node is someone else's): the item is off. If it is held, the verdict is the same as for an item that left the to-do, read from the same brief. If its old step is still current with other owners, it is "No longer assigned to you", naming them. Otherwise it moved on.
  - Meegle refuses the brief (not found or no permission): the item keeps today's rule (the first listed node that is not finished work), and the run notes it. Any other failure fails the run, as for items that left.
- **The record** keeps, for each node-flow item it has looked up, the node names the to-do listed at that lookup, the current step it found (or that the owner holds none), and when. Items left out are kept too, so they aren't looked up on every run. An entry goes once the item is no longer on the to-do. Existing records load as they are (the new part starts empty), so the first run after the change looks up the held node-flow items once, within the cap.
- **The first run after the change** posts nothing for held items. A held Story now past development leaves as moved on, and a held Story shown at the wrong step gets its current step. Today that means 16795363 moves to In Development, and 16727704 (already Done) leaves as moved on, as it would anyway.
- **Unchanged:** the tool's inputs and its JSON result's shape (so its version stays 0.1.0), the reading of the to-do with scope `all`, how state-flow steps are read, the weekly report check, the assignment alert texts and batching, the morning reminder's layout, and the dashboard page's code (it shows what the record holds).
- **Docs in the same change:** the README's Meegle to-do bullet on Done steps names Code Review too, and says node-flow steps are Meegle's current node. The design record's "Done steps are finished work" entry gains Code Review (Vince, 2026-12-18), the reason the current node must be read, and when it is read. `GLOSSARY.md` gains **Finished work** (a step whose name says Done or Code Review; work items there are not tracked). `CHANGELOG.md` gains a line under Unreleased.

## Testing Decisions

- A good test drives `meegle-todo` the way the scheduled job and the owner do: `run()` with a fake Meegle behind the fake Claude Code session. It checks only what the owner sees: the items and steps listed, the counts, the messages the personal bot posted, the morning reminder, and the notes. It never checks the record's fields or a reading helper directly.
- **One seam:** the tool's `run()` through the existing fake Claude Code session and fake Meegle, approved by Vince on 2026-12-18. The fake Meegle grows in two ways. Its brief answers current nodes for items still on the to-do, not only for items that left. A node-flow item can also have nodes not reached yet that come before or after its current node, listed before the current node the way Meegle listed them on 2026-12-10 and 2026-12-18.
- Tests to add:
  - A Story in development whose Code Review and Done nodes are also listed (the 16795363 shape) is listed at In Development, not Code Review.
  - A Story whose current node is Code Review is not listed, announced, reminded or counted as untouched.
  - A held Story that moves from In Development to Code Review leaves quietly: counted as moved on, nothing posted.
  - A Story sent back from Code Review to In Development is announced as assigned at In Development.
  - A Story whose current node is Story Planning, owned by someone else, is left out even though the owner owns In Development ahead. When it reaches In Development it is announced.
  - A held Story whose current node now belongs to someone else is announced as "No longer assigned to you", naming them.
  - A Story listed only under Code Review and Done asks Meegle nothing about it.
  - A node-flow item whose listed nodes haven't changed is not looked up again before the hourly read. One whose listed nodes changed is looked up in that run.
  - A run with nothing due starts one session (the existing quiet-run test keeps passing as is).
  - State-flow items are never looked up, and Dev Done, Testing Done and Done are still left out.
  - On the first run after the change (a record without lookups), a held Code Review Story leaves quietly and a held Story at the wrong step is corrected, with nothing posted.
  - With more than 20 items to look at, 20 are looked at, the note says how many the next run looks at, and the rest follow.
  - A brief Meegle refuses keeps the to-do's step and adds a note.
  - The plain run without `--notify` lists the same steps and posts nothing.
- Prior art in the same test file: "a node item also listed for its end node is announced at its current step", "a node item listed only for its end node is left off", "a work item whose step moved on is not announced", "leaves out items in a finished state and items someone else owns", "more than twenty items leaving at once are looked at twenty a run", and "a quiet run starts one read-only session".

## Out of Scope

- A page setting to choose which steps count as finished work. The rule is fixed by name, as the Done rule is.
- Other steps after development (testing, QA, UAT) unless their name says Done or Code Review.
- Whether the owner's own share of a node with several owners is finished (In Development on 16795363 is owned by Vince and Rafael). A node counts as current until Meegle moves the work item on.
- Asking the to-do with another scope: the narrower scopes answered nothing on 2026-12-09.
- The weekly report check, which still means "in a Done step".
- Any write to Meegle, and any change to how the job reaches Meegle (the claude.ai connector session).
- Other tools (`lark-track`, `meegle-search`, `meegle-item`).

## Further Notes

- **Checked in Meegle on 2026-12-18**, through the claude.ai Meegle connector:
  - The to-do (scope `all`, two pages, 83 rows) listed 16795363 twice: "Code Review" first, then "In Development". Its node details showed Story Planning finished, In Development doing, Code Review not started, and Done not started (owned by the project manager).
  - 16727704 is no longer on the to-do. Its brief shows status Done and no current node. Its nodes show In Development finished on 2026-12-15 at 15:30 Manila and Code Review finished on 2026-12-18 at 10:04 Manila.
  - The Finance AI task flow is To Do → In Progress → Dev Done, with no code review state. The current rule already hides Dev Done.
  - The record's last good read was at 08:38 Manila, and the 09:47 run failed because the connector's tools were not available.
- The vault note `meegle-connector-quirks` could gain one line: the to-do with scope `all` lists nodes not reached yet before the current one. That belongs to an `/obsidian-audit` run, not this build.
- **Decisions**
  - 2026-12-18. Vince: "in meegle no need to track if its dev done or code review done check meegle". Q: what stops being tracked? A: once development is done, so a Story waiting in Code Review is not tracked, and Done stays hidden (recommended option).
  - 2026-12-18. Q: test seam? A: the tool's `run()` through the fake Claude Code session and fake Meegle, extended for current nodes and nodes listed before the current one (recommended option).
