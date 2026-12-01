# tool-shed

A collection of CLI and MCP tools for AI coding agents, run for one person on their own machine: the owner. This glossary holds the words whose meaning was settled on purpose, so tools, skills and specs use them the same way.

## Language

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
The Lark group whose only members are the owner and the personal bot, and the place the personal bot posts to by default.
_Avoid_: bot DM, notification channel, my chat

**Digest**:
A message the personal bot posts to the private group that lists the pending mentions.
_Avoid_: summary, report, reminder

**Job alert**:
A message the personal bot posts to the private group because a scheduled job is failing, or because a job's result flags something for the owner's attention.
_Avoid_: notification, push, warning

**Allow-listed chat**:
A chat other than the private group that the owner has named in their configuration as one the personal bot may post to. The personal bot posts to the private group and to allow-listed chats, and nowhere else.
_Avoid_: whitelist, target, channel
