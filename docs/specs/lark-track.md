# Tracked messages: the owner's Lark conversations, each ongoing until the owner marks it resolved

Status: draft, written on 2026-12-11. Vince accepted the defaults listed under Further Notes the same day ("Plan it as written"). Triage: ready-for-agent. The test seams below were approved by Vince on 2026-12-11. No issue tracker is configured for this repo, so this file is the spec. Words in this spec (owner, personal bot, group, mention, default chat, send list, mention alert, request, material) are defined in `GLOSSARY.md`. "Tracked message", "ongoing", "resolved" and "track request" are new, and the build adds them there.

## Problem Statement

Vince is in many Lark conversations at once: people mention him, he answers in threads, and others answer back. Mention alerts tell him when he is mentioned, but nothing keeps a list of the conversations he is still in, and nothing records which of them are finished. A mention alert is gone once read, and a thread where someone answered him is on no list at all.

He also comes across messages he wants to keep an eye on that do not mention him. All he can do today is paste the link into the default chat. A request with a link and nothing forwarded gets the answer "I cannot open a message link" (`docs/specs/bot-requests.md`, 2026-12-07).

## Solution

A new tool, `lark-track`, in the `lark` feature, keeps a list of tracked messages. Each one stays ongoing until Vince marks it resolved. The shed never marks one resolved by itself, and nothing leaves the list while it is ongoing.

There are three kinds of tracked message:

- **mention**: every mention that got a mention alert;
- **thread**: a group thread the owner posted in, once someone else posts after the owner;
- **added**: what the owner adds in the default chat with a track request. That is a message that mentions the personal bot and begins with "track", followed by a message link, a reply to a message, or forwarded messages, and optionally a few words.

To mark one resolved, Vince gives the Done reaction to the personal bot's message about it (the confirmation of a track request, or a single mention alert), or clicks Resolve on the dashboard's tracker page. Reopen on that page turns it back. The personal bot posts the list of ongoing ones to the default chat on weekdays at 09:00 and 17:00 Manila.

A scheduled job runs `lark-track --work` every five minutes. `lark-requests` already reads the default chat every minute. It hands track requests to `lark-track` instead of starting an investigation.

## User Stories

1. As the owner, I want every mention I was alerted to to start as an ongoing tracked message, so that a mention I have not dealt with stays visible after I have read the alert.
2. As the owner, I want a thread I posted in to be tracked once someone else posts after me, so that a conversation waiting on me is not lost.
3. As the owner, I want a thread where nobody posted after me to stay untracked, so that the list holds only conversations that moved.
4. As the owner, I want to paste a message link in the default chat as "@personal bot track <link> <words>", so that a message that does not mention me is tracked under my words.
5. As the owner, I want to forward messages and then send "@personal bot track <words>", or reply to a message with it, so that what I forwarded or replied to is tracked as one item.
6. As the owner, I want the personal bot to confirm a track request within a minute, saying what it tracks and how to resolve it.
7. As the owner, I want to resolve a tracked message by giving the Done reaction to the personal bot's message about it, so that I can do it from my phone.
8. As the owner, I want Resolve and Reopen buttons on the dashboard, so that I can flip any tracked message, including threads, which have no message of the personal bot.
9. As the owner, I want nothing to leave the list while it is ongoing, however old it is.
10. As the owner, I want the ongoing tracked messages listed in the default chat on weekdays at 09:00 and 17:00, and nothing posted when none is ongoing.
11. As the owner, I want a mention in a thread that is already tracked to add no second item.
12. As the owner, I want "@personal bot" without "track" to keep starting an investigation as it does today.
13. As an agent, I want `lark-track` run plain to list the tracked messages without changing anything, so that I can answer "what am I still on".
14. As the owner, I want no text written by other people on the dashboard or in the tracker's record, as for the other Lark tools.
15. As the owner, I want a track request with nothing to track (no link, no reply, nothing forwarded) to get an answer saying how to make one, so that a mistyped request is not silently ignored.
16. As the owner, I want a link I tracked to open in the Lark app from the dashboard and the daily list, so that I can get back to the message although the shed cannot read it.
17. As the owner, I want a track request for something already tracked to add nothing, so that tracking the same message twice does not double the list.
18. As the owner, I want taking a Done reaction off to leave the item resolved, and Reopen on the dashboard to be the way back, so that an accidental tap on my phone has one clear undo.
19. As the owner, I want a Done reaction on an alert that covers several mentions to resolve none of them, so that one tap never closes mentions I have not looked at.
20. As the owner, I want resolved items to stay visible on the dashboard for 30 days, so that I can reopen one I closed too early.
21. As the owner, I want the daily list's hours and days set on the dashboard, so that I can change them without editing a file.
22. As the owner, I want no daily list on weekends and never two in the same hour, so that the default chat stays quiet when it should.
23. As the owner, I want the first run to track nothing from before it, so that switching the tracker on does not fill the list with old mentions and threads.
24. As the owner, I want to be told once, in the default chat, when tracking stops because the Lark sign-in is missing or has ended, and how to sign in again.
25. As the owner, I want a run that cannot reach Lark to post nothing and the next run to try again, so that a network blip makes no noise.
26. As an agent, I want the job's last run to say how many items are ongoing and resolved, so that I can answer from the record without calling Lark.

## Implementation Decisions

### The tool

- One new tool, `lark-track`, in the `lark` feature. Inputs: `work` (track new items, read Done reactions, post the daily list; default off), `limit` (how many items the result lists), and the personal bot's env file, as `lark-inbox` takes it. It takes no destination.
- It reads Lark as the owner through the session module beside `lark-login`, and posts only by running `lark-send` through the registry with no destination, as `lark-inbox` and `lark-requests` do.
- Run without `--work`, it lists what the record holds, posts nothing and changes nothing.
- A run with `--work` holds a lock on the record while it works, as `lark-inbox` does.

### A tracked message

- Each one holds its kind (mention, thread, added), its state (ongoing, resolved), when it was tracked, when and how it was resolved (reaction or dashboard), the group and chat id, the sender (for a thread, the last sender), the time of the message, its link, the owner's note (added ones only) and, when there is one, the id of the personal bot's message about it.
- A message in a thread is keyed by its thread, any other by its message id. A mention or a track request for something already tracked adds nothing, and does not reopen it when it is resolved.
- A message tracked by its own id before someone started a thread on it is the thread's first message. When a mention in that thread, or a post after the owner's there, shows the thread (a reply's `root_id` names the first message), the item is kept by the thread from then on and nothing is added. If both were already tracked, the ongoing one stays, else the thread's.
- An ongoing tracked message never leaves the record. A resolved one leaves 30 days after it was resolved.
- The record is one owner-only file under the shed's state folder, kept through the store beside `lark-login` as the other Lark tools keep theirs. It holds ids, times, names, links and the owner's own notes, never text written by anyone else.

### Mentions

- Each `--work` run reads `lark-inbox`'s record and tracks every mention whose mention alert was posted. A mention in the default chat, a message that is not a mention, and a mention Lark would not show are not tracked.
- `lark-inbox` starts keeping, for each mention, the id of the alert it posted, so that a reaction on the alert can be read. When one alert covers several mentions, a Done reaction on it resolves none of them; they are resolved on the dashboard.
- `lark-inbox` keeps an entry for seven days and the job runs every five minutes, so no alerted mention is missed while both jobs run.

### Threads

- Each `--work` run searches Lark, as the owner, for the group messages the owner sent since the last search, and keeps those that are in a thread. A thread stays a candidate for seven days after the owner's last post in it.
- A candidate is read at most once every 15 minutes (a named constant). It becomes tracked when a message from anyone but the owner follows one of the owner's posts in it. Messages from bots count, as they do for mentions.
- A group message outside a thread is never tracked as a thread.

### Track requests

- A request whose words after the mention of the personal bot begin with "track", in any case, is a track request. `lark-requests` records it with a new state, `tracked`, starts no investigation, and in the same run hands it to `lark-track`, the way `lark-inbox` hands mentions to `lark-requests` today.
- What it tracks, by the material rules requests already have: the message it replies to; otherwise a message link in its words; otherwise the messages forwarded just before it, as one item. The note is the words after "track", without the link.
- A pasted link is kept as it is, to be opened in the Lark app. The tracker reads nothing behind it. A forward or a reply is read for its sender, group and time, and its text is not kept.
- The personal bot answers in the default chat with "Tracking: <note or label>" and a line saying that a Done reaction on that message resolves it. When there is nothing to track (no reply, link or forward), it says how to make a track request and tracks nothing.
- A track request that holds a link no longer gets the "I cannot open a message link" answer. A request without "track" is worked exactly as today.

### Resolving

- Each `--work` run reads, as the owner, the Done reactions on the personal bot's messages about ongoing tracked messages. It reads only messages posted in the last seven days, one call each. A Done reaction from the owner resolves the item. An item whose message is older is resolved on the dashboard.
- Taking the reaction off does not reopen an item; Reopen on the dashboard does.
- Nothing is posted when an item is resolved.

### The daily list

- It is posted at the hours (09:00 and 17:00 to begin with) and on the days (weekdays) the settings give, Manila time, by the first `--work` run at or after each hour, once per hour on that day, so a machine that was asleep at the hour posts when it wakes (Vince, 2026-12-11), and only when at least one item is ongoing. A slot with nothing ongoing posts nothing and is not posted later.
- It goes through `lark-send` as a card with one table, oldest first: how long ago, kind, group, who, the note for added ones, and the link. It holds no text written by anyone else.
- The hours and days are kept in a small settings file of the tool's own and set on the dashboard page, the way `meegle-todo` keeps its reminder settings. No file means the defaults.

### The dashboard page

- A tool page titled "Lark tracker", served to this machine only like every tool page. It shows the ongoing items, oldest first, and the items resolved in the last 30 days, newest first. Each row has the kind, group, who, how long ago, the note, the link and a Resolve or Reopen button. Below them are the daily list's hours and days, when the job last ran, and whether the sign-in is live.
- No text written by anyone else is on the page.
- The layout is shown to Vince as a mock-up before it is built.

### The first run

- The first `--work` run takes stock and tracks nothing that is already there: mentions already in `lark-inbox`'s record and threads from before it. Track requests count from then on.

### When the sign-in is missing or has ended

- The same rule as `lark-requests`. One message goes through `lark-send` saying that tracking has stopped, with the sentence from `lark-login` that names `shed lark-login`, and the run fails. Nothing more is said until a run has read Lark again. When Lark is unreachable, nothing is posted and the next run tries again.

### The result

- The first line of the rendered output is counts only: ongoing items by kind, and those resolved in the last 30 days. It becomes the run's summary line on the dashboard.
- Then a list, ongoing first and up to `limit`: key, kind, state, group, who, time, link and the owner's note.
- For a run with `--work`: what was tracked, what was resolved, and whether the daily list was posted or why not.

### The job

- One job in the owner's cron file runs `lark-track` with `work` on every five minutes. The README gives the lines; the job is added with Vince during the real run, not by the build.

### The checks come first

The build begins by reading these on the real tenant as the owner, with Vince:

- the message search filtered to the owner as sender in groups returns ids, and the messages it finds say which thread they are in;
- a thread read as the owner gives each message's sender and time, in order;
- the reactions on one of the personal bot's messages in the default chat, read as the owner, show the owner's Done reaction, and under what type name (`DONE` is expected);
- what a forwarded message looks like when it is read back, still unseen since 2026-12-07.

If the search cannot filter by sender, the thread kind stops there and goes back to Vince. Mentions and added items are built without it.

### Records

- `GLOSSARY.md` gains tracked message, ongoing, resolved and track request. Request's definition gains "that does not begin with track". Answered lists "resolved" as a word to avoid; the entry says instead that resolved is the tracker's state, set by the owner.
- `AGENTS.md` gains one rule: an agent lists tracked messages with `lark-track` run plain, or reads the job's last run, and leaves `--work` to the scheduled job.
- The README gains the tool's row, the job's lines, and how to track a message from Lark.
- The design record gains a section: why only the owner resolves, why `lark-requests` routes track requests instead of a second reader of the default chat, and why a pasted link is kept unread.
- The changelog lists the new tool, `lark-requests`' new state (its version is bumped), and that `lark-inbox` keeps the id of each alert it posts.

## Testing Decisions

- A good test drives a tool the way the job or the dashboard does and asserts on what comes out: the result, the rendered output, what the personal bot posted, and what the page shows after a button. It does not assert on how a helper parsed or classified a message. Tests run offline: every Lark call is faked, and time comes from the tool's own seam.
- The seams, all at the top of a tool (approved by Vince on 2026-12-11):
  - `lark-track`'s `run()`, for tracking, resolving by reaction, the daily list, the first run and the sign-in rule. The owner's Lark reads are faked where `lark-inbox`'s tests fake them, and posting where `lark-send`'s client is faked.
  - The tracker page's `page()` and `submit()`, for the lists, Resolve and Reopen, and the daily list settings.
  - `lark-requests`' `run()`, an existing seam, for the routing of track requests and the confirmation.
  - `lark-inbox`'s `run()`, an existing seam, for keeping the id of each alert it posts.
- Prior art: `lark-inbox`'s and `lark-requests`' tests and fakes for Lark reads, hand-overs and posting; `meegle-todo`'s page and reminder tests for a settings page and a post due at an hour.
- Cases: a track request with a link and words, with a reply, with forwards, and with nothing to track; "@personal bot" without "track" still starts an investigation; a mention alerted, combined, in the default chat, and already tracked through its thread; a thread with a later post by someone else, by the owner only, by a bot, and older than seven days; a Done reaction from the owner, from someone else, and on a message older than seven days; Resolve and Reopen on the page; an ongoing item that is months old stays; a resolved one leaves after 30 days; the daily list at 09:00 and 17:00 on a weekday, not on a weekend, not twice in one hour, and not when nothing is ongoing; the first run takes stock; a missing sign-in is said once.

## Out of Scope

- Marking an item resolved automatically, or reopening one when its thread moves again.
- Reading what a pasted message link points to. Lark documents no way to do it (`docs/DESIGN.md`).
- Group messages outside a thread, and 1:1 chats.
- Buttons inside the personal bot's cards. They need an address Lark can call back, and the shed has none.
- Adding or editing an item on the dashboard.

## Further Notes

- Vince's words on 2026-12-11: "i want to add something in in lark messages. I want to track messages i was involve in to flag it ongoing or resolved/completed. also i can send a lark message linl and i want it to be track as well i will send in the gc".
- His answers on 2026-12-11, in two rounds of questions:
  - What is tracked: mentions, what he adds in the default chat, and threads he replied in.
  - Adding: a message link or a forward both work. A link is kept with his words as its label; a forward also gives group and sender.
  - Resolving: only he marks an item resolved, with a Done reaction on the personal bot's message about it or on the dashboard.
  - Where: the dashboard page, and a daily list in the default chat on weekdays at 09:00 and 17:00.
  - How a track request is told apart: it mentions the personal bot and begins with "track".
  - Ageing: nothing ongoing ever leaves the list.
  - Threads: only threads he posted in where someone else posted after him.
- Defaults this spec chose, accepted by Vince on 2026-12-11:
  - The tool is called `lark-track`, and its page "Lark tracker", its own page in the nav rather than a section of the "Lark messages" send-list page.
  - The first run tracks nothing that is already there.
  - A resolved item leaves after 30 days.
  - A Done reaction on a combined mention alert resolves none of its mentions.
  - Reactions are read for seven days after the personal bot's message; after that an item is resolved on the dashboard.
  - A thread is a candidate for seven days after his last post in it, and is read at most every 15 minutes.
  - Nothing is posted when an item is resolved, and the daily list holds no text written by others.
  - The job runs every five minutes.

## Decisions during build

- 2026-12-11. The checks, first half, read on the real tenant as the owner. The message search filtered by sender takes `from_ids`: over three days it returned 24 of the owner's group messages, every one sent by the owner, and 9 of the first 15 were in a thread. A thread read newest first gives each message's sender and time. Messages inside a thread carry no position in their chat, so a thread's link opens its group rather than the message.
- 2026-12-14. Added by Vince, in his words: "i dev chat allow if im the one mentioned myself for testing purposes do this all for future". Read as: a message the owner sends in the default chat that mentions the owner counts as a mention and is tracked, so he can try the tracker on himself, as mention alerts already allow. This is the one exception to "a mention in the default chat is not tracked"; other people's mentions in the default chat stay untracked. The same holds for every later Lark feature that reads mentions.
- 2026-12-14. Decided by Vince during the build, after review found duplicates three rounds running when a track reply to a mention alert was merged with the mention: a track request that replies to one of the personal bot's own messages (a mention alert, single or combined, a "Tracking" confirmation, findings) adds nothing. When a tracked message carries that message as its bot message, the answer is "Already tracked: <label>"; otherwise the bot answers "Nothing new to track" and says that the mentions it alerts the owner to are tracked by themselves. The words in such a request are not kept, and a Done reaction on a single mention alert still resolves its mention.
- 2026-12-14. Asked by Vince during the build: "IT SHOULD BE IN LARK MESSAGES". Shown a mock-up with two layouts, he answered "do recommended", option A. The tracker is not its own page in the nav. It is the first tab, "Tracked", of the dashboard's "Lark messages" page, beside the "Send list" tab, under the heading "Lark messages" with "what the personal bot posts, and what you are tracking". The nav's Lark messages link opens the Tracked tab. The Lark texts that named the "Lark tracker page" name "the Tracked tab of the dashboard's Lark messages page" instead. This replaces the 2026-12-11 default that gave the tracker a page of its own.
