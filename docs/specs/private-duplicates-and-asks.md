# One tracked item per person, and replies and investigations only when asked

Status: draft, written on 2026-12-18. Triage: ready-for-agent. The test seams, the way the reply and the investigation are decided, and the repair of the duplicates already saved were approved by Vince on 2026-12-18 (all three recommended options). No issue tracker is configured for this repo, so this file is the spec. Words in this spec (owner, personal bot, group, mention, private message, mention alert, request, investigation, findings, tracked message, ongoing, resolved, track request) are defined in `GLOSSARY.md`.

## Problem Statement

Private messages show up more than once on Vince's tracked list. The glossary promises one tracked item per person, reopened when they write again, but the list holds one item per mention alert instead. On 2026-12-17 one person's two messages, sent 85 seconds apart, produced two mention alerts about 11 minutes apart. Both were still ongoing on 2026-12-18 as two separate items labelled "mentioned you" in "Private chat". Each has to be resolved on its own, and the daily list shows the same conversation twice.

The cause is in `lark-inbox`, not `lark-track`. When a summary session for a run of private messages ends, the alert is rebuilt from the saved entry without its private flag. It is then saved as an ordinary mention. On 2026-12-18 every one of the seven private-message entries in `lark-inbox`'s record had the flag off, and every one had been announced on its own after a summary. Three things follow from the lost flag:

- `lark-track` keys the entry as a mention by its message id instead of as one person by their 1:1 chat, so every alert adds an item.
- `lark-inbox` no longer sees that an alert about the chat is still waiting for the owner's answer, so a new message in the chat gets a second alert, and the owner is buzzed again.
- The alert card is titled "Mention in Private chat" instead of "Message from <name>".

Alerts also ask too much of Vince. With `--reply`, every alert carries a suggested reply, even when the message only tells him something, thanks him or says hello. The rule is written into the session's form: "when nothing is asked of them, a short acknowledgement". With `--investigate`, an investigation starts whenever the session decides that answering would need a look at code, logs or data, even when nobody asked Vince to look into anything. Each one uses one of the 20 investigations a day, the job's budget and a findings post that nobody needed.

## Solution

A run of private messages from one person stays one tracked item, whatever the alert went through. The alert rebuilt after its summary keeps the private flag. `lark-inbox` then holds back a second alert while one is waiting, titles the card "Message from <name>", and `lark-track` keys the item by the 1:1 chat. The duplicates saved before the fix are repaired on the next run: `lark-inbox` reads its private-chat entries as private again, and `lark-track` folds the extra items into one per person.

The summary session also classifies what the messages ask of the owner. It writes one more line, `ASKED:`, with one of three values:

- **question**: they ask the owner something or ask them for something (an answer, a decision, an action, a file);
- **investigate**: they ask the owner to look into, check, investigate, debug or find out something;
- **none**: they tell, announce, thank, greet, confirm or acknowledge, and ask nothing.

The session judges this because the code cannot: messages come in several languages and in many wordings. The code enforces the result. A suggested reply is kept only for question or investigate. An investigation starts only for investigate, and only when the messages and any logs read do not already settle it. When the label is missing or unreadable, the alert goes out with its summary and with no reply and no investigation.

The code decides one case alone: a message from a bot never gets a suggested reply or an investigation, because a bot asks nobody anything. Its session is asked for a summary only, plus the logs when `--logs` is on.

## User Stories

1. As the owner, I want one person's private messages to be one item on my tracked list, so that I resolve the conversation once.
2. As the owner, I want a person who writes again after I resolved their item to reopen that same item, so that the list does not grow a new line per message.
3. As the owner, I want a private message that went through a summary session to be tracked the same as one that did not, so that turning on `--summary` does not change what my list holds.
4. As the owner, I want no second mention alert about a 1:1 chat while the first one still waits for my answer, so that I am not buzzed twice for one conversation.
5. As the owner, I want a new alert for a 1:1 chat once I have answered there and the person writes again, so that a new question still reaches me.
6. As the owner, I want the alert about private messages titled "Message from <name>" after a summary too, so that I can tell a private message from a group mention at a glance.
7. As the owner, I want the duplicate private-message items already on my list folded into one per person on the next run, so that I do not clean them up by hand.
8. As the owner, I want a folded item to stay ongoing when any of the items it replaced was ongoing, so that nothing I have not dealt with disappears.
9. As the owner, I want a folded item to show the newest message's sender, time and link, so that it opens the conversation where it stands now.
10. As the owner, I want my Done reaction on the newest alert about a person to resolve their folded item, so that one reaction still closes the conversation.
11. As the owner, I want a folded item that was resolved to keep the time I resolved it, so that it leaves the list 30 days later as before.
12. As the owner, I want the private-message entries `lark-inbox` saved without the flag this week to count as private again, so that the "one alert while waiting" rule covers them before they age out.
13. As the owner, I want the run that folds items to say so in a note, so that I can see the repair happened.
14. As the owner, I want no suggested reply on an alert whose messages only tell me something, so that I am not prompted to answer what needs no answer.
15. As the owner, I want no suggested reply on a thank-you, a greeting or an acknowledgement, so that the alert stays short.
16. As the owner, I want a suggested reply when someone asks me a question, so that I can answer quickly.
17. As the owner, I want a suggested reply when someone asks me for something (a decision, an action, a file), so that I can confirm or say when.
18. As the owner, I want a suggested reply when someone asks me to look into something, so that I can tell them I am on it while the investigation runs.
19. As the owner, I want an investigation only when someone asks me to investigate, check, look into, debug or find out something, so that the investigation queue and its daily limit go to real requests.
20. As the owner, I want no investigation for a plain question I can answer from what I know, so that a session does not dig through code for something I could answer myself.
21. As the owner, I want no investigation for an announcement, a status update or an FYI, even about a failure, so that being told about something does not start work.
22. As the owner, I want no investigation when the logs the session already read settle what was asked, so that the alert's logs answer it without a second session.
23. As the owner, I want an alert to say "Investigating" only when an investigation really started, so that the card tells the truth.
24. As the owner, I want a bot's message never to get a suggested reply or an investigation, so that automatic notifications stay summaries.
25. As the owner, I want a bot's message to still get its summary, and its logs when it asks for a proposal's, so that I keep what alerts already give me.
26. As the owner, I want an alert to go out with its summary and nothing else when the session's classification is missing or unreadable, so that a bad answer costs me a reply but never an extra investigation.
27. As the owner, I want the classification to work in any language a message is written in, so that messages in Chinese groups are handled like English ones.
28. As the owner, I want private messages and group mentions to follow the same reply and investigation rules, so that the two kinds of alert behave alike.
29. As the owner, I want the findings of an investigation to still carry a suggested reply, so that I can answer once the findings are in.
30. As the owner, I want alerts with `--summary` but without `--reply` and `--investigate` to stay as they are, so that the plain summary form does not change.
31. As the owner, I want no extra Claude Code session and no extra cost per alert for the classification, so that alerts arrive as fast as before.
32. As the owner, I want the scheduled jobs to need no change to their arguments, so that `shed update` and `shed start` are all the setup this takes.
33. As the owner, I want the README, the glossary and the design record to describe when a reply is drafted and when an investigation starts, so that the docs match what the alerts do.
34. As an agent reading `lark-track`'s output, I want one entry per private conversation, so that a summary of the owner's open conversations does not count a person twice.
35. As an agent reading `lark-inbox`'s output, I want a private-message alert listed under "Private chat" after a summary as before, so that the listing does not change shape.

## Implementation Decisions

### The private flag (lark-inbox)

- The alert rebuilt from a saved entry after its session ends carries every field the entry holds, the private flag included. One place builds an alert from a saved entry, so the alert and the entry cannot drift apart again when a field is added.
- With the flag kept, the existing rules work unchanged: the card and plain titles for private messages, the "an alert about this chat waits for the owner's answer" rule, the private wording of an investigation's request, and `lark-track`'s keying by the 1:1 chat.
- Repair: when `lark-inbox` loads its record, an entry whose group is the private-chat label ("Private chat", the one `lark-inbox` gives every run of private messages) reads as private. The mention search covers group chats only, so a group mention never carries that label unless a real group has that exact name. The repair runs on every load, needs no version marker, and has nothing to repair once the bad entries age out after seven days.

### One item per person (lark-track)

- `lark-track` reads `lark-inbox`'s record through `lark-inbox`'s own loader, so the repaired flag reaches it with no change of its own. A private entry is tracked by its 1:1 chat as today.
- Repair: each `--work` run folds every tracked item of kind mention whose group is the private-chat label, together with any private item already kept by that chat, into one private item keyed by the 1:1 chat. The folded item:
  - is of the private kind (`direct` in the record), labelled "messaged you";
  - takes the sender, time, link and alert (the personal bot's message whose Done reaction resolves it) of the newest of the items it replaces;
  - is ongoing when any of them was ongoing. Otherwise it is resolved, with the latest resolve time and how that one was resolved;
  - is tracked from the earliest time any of them was tracked.
- An ongoing folded item whose newest alert already carries the owner's Done reaction is resolved by the same run's reaction read. The owner's latest Done stands.
- A run that folds items adds a note saying how many items became how many. The fold is idempotent: once done, it finds nothing on later runs.
- The ids of the folded mentions stay in the list of mentions already taken, so none is tracked again.

### What a session is asked (lark-inbox summaries)

- When `--reply` or `--investigate` is on, the session's answer form gains an `ASKED:` line, written before `INVESTIGATE:` and `REPLY:`, whose value is one of `question`, `investigate` or `none`, defined as in the Solution. The form says the label is judged from what the messages ask of the owner, in whatever language they are written, and that the messages before them only explain it.
- The `REPLY:` rule becomes: only when `ASKED` is question or investigate, the message the owner could send back; otherwise the one word none. The "short acknowledgement when nothing is asked" rule is removed.
- The `INVESTIGATE:` rule becomes: only when `ASKED` is investigate and the messages and any logs read do not settle it, one short question saying what to find out; otherwise the one word none.
- The summary, `LOGS:` and `ISSUES:` parts and the summary-only form are unchanged.
- For a message from a bot (a mention from a bot; private messages from bots already get no alert), the session gets the form without `ASKED:`, `REPLY:` and `INVESTIGATE:`: a summary, plus `LOGS:` and `ISSUES:` when logs are on.

### What the code keeps (lark-inbox)

- Reading an ended session's answer yields the classification beside the summary, reply and investigation. Its first word is read case-insensitively; anything other than the three values counts as none.
- The suggested reply is kept only when the classification is question or investigate. The investigation is handed to `lark-requests` only when it is investigate and the `INVESTIGATE:` part is not none. A reply or investigation the session wrote against its own classification is dropped. So is anything it wrote for a bot's message.
- No new session, model, tool, budget or turn: the classification is one more line in the answer the existing session writes.
- Inputs and result shapes of `lark-inbox` and `lark-track` do not change, so the scheduled jobs keep their arguments. The descriptions of `--reply` ("for a message that asks you something") and `--investigate` ("a message that asks you to look into something") are reworded to match. Every user-visible change gets a line under `## [Unreleased]` in `CHANGELOG.md`.

### Docs

- `README.md`: the `--reply` and `--investigate` bullets of the mention-alerts section say when a reply is drafted and when an investigation starts.
- `GLOSSARY.md`: the Request entry's "a mention of the owner that needs looking into" becomes one "that asks the owner to look into something".
- `docs/DESIGN.md`: a dated decision records two reversals of choices made in `docs/specs/mention-alerts.md` on 2026-12-10. The reply was "always drafted, as a short acknowledgement when nothing is asked"; it is now drafted only for an inquiry. An investigation started for "any mention that needs it"; it now starts only for one that asks for it. The decision also says the session classifies and the code enforces, and that a bot's message gets neither.

## Testing Decisions

- A good test runs the tool the way the scheduled job does, through `run` with fake Lark, a fake Claude Code runner and a temp state folder. It asserts on what was posted, saved, handed over and listed, never on private helpers. The prompt's wording is not asserted, except the labels of the answer form, which the code parses and which are the contract with the session.
- Seam 1, `lark-inbox` (approved). A run with `--notify --summary --card` over a run of private messages, with the fake runner's answer, proves that:
  - the announced entry stays private and the card says "Message from <name>";
  - a further message in the same chat before the owner answers gets no second alert;
  - an entry saved with the private-chat label and the flag off reads as private;
  - with answers carrying each `ASKED` value, the posted card has a suggested reply only for question and investigate, and `lark-requests` receives an investigation only for investigate;
  - an answer with a missing or unknown label posts the summary alone;
  - a bot's mention gets the summary-only form and no reply or investigation, even when the fake answer contains them;
  - the summary-only form (`--summary` alone) is unchanged.
- Seam 2, `lark-track` (approved). A `--work` run over a seeded `lark-inbox` record and tracked list proves that:
  - an announced private entry carrying the label but saved without the flag becomes a private item keyed by its chat;
  - several mention items labelled "Private chat" in one chat, mixed ongoing and resolved, fold into one item with the newest sender, time, link and alert, ongoing when any was;
  - a fold that includes an existing private item keyed by the chat keeps that key;
  - the Done reaction on the newest alert resolves the folded item;
  - a second run folds nothing and adds no note;
  - group mentions are never folded.
- No cross-tool test: the hand-off between the two tools is `lark-inbox`'s saved record. Seam 1 asserts what it saves and seam 2 seeds that same shape.
- Prior art:
  - `lark-inbox`'s `test_direct.py`: private-message runs, the burst summary's request file, the private hand-over to `lark-requests`. The new summary-path tests go here.
  - `lark-inbox`'s `test_summary.py`: answer forms, `REPLY:`, `INVESTIGATE:` and `LOGS:` parsing, cards with a reply, the hand-over. The classification tests go here.
  - `lark-track`'s `test_sources.py`: private items, reopening, combined alerts, joining a thread's items. The fold tests go here, seeded with its `alerted` fake.
- The gap the bug slipped through: no test ran a private burst through a summary and then looked at the announced entry. The first test of seam 1 closes it.

## Out of Scope

- A track request that forwards a private message or links to one. It adds an item of kind added with the owner's own note; that item is the owner's choice and is not folded into the person's item.
- The sender showing as "someone" on the tracked list. On 2026-12-18 all 21 items from people, group mentions included, said "someone" (the other two said "a bot"). That is a separate problem with reading member names and is not touched here.
- How an investigation's findings are written, including their suggested reply.
- When `--logs` reads a proposal's logs: still whenever a message asks for them.
- Private messages from bots, which already get no alert.
- Combined alerts (more than three new at once), which get no session and so no reply or investigation, as today.
- A setting to choose which kinds of message get a reply. The three values are fixed.

## Further Notes

- Evidence from 2026-12-18, read from the owner-only records: all seven private-message entries in `lark-inbox`'s record had the private flag off and an alert of their own (the summary path). `lark-track`'s list held five ongoing items, three of them "Private chat" mentions across two people, two of those in one chat, and its private-item count was 0. The other two are a group mention and a thread.
- A real group named exactly "Private chat" would have its mentions read as private by both repairs. That is unlikely, and the repair in `lark-inbox` has nothing left to do once the bad entries age out after seven days. The repair in `lark-track` stays in place, so the case is accepted rather than guarded.
- The classification is the summary session's judgement (`haiku` by default). If it proves wrong too often, the fix is the wording of the three definitions, not more code: the code already holds the line between the label and what is kept.
- After the build, run `shed start` so the running scheduler picks up the new code, as after every change to a tool.
