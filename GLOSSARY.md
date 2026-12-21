# tool-shed

A collection of CLI and MCP tools for AI coding agents, run for one person on their own machine: the owner. This glossary holds the words whose meaning was settled on purpose, so tools, skills and specs use them the same way.

## Language

### Features

**Feature**:
A top-level folder of tools/ with a feature.toml, holding the tools (and, in skills/, the skills) for one purpose, such as git, vault or lark. Each machine switches features on or off; the CLI and JSON call a feature a group (`--group`, `shed mcp groups`).
_Avoid_: module, plugin, package; "group" for anything else in prose, since a Lark group is a chat

**Starter set**:
The features a machine has on before it has chosen any: git, dev, database, research, vault and agents.
_Avoid_: defaults, core

**Switched off**:
A feature this machine has turned off: its tools are refused and hidden at once, and what it installed stays until it is uninstalled.
_Avoid_: disabled (a job's `enabled = false`), removed

**Uninstall**:
Removing what the shed set up for a switched-off feature on this machine: its MCP registration, skill links, event hooks and, when asked, scheduled jobs. Never the feature's own data.
_Avoid_: delete, purge

### Dashboard

**App shell**:
The frame of the dashboard app that every page shares: the nav, the health strip, the theme button and the refresh, around the page the address names.
_Avoid_: layout, chrome, template

**Embedded page**:
A dashboard page whose HTML the server still builds, shown inside the app shell, which handles its links and forms. Every tool view and tool page is one until its tool is ported.
_Avoid_: legacy page, iframe, server page

**Ported**:
Said of a tool whose view or page the app draws itself from the data its `view.py` or `page.py` returns, instead of embedding its HTML.
_Avoid_: migrated, converted, rewritten

**Settings page**:
The dashboard page that holds this machine's setup and every setting, a tab each: This machine (the Setup tab until 2026-12-18), Features, a tab per switched-on feature whose tools have settings, Jobs and Appearance. On a feature's tab, each tool's settings are one card.
_Avoid_: Setup tab, preferences, config page

### Lark messages

**Owner**:
The one person the shed runs for, and the only person whose Lark conversations the message tools read.
_Avoid_: user, me, account

**Personal bot**:
The Lark app that belongs to the owner alone and that the message tools run as.
_Avoid_: the bot, chatbot (the finance-ai chatbot is a different app)

**Bot identity**:
Acting in Lark as the personal bot, which sees only the chats it has been added to.
_Avoid_: app access, tenant access

**User identity**:
Acting in Lark as the owner after they have signed in, which sees every group the owner is in.
_Avoid_: personal access, login mode

**Group**:
A Lark chat with several members that the owner belongs to. A 1:1 chat is not a group; the message tools read one only for its private messages.
_Avoid_: channel, room, conversation

**Mention**:
A message in a group that names the owner directly with an @. A message that tags everyone (@all) is not a mention.
_Avoid_: tag, ping, notification

**Private message**:
A message a person sends the owner in a 1:1 chat. One person's private messages since the owner last wrote in that chat get one mention alert, and none once the owner has answered there. A bot's private message gets none.
_Avoid_: DM, PM, direct message, p2p message

**Answered**:
The state of a mention once the owner has posted after it, in the same thread or in the group when it is not in a thread, or has reacted to it with Done, Yes or No. Any other reaction leaves it pending.
_Avoid_: handled, read, resolved (resolved is a state of a tracked message), seen

**Pending**:
The state of a mention that is not yet answered.
_Avoid_: unanswered, open, waiting, unread

**Watched group**:
A group the owner has named as one to look through for keywords.
_Avoid_: monitored group, subscribed group

**Keyword match**:
A message in a watched group that contains one of the owner's keywords and is not a mention. It is never pending or answered, and never part of the digest.
_Avoid_: hit, alert, soft mention

**Inbox**:
The recorded list of mentions, each pending or answered, together with the keyword matches.
_Avoid_: mentions inbox, notifications, feed, queue

**Private group**:
A Lark group whose only members are the owner and the personal bot.
_Avoid_: bot DM, notification channel, my chat

**Send list**:
The chats the owner has allowed the personal bot to post to. The personal bot posts to a chat on the send list and nowhere else, and with an empty send list it posts nowhere. The owner keeps it on the Lark tab of the Settings page.
_Avoid_: allow-list, whitelist, allow-listed chats, targets

**Default chat**:
The one chat on the send list that receives a message sent without naming a chat. There may be none, and then every message must name its chat.
_Avoid_: private group (a kind of chat, not a setting), main chat, home chat

**Digest**:
A message the personal bot posts to the default chat that lists the pending mentions.
_Avoid_: summary, report, reminder

**Job alert**:
A message the personal bot posts to the default chat because a scheduled job is failing, or because a job's result flags something for the owner's attention.
_Avoid_: notification, push, warning

**Mention alert**:
A message the personal bot posts to the default chat because the owner was mentioned, sent once per mention, or because someone sent the owner private messages, sent once until the owner answers in that chat.
_Avoid_: mention notification, ping, digest (a digest repeats and lists the pending mentions)

**Request**:
A message the owner posts in the default chat that mentions the personal bot, asking for an investigation. A mention that asks the owner to look into something is handed over by the mention alerts and investigated the same way; it is still called a mention. A request whose words begin with "track" is a track request instead.
_Avoid_: command, prompt, task, ask

**Material**:
The messages a request is about: the one it replies to, or what the owner forwarded or wrote in the default chat just before it.
_Avoid_: context, attachment, payload

**Investigation**:
One read-only agent session the shed starts to work on a request.
_Avoid_: job, run, task

**Findings**:
The message the personal bot posts to the default chat with what an investigation found.
_Avoid_: report, answer (answered is a state of a mention), reply

**Tracked message**:
A conversation the owner is in, kept on their tracked list until they resolve it: a mention whose mention alert was posted, a person whose private messages got one (one item per person, reopened when they write again), a thread where someone else posted after the owner, or a message the owner added with a track request.
_Avoid_: task, ticket, follow-up, bookmark

**Track request**:
A request whose words begin with "track": it adds the message it replies to, the message link in it, or what the owner forwarded just before it to the tracked list, and starts no investigation.
_Avoid_: bookmark, save, pin

**Ongoing**:
The state of a tracked message until the owner resolves it. An ongoing tracked message never ages out.
_Avoid_: open, pending (pending is a state of a mention), active

**Resolved**:
The state of a tracked message the owner closed, with a Done reaction on the personal bot's message about it or on the dashboard's Lark messages page. Only the owner resolves one, and it leaves the list 30 days later.
_Avoid_: done, closed, answered (answered is a state of a mention), completed

### Meegle

**Meegle to-do**:
The work items Meegle shows as waiting on the owner: those whose current step the owner owns. A work item is assigned to the owner while it is on the to-do.
_Avoid_: my tickets, backlog, queue

**Step**:
The node (in a node-flow work item) or the state (in a state-flow work item) that puts a work item on the owner's to-do.
_Avoid_: stage, status (a status is one kind of step)

**Assignment alert**:
A message the personal bot posts to the default chat because a work item joined the owner's Meegle to-do or was taken off them, sent once per change.
_Avoid_: notification, ping, digest

**Untouched**:
A work item on the Meegle to-do that nobody has changed for at least the untouched threshold (one day unless the owner chose otherwise).
_Avoid_: stale, idle, pending

**Morning reminder**:
A message the personal bot posts to the default chat once a day that lists the untouched work items.
_Avoid_: digest (a digest lists pending mentions), summary, report

### PMS logs

**Proposal trail**:
The log lines of the SLS logstore that name one PMS proposal, in time order.
_Avoid_: proposal history (that is the proposal's record in the database), audit log

**Stage**:
The part of a proposal's dealings with a merchant that a log line belongs to: request, query, callback or token, and other for everything else. It is read from the line's wording, except for PMS's own `merchantPaymentEvent` lines, which state it.
_Avoid_: step (a step is Meegle's), phase, type

**Merchant traffic**:
The lines of a proposal trail in the stages request, query, callback and token: what PMS sent to a merchant and what came back.
_Avoid_: third-party logs, gateway logs

### Attendance

**Clock-in**, **Clock-out**:
The time Lark's Attendance recorded the owner arriving or leaving, with what Lark made of it (its result: Normal, Late, Lack for none, NoNeedCheck for none needed, Todo for not yet).
_Avoid_: check-in, check-out (Lark's field names), punch, time in, time out

**Supplement**:
What Lark says explains a clock's result when something does: Travel, Leave, GoOut and the like. A clock-out with a supplement is covered by a request.
_Avoid_: reason, excuse, note

**Shift end**:
When Lark says the day's shift ends. On a flexible shift it follows the clock-in.
_Avoid_: off-duty time, end of day

**Owed clock-out**:
A clock-out Lark still expects: the owner clocked in, has not clocked out, Lark's result does not settle it and no supplement covers it.
_Avoid_: missing clock-out (Lark marks that only after the day, as Lack), pending

**Clock-out reminder**:
A card the personal bot posts to the default chat, with a buzz, while a clock-out is owed: 30 and 5 minutes before the shift end, at it, and a last time 5 minutes after.
_Avoid_: attendance alert, morning reminder (that one lists Meegle work items)

**Buzz**:
Lark's urgent notice on one message, which stays on the owner's screen until they open it. The personal bot can buzz only the owner, and only on a message it sent.
_Avoid_: ping, push, urgent message, tag (a buzz names nobody in the message)
