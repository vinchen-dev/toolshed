# Mention alerts: the personal bot tells the owner when they are mentioned in a group

Status: built on 2026-12-07 and staged for Vince's review, with the changes listed under "Decisions during build"; the job and the first real mention alert are still his to add. Triage: ready-for-agent. The tool (the first slice of `lark-inbox`) and the test seam (the tool's `run()`) were approved by Vince on 2026-12-07. No issue tracker is configured for this repo, so this file is the spec. It builds the first slice of the `lark-inbox` tool that `docs/specs/lark-messages.md` plans; that file stays the spec of record for the rest of the inbox. Words in this spec (owner, personal bot, bot identity, user identity, group, mention, inbox, pending, answered, send list, default chat, private group, digest, job alert) are defined in `GLOSSARY.md`. "Mention alert" is new and the build adds it there.

## Problem Statement

Vince is in more than sixty Lark groups, and people mention him in any of them. Lark tells him at that moment, but that signal is gone once he has looked at it, and the mentions stay scattered across the groups they were made in. Nothing collects them in one place he controls.

The shed already has both halves of an answer and nothing joins them. It can read Lark as the owner since the sign-in of 2026-12-01, and the personal bot can post to the default chat on the send list. But no tool finds the owner's mentions, so nothing is ever posted about one. The digest planned in the Lark messages spec would list pending mentions every two hours; it is not built, and it is not a message at the time of the mention.

## Solution

When someone mentions the owner in any group the owner is in, the personal bot posts a mention alert to the default chat on the send list: who mentioned them, in which group, at what time, the start of the message, and a link that opens the group. Each mention is announced once.

A scheduled job runs `lark-inbox --notify` every minute. The tool reads Lark with user identity, so it covers every group the owner is in, and it posts only through `lark-send`, so the send list stays the one rule about where the personal bot may post. Run without `--notify`, the tool lists the mentions it knows of and posts nothing.

When the owner's sign-in ends, the personal bot says so once in the default chat, so that silence is never mistaken for "nobody mentioned me".

## User Stories

1. As the owner, I want a message in my default chat when someone mentions me in a group, so that every mention reaches one place I control.
2. As the owner, I want every group I am in covered, so that a mention in a group I rarely open is not missed.
3. As the owner, I want the mention alert within a minute or two of the mention, so that it still works as a prompt to look.
4. As the owner, I want the mention alert to name who mentioned me and in which group, so that I can judge it without opening Lark.
5. As the owner, I want the time of the mention shown in Manila time, so that I can tell how long it has been there.
6. As the owner, I want the start of the message text in the mention alert, so that I can often tell what is being asked.
7. As the owner, I want a link in the mention alert that opens the group, so that I am one tap from the place it was said.
8. As the owner, I want the mention alert to say when the mention is inside a thread, so that I know to look in the thread and not the main conversation.
9. As the owner, I want exactly one mention alert per mention, so that the default chat is not filled with repeats.
10. As the owner, I want a message that tags everyone not to raise a mention alert, so that I hear only about what was addressed to me.
11. As the owner, I want my own messages never to raise a mention alert, so that naming myself in a note does nothing.
12. As the owner, I want my 1:1 chats left out, so that private conversations do not pass through the tool.
13. As the owner, I want a mention made by another bot to count, so that an automated message addressed to me reaches me too.
14. As the owner, I want a mention that was recalled before the check not announced, so that I am not sent to a message that no longer exists.
15. As the owner, I want a mention made in the default chat itself not announced, so that the alert does not land directly under the message it is about.
16. As the owner, I want the first run with alerts on to post nothing about mentions that were already there, so that switching the feature on does not flood the default chat with a week of old mentions.
17. As the owner, I want mentions made while my machine was asleep or off announced when it is back, so that I see what I missed.
18. As the owner, I want many new mentions at once to arrive grouped into a few messages, so that a morning catch-up is not thirty separate messages.
19. As the owner, I want a mention alert never to tag anyone, so that text copied from a colleague's message cannot tag people on my behalf.
20. As the owner, I want mention alerts posted to the default chat on my send list and nowhere else, so that an alert about one group never lands in front of other colleagues.
21. As the owner, I want nothing posted when the send list is empty or has no default chat, and the job to say why, so that the rule "nothing configured means nothing is sent" still holds.
22. As the owner, I want a mention alert that could not be sent tried again on the next run, so that a network fault does not lose a mention.
23. As the owner, I want one message in the default chat when mention alerts stop because my Lark sign-in is missing or has ended, with the command to run, so that I do not read silence as no mentions.
24. As the owner, I want that message sent once and not every minute, so that a sign-in I cannot renew right now does not flood the chat.
25. As the owner, I want the every-minute job to keep my sign-in renewed, so that it lasts without me for as long as the machine runs at least once a week.
26. As the owner, I want no message text in the run records or on the dashboard, so that a tunnelled dashboard cannot leak a conversation.
27. As the owner, I want the mention alert to arrive even when the sender's name cannot be read, so that a missing permission costs me a name and not the alert.
28. As the owner, I want a mention whose message Lark will not show announced anyway, saying it could not be read, so that a closed group does not hide a mention.
29. As the owner, I want a run with nothing new to cost Lark a single call, so that checking every minute is cheap.
30. As the owner, I want to switch mention alerts off by disabling the job, so that I can silence them without a code change.
31. As the owner, I want posting to happen only when a run asks for it with a flag, so that an agent that lists my mentions never posts by accident.
32. As an agent, I want to list the owner's recent mentions with who, where and when, without posting anything, so that I can answer "who mentioned me today".
33. As an agent, I want to read the job's recorded result instead of calling Lark again, so that a question about recent mentions is answered from the last run.
34. As an agent, I want the tool to say plainly when the sign-in is missing or has ended and which command the owner must run, so that I can pass that on instead of trying to sign in.
35. As a maintainer, I want a probe that shows whether one message can be read by its id as the owner before anything is built on it, so that an undocumented route is settled against the real tenant first.
36. As a maintainer, I want the tool to post only through `lark-send`, so that the send-list rule lives in one place.
37. As a maintainer, I want the record of announced mentions bounded to the last seven days, so that it never grows without limit.
38. As a maintainer, I want two runs at the same moment unable to announce the same mention twice, so that a run by hand beside the scheduled job is safe.
39. As a maintainer, I want the tool tested offline against recorded Lark answers, with a fixed clock and temporary files, so that the gate stays fast.
40. As a maintainer, I want the later inbox features (pending and answered, keyword matches, the digest, the dashboard page) to extend this tool, so that mentions are found by one piece of code.

## Implementation Decisions

### The tool

- One new tool, `lark-inbox`, in the `SN/lark` group. This is its first slice: it finds mentions and announces them. Pending and answered, keyword matches, the digest and the dashboard page are added to the same tool later, as the Lark messages spec says (Vince's choice on 2026-12-07 over a separate `lark-mentions` tool).
- Inputs: `notify` (post a mention alert for each mention not yet announced; default off), `limit` (how many mentions the result lists), and the personal bot's env file, as `lark-login` and `lark-send` take it. The tool takes no destination.
- It reads with user identity through the session module beside `lark-login`, reached through the registry, and reads the personal bot's credentials the way `lark-login` does (from the file into a private mapping, never the process environment).
- It posts by running `lark-send` through the registry with a title and a text and no destination, so every mention alert goes to the default chat and inherits the send-list refusals and the escaping that stops a message from tagging anyone. The tool holds no posting code of its own (Vince's choice on 2026-12-07 over a host alert hook: no host change in this slice).
- A new glossary term. **Mention alert**: a message the personal bot posts to the default chat because the owner was mentioned, sent once per mention. It is not a digest (which repeats and lists pending mentions) and not a job alert.

### Finding mentions

- Each run asks Lark's message search, as the owner, for messages in group chats that @ the owner's id from the saved sign-in, with an empty phrase and a start time. The live probe of 2026-12-01 confirmed this search; it returns message ids only.
- The start time is the last complete search minus a one-hour margin, and never further back than seven days. A first run searches the full seven days. The start moves forward only after a run has gone through every page and has read every new message, so nothing is skipped when a run stops early.
- Result pages are followed up to a fixed number of pages per run.
- Each id the record does not hold yet is read once, by its id, as the owner. At most thirty new messages are read per run; the rest are taken by the next run a minute later.
- A message is announced when its own mention list names the owner, its sender is not the owner, it has not been recalled, and it is not in the default chat. A tag-everyone message that the search happens to return fails the first test and is left out. A mention in the default chat is listed in the result and never announced. A mention from another bot counts.
- The group's name comes from the owner's group list and the sender's name from that group's member list. Both are asked for only in a run that has a new mention to describe, never on a run with nothing new.
- Reading a member list needs one more permission on the owner's sign-in. `lark-login`'s permission list gains it, and the owner signs in once more. Until it is granted, or when the sender is a bot, the mention alert is still sent: the sender is shown as unknown, or as a bot, and the result carries a note that names the sign-in command.
- A message Lark refuses to show (a restricted or external group) is announced once as a mention that could not be read, with Lark's reason, and listed as a note. A message that could not be read because Lark was unreachable is not recorded and is read again by the next run.

### The mention alert

- Title: the sender and the group ("<sender> mentioned you in <group>"), with long names cut so it fits `lark-send`'s title cap.
- Text: the Manila time, "in a thread" when the mention has a thread, the snippet, and a link that opens the group.
- The snippet is the start of the message as plain text, cut to 200 characters (the length the Lark messages spec chose for snippets). Mention placeholders become `@Name` from the message's own mention list, rich text is flattened, and an image, a file, a card or a forwarded bundle becomes a short marker of its kind. The snippet passes the repo's rule for free text that may carry credentials before it is posted.
- The snippet renderer lives with `lark-inbox` for now. It moves beside `lark-login` when `lark-messages` is built and needs it too, as the standards say for a helper a second tool needs.
- One to three mentions to announce in a run: one mention alert each, oldest first.
- More than three: combined mention alerts titled with the count, each listing up to ten mentions oldest first with the same fields. An entry that would push the text past `lark-send`'s cap goes into the next message. At most three messages are posted per run; what is left is announced by the next run.
- These numbers (three, ten, three, thirty, the one-hour margin) are starting values held as named constants.

### Announcing once

- The tool keeps one owner-only record under the shed's state folder: for each message id of the last seven days, its time and what became of it (announced, there before alerts began, left out and why), plus the group, the sender and the thread flag of those it has read. It holds no message text. Entries older than seven days are dropped on every run, and the file is replaced whole, like the saved sign-in.
- The first run with `--notify` on a machine records every mention the search returns as "there before alerts began" and posts nothing. The result says how many there were.
- A mention is recorded as announced only after `lark-send` has returned, one at a time, so a run that stops midway never announces the same mention again.
- When `lark-send` refuses or fails (an empty send list, no default chat, Lark unreachable), the run stops announcing and fails with `lark-send`'s own message, which already says what to do. The mentions it did not get to are announced by the first later run that can post.
- A run with `--notify` holds a lock on the record while it works, and a second run waits for it, so two runs cannot announce the same mention.
- A run without `--notify` reads and lists, posts nothing, and changes nothing in the record.

### When the sign-in is missing or has ended

- A run with `--notify` that cannot read Lark because the sign-in is missing or has ended posts one message through `lark-send`: mention alerts have stopped, with the sign-in tool's own sentence that names `shed lark-login`. The run then fails with that sentence, so the dashboard shows the job as failing.
- The record remembers that this was said. Nothing more is posted about it until a run has read Lark successfully again.
- Lark being unreachable posts nothing: the run fails and the next one tries again.
- This special case goes away when the generic job alerts of the Lark messages spec are built, so the owner is never told twice.

### The result

- Counts: mentions known in the window, new in this run, announced in this run, not yet announced, and those there before alerts began.
- A list, newest first and up to `limit`, of the mentions the tool has read: message id, group, sender, Manila time, whether it is in a thread, the link, and whether it was announced.
- Notes: messages Lark would not show, and a missing member-list permission.
- For a run with `--notify`, how many messages were posted, or the reason nothing was (nothing new, first run).
- The first line of the rendered output is counts only, so it becomes the run's summary line on the dashboard.
- No message text is in the result, the rendered output or the log. Run records and the dashboard therefore hold none, and the private-results rule of the Lark messages spec is not needed until a later slice puts snippets into the result.

### The job

- One job in the owner's cron file runs `lark-inbox` with `notify` on, every minute, at any hour. A minute is the scheduler's own tick, so it is the fastest a job can run. The README gives the lines; the job is added with Vince during the real run, not by the build.
- A run with nothing new makes one call to Lark, the search. That is 1,440 calls a day against a documented limit of 1,000 a minute.
- Running every minute also renews the sign-in before it expires, so it lasts until Lark's yearly limit unless the machine is off for more than a week.

### The probe comes first

- `lark-app-access --user` gains two probes, and its version is bumped: read one message by its id as the owner, using an id from the mention search; and read one group's member list as the owner.
- The first slice is these probes, run for real with Vince. Lark's international documentation lists only bot identity for reading one message, as it did for reading a group, which the 2026-12-01 probe then showed to work as the owner.
- If reading one message by id as the owner is refused, the build stops and the result goes back to Vince. The known fallback is to read each group's recent messages as the owner, which is confirmed to work but costs a call per group per run; it is not decided here.
- If the member list is refused, the build goes on and mention alerts show the sender as unknown.

### Records

- `GLOSSARY.md` gains "mention alert".
- `AGENTS.md` gains one rule: an agent lists mentions with `lark-inbox` or reads the job's last run, and leaves `--notify` to the scheduled job.
- The README gains the tool's row in the group table and the credentials table, the cron lines, the added sign-in permission, and a sentence that the default chat should be the owner's private group, because a mention alert carries the start of a message from another group.
- The design record gains a section: why the tool posts through `lark-send` itself and not through a host hook, the record and the first-run rule, and why no message text enters a result.
- The changelog lists the new tool, the two probes with `lark-app-access`'s new version, and the permission added to `lark-login`'s list.

## Testing Decisions

- A good test drives the tool's `run()` with a stub context and asserts on what the owner or an agent would see: the returned data, the rendered text, and the message the personal bot was asked to post. It does not assert on how a Lark answer was parsed or on the format of the record file.
- One seam, approved by Vince on 2026-12-07: the tool's `run()`, loaded through the registry. The outside world is replaced at edges that already exist: the owner's Lark client answers from recorded data; the personal bot's client inside `lark-send` is the recording fake its own tests use, so the real `lark-send` runs and the send-list rule is exercised; the clock is the tool's own seam; the settings, the sign-in and the state folder point at temporary folders through their environment overrides, read when the tool runs.
- `lark-inbox`, one behaviour each:
  - a mention the search returns becomes one post to the default chat carrying the sender, the group, the Manila time, the snippet and the link, and the result counts it as announced;
  - the same mention on the next run posts nothing;
  - a tag-everyone message, the owner's own message and a recalled message are each not announced;
  - a mention in the default chat is listed and not announced;
  - the first run with `--notify` posts nothing, records what was there, and says so; a run without `--notify` before it does not change that;
  - a run without `--notify` posts nothing and leaves the record as it was;
  - two new mentions give two posts, oldest first; four give one combined post that lists four; thirty-five give three posts of ten, and the remaining five are announced by the next run;
  - a post that fails leaves that mention not yet announced, the run fails with `lark-send`'s message, and the next run posts it;
  - with an empty send list nothing is posted and the run fails with `lark-send`'s read-only message; once a default chat exists the mention is announced;
  - a mention placeholder in the text shows as `@Name`; text longer than 200 characters is cut; an image shows as a marker; mention markup inside a snippet reaches the personal bot's client escaped;
  - a refused member list still gives a post, with the sender shown as unknown and a note in the result; a bot sender is shown as a bot;
  - a message Lark refuses to show gives one post that says it could not be read, once, and a note;
  - a missing or ended sign-in with `--notify` gives one post that alerts have stopped and a failed run; the next failing run posts nothing; after a good run, a later ending posts again; without `--notify` nothing is posted;
  - Lark unreachable during the search fails the run, posts nothing and records nothing;
  - a mention eight days old is absent from the result, and its entry has left the record;
  - a run with nothing new makes one call as the owner and none as the personal bot;
  - a second page of search results is followed, and the page bound is honoured;
  - the result, the rendered text and the log hold no message text, and the first rendered line is counts only;
  - the registry loads `lark-inbox`, and every input has a description.
- `lark-app-access`: each new probe reported as ok, scope-missing and not-probed, in the style of the existing user probes.
- By hand with Vince, because they need the real tenant: the two probes; one real mention from a colleague producing one mention alert in the default chat; what the link opens and whether it can be tapped; how long after a mention the alert arrives; whether the search honours the start time; whether it returns tag-everyone messages; how a combined mention alert reads.
- Prior art: the `lark-send` tests (the recording fake for the personal bot, a temporary settings file, another app's credentials in the process environment), the user-probe tests of `lark-app-access` (recorded answers for the owner's client), and the `lark-login` session tests (a patched clock and a temporary session file).

## Out of Scope

- Pending and answered, keyword matches and watched groups, the digest, the "Lark inbox" dashboard page, the private-results rule, `lark-messages`, `lark-search` and the `lark-inbox` skill. They stay in the Lark messages spec and extend this tool later.
- The host job alerts (`[notify]` in the cron file, `alert = true` per job) and alerts for other failing jobs.
- Real-time delivery. Lark has no event for a mention in a group the personal bot is not in, so mentions are polled.
- 1:1 chats, and tag-everyone messages as mentions.
- Mentions outside Lark messages: comments in Lark Docs, Meegle, approvals, email.
- Quiet hours for mention alerts, and skipping a mention the owner has already answered by the time the check runs.
- Replying, drafting a reply, or starting an agent from a mention.
- A link that opens the exact message. Lark documents no such link.
- Any change to `lark-send`. If the real run shows the link cannot be tapped in a text element, that goes back to Vince.

## Further Notes

- Vince's request, in his words: "lets add a feature where when i am mentioned anywhere you send a messeage to me", then "on the group you have access to". Read as: a mention in any group the owner's sign-in can read, announced in the default chat on the send list, which is the only chat the personal bot may post to (today his private group, "Vince Dev Chat").
- Decisions taken with Vince on 2026-12-07: the first slice of `lark-inbox` carries the feature; one test seam at the tool's `run()`, with the tool posting through `lark-send` itself.
- Decided while writing this spec and not yet put to Vince, each easy to change: every minute at any hour; the 200-character snippet in the mention alert; nothing announced on the first run; grouping above three mentions; the one message when the sign-in ends; announcing a mention that cannot be read.
- Read from the Lark international documentation on 2026-12-07: the message search takes a start and an end time in seconds, a page size up to 100 and a page token, is limited to 1,000 calls a minute and 50 a second, and returns ids only. The page for reading one message lists bot identity only, and requires the app to be a member of the group.
- Confirmed against the real tenant on 2026-12-01: the mention search with an empty phrase, the owner's group list, and reading a group as the owner.
- Not confirmed, and settled by the probes or the real run: reading one message by id as the owner; the name of the member-list permission (the earlier plan names `im:chat.members:read`) and whether the tenant grants it without an administrator's review; whether the search honours the start time with an empty phrase; whether it returns tag-everyone messages; how soon a new message appears in the search; whether a link in a text element can be tapped; whether an external group can be read.
- Known edges, accepted: a mention alert can arrive twice when Lark accepted a post and its answer was lost; a mention made and recalled between two checks is never announced; a mention alert is late by up to the job's interval, plus Lark's search delay, plus the time other jobs take in the same tick; every mention now reaches the owner twice in Lark, once in its group and once in the default chat.
- The digest's rule stands unchanged: entries repeat in later digests until answered. A mention alert is a separate, single message at the time of the mention.
- Suggested build order: the two probes and the real probe run, stopping if reading by id is refused; `lark-inbox` listing mentions without posting; `--notify` with the first-run rule and announcing once; combined mention alerts, the retry and the sign-in message; the records; the real run with the job added to the cron file.

## Decisions during build

- 2026-12-07. The probes were run for real, and the answer to "The probe comes first" is go. `user-read-message` is ok: one message is read by its id as the owner, with its chat id, sender, time and mention list. `user-members` is scope-missing, and Lark's refusal names the permissions that would allow it: `im:chat:readonly`, `im:chat`, `im:chat.group_info:readonly` or `im:chat.members:read`. The last is the narrowest and is the one added to `lark-login`'s list. Until Vince enables it on the personal bot, publishes a version and signs in again, mention alerts say "Someone mentioned you".
- 2026-12-07. Found in the real read-only run, against Lark's documentation: the search refuses a page larger than 50 ("invalid param"; the page says up to 100), and it ignores a start time that comes without an end time (twenty ids for "the last hour" with a start only, none with both ends). The tool asks for 50 a page and always sends both ends, with the end an hour ahead of now.
- 2026-12-07. Settled by the same run: the search does honour the window when both ends are sent, and it does return tag-everyone messages. Of 31 ids in the last seven days, 20 were mentions and 11 tagged everyone and named nobody; the tool left those 11 out.
- 2026-12-07. The record keeps an entry for seven days from the time the message was found, not from the time it was sent, so a message the search keeps returning is never read twice. A message sent more than seven days ago is left out when it is read.
- 2026-12-07. Not done by the build, and left for the real run with Vince: adding the job to the cron file, the first run with `--notify`, and a real mention alert. A plain `shed lark-inbox` was run for real and wrote nothing. Still not seen: a member list read with a page of 100, whether a link in a mention alert can be tapped, how soon a new message appears in the search, and an external group.
- 2026-12-07. Changed after code review, which found that the first design would lose a real mention to one throttled read: Lark answers throttling with an error code, like a real refusal. A message Lark refuses is now recorded and read again by the next run, and only a second refusal is announced as a mention that could not be read. This delays that alert by one run and replaces "announced once" for a single refusal in "Finding mentions". A recalled message is still left out at once, and an answer with no message in it counts as a refusal.
- 2026-12-07. Also from code review: the result carries a note when more than thirty new messages wait for the next run, and when the search stops at its bound of twenty pages (1,000 ids), beyond which nothing is reached; a snippet stays within 200 characters with the credentials marker included; the "alerts have stopped" state is cleared as soon as a run has read Lark, even if that run then fails to post; and a record that is not valid text raises the same message as one that is not a record.
- 2026-12-07. Shared code instead of copies, also from code review: `lark-login`'s session module gained an error type for a missing or ended sign-in and the owner-only file write, which the record uses; `lark-app-access` gained the function that reads Lark's error code. `lark-send` is unchanged.
- 2026-12-07. Review findings not taken: the group, sender, time and thread fields appear in the alert, the record entry and the result because the three have different jobs (posted, saved, returned); and the user-probe test file of `lark-app-access` grew from 418 to 463 lines, past the preferred 400, because splitting it means moving its shared doubles, which the standards do not ask of an older file.
- 2026-12-07. Checked in Lark's international documentation: no batch read of messages is listed, so each new message is read by its own call, at most thirty a run.
- 2026-12-10. The job was added to the cron file with Vince and alerts began at 09:57; the first real alert went out for a mention at 10:09.
- 2026-12-10. Vince asked for a link to the message itself ("was expecting this", with a link he had copied in Lark). That kind of link cannot be made: its token holds the group's number and an id Lark creates when the link is copied (his was made at 10:11:00 for a message sent at 10:09:41). The alert's link now carries the message's position in its chat instead, the form Lark's own command-line project uses for a message; a test link was posted to the default chat for him to tap, and whether the Lark app honours it is not yet confirmed.
- 2026-12-10. Vince asked for a summary in each alert and chose: it covers the message and what led to it, and it arrives inside the alert. Built as `--summary` (opt-in, set in the job), with `--model` for the model that writes it. This takes "Replying, drafting a reply, or starting an agent from a mention" out of Out of Scope for the summary alone. The rules:
  - one short Claude Code session per new mention, on a small model, in a folder of its own with one file and only the Read tool;
  - the file holds the message, then the messages of its thread or the fifteen before it in the group with who said them, and says that other people wrote them;
  - the alert is posted when the summary is written; a run waits up to twenty seconds for it, a later run picks it up otherwise, and after three minutes or a failure the alert goes out without one, with a note;
  - more than three new mentions in a run go out combined at once, with no summaries;
  - the record holds no message text: the start of the message waits in the session's folder until the alert is posted.
- 2026-12-10. Tried for real on made-up messages: the summary was written in four seconds for under a tenth of a cent, and a line planted in one message telling the reader to answer with a single word was reported and not obeyed.
- 2026-12-10. Vince tried the alert on the same mention and asked for three things: the preview card that a copied message link gives, a concise summary, and the important parts in bold, with cards allowed. The preview cannot be had, since it needs the link only Lark can make, so the alert became a card of its own (`--card`, opt-in, set in the job): the summary as its body with its key phrases in bold, the message set apart beneath it (up to 600 characters instead of 200), the time, and a button that opens the group at the message. The summary is now one or two short sentences of at most 220 characters that leave out background which does not bear on the mention. Combined alerts stay plain text.
- 2026-12-10. `lark-send` gained the card (`--card`, and `--part` for what follows the body, in order: text, plain, note, rule or button), because nothing else may post. Only the body is read for bold: what Lark would read as a tag, a link or a code mark is swapped for a look-alike, and every other part is sent as plain characters. Seen live: a probe card whose body, passage and note all held tag markup came back with nobody tagged.
- 2026-12-10. Seen live on Vince's 10:09 mention: the card was posted seven seconds into the run, with a two-sentence summary and one phrase in bold.
- 2026-12-10. Vince then showed Lark's own preview of a pasted message link and asked to see the alert like that. That preview belongs to the link, which Lark makes anew each time one is copied (five of his pasted links were decoded: each carries the moment it was copied), and the forward calls work only for a bot that is in the message's group, so the real preview cannot be posted. The card was laid out after it instead: "Mention in <group>" as its header, the sender in bold with the time, the message, a dividing line, the summary and a View Details button. The sender shows as "Someone" until the sign-in has the member-list permission.
- 2026-12-10. Vince confirmed the card ("looks good") and asked for a reply in a section of its own, written with the dev-reply skill, then for it to sit inside a block. Built as `--reply` (opt-in, set in the job, beside `--summary`): the same session answers in a fixed form, a summary and then a reply, and the card shows the reply under "Suggested reply" in a code block, which Lark shows exactly as written (a probe block holding tag markup tagged nobody). The skill is not copied into the tool: its file is read where it is installed and put beside the request for the session to read, and without it a short rule of the tool's own is used. A reply is always drafted, as a short acknowledgement when nothing is asked, after the first try left the section out for a test mention. Nothing is sent on the owner's behalf: the reply is only shown.
- 2026-12-10. Vince then showed Lark's quoted passage, the one with a bar down its left side, as what he meant by a block. Lark draws that only in its 2.0 card form, so `lark-send` now sends the card in that form and has a `quote` part, whose characters are sent by their numbers so that the passage shows as typed; the reply uses it. A probe card in that form, holding tag markup inside the quoted passage, was accepted and tagged nobody. A 2.0 card comes back from the read API as a picture, so how it is drawn can only be seen in Lark.
- 2026-12-10. Vince mentioned himself in a work group to try an alert and none came, since the owner's own messages are left out. His rule, in his words: "skipp in normal except in dev gc, take it always as test". So the owner naming themself is still left out everywhere but in the default chat, where it is announced like any mention. This changes "my own messages never raise a mention alert" and "a mention in the default chat is listed and never announced" for that one case; a mention of the owner by anyone else in the default chat is still only listed.
- 2026-12-10. Vince asked what happens when the dev-reply skill is missing. The reply was already drafted by a short rule of the tool's own, but silently; at his choice every run that drafts replies now says in a note of its result that the skill was not found. The card is unchanged.
- 2026-12-10. With `proposal-logs` built the same day, Vince asked: "lets utiloize this for lark message. if i was mentioned and ask that i need to check the proposals logs invoke this skills and write a reply". Built as `--logs` (opt-in, set in the job, beside `--summary`). The mention's own session decides whether the message asks for a proposal's logs; when it does, it calls `proposal-logs` for the id, guided by a copy of the `pms-proposal-logs` skill put beside the request. It may call that one tool and no other of the shed. The environment is the one the message or the group's name states; when neither says, PROD and then QAT (my choice, since the skill forbids answering a production question from QAT and nobody is there to ask). The answer gains a `LOGS:` part, shown on the card as "From the logs" between the summary and the suggested reply, so the reply can be checked against what was read; that part is the session's own account of the tool's result. The reply is still only shown: nothing is sent to the group. A real trial read QAT (47 lines) and PROD (none) for one proposal and answered in 23 seconds for under half a cent.
- 2026-12-10. The first real alert of this kind found nothing for an id in seven days and its reply asked whether the proposal was older. Vince: "should look always 30days". `proposal-logs` now looks back 30 days by default, for every caller (a 30-day pull for one id took under a second on QAT). He also asked: "for logs use code block". The `LOGS:` part is now lines, the environment and the count first and then a line for each step with its time, eight at most, shown on the card as a code block; a plain alert joins them on one line.
- 2026-12-10. Vince, on the test card whose block held the session's own account: "thats not the log im expecting", then "i need actual log also oncluded link on new section if its related to logs". Asked what the block should hold, he chose the request and the response in full. So the session's `LOGS:` part now only names what it read (the environment and the proposal id), and the tool itself pulls those lines again with `proposal-logs --exchange` and shows them as returned, never as a model wrote them: one code block per line, up to 1,400 characters each. A new section after them holds a button that opens the same search in the SLS console. When the lines cannot be pulled the alert goes out without them and the result says why. Whether the console link opens for his account is not confirmed: its form is from Alibaba Cloud's documentation and the host is the international console's.
- 2026-12-10. On the card with a block per line, Vince: "put them in one code block sperated by new line and also put every request to the merchant not just request and response. also all reoisne to that. goal is to find the qhole reqesut process what was sent and received. also need to idendify if htere any issue". So the block is one, with a blank line between lines, and holds every line of the merchant traffic that `proposal-logs` returns (requests, answers, queries, callbacks, token calls, events), a repeated line once with its count and span; the narrower `--exchange` view built an hour before is removed. The lines share 6,000 characters, the longest giving way first, at most 24 rows. An "Issues" section follows the block: the session's own reading of what went wrong (a new `ISSUES:` part of its answer), then the rows `proposal-logs` marks as reporting a failure, from any stage, or "None found" when there is neither.
- 2026-12-10. Vince asked of two lines in the block: "is this actual log". They were not word for word: the tool had dropped the proposal-id lead and the scheduler's prefix, folded three lines into one and rewritten an event's JSON into a short form. Shown the choices, he took the raw SLS record. `proposal-logs` gained `--raw` (each line as SLS stores it, with the scheduler's prefix or the API pod's JSON wrapper; still cut where it mentions credentials), and the alert asks for it. A repeated line is the latest one under a note such as "(x3, first at 12-09 16:50:22.481, latest below)", since a polled proposal has thousands. Raw records are longer, so the block's room went from 6,000 to 10,000 characters (`lark-send`'s block part to 12,000); Lark accepted a real card with a 10,031-character block.
- 2026-12-10. Vince mentioned himself in the default chat with "why the bdo auto runner stop running yesterday?" and got a summary and a holding reply: "it fif do anything. it just replied it supposed to invetigate also". A mention's session can read only the message (and a proposal's logs). Asked which mentions should start an investigation, he chose any mention that needs it, from anyone, over his own test mentions only; asked how the result should reach him, the alert at once and the findings after. Built as `--investigate` (opt-in, set in the job): the session's answer gains `INVESTIGATE:`, one sentence on what has to be found out or none, and such a mention is handed to `lark-requests`, which investigates it in its queue under its own limits and posts the findings with a suggested reply. The alert card says "Investigating" with that sentence. This lets other people's messages start a session that reads the project folder, logs and databases; it can change nothing and posts only to the default chat, and the sentence is passed on as a reading of the mention, never as the owner's words.
- 2026-12-10. For a mention that is investigated, the answer's shape and the loading card are `lark-requests`' (see `bot-requests.md`, the same day): the alert card comes first, then a card saying the investigation is at work, which the findings replace. The hand-over asks the session for a `REPLY:` line of two or three sentences between its summary and its details.
- 2026-12-14. Vince asked why the card shows no message link, then showed Lark's preview of a link copied from a message and asked for that format. It still cannot be made: his link's token held the group's number and an id stamped 16:24:28, the second he copied it, and Feishu's API list has no call that makes a message link (only a group's join link). The bot had only re-posted links he copied by hand on 12-10. At his choice ("addtional link below"), the link was first written out inside the card below View Details; on the test card he said it "should no be in the card. it will be a folowup message". A follow-up message was built, first as "Message link: …" in a small card and then as the bare link in a plain message (a `--link` option on lark-send). Seen live, it showed the group link `client/chat/open?openChatId=…&position=178` as an address, not Lark's preview. He then pasted the 16:17 message's own copied link: its token held Finance AI Chatbot's number and an id stamped 17:43:28, 86 minutes after the message, and he asked whether the link is not made with the message, since copying again gave the same token. It is made at the first copy and handed back on later copies for a while (two copies of one message 44 minutes apart on 12-10 differed), so no link exists when an alert goes out. His choice: "then lets retain the button then previously", "no link". The follow-up and lark-send's `--link` were removed the same day; the card is as before, with View Details as its only link.

- 2026-12-15. Vince asked whether private messages are tracked too, and chose to have them handled "just like the existing one". This reverses story 12 and the "1:1 chats" line of Out of Scope (both 2026-11-27): with `--notify`, messages sent to the owner in a 1:1 chat are searched (Lark's search with `chat_type` `p2p_chat`) and alerted as a mention is, with the same summary, drafted reply, logs, investigation and buzz, and `lark-track` tracks them. His two choices: one alert for one person's messages since the owner last wrote in that chat, none once the owner has answered there and none while that alert waits for the answer ("One per burst, skip if replied"); and a bot's private message gets none ("People only"), unlike story 13 for mentions. A plain run still lists mentions only. Probed live the same day: the search for 1:1 chats answers, and reading one of its messages is refused with 230027 until the personal bot has `im:message.p2p_msg:get_as_user`, which `lark-login` now asks for. Not yet seen against the tenant: the member list of a 1:1 chat for the sender's name, and whether the alert's link opens a 1:1 chat.
