# Muted chats: no mention alerts from the groups and 1:1 chats the owner mutes

Status: draft, written on 2026-12-18. Triage: ready-for-agent. Vince approved four choices on 2026-12-18. Muting covers the whole chat; the recommended per-chat "only its bots" mode was not chosen. A muted chat gets nothing but the plain listing. A chat is muted from both the dashboard and Lark. The test seams are the three below. No issue tracker is configured for this repo, so this file is the spec. Words in this spec (owner, personal bot, group, mention, private message, mention alert, default chat, buzz, request, track request, investigation, tracked message) are defined in `GLOSSARY.md`; this spec adds muted chat and mute request.

## Problem Statement

The `lark-inbox` job runs every minute with `notify`, `summary`, `reply`, `card`, `logs`, `investigate` and `buzz` on. Every mention of Vince in any group, and every run of private messages someone sends, becomes a card in the default chat and a buzz that stays on screen until it is opened. A summary session starts for each one, and each lands on the tracked list, where it waits to be resolved by hand.

Some chats mention Vince for nothing that needs Vince: a bot that posts notifications and tags the owner, a group that tags them as routine, or a 1:1 chat that only sends updates. Each such message still costs a buzz, a Claude Code session, possibly a drafted reply or an investigation, and a tracked item to resolve. Nothing can say "not this chat". The job's flags apply to every chat at once, and the only other lever is switching the job off. Muting the chat in Lark does not help either: a mention alert is the personal bot's post in the default chat, and it ignores what the owner sets on the source chat.

On 2026-12-18 `lark-inbox`'s record of the last seven days held 28 announced entries under nine chat labels. Two of them were a bot's mentions in "PMS notification". Seven private messages from bots had already been left out by the existing rule.

## Solution

The owner can mute a chat: a group, or a 1:1 chat with one person. A mute covers the whole chat: every mention in a muted group, from people and bots alike, and every private message in a muted 1:1 chat. In a muted chat:

- a mention or private message gets no mention alert, no buzz, no summary session, no suggested reply and no investigation;
- nothing from it reaches the tracked list;
- a mention in a muted group is still recorded, and plain `shed lark-inbox` still lists it, marked muted, so the listing stays true;
- private messages in a muted 1:1 chat are left out, as a bot's private messages are today.

Unmuting brings alerts back for messages that arrive from then on. Nothing that arrived while the chat was muted is announced later.

The owner mutes and unmutes in two places:

- **The Muted tab** of the dashboard's Lark messages page. It lists the muted chats, each with Unmute. It also lists the chats that produced mention alerts in the last seven days, with how many alerts and when the last one came, each with Mute. A chat is picked from that list, never typed in as an id.
- **Lark**: in the default chat, a reply to a mention alert with `@personal bot mute` mutes that alert's chat, and the personal bot confirms with "Muted: <chat>". A reply with `unmute`, to that alert or to the confirmation, unmutes it. This is a mute request, handled by the `lark-requests` job like a track request, and it starts no investigation.

The mute list belongs to `lark-inbox` and is kept in a settings file of its own, written only by the Muted tab and by mute requests. The scheduled jobs keep their arguments, so `shed update` and `shed start` are all the setup this takes.

## User Stories

1. As the owner, I want to mute a group, so that a group that tags me for nothing stops posting mention alerts to my default chat.
2. As the owner, I want to mute a 1:1 chat, so that one person's routine messages stop alerting me.
3. As the owner, I want a muted chat to stop buzzing me, so that a bot's notifications no longer stay on my screen until I open them.
4. As the owner, I want a muted chat to start no summary session, so that a bot's spam costs no Claude Code time.
5. As the owner, I want a muted chat to get no suggested reply and no investigation, so that my investigation budget goes to chats I care about.
6. As the owner, I want nothing from a muted chat added to my tracked list, so that I do not resolve its items by hand.
7. As the owner, I want every mention in a muted group muted, whoever sent it, so that one mute is enough for that group.
8. As the owner, I want a mention in a muted group still to show in `shed lark-inbox`'s listing, marked muted, so that the listing never hides that I was mentioned.
9. As the owner, I want a muted mention not counted as "not yet announced", so that the listing does not suggest an alert is on its way.
10. As the owner, I want the listing to say how many mentions were muted, so that I can tell whether a mute is hiding more than I expected.
11. As the owner, I want unmuting to bring alerts back for new messages only, so that unmuting does not flood me with what I muted.
12. As the owner, I want an alert already on its way when I mute its chat to arrive as usual, so that muting never loses an alert that was already being written.
13. As the owner, I want a person's next message after I unmute them to alert me as today, with their unanswered messages, so that the conversation picks up where it stands.
14. As the owner, I want a Muted tab on the Lark messages page, so that I see in one place which chats I muted.
15. As the owner, I want the tab to list the chats that alerted me in the last seven days, with how many alerts and when the last came, so that I can find the noisy ones.
16. As the owner, I want those chats ordered with the most alerts first, so that the noisiest chat is at the top.
17. As the owner, I want a Mute button beside each of those chats, so that muting is one press.
18. As the owner, I want an Unmute button beside each muted chat, so that undoing a mute is one press.
19. As the owner, I want each chat on the tab to have an Open in Lark link, so that I can check which chat it is before I mute it.
20. As the owner, I want a 1:1 chat shown as "Private chat with <name>", so that I can tell people's chats apart from groups.
21. As the owner, I want each muted chat to show when and how it was muted, so that I remember why it is quiet.
22. As the owner, I want the tab to say what muting does, so that I know what I give up before I press Mute.
23. As the owner, I want the tab never to ask Lark anything, so that opening it is instant and costs no calls.
24. As the owner, I want the page to refuse a chat id that is not one of the chats it listed, so that a crafted request cannot mute an arbitrary chat.
25. As the owner, I want the default chat never offered for muting, so that I cannot stop the alerts I use to test the shed.
26. As the owner, I want each press on the tab to say what happened, so that I know the change was saved.
27. As the owner, I want to mute a chat from my phone by replying `@personal bot mute` to a mention alert, so that I can stop the spam the moment it arrives.
28. As the owner, I want the personal bot to confirm a mute request with the chat's name, so that I know which chat was muted.
29. As the owner, I want to reply `unmute` to that confirmation or to the alert, so that I can undo a mute from my phone too.
30. As the owner, I want a mute request that replies to a combined alert, or to nothing, to be answered with what to do instead, so that I am never left guessing.
31. As the owner, I want a mute request on a chat that is already muted to say so, so that a repeated request changes nothing.
32. As the owner, I want a mute request to start no investigation, so that "mute" is never taken as a question to look into.
33. As the owner, I want a mute from the page and one from Lark at the same moment not to undo each other, so that the mute list keeps both.
34. As the owner, I want the scheduled jobs to keep their arguments, so that `shed update` and `shed start` are all the setup this takes.
35. As the owner, I want the README, the glossary and the design record to describe muting, so that the docs match what the alerts do.
36. As the owner, I want the README to say that muting a chat in Lark does not mute its alerts, so that I mute in the right place.
37. As an agent reading `lark-inbox`'s output, I want each mention to say whether its chat is muted, so that I do not report a muted mention as missed.
38. As an agent, I want to be told never to mute or unmute a chat for the owner, so that only the owner decides what goes quiet.

## Implementation Decisions

### The mute list (lark-inbox)

- `lark-inbox` owns the mute list. It is kept in a settings file of its own, `~/.config/shed/lark-inbox.toml`, beside `lark-track`'s, with an environment override (`SHED_LARK_INBOX_SETTINGS`) so tests keep away from the real file. It is written back whole through the TOML writer beside `lark-send`, as `lark-track`'s settings are. No file means nothing is muted. A file that cannot be read fails the run with a `ToolError` that names the file, as `lark-track`'s settings and the send list do, so the scheduler's job alert tells the owner.
- Each muted chat holds:
  - the chat id;
  - the label shown when it was muted: the group's name, or "Private chat with <name>";
  - whether it is a 1:1 chat;
  - when it was muted;
  - how: from the dashboard or by a mute request.
- One module of `lark-inbox` reads the list and changes it, and the Muted tab and `lark-requests` both go through it. It offers the muted chat ids, the list for display, mute and unmute. Every change reads, changes and writes the list under one lock, so a press on the page and a mute request cannot undo each other. Muting a chat already on the list, or unmuting one that is not, changes nothing and reports that.
- The default chat cannot be muted. The owner's own mentions there are how they test alerts, and other people's are only listed already. Both the page and a mute request refuse it.
- A mute covers the whole chat. There is no per-sender or bots-only mode.

### What a run does with a muted chat (lark-inbox)

- Every run reads the list once, with or without `--notify`.
- A mention found in a muted group is not lined up for an alert. With `--notify` it is recorded in a new state, `muted`: shown in the listing and never announced, like `listed`. It starts no summary session and is never handed to `lark-requests` for an investigation. `lark-track` never takes it, because `lark-track` takes only announced entries, so `lark-track` needs no change.
- Private messages in a muted 1:1 chat are left out, with the reason "in a muted chat". They are left out before the chat's history is read, so a muted chat costs no Lark reads beyond the search. They never make a burst.
- The list is checked when a message is first sorted. A mention already being summarised or announced when its chat is muted goes on as before. So does an alert about a 1:1 chat that waits for the owner's answer.
- Unmuting revisits nothing. A `muted` entry stays muted, and a left-out private message stays left out, until it ages out after seven days. After unmuting, the next private message in the chat alerts as today, and its alert shows that person's unanswered messages since the owner last wrote there, up to ten, including any sent while the chat was muted.
- In the listing, each mention gains `muted`. A muted mention is neither announced nor counted as not yet announced. The result gains a count of muted mentions in seven days, and the plain text adds it to its first line. In a plain run, a found mention whose chat is on the list is listed as muted too.
- This changes `lark-inbox`'s result shape, so its version is bumped and `CHANGELOG.md` gets a line under `## [Unreleased]`. Its inputs do not change.

### The Muted tab (lark-inbox page)

- `lark-inbox` gets a dashboard page that is a tab of Lark messages (its page names `lark-send` as the tool it is a tab of), labelled "Muted". This follows the rule that a Lark tool's page is a tab of Lark messages. It has no badge.
- It reads only `lark-inbox`'s record and the mute list, and never asks Lark.
- From top to bottom:
  - one line saying what muting does, and that muting a chat in Lark does not mute its alerts;
  - **Muted**: chat, kind (group or private), muted since, how, Open in Lark, Unmute; an empty state when nothing is muted;
  - **Chats that alerted you in the last seven days**: chat, kind, number of alerts, last alert, last sender, Open in Lark, and Mute. Instead of the button, a chat already muted shows "muted" and the default chat shows "default chat". The rows come from the announced entries in the record, grouped by chat, most alerts first;
  - how to mute from Lark.
- A 1:1 chat is shown as "Private chat with <name>", from the sender the record holds. The Open in Lark link tells two such chats apart when names cannot be read.
- Mute takes a chat id only from the chats the record has announced in the last seven days, and refuses any other id with nothing changed. Unmute takes only a chat on the list. Each press says what happened, for example `"PMS notification" is muted: no mention alerts from it until you unmute it`.
- The dashboard serves the page to this machine only, as it does every tool page.

### Mute requests (lark-requests)

- A request whose words begin with `mute` or `unmute` (any case) is a mute request. Like a track request, it starts no investigation and is checked before anything else is made of the request. Words after the verb are ignored.
- What it points at:
  - a reply to a mention alert the personal bot posted on its own. `lark-requests` finds that alert in `lark-inbox`'s record by the alert's message id, and the entry gives the chat, its label and whether it is a 1:1 chat;
  - for `unmute`, also a reply to the personal bot's "Muted" confirmation. The mute request's own entry keeps the chat it muted and the id of the confirmation it got, and the unmute is matched to it through that id.
- It changes the list only through `lark-inbox`'s mute module, never by writing the file.
- What the personal bot posts back:
  - **Muted: <chat>**: no mention alerts from this chat until it is unmuted, by replying `unmute` to this message or on the Muted tab of the dashboard's Lark messages page;
  - **Already muted: <chat>**;
  - **Unmuted: <chat>**: alerts come back for new messages;
  - **Not muted: <chat>**: an unmute request for a chat that is not on the list;
  - **Nothing to mute**, with the reason and what to do instead, when:
    - the request replies to nothing;
    - it replies to something that is not a mention alert of its own, such as a combined alert that covers several chats (the owner should use the Muted tab);
    - it points at the default chat.
- The request record gains the states for these outcomes, and `lark-requests`' result shows them, so its version is bumped and `CHANGELOG.md` gets a line.

### Docs

- `README.md`:
  - the mention-alerts section gets a "Muting a chat" bullet, which says that muting in Lark does not mute alerts;
  - the requests section describes mute requests;
  - the table of what each tool needs lists `lark-inbox`'s settings file and its override.
- `GLOSSARY.md`:
  - new entries **Muted chat** and **Mute request** (_Avoid_: blocked, blocklist, ignored, silenced);
  - **Mention alert** says none is sent for a muted chat;
  - **Request** says a request whose words begin with "mute" or "unmute" is a mute request instead.
- `docs/DESIGN.md`: a dated decision records the four choices and what each one rejected:
  - the whole chat, over a per-chat bots-only mode and over a switch for every bot's mentions;
  - nothing but the listing, over tracking without an alert and over a quiet alert;
  - the dashboard and Lark, over the dashboard alone;
  - Lark's own chat mute is not read.
- `AGENTS.md`: the `lark-inbox` bullet says a mention in a muted chat is listed with `muted`. It also says to never mute or unmute a chat, send a mute request or edit `lark-inbox.toml`; when the owner wants a chat muted, point them at the Muted tab or a mute request.

## Testing Decisions

- A good test runs the tool the way the scheduled job or the dashboard does: through `run` with fake Lark, a fake Claude Code runner, a temp state folder and a temp settings file, or through the page's `page` and `submit`. It asserts on what was posted, buzzed, started, saved and listed, never on private helpers.
- **Seam 1, a `lark-inbox` run (approved).** A `--notify --summary --card --buzz` run, with one muted group, one muted 1:1 chat and one group that is not muted, proves that:
  - a mention in the muted group is not posted or buzzed, starts no session, is recorded `muted` and is listed with `muted` set, while the unmuted group's mention in the same run is announced as before;
  - a bot's mention and a person's mention in the muted group are both muted;
  - private messages in the muted 1:1 chat make no alert, are left out as in a muted chat, and the chat's history is not read;
  - a mention already being summarised when its chat is muted is announced when its session ends;
  - after unmuting, a new mention alerts and the earlier muted one is not announced;
  - a plain run lists a mention in a muted chat as muted and posts nothing;
  - with no settings file nothing is muted, and an unreadable one fails the run with an error naming the file.
- **Seam 2, the Muted tab (approved).** `page` and `submit`, with a seeded `lark-inbox` record and a temp settings file, prove that:
  - the tab lists the chats that alerted, with counts, most first, and a 1:1 chat as "Private chat with <name>";
  - Mute adds a chat to the list and Unmute removes it, each saying so;
  - muting twice, or unmuting a chat not on the list, changes nothing and says so;
  - a chat id the record does not hold, and the default chat, are refused with nothing written.
- **Seam 3, a `lark-requests --work` run (approved).** Over the fake default chat, it proves that:
  - `@personal bot mute` replying to a mention alert of its own mutes that alert's chat and posts "Muted: <chat>";
  - `unmute` replying to that confirmation unmutes it;
  - a reply to a combined alert, a request that replies to nothing, and the default chat each post "Nothing to mute" and change nothing;
  - a mute request on a chat already muted posts "Already muted";
  - no mute request starts a session.
  The mute list is read back through `lark-inbox`'s mute module, which is the hand-off.
- There is no `lark-track` test. It takes only announced entries, and seam 1 proves that a muted mention is never announced.
- Prior art:
  - `lark-inbox`'s `test_tool.py` and `test_alerts.py`: runs with `--notify`, cards, buzz and what is recorded. The tests for muted groups go here.
  - `lark-inbox`'s `test_direct.py`: private-message runs and their left-out reasons. The tests for muted 1:1 chats go here.
  - `lark-inbox`'s `test_alert_ids.py`: the alert id kept for an alert posted on its own, which mute requests rely on.
  - `lark-track`'s `test_page.py` and `lark-send`'s `test_page.py`: a tab's `page` and `submit`, settings written through the TOML writer, refusals that change nothing.
  - `lark-requests`' `test_track.py`: track requests replying to a message, their confirmations and their hand-over to another tool's module. The mute-request tests go beside them.

## Out of Scope

- Muting only a chat's bots, or one sender (a bot or a person) across every group. A mute covers the whole chat.
- A switch that mutes every bot's mentions everywhere.
- A quiet alert (posted without the buzz, summary or investigation), and tracking a muted chat's messages without an alert.
- Muting for a while (until tomorrow, for an hour). A mute lasts until the owner unmutes.
- Reading the owner's own Mute notifications setting in Lark.
- Threads on the tracked list. `lark-track` still tracks a thread in a muted group where someone posted after the owner, because the owner took part in that conversation.
- Track requests. A message the owner adds by hand from a muted chat is still tracked.
- Mentions in the default chat, which are only listed already.
- A muted chat's mentions appearing in alerts posted before it was muted, or in combined alerts: those are not recalled or edited.
- The sender showing as "someone". A 1:1 chat then shows as "Private chat with someone", and its Open in Lark link tells which it is. The names problem is separate.

## Further Notes

- Evidence from 2026-12-18, read from the owner-only `lark-inbox` record: 84 entries in seven days, 28 announced and 56 left out. Seven of those left out were private messages from bots. The announced entries came under nine chat labels. "PMS notification" had two, both a bot's mentions.
- The "Private chat" label in the record of those days is affected by the lost private flag that `docs/specs/private-duplicates-and-asks.md` fixes. The Muted tab groups by chat id, not by label, so it is right either way.
- If a whole-chat mute proves too coarse for a mixed group, the next step is a per-chat bots-only mode. Every message read already says whether a bot sent it. That mode was considered and not chosen on 2026-12-18.
- After the build, run `shed start` so the running scheduler and dashboard pick up the new code, as after every change to a tool.
