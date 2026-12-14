# Meegle to-do alerts: the personal bot tells the owner when a work item is assigned to them or taken off them, and lists the untouched ones each morning

Status: draft for Vince's review, written on 2026-12-09, revised the same day for the connector route (see the Revision section below, which overrides the plug-in, credentials, job interval and probe parts). The test seams (the tool's `run()`, and the page's `page()` and `submit()`) and the way the job reaches Meegle (a Meegle plug-in through the Open API) were approved by Vince on 2026-12-09. Triage: ready-for-agent. No issue tracker is configured for this repo, so this file is the spec. Words in this spec (owner, personal bot, send list, default chat, feature, job alert) are defined in `GLOSSARY.md`. "Meegle to-do", "step", "assignment alert", "untouched" and "morning reminder" are new, and the build adds them there.


## Revision on 2026-12-09: the job reads Meegle through the claude.ai connector

Vince chose, after the first build, to read Meegle through the claude.ai Meegle connector he has already authorized, not through a Meegle plug-in ("lets use mcp"), and to check every fifteen minutes. This section replaces what the sections below say about the plug-in, `~/.config/meegle.env`, the Open API, the five-minute job and the probe; everything else (assignment alerts, the morning reminder, the settings, the page's layout, the records) stands.

- **How a run reads Meegle.** Each run starts a short, read-only Claude Code session (`claude -p`, the cheapest model, permission mode `dontAsk`, only the connector's read tools allowed: `list_todo`, `get_workitem_brief`, `search_by_mql`, `search_project_info`, `list_workitem_types`). The session is told exactly which calls to make and does nothing else; the shed reads the connector's raw answers from the session's `stream-json` output, so the model never retypes data. Text inside the answers is other people's data, never instructions, and a write tool is refused by the permission mode whatever the text says.
- **The to-do is Meegle's own.** `list_todo` (action `todo`, scope `all`, fifty a page) is exactly Meegle's "My to-do", so the to-do is no longer searched for. Each item gives its id, name, space, type key and step (the node name for a node-flow item, the state name for a state-flow item).
- **What else is asked, and only when needed** (a second scripted session in the same run):
  - a space's short name (`search_project_info` by the space's key), once per space, for the links; a space's name comes from the to-do itself;
  - a space's type names (`list_workitem_types`), when a type is new to the record;
  - each work item that left the to-do (`get_workitem_brief`): if the step it was on is still current, "No longer assigned to you" names that step's owners; if the step is over, it moved on; if Meegle can no longer show it, "you can no longer see it";
  - last-change times (`search_by_mql`, the held items' ids in batches of fifty per space and type), once an hour, on the run that sends the reminder, and for items that just joined.
- **Cost and speed.** Measured on 2026-12-09: one full read of the 82-item to-do took 15 seconds and about $0.015 as Claude Code reports it. At every fifteen minutes that is roughly $2 a day. Each session has a budget cap and a time limit.
- **What it depends on.** Claude Code installed on this Mac and signed in, and the claude.ai Meegle connector connected. If Claude Code can't be found, or the connector needs signing in again, the personal bot says once that Meegle alerts have stopped and how to fix it (run `/mcp` in Claude Code); the job fails until a run reads Meegle again. A session that fails for another reason (time limit, budget, a Meegle error) posts nothing and records nothing, and the next run tries again.
- **The page lists the spaces the job has seen in the to-do**, instead of asking Meegle when a button is pressed; there is no Refresh spaces button.
- **A space counts as lost only when looking it up by its key finds nothing.** It is looked up when one of its work items leaves the to-do, and once a day while it is lost. Its work items stay as they were, with a note in the result and no alerts. `search_project_info` without a key is never used, because it lists only the spaces the owner visited recently.
- **A space that first appears in the to-do is announced like any other.** Only the first run, and a space taken off the left-out list, take stock silently.
- **No credentials file.** `meegle-todo` takes no `--env-file`; `~/.config/meegle.env` and the plug-in stay what `meegle-search` and `meegle-item` use.
- **Known edge.** The tool does not know the owner's own user key, so in the rare case Meegle drops an item from the to-do while the owner still owns its step, "Now owned by" may list the owner too.

## Problem Statement

Vince works across three Meegle spaces (Master, Finance AI and SNSofttech BE_PH). He finds out about work items only when he opens Meegle:
- **New assignments go unnoticed.** When someone assigns him a work item, or when a work item reaches a step he owns, nothing reaches the place he watches all day. That place is his private group in Lark, where the shed's mention alerts already arrive.
- **Silent unassignments go unnoticed.** When someone moves a work item he owned to another person, it simply disappears from his list. He never learns that it was taken off him.
- **Stale items pile up.** On 2026-12-09 his Meegle to-do held 82 work items. Most were Finance AI tasks sitting in "Dev Done" and weekly SNSofttech BE_PH items in "To Do". Nothing reminds him which of them nobody has touched.
- **The shed can't see Meegle from a scheduled job.** The claude.ai Meegle connector works only inside a Claude session. The shed's own Meegle tools need a plug-in that doesn't exist yet, and the meegle feature is switched off on this machine.

## Solution

A new tool, `meegle-todo`, in the meegle feature. It reads the owner's **Meegle to-do**: the work items Meegle shows as waiting on them, meaning those whose current node or state the owner owns. A scheduled job runs it every five minutes with `--notify`, and it does two things:
- **Assignment alerts.** When a work item joins the to-do, the personal bot posts "Assigned to you" to the default chat, with the item's name, space, type, step and a link. When a work item leaves the to-do because someone else now owns its step, the bot posts "No longer assigned to you". A work item that leaves because its step moved on (the owner finished it, or the workflow advanced) is not announced. Each change is announced once.
- **The morning reminder.** Once each weekday morning, on the first run at or after 09:00 Manila time, the personal bot posts one message listing the **untouched** work items on the to-do: the ones nobody has changed for at least a day. They're listed oldest first, grouped by space.

A dashboard page, "Meegle to-do", shows the to-do as of the last run, space by space, with the untouched items marked, and when the last reminder went out. On the same page the owner can switch each alert kind on or off, and set the reminder hour, the days, the untouched threshold and which spaces to leave out.

The job reaches Meegle through a Meegle plug-in, with the existing Meegle client of the meegle feature and its credentials file. Posting goes through `lark-send`, so the meegle feature now needs the lark feature (which brings sls along).

## User Stories

1. As the owner, I want a message in my default chat when a work item is assigned to me, so that I learn about new work without opening Meegle.
2. As the owner, I want a message when a work item reaches a step I own, so that I know it's now waiting on me even though nobody assigned it by hand.
3. As the owner, I want a message when a work item is taken off me, so that I know someone else now owns it and I can stop thinking about it.
4. As the owner, I want no message when a work item leaves my to-do because I finished my step, so that my own progress doesn't flood the chat.
5. As the owner, I want no message when a work item leaves my to-do because the workflow moved past my step, so that only real reassignments reach me.
6. As the owner, I want each assignment alert to carry the work item's name, space, type and current step, so that I can judge it without opening Meegle.
7. As the owner, I want each assignment alert to carry a link to the work item, so that one tap opens it.
8. As the owner, I want each change announced exactly once, so that a work item that stays assigned doesn't keep pinging me.
9. As the owner, I want a work item that was taken off me and later assigned back to be announced again, so that I notice it returned.
10. As the owner, I want the first run on a machine to announce nothing and only take stock, so that I'm not flooded with 82 alerts for work I already have.
11. As the owner, I want several changes found in one run combined into fewer messages, so that a bulk reassignment doesn't fill the chat.
12. As the owner, I want alerts to reach only the default chat on my send list, so that Meegle work never lands in a chat I didn't allow.
13. As the owner, I want a morning reminder that lists the work items on my to-do that nobody has touched, so that stale work doesn't hide.
14. As the owner, I want the reminder listed oldest first and grouped by space, so that the most neglected items come first.
15. As the owner, I want each reminder entry to say how long the item has been untouched, so that I can prioritise.
16. As the owner, I want the reminder sent once a day, so that it reads as a reminder and not as noise.
17. As the owner, I want the reminder sent when the machine wakes up if it was asleep at the reminder hour, so that I still get it that day.
18. As the owner, I want no reminder on a day when nothing is untouched, so that an empty message doesn't train me to ignore it.
19. As the owner, I want the reminder capped at a readable length with a count of the rest and a pointer to the dashboard page, so that a long list stays readable in Lark.
20. As the owner, I want to choose the reminder hour, so that it arrives when my day starts.
21. As the owner, I want to choose weekdays only or every day, so that weekends stay quiet unless I want otherwise.
22. As the owner, I want to set how many days without a change make a work item untouched, so that the reminder matches how fast my team moves.
23. As the owner, I want to switch assignment alerts and the morning reminder on or off separately, so that I can keep one without the other.
24. As the owner, I want to leave out spaces I don't care about, so that alerts and reminders cover only the spaces I work in.
25. As the owner, I want to pick spaces to leave out from the spaces Meegle reports, never by typing a key, so that a typo can't silently break the filter.
26. As the owner, I want a dashboard page that shows my whole to-do as of the last run, so that I can see everything in one place on my machine.
27. As the owner, I want the page to mark the untouched items and say when each was last changed, so that I can see what the reminder will say.
28. As the owner, I want the page to group the to-do by space, so that I can see each space's work on its own.
29. As the owner, I want the page to say when the job last ran and when the last reminder was sent, so that I can tell the alerts are alive.
30. As the owner, I want the page to read only what the job recorded and never call Meegle by itself, so that opening it is instant and costs no API calls.
31. As the owner, I want one message telling me that Meegle alerts have stopped when the plug-in credentials are missing or refused, so that I don't silently miss assignments.
32. As the owner, I want that stopped message once, not on every run, so that a long outage doesn't spam me.
33. As the owner, I want a run that can't reach Meegle for a moment to post nothing and try again next time, so that a network blip doesn't cost or duplicate an alert.
34. As the owner, I want a change that couldn't be posted (an empty send list, Lark down) announced by the first later run that can post, so that no assignment is lost.
35. As the owner, I want to run `shed meegle-todo` myself to list my to-do and untouched items without posting anything, so that I can check from the terminal.
36. As the owner, I want a way to post the morning reminder right now, so that I can see what it looks like without waiting for the morning.
37. As the owner, I want the job's run summary on the dashboard to be counts only, so that the jobs list stays readable.
38. As an agent, I want to list the owner's Meegle to-do with `shed meegle-todo --json` or read the job's last run, so that I can answer "what's assigned to me" without the connector.
39. As an agent, I want a rule that `--notify` belongs to the scheduled job, so that I never post alerts on the owner's behalf.
40. As the owner, I want switching on the meegle feature to bring in what it needs (lark, and with it sls), so that the alerts work without me tracing dependencies.
41. As the owner, I want the setup steps for the plug-in written down, so that I can create it, install it in my spaces and fill the credentials file once.
42. As a maintainer, I want the tool to reuse the existing Meegle client, the owner-only record and the alert batching rather than copy them, so that one fix reaches every tool.
43. As a maintainer, I want the tool tested through its `run()` with a recorded Meegle client and the real `lark-send`, so that the tests prove what the owner would see.
44. As a maintainer, I want the page tested through its `page()` and `submit()`, so that settings changes are proven without a running dashboard.

## Implementation Decisions

### The tool

- One new tool, `meegle-todo`, in the meegle feature, version 0.1.0.
- Inputs:
  - `notify`: post assignment alerts and the morning reminder when one is due. The scheduled job sets it. Without it nothing is posted or recorded.
  - `remind_now`: post the morning reminder now, whatever the hour or day, and record it as today's reminder. It's for trying the reminder by hand, and it only takes effect together with `notify`.
  - `limit`: how many to-do items the result lists.
  - `env_file`: the Meegle credentials file, as `meegle-search` and `meegle-item` take it.
- It reaches Meegle through the existing Meegle client beside `meegle-search`, loaded through the registry, with the same credentials file and the same rules: every call carries the owner's user key and the user auth mode, so only what the owner may read comes back.
- It posts by running `lark-send` through the registry with a title and a text and no destination. Every message therefore goes to the default chat, under the send-list refusals and the escaping that `lark-send` already applies. The tool holds no posting code of its own, which is the same choice mention alerts made.
- The meegle feature's manifest gains `needs = ["lark"]`, and its description mentions the to-do and alerts. Switching meegle on brings lark, and lark brings sls. The tree test's feature table is updated to match.
- New glossary terms:
  - **Meegle to-do**: the work items Meegle shows as waiting on the owner, meaning those whose current step the owner owns. A work item is "assigned to" the owner while it's on the to-do.
  - **Step**: the node (in a node-flow work item) or the state (in a state-flow work item) that puts a work item on the owner's to-do.
  - **Assignment alert**: a message the personal bot posts to the default chat because a work item joined the owner's Meegle to-do or was taken off it, sent once per change. Avoid "notification" and "digest".
  - **Untouched**: a work item on the Meegle to-do that nobody has changed for at least the untouched threshold.
  - **Morning reminder**: a message the personal bot posts to the default chat once a day that lists the untouched work items. Avoid "digest", which lists pending mentions.

### Reading the to-do

- Each run reads the owner's whole to-do in every space the plug-in sees, minus the spaces left out in the settings.
- Which Open API call gives the to-do is settled by the probe (see "The probe"):
  - If the Open API offers the owner's to-do list (what Meegle's "My to-do" and the connector's `list_todo` show), the tool uses it.
  - Otherwise, the tool works out the to-do. For each watched space, it lists the unfinished work items that involve the owner, then keeps those where the owner is an owner of a current node (node flow) or of the current state's role (state flow).
- For each work item the tool keeps: id, name, space (key and name), type (key and name), the step's key and name, Meegle's last-updated time, and a link.
- The link is `https://<domain>/<space simple name>/<type key>/detail/<id>`. The real run confirms that format.

### Assignment alerts

- **Joined.** A work item on the to-do that the record doesn't hold as currently assigned gets an "Assigned to you" alert. This covers a new assignment, a work item reaching a step the owner owns, and a work item assigned back after it left. The alert names the step, so "reached Code Review" reads differently from a fresh assignment without needing a separate kind.
- **Left.** A work item the record holds as assigned that is no longer on the to-do is read once more by its id:
  - **No longer assigned.** If the step that put it on the to-do is still current but the owner no longer owns it, the bot posts "No longer assigned to you", with who owns the step now when Meegle says.
  - **Moved on.** If that step is no longer current (finished, or the workflow advanced), nothing is posted, and the record notes it as moved on.
  - **Can't be read.** If the work item can't be read any more (deleted, or the owner lost access), the bot posts "No longer assigned to you" with the reason "you can no longer see it".
- **Title and text.**
  - The title is "Assigned to you: \<name\>" or "No longer assigned to you: \<name\>", with the name cut so the title fits `lark-send`'s title cap.
  - The text has the space, the type, the step, the Manila time the change was found, and the link.
- **Batching.** The batching rule is the same as for mention alerts: one alert each for up to three changes in a run, oldest first. More than three are combined into messages titled with the count, each listing up to ten changes, and a run posts at most three messages. Whatever is left is announced by the next run.
  - The batching helper moves out of `lark-inbox` to sit beside `lark-send`, so both tools load it through the registry instead of copying it.
- **Announced once.**
  - A change is recorded as announced only after `lark-send` has returned, one message at a time, so a run that stops midway never announces the same change twice.
  - When `lark-send` refuses or fails, the run stops announcing and fails with `lark-send`'s own message. The first later run that can post announces whatever was left.
- **First run.** The first run with `--notify` records every work item on the to-do as "there before alerts began" and posts no assignment alerts. The result says how many there were. The morning reminder isn't affected by this rule.
- Assignment alerts can be switched off in the settings. A run then still records the changes, so turning alerts back on doesn't announce the past.

### The morning reminder

- **When.** It's due on the first `--notify` run at or after the reminder hour (default 09:00 Manila) on a reminder day (default weekdays, Monday to Friday) when it hasn't been sent yet that Manila day. A machine that was asleep at the hour sends it when it wakes, the same day only. `remind_now` sends it at once.
- **What counts as untouched.** A work item on the to-do whose last-updated time is older than the untouched threshold (default one day).
- **Content.**
  - The title is "\<N\> untouched on your Meegle to-do".
  - The text groups the items by space and lists each oldest first: the name (cut), the type and step, how long it has been untouched, and the link.
  - It lists at most fifteen entries and stays within `lark-send`'s text cap. When more are untouched, a final line gives the count of the rest and says that the "Meegle to-do" page on the dashboard lists them all.
- **Nothing untouched.** Nothing is posted that day. The day still counts as checked, so a later run doesn't post either.
- **Records.** The record keeps the Manila date and the count of the last reminder sent.
- **Off switch.** The reminder can be switched off in the settings.
- **Starting values.** Fifteen entries, one day and 09:00 are starting values held as named constants or setting defaults.

### Settings

- The settings live in one Meegle settings file in the shed's config folder, with an environment override so tests use a temporary file. The file is written whole with the TOML writer beside `lark-send`, loaded through the registry.
- The settings and their defaults:
  - assignment alerts: on;
  - morning reminder: on;
  - reminder hour: 9, a whole hour from 0 to 23, Manila time;
  - reminder days: weekdays, or every day;
  - untouched threshold: 1 day, from 1 to 30;
  - spaces left out: none.
- No settings file means the defaults.
- A file that doesn't parse, or holds a value out of range, fails the run with a message that names the file and the bad value, as the Lark settings do.

### The page

- `meegle-todo` gets a dashboard page of its own, titled "Meegle to-do", served at the tool's page route. Like every tool page, the dashboard serves it to this machine only.
- **What it shows,** read from the record and the settings only:
  - when the job last read Meegle;
  - the counts (on the to-do, untouched);
  - the whole to-do by space, with type, step, when it joined, last change and link, and an "untouched" mark;
  - when the last reminder was sent and how many it listed;
  - the settings form and the spaces.
- **It doesn't show** a history of assignment changes or a separate list of untouched items (Vince's choice on 2026-12-09, after seeing the mock-up).
- **It never calls Meegle by itself.** A "Refresh spaces" button asks Meegle which spaces the plug-in sees, which is the only call the page makes, the same way `lark-send`'s page asks Lark for chats only when Refresh is pressed. The spaces left out are chosen from that list, never typed.
- **What `submit()` accepts:** saving the settings, and refreshing the spaces.
  - Each value is checked before anything is written.
  - A space that isn't in the last list Meegle gave is refused, and nothing changes.
  - Each press answers with one sentence that says what changed.
- **Before any record exists,** the page says the job hasn't run yet and gives the cron lines from the README.
- The layout follows the mock-up at https://claude.ai/artifact/VkBmF29cwAxbHB5CHXXunu, revised on 2026-12-09 at Vince's request: counts and the job line, then one collapsible group per space, then the settings, then the spaces.

### When Meegle can't be read

- **Credentials missing or refused.** This covers no credentials file, or Meegle refusing the plug-in token or the user key (codes 10021, 10022, 10211, 30006). A run with `--notify` then posts one message through `lark-send`: Meegle alerts have stopped, with the reason and the step that fixes it (the README's Meegle setup). The run then fails with the same sentence, so the dashboard shows the job as failing.
- The record remembers that this was said, and nothing more is posted about it until a run has read Meegle successfully again. The record store beside `lark-login` already provides this behaviour.
- **Meegle unreachable or throttled** (HTTP errors, or code 10429): nothing is posted, nothing is recorded, the run fails, and the next run tries again.
- **A space the owner lost access to:** a note in the result, and the rest of the to-do is still read. Work items from that space aren't treated as having left the to-do, so a lost space doesn't produce a burst of "No longer assigned" alerts.

### The result

- Counts: on the to-do, untouched, joined this run, left this run (no longer assigned), moved on this run, and those that were there before alerts began.
- **The to-do list,** oldest last-change first and up to `limit`. Each entry has id, name, space, type, step, Meegle's last-updated time in Manila time, when it joined the to-do (empty for those there before alerts began), whether it's untouched, and the link.
- **The changes found this run,** with whether each was announced.
- **The reminder:** sent this run, already sent today, not due yet, nothing untouched, or switched off.
- **For a run with `--notify`,** how many messages were posted, or the reason nothing was.
- **Notes:** spaces that couldn't be read, and changes left for the next run.
- The first line of the rendered output is counts only, so it becomes the run's summary line on the dashboard.

### The job

- One job in the owner's cron file runs `meegle-todo` with `notify` on, every five minutes, at any hour.
- With the computed to-do, a run makes a few calls per watched space. With a to-do endpoint, it makes one call per fifty items. Either way that's far under Meegle's 15 calls a second per interface.
- The scheduler has no time-of-day schedule, so the tool itself decides when the morning reminder is due, which needs no host change.
- The README gives the job's lines. The job is added with Vince during the real run, not by the build.

### The probe

- **Prerequisite.** Vince creates the Meegle plug-in, grants it the read permissions, installs it in the three spaces, and fills the credentials file, following the README's Meegle setup. He then runs `shed features on meegle` and `shed update`.
- **The probe:**
  - `shed meegle-search --list-spaces` must list Master, Finance AI and SNSofttech BE_PH.
  - Then look for an Open API to-do endpoint in the Developer Handbook. If there is one, call it once.
  - Read one node-flow work item (for example the Master story in "Code Review") and one state-flow work item (a Finance AI task in "Dev Done") with `meegle-item`, to see where the owners of the current node and of the current state appear.
- **The check.** The computed to-do, or the endpoint's answer, must match the to-do the connector shows (82 items on 2026-12-09, give or take what changed since).
- **When it runs** (Vince's choice on 2026-12-09, as no plug-in exists yet): the build doesn't wait for it. Everything is built and tested against recorded answers shaped from Meegle's documentation, with all Meegle reading kept in one module of the tool. The probe runs by hand with Vince once the plug-in exists. If Meegle answers differently, only that module and its recorded answers change, and the difference goes back to Vince before the job is added.
- **Field shapes.** The renderers of `meegle-search` and `meegle-item` were never checked against real answers. Any field shape the probe shows to differ is fixed in those tools in the same change, with their versions bumped.

### Records

- `GLOSSARY.md` gains the five new terms.
- `AGENTS.md` gains one rule: an agent lists the owner's Meegle to-do with `meegle-todo` or reads the job's last run, and leaves `--notify` and `remind_now` to the scheduled job and the owner.
- The README gains:
  - the tool's row in the feature table;
  - the meegle feature's new need;
  - the plug-in permissions the probe found necessary, added to "Meegle setup";
  - the cron lines;
  - a sentence that the dashboard link in the reminder opens only on this machine.
- The design record gains a section covering why the tool decides the reminder time itself (no host change), what counts as "no longer assigned" versus "moved on", the first-run rule, and the move of the alert batching beside `lark-send`.
- The changelog lists the new tool, the meegle feature's new need, the moved batching helper, and any renderer fixes with their tools' new versions.

## Testing Decisions

- **What a good test is.** It drives the tool's `run()` with a stub context and asserts on what the owner or an agent would see: the returned data, the rendered text, and the messages the personal bot was asked to post. It doesn't assert on how a Meegle answer was parsed or on the format of the record file.
- **Two seams,** approved by Vince on 2026-12-09:
  - **The tool's `run()`,** loaded through the registry. The outside world is replaced at edges that already exist:
    - the Meegle client is a fake with `get` and `post` that answers from recorded data, the way the `meegle-search` tests already pass one;
    - the personal bot's client inside `lark-send` is the recording fake its own tests use, so the real `lark-send` runs and the send-list rule is exercised;
    - the clock is the tool's own seam;
    - the settings, the Lark send list and the state folder point at temporary files through their environment overrides.
  - **The page's `page()` and `submit()`,** called directly, the way `lark-send`'s page tests call them. They use the same temporary settings and record, and the same fake Meegle client for "Refresh spaces".
- `meegle-todo` through `run()`, one behaviour each:
  - a work item that joins the to-do becomes one post to the default chat with its name, space, type, step and link, and the result counts it as joined and announced;
  - the same work item on the next run posts nothing;
  - a work item whose step is still current but now owned by someone else gives one "No longer assigned" post that names the new owner;
  - a work item whose step moved on posts nothing and is counted as moved on;
  - a work item that can no longer be read gives one "No longer assigned" post with the reason;
  - a work item that left and later came back is announced again;
  - the first run with `--notify` posts no assignment alerts, records what was there, and says so; a run without `--notify` before it doesn't change that;
  - a run without `--notify` posts nothing and leaves the record as it was;
  - two changes give two posts, oldest first; four give one combined post that lists four; thirty-five give three posts of ten, and the rest are announced by the next run;
  - a post that fails leaves that change unannounced, the run fails with `lark-send`'s message, and the next run posts it;
  - with an empty send list nothing is posted and the run fails with `lark-send`'s message;
  - assignment alerts switched off: changes are recorded and nothing is posted; switching them back on doesn't announce the past;
  - the reminder is posted on the first run at or after the hour on a weekday, lists the untouched items oldest first by space, and isn't posted again that day;
  - before the hour, on a Saturday with weekdays chosen, or switched off, no reminder is posted;
  - a machine that wakes after the hour posts the reminder once; one that wakes the next day doesn't post yesterday's;
  - nothing untouched posts nothing, and a later run that day doesn't post either;
  - twenty untouched items list fifteen and a line with the count of the rest;
  - `remind_now` posts the reminder at once, outside the hour, and counts as today's;
  - the untouched threshold from the settings moves an item in and out of the reminder;
  - a space left out in the settings gives neither alerts nor reminder entries;
  - missing credentials with `--notify` give one "Meegle alerts have stopped" post and a failed run; the next failing run posts nothing; after a good run, a later failure posts again; without `--notify` nothing is posted;
  - Meegle unreachable fails the run, posts nothing and records nothing;
  - a space the owner lost access to gives a note, and no "No longer assigned" posts for its items;
  - an assignment change older than seven days has left the record and the result;
  - the first rendered line is counts only;
  - the registry loads `meegle-todo`, and every input has a description.
- The page through `page()` and `submit()`:
  - before any run it says the job hasn't run yet;
  - after a run it shows the to-do from the record, grouped by space, with the untouched items marked;
  - saving valid settings writes them and says what changed;
  - an out-of-range hour or threshold is refused and nothing is written;
  - "Refresh spaces" asks the fake client once and lists the spaces;
  - leaving out a space Meegle didn't list is refused;
  - page text escapes a work item name that holds markup.
- **The moved batching helper:** `lark-inbox`'s tests still pass unchanged after the move, which proves mention alerts didn't change.
- The tree test still passes with meegle needing lark.
- **By hand with Vince,** because they need the real Meegle and Lark:
  - the probe;
  - one real assignment by a colleague giving one alert;
  - one real reassignment giving "No longer assigned";
  - one step finished by Vince giving nothing;
  - whether the link opens the work item;
  - how a real morning reminder reads on a phone.
- **Prior art:**
  - the `lark-inbox` tests (the real `lark-send` with its recording fake, the clock seam, the first-run rule, batching);
  - the `lark-send` page tests (`page()` and `submit()` with a temporary settings file);
  - the `meegle-search` and `meegle-item` tests (a fake client answering `get` and `post` from recorded data).

## Out of Scope

- Writing to Meegle: commenting, transitioning, or reassigning from an alert or the page.
- Real-time delivery. Meegle's plug-in events would need an endpoint Meegle can reach, and the shed listens on localhost only, so the to-do is polled.
- Other Meegle events: comments, @mentions inside Meegle, due dates and overdue items, field changes, and work items the owner follows but doesn't own a step in.
- Filtering by work item type, priority or tag. Spaces are the only filter in this spec.
- Quiet hours for assignment alerts.
- A reminder link that opens on a phone. The dashboard listens on localhost, so its link opens only on this machine.
- Turning off Meegle's own Lark notifications, or any change to them.
- Any use of the connector's write tools: the session may call only its read tools.
- A Meegle skill. The AGENTS.md rule covers the one thing an agent must not do. A skill can come later if agents need judgment about the to-do.
- Any change to `lark-send` beyond the batching helper moving beside it.

## Further Notes

- **Vince's request,** in his words: "its for meegele i want to get notified when a ticket is assigned or iunaasign to me. also notify me if theres untouched pending ticket every morning. add a new page fo it".
  - "Ticket" is read as any Meegle work item in any space the plug-in sees.
  - "Assigned" is read as joining the Meegle to-do, which is what Meegle itself calls assigned to you ("指派给我的待办").
  - "Untouched pending" is read as on the to-do and unchanged for at least the threshold.
  - "Notified" is read as a message in the default chat, the way mention alerts arrive.
- **Decided with Vince on 2026-12-09** (question dialog):
  - two test seams: the tool's `run()`, and the page's `page()` and `submit()`;
  - the job reaches Meegle through a Meegle plug-in and the Open API, not a browser sign-in or a scheduled Claude session with the connector.
  - This replaces the memory decision of the same day to keep the shed's Meegle tools off: a cron job now needs Meegle, which was the stated trigger to switch them on.
- **Decided while writing this spec and not yet put to Vince,** each easy to change:
  - the tool name `meegle-todo`;
  - every five minutes;
  - 09:00 on weekdays;
  - a one-day threshold measured from Meegle's last-updated time, by anyone;
  - no assignment alerts on the first run;
  - "moved on" posting nothing;
  - fifteen reminder entries;
  - nothing posted when nothing is untouched;
  - posting through `lark-send`, which makes meegle need lark;
  - one alert kind for "assigned" and "reached your step".
- **Confirmed live through the claude.ai connector on 2026-12-09** (read-only):
  - the three spaces, with keys and simple names: Master is `spaces`, Finance AI is `4pzkfw`, SNSofttech BE_PH is `d2svz8`;
  - the to-do holds 82 work items;
  - both kinds of step appear: node-flow items with a node name (a Master story at "Code Review"), and state-flow items with a state name ("Dev Done", "Testing Done", "To Do").
  - This was read through the connector, not the Open API, so Open API field shapes are still unconfirmed.
- **Not confirmed, and settled by the probe or the real run:**
  - whether the Open API offers the to-do list;
  - where the owners of the current node and the current state appear in an Open API answer;
  - whether a comment changes Meegle's last-updated time;
  - the work item link format;
  - whether the tenant needs an administrator to approve a plug-in;
  - how soon a reassignment shows in the to-do.
- **Known edges, accepted:**
  - a work item reassigned and moved on between two runs counts as moved on and isn't announced;
  - an alert can arrive twice when Lark accepted a post and its answer was lost;
  - an alert is up to five minutes late, plus the time other jobs take in the same tick;
  - Meegle's own Lark notifications, if they're on, may tell Vince about the same assignment;
  - with today's 82 items, most untouched for weeks, the first reminders will hit the fifteen-entry cap until the threshold or the spaces left out are tuned.
- **Decided with Vince on 2026-12-09, while planning:**
  - build now against recorded answers, and run the probe by hand once the plug-in exists;
  - keep the record store, the TOML writer and the batching helper in the lark feature, loaded through the registry. `lark-send`'s settings save takes the file and its name, and the standards allow loading a helper from a feature that the loading tool's feature needs;
  - the page shows no change history and no separate untouched list, only the to-do by space with untouched items marked.
- **Suggested build order** (the plug-in setup and the probe move to the end, as decided above):
  1. `meegle-todo` reading the to-do through one module, tested against recorded answers;
  2. listing the to-do and untouched items without posting;
  3. `--notify` with the first-run rule and "Assigned to you";
  4. "No longer assigned" and "moved on";
  5. the batching helper moved beside `lark-send`, and combined alerts;
  6. the morning reminder and `remind_now`;
  7. the stopped message;
  8. the settings;
  9. the page, following the mock-up;
  10. the records;
  11. the plug-in setup, the probe, and the real run, with the job added to the cron file.

## Decisions during build

- 2026-12-09. Question: when Meegle won't name a work item's new owner, what does "No longer assigned to you" say? Answer (Vince): "Now owned by someone else", so the alert never shows a raw user key.
- 2026-12-09. Question: Meegle's `search_project_info` without a key lists only recently visited spaces, so it can't say a space is lost; how should meegle-todo know your spaces? Answer (Vince): look up each space by its key; names come from the to-do, and a space is lost only when a lookup by its key finds nothing. The Revision section's spaces bullets were edited to match, and a space new to the to-do is now announced rather than taken in silently.
- 2026-12-09. Vince asked to trigger the check by hand from the page. The page shows a **Check now** button when the cron file has a `meegle-todo` job; it posts to the dashboard's own guarded Run now for that job, so a manual check runs and is recorded like a scheduled one. A job with `enabled = false` runs only when the button is pressed, which the page's empty state explains.
- 2026-12-09. After the first live run posted 80 'Dev Done' items, Vince asked that only active work count. Q: which steps? A: hide any step whose name contains "Done" (Dev Done, Testing Done, Done), everywhere: alerts, the morning reminder and the page. A held item that reaches a Done step drops off quietly, as moved on.
- 2026-12-09. Vince: SNSofttech BE_PH holds only weekly reports. Q: how to treat it? A: a **Weekly report** setting on the page picks a space and work item type; that space is left out of alerts and the morning list, and on each reminder morning the job posts when no report the owner created last week exists, or none of them is in a Done step.
- 2026-12-09. Vince: "include current status". Q: where? A: all three: the page shows last week's and this week's report with their step as of the last reminder-morning check; the check posts every reminder morning, even when last week's is done; and the message lists this week's report too.
- 2026-12-09. After the test send, Vince: the morning message should list the open work items (In Progress too), not only the untouched ones; the weekly report is posted only when last week's is not done (or not created), and on Friday morning when this week's is not created. This replaces posting it every morning; the page still shows the status from every reminder-morning check.
