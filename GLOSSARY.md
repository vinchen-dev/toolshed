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
A Lark chat with several members that the owner belongs to. A 1:1 chat is not a group and is outside what the message tools read.
_Avoid_: channel, room, conversation

**Mention**:
A message in a group that names the owner directly with an @. A message that tags everyone (@all) is not a mention.
_Avoid_: tag, ping, notification

**Answered**:
The state of a mention once the owner has posted after it, in the same thread or in the group when it is not in a thread, or has reacted to it with Done, Yes or No. Any other reaction leaves it pending.
_Avoid_: handled, read, resolved, seen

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
The chats the owner has allowed the personal bot to post to. The personal bot posts to a chat on the send list and nowhere else, and with an empty send list it posts nowhere.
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
A message the personal bot posts to the default chat because the owner was mentioned, sent once per mention.
_Avoid_: mention notification, ping, digest (a digest repeats and lists the pending mentions)

**Request**:
A message the owner posts in the default chat that mentions the personal bot, asking for an investigation.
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
