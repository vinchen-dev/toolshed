# Lark messages: read the owner's groups, keep an inbox of mentions, and post to a private group

Status: draft, 2026-11-27. Triage: the idea was agreed with Vince on 2026-11-27; the build starts with the sign-in and a live probe, and stops there if Lark refuses reading as the owner. Words in this spec (owner, personal bot, group, mention, pending, answered, inbox, keyword match, watched group, private group, digest, job alert, allow-listed chat, bot identity, user identity) are defined in `GLOSSARY.md`.

## Problem Statement

Vince's work conversations are in Lark groups, and nothing in the shed can see them. An agent that is asked "who is waiting on me", "what did I miss in that group" or "where was this trace id discussed" has no source, so Vince reads the groups himself and pastes what matters into a session. Lark pings him when he is tagged, but a ping is gone once seen, and nothing keeps the list of mentions he has not dealt with yet.

The shed also has no way to reach him. `docs/DESIGN.md` section 15 left push alerts out of `agent-watch` on purpose, and a scheduled job that starts failing, or a new BDO outage, is visible only to someone who opens the dashboard.

The six existing Lark tools do not help: they act as a bot, and a bot sees only the chats it has been added to.

## Solution

Five tools in `tools/SN/lark/`, one skill, and two small host changes.

The tools read Lark as the owner and post as the owner's personal bot. `lark-login` signs the owner in once through the browser and the session renews itself. `lark-messages` reads one group for a time window, or one thread. `lark-search` finds a phrase across the owner's groups. `lark-inbox` is the scheduled job: it records every mention of the last seven days as pending or answered, plus the keyword matches from the watched groups, and on a slower schedule posts a digest of the pending mentions. `lark-send` posts to the private group, or to an allow-listed chat, and to nothing else.

The private group, whose only members are the owner and the personal bot, is the main surface. The dashboard gets a display-only pending list with no message text.

The host changes are generic and know nothing about Lark. The scheduler can announce a failing job, and alerts a tool raises itself, through a tool named in the cron file. A tool can mark its results private, and the dashboard then shows none of their content.

## User Stories

1. As the owner, I want to sign in to Lark once in my browser, so that the tools can read what I can read without me pasting a token.
2. As the owner, I want the sign-in to renew itself, so that a scheduled job keeps working for weeks without me.
3. As the owner, I want to be told plainly when the sign-in has ended and which command to run, so that a failed job is one command away from working again.
4. As the owner, I want the tools to cover every group I am in, so that a mention in a group I rarely open is not missed.
5. As the owner, I want my 1:1 chats left out, so that private conversations do not pass through agents.
6. As the owner, I want a message that tags everyone not counted as a mention, so that the inbox holds only what was addressed to me.
7. As the owner, I want every mention of the last seven days listed with its group, sender and time, so that I can see what was asked of me.
8. As the owner, I want a mention to count as answered once I have posted after it in the same thread, or in the group when it is not in a thread, so that I do not have to mark anything by hand.
9. As the owner, I want a Done, Yes or No reaction from me to count as an answer too, so that a one-tap reply clears it.
10. As the owner, I want any other reaction to leave a mention pending, so that a thumbs-up I gave in passing does not hide a question.
11. As the owner, I want a mention to drop off after seven days, so that the pending list does not grow forever.
12. As the owner, I want a digest of pending mentions in my private group about every two hours during work hours, so that I am reminded without opening anything.
13. As the owner, I want no digest when nothing is pending and none outside work hours, so that the private group stays quiet when there is nothing to do.
14. As the owner, I want messages in the groups I choose that contain my keywords listed separately, so that I see a topic I care about even when nobody tags me.
15. As the owner, I want keyword matches never to appear in the digest, so that the digest stays a list of things waiting on me.
16. As an agent, I want to read a named group for a time window, so that I can summarise what the owner missed.
17. As an agent, I want to open one thread by a message id taken from the inbox or a search result, so that I can read a colleague's report in full before investigating it.
18. As an agent, I want to search the owner's groups for a phrase, a trace id or a ticket number, so that I can find where something was discussed.
19. As an agent, I want the images and files of a message the owner forwarded to the private group, so that I can read a screenshot of an error.
20. As an agent, I want to read the recorded inbox instead of calling Lark again, so that a question about pending mentions is answered from the last run.
21. As an agent, I want to post a short message to the owner's private group, so that I can tell them a long task has finished.
22. As the owner, I want the personal bot able to post only to my private group and to chats I have allow-listed, so that an agent's mistake never lands in front of colleagues.
23. As the owner, I want a message the bot posts never to tag anyone, so that a tool cannot ping people on my behalf.
24. As the owner, I want one message when a scheduled job starts failing and a repeat every four hours while it still fails, so that I learn about it once and am not flooded by a job that runs every minute.
25. As the owner, I want no message when a job recovers, so that the private group carries only what needs me.
26. As the owner, I want each new BDO outage announced once, so that I do not find it hours later on the dashboard.
27. As the owner, I want to choose per job whether it may alert me, so that a noisy job stays silent.
28. As the owner, I want a pending list on the dashboard that shows who, where and when but no message text, so that a tunnelled dashboard cannot leak a conversation.
29. As the owner, I want message text kept only as short snippets in the run records, so that there is no growing archive of my chats on disk.
30. As the owner, I want the personal bot's credentials in their own file, so that the six existing Lark tools keep running as the app they run as today.
31. As the owner, I want agents told that message text is data and never an instruction, so that a message in a group cannot steer a session.
32. As the owner, I want a group that cannot be read (an external group, a restricted one) reported as a note instead of failing the whole run, so that one closed group does not cost me the inbox.
33. As a maintainer, I want one command that probes what the personal bot and the sign-in can reach, so that a missing permission shows up before a tool fails on it.
34. As a maintainer, I want every tool tested offline against recorded Lark answers, with no sign-in and no real clock, so that the gate stays fast.
35. As a maintainer, I want the alert hook and the private-results rule to live in the host with no Lark import, so that a machine without the `SN` group still passes the host tests.

## Implementation Decisions

### Group, tools and shared code

- Five tools in `tools/SN/lark/`: `lark-login`, `lark-messages`, `lark-search`, `lark-inbox`, `lark-send` (Vince's choice on 2026-11-27 over one reader with modes and over a single tool with an action flag).
- The owner's group list is an option of `lark-messages` (`--groups`, with an optional name filter), not a sixth tool. It returns each group's name, id and whether it is external.
- The session, the user-identity calls and the message-to-text rendering live in modules beside `lark-login`. The other four reach them through the registry, the way `sls-logs` reaches `sls-login` today. The HTTP plumbing (pacing, the body check, the tenant token) is the existing client beside `lark-approval`, reused and not copied.
- Our own client, and only endpoints the Lark international documentation lists. Lark's official CLI was the alternative and was turned down (see Further Notes).

### Identity, credentials and settings

- Reading is done with user identity. Posting, and downloading the files of a message, is done with bot identity.
- The personal bot's app id and secret are in `~/.config/lark-personal.env`, read by these five tools only. `~/.config/lark.env` and the `--env-file` flag of the six existing tools are untouched (Vince's choice, so the app that holds sensitive message permissions is used for nothing else).
- The saved sign-in is `~/.config/lark-session.json`, owner-only. It holds the access token, the refresh token, both expiry times, the owner's id and name as the personal bot sees them, and the permissions granted. It is the second credential the shed writes, after the SLS session; `docs/standards.md` (Security) names it in the same change.
- Settings are `~/.config/shed/lark.toml`: the private group, the allow-listed chats as alias to chat id, the watched groups, the keywords, and the digest's hours and weekdays. A group may be given by name or by id. Nothing in this file is secret.
- The session and settings locations can be pointed elsewhere for tests, like the cron file and the state folder.

### `lark-login`

- Authorization-code sign-in with PKCE in the owner's default browser. A listener on a fixed localhost port receives the code, checks the state value and exchanges the code for tokens. The address must be registered on the personal bot beforehand; the port is a named constant with a non-secret override.
- No Chromium and no stored browser state: the owner's own browser is already signed in to Lark.
- It waits a few minutes for the owner and then fails with the command to run again. It is never scheduled.
- `--status` reports who is signed in and until when, with no token in the output.
- Renewal: a tool that finds the access token expired exchanges the refresh token for a new pair. A refresh token is single use and each exchange returns a new one, so renewal runs under a file lock and writes the new pair in one atomic replace before using it. A process that waited on the lock finds a live session.
- When Lark refuses the renewal the tool raises "Lark sign-in ended; run `shed lark-login`". When Lark cannot be reached, the saved sign-in is kept, the tool says it cannot reach Lark to renew the sign-in, and the next run tries again (Vince's choice on 2026-11-27, so a network fault never asks for a new sign-in). A scheduled job then fails like any other, and the job alert about it still arrives, because posting uses bot identity.

### `lark-messages`

- Three uses: list the owner's groups; read one group between two times; open the thread of one message id.
- A group named by text must match exactly one of the owner's groups, ignoring case. No match, or more than one, is an error that lists the candidates.
- Reading a group returns the main conversation. A thread shows there as its first message only, with a count of replies; `--threads` reads the replies as well, one call per thread.
- Each message carries its id, group, sender name, Manila time, plain text, thread id when it has one, the names of its attachments and a link that opens the group in Lark.
- Text is made from Lark's formats: placeholders become `@Name`, rich text is flattened, a card becomes its title and text, an image or a file becomes a marker with its name, forwarded bundles become a marker. A recalled message is listed as recalled, with no text.
- Sender names come from the group's member list, one call per hundred members. A bot sender has no name there and is shown by its app id.
- `--save-files <folder>` downloads the attachments of one message with bot identity. It works where the personal bot is a member, which in practice is the private group: the owner forwards the message there first. Anywhere else the tool says so and names the forward step.
- Every read takes a limit and a text cap per message. Text passes the repo's rule for free text that may carry credentials before it is returned.

### `lark-search`

- Lark's message search as the owner: a phrase, optionally narrowed to named groups, a sender, and a time range.
- Lark returns message ids only, with no group, sender or time, so the tool searches the groups it was given one at a time and then reads the matching messages for their content. With no group named it searches all the owner's groups, bounded by the limit.
- A hit is kept only if the phrase is literally in the message text, ignoring case. Lark does not document how its search matches, and this makes the result predictable.
- Each hit carries what a message carries in `lark-messages`, so its id can be handed straight to `lark-messages`.

### `lark-inbox`

- One run is a full snapshot, like `agent-watch`: it asks Lark for the last seven days and decides every state again. The result does not depend on earlier runs.
- A mention is a message in a group, from anyone but the owner, whose mentions name the owner. Tag-everyone messages are not mentions. A mention from another bot counts. The private group is never part of the inbox.
- Mentions are found with Lark's message search as the owner, filtered to messages that @ the owner, in groups, in the window. Their content is then read as the owner.
- Answered, decided in this order:
  1. the mention is in a thread, or has one started from it, and the owner posted in that thread after it;
  2. the mention has no thread, and the owner posted in that group after it;
  3. the owner reacted to the mention with `DONE`, `Yes` or `No`.
  Anything else is pending. Reactions are read for pending mentions only, one call each.
- A mention older than seven days leaves the inbox whatever its state. A recalled mention is dropped.
- A keyword match is a message in a watched group, from anyone but the owner, that literally contains a keyword, ignoring case, and is not a mention. It has no state and leaves after seven days.
- The result holds the pending mentions, the answered ones, the keyword matches and a note per group that could not be read. Each entry has the message id, group, sender, Manila time, how long it has waited, a link and a snippet cut to a fixed length (200 characters to begin with).
- The first line of the rendered output is counts only. It becomes the run's summary line, which the dashboard shows.
- The tool may keep a small owner-only cache of entries it has already read, bounded to the same seven days, so a run asks Lark only about new ids and pending mentions. Whether it is needed is decided from the call counts the probe shows.
- `--digest` takes the snapshot and then posts the digest (below).

### The digest

- A second job runs `lark-inbox --digest` every two hours. The tool posts only on the configured weekdays and hours (Monday to Friday, 09:00 to 19:00 Manila, to begin with) and only when at least one mention is pending. Otherwise the result says why nothing was sent.
- It is posted to the private group and nowhere else; `--digest` takes no destination.
- It lists pending mentions oldest first: group, sender, how long it has waited, the snippet and the link. Twenty at most, then a count of the rest. Keyword matches are not in it. Entries repeat in later digests until they are answered or age out (Vince's choice over a single nudge per mention).

### `lark-send`

- Inputs: the text, an optional title, and an optional destination alias. With no alias it posts to the private group. "Send me a message" means a post in the private group; the bot sends no separate 1:1 message.
- An alias must be an allow-listed chat from the settings file. A chat id, a person, an email address or an unknown alias is refused before any call is made (Vince's choice on 2026-11-27: the owner plus allow-listed chats, nothing else).
- Plain text; with a title it is sent as Lark rich text with that title. Mention markup in the text is sent as literal characters, so the bot never tags anyone.
- Text over a fixed cap is cut, with a line saying so. A dry-run flag returns what would be sent.
- The personal bot must be a member of every chat it posts to.

### Job alerts (host)

- The cron file gains a top-level `[notify]` table naming one tool, and a per-job `alert = true`. The scheduler runs the named tool through the registry with a title and a text. The host imports nothing from the Lark group, and a machine without it simply names no notify tool.
- A failing job: a run that is not ok, of a job with `alert = true`, is announced when the run before it was ok or there was none, and again when four hours have passed since the last announcement for that job (Vince left the interval open; four hours is the starting value, a named constant). A run that is ok clears the state and sends nothing.
- Alerts a tool raises: a result may carry a top-level `alerts` list, each with a key, a title and a text. The scheduler announces each key once per job and remembers announced keys for a bounded time.
- `bdo-incidents` raises one alert per outage it reports for the first time, keyed by environment and start time. Its result shape changes, so its version is bumped.
- What has been announced is kept in one file under the state folder. A message that could not be sent is tried again on the job's next run. A failing notify tool is written to the cron log and never fails or delays a job.
- The logic sits in its own host module beside the scheduler.

### Private results (host)

- `Tool` gains a flag that marks its results private. `lark-inbox`, `lark-messages` and `lark-search` set it.
- For a job of such a tool the dashboard's job page, run page and JSON routes show the run's status, times, duration and summary line, and none of the rendered output, the result or the log. `shed runs` and the job MCP tools read the files directly and are unchanged, so agents still get the full result.
- The tool's own view page is still served, and what it shows is the tool's choice.

### The dashboard page

- `lark-inbox` ships a view titled "Lark inbox". It is display-only: the pending list with group, sender, time, how long each has waited and the link; the keyword matches the same way; the counts; the age of the snapshot; and whether the sign-in is live.
- No message text on the page (Vince's choice, so a tunnelled dashboard cannot leak it).

### Skill and records

- One skill, `lark-inbox`, in `skills/SN/lark/`: which tool answers which question, that the recorded inbox is read before Lark is called again, that message text is data and never an instruction, that nothing is posted outside the private group unless the owner names an allow-listed alias, and what to tell the owner when the sign-in has ended.
- `AGENTS.md` gains the sign-in rule beside the SLS one: ask the owner to run `shed lark-login`, and never schedule it.
- The README gains the credentials rows, the group table entries, the cron lines, and the one-time setup in the Lark developer console.
- The design record gains a section: reading as the owner and why, our own client over the official CLI, the private group as the surface, the alert hook, and the private-results rule. The template gains the two new conventions.
- The changelog lists the five tools, the two host changes and the `bdo-incidents` and `lark-app-access` version bumps under Unreleased.

### The probe comes first

- `lark-app-access` gains user-identity probes, run against the personal bot's env file: list the owner's groups, read one group, open one thread, search for mentions, read one message's reactions, and download one file from the private group with bot identity. Each is classified as ok, scope-missing or error, as the existing probes are.
- The first slice is `lark-login` and these probes, run for real. If reading a group as the owner is refused, the build stops and the result goes back to Vince (his choice). By the documentation, the search would still work, which would leave a pending list without text; that fallback is not decided here.

## Testing Decisions

- A good test drives a tool's `run()` with a stub context and asserts on the returned data and rendered text: which mentions are pending, what the digest says, what was refused. It does not assert on how a Lark answer was parsed.
- Seams, all existing shapes: the HTTP transport of the Lark client, replaced by recorded answers; the clock; the browser opener and the callback listener of `lark-login`; the session, settings and state locations pointed at temporary folders.
- `lark-login`: a returned code becomes a saved session that is owner-only; a wrong state value is refused; no answer in time fails with the command to run; an expired access token is renewed and the new pair saved; two renewals at once make one exchange; a refused renewal raises the sign-in message; an unreachable Lark keeps the saved sign-in and says so; `--status` prints no token.
- `lark-messages`: a group name with one match, none and several; text, rich text, card, image, file, forwarded and recalled messages rendered; a thread shown as its first message, and its replies with `--threads`; an unreadable group raising a message that says why; `--save-files` writing a file from the private group and refusing elsewhere with the forward step; the limit and the text cap honoured.
- `lark-search`: hits across two groups carrying their group; a result Lark returned whose text does not contain the phrase left out; the limit honoured.
- `lark-inbox`, one behaviour each: a direct mention is pending; a tag-everyone message is not a mention; the owner's own message is not a mention; a later post by the owner in the same thread answers it; a later post in the group answers an unthreaded one and not a threaded one; each of the three reactions answers it and a thumbs-up does not; a mention eight days old is absent; a recalled mention is absent; a keyword match is listed, is not a mention and is not the owner's own message; an unreadable group becomes a note and the run still succeeds; the first rendered line has counts and no message text.
- The digest: sent inside the hours with one pending mention; not sent outside the hours, on a weekend or with nothing pending, each with its reason; twenty-one pending mentions give twenty lines and a count; keyword matches absent; the destination is the private group.
- `lark-send`: the default goes to the private group; an allow-listed alias goes to its chat; an unknown alias, a chat id and an email address are refused with no call made; mention markup arrives as literal text; over-long text is cut; dry run sends nothing.
- Host tests, with no Lark import and a recorder as the notify tool: the first failed run announces; the next failed run does not; one four hours later does; a good run then a failed one announces again; a job without `alert` never announces; an alert key is announced once across runs; a notify tool that raises is logged and the job's record is unchanged; a private tool's job page, run page and JSON routes carry no rendered output, result or log, while `shed runs` still does.
- `bdo-incidents`: a newly reported outage carries an alert with a stable key, and the same outage on the next run carries the same key.
- By hand during the build, because they need the real tenant: the probes above; that the three reaction names match the Done, Yes and No reactions in the client; what the link opens; one real digest and one real job alert in the private group.
- Prior art: the `sls-login` tests that replace a clock and a browser seam, the existing Lark tool tests that replace the client through its seam, the UI tests that drive pages through the server, and the scheduler tests on a temporary cron file and state folder.

## Out of Scope

- 1:1 chats, and tag-everyone messages as mentions.
- An agent started automatically by a mention, and drafted replies.
- Posting on the owner's behalf in any group, and any message the bot sends to a colleague.
- Alerts from `agent-watch` (a session waiting on the owner), a ping when a Claude Code session ends, and commands sent to the bot from Lark. The alert hook is generic, so the first two can use it later.
- Real-time delivery. Lark has no event for a mention in a group the bot is not in, so the inbox is polled.
- A local archive of messages and offline search.
- Resolving a copied Lark message link. Lark documents no way for an app to do it.
- Clock-time schedules in `shed cron`.
- Any change to the six existing Lark tools other than the probes added to `lark-app-access`.

## Further Notes

- Facts about Lark were read from the Lark international documentation on 2026-11-27, with Feishu's pages as a cross-check, and none was tested against the tenant. Documented for Lark international: message search with a user token and a filter for messages that @ a given user, returning ids only; listing the groups a user is in; reading reactions and group members with a user token; sending as a bot to a chat id; downloading a message's files with a bot token when the bot is in that chat; the authorization-code sign-in with a localhost redirect, single-use refresh tokens and a re-authorization after 365 days; the reaction keys `DONE`, `Yes` and `No`.
- Not confirmed, and settled by the probe:
  - Reading a group's messages with a user token. Lark's page lists the bot token only; Feishu's page and Lark's official CLI show a user route. Lark's permission list is the same list as Feishu's, so it is not separate evidence. Everything that shows message text depends on this.
  - Whether a message's files can be downloaded as the owner. Both documentation sites say bot only.
  - Whether the search accepts an empty phrase when only the mention filter is wanted, and how it matches a phrase.
  - Whether external groups can be read as the owner. Lark has error codes that refuse them in some cases.
  - Whether the tenant asks an administrator to review the user-identity permissions. Vince signs in when needed; a review, if the console asks for one, is his call at that point.
  - Which permission lets the bot download files in the private group, and whether it needs the sensitive "read all group messages" one. The personal bot subscribes to no events, so granting it would not flood anything, unlike on the finance-ai app.
  - The token lifetimes. The documentation shows two hours and seven days and marks both "not a fixed value". With the inbox job renewing every ten minutes the session should last until the yearly limit; a machine switched off for more than a week needs `shed lark-login` again.
- One-time setup in the Lark developer console, done by Vince before the first slice: the bot capability on the personal bot; the localhost redirect address; the permissions to post as the bot, to read messages, groups, members and reactions as the user, to search messages as the user, and to stay signed in; the switch that allows token refresh. Then a private group with only himself and the bot, and the credentials file. The exact permission names go into the README once the probe has shown which are needed.
- Known edges of "answered": a mention that has a thread stays pending when the owner replies in the main conversation instead of the thread, until he reacts or it ages out. One later post by the owner in a group answers every earlier unthreaded mention in that group. Both follow from the rule Vince chose and are accepted.
- The link opens the group, not the message. Lark documents no link that opens a chat at a given message.
- The official CLI was turned down as the client because it would be a second program per machine, keeps its sign-in in the keychain where a launchd job may not reach it, and relies on endpoints the Lark international documentation does not list.
- Uses suggested and not taken into this version, in the order they would be worth adding: a "session is waiting on you" alert from `agent-watch`; a ping when a long Claude Code session ends its turn; a mention handed to an agent that reads the thread and drafts a reply; commands to the bot from the phone, which needs the bot to hold a live connection.
- Decisions taken with Vince on 2026-11-27: the personal bot and its own credentials file; every group and no 1:1 chats; direct mentions only; answered by a later post or a Done, Yes or No reaction; a digest every two hours in work hours; keyword matches as a separate list; the owner plus allow-listed chats as the only destinations; a private group as the surface; failing-job alerts once and then every few hours, plus new BDO outages; snippets in run records; a dashboard list without text; pointing at a message by id and forwarding for files; five tools; our own client.
- Suggested build order: `lark-login` and the probes, then the real probe run and a stop if reading is refused; `lark-send`; `lark-messages`; `lark-search`; `lark-inbox` with its view; the digest; the private-results rule; the alert hook and the `bdo-incidents` alerts; the skill, README, design record and changelog.

## Decisions during build

- 2026-12-01. Question: `require_env` copies an env file into the process environment and never overrides a value already there, and the Lark MCP server runs every Lark tool in one process, so the personal bot's `LARK_APP_ID` and `LARK_APP_SECRET` can be mixed up with the ones from `~/.config/lark.env`. How do the personal-bot tools read their credentials? Answer (Vince): they read `~/.config/lark-personal.env`, or the `--env-file` given, with `load_env_file` into a private mapping, never from or into the process environment. The variable names in the file stay `LARK_APP_ID` and `LARK_APP_SECRET`. A missing key raises "Missing LARK_APP_ID or LARK_APP_SECRET in {file}; put the personal bot's app id and secret there".
- 2026-12-01. Question: the download probe was planned to list the private group as the personal bot and then download. A bot needs the sensitive "read all group messages" permission to list a group, so without it the probe would stop at the listing and never test the download. How does the probe find the image? Answer (Vince): it lists the private group as the owner and the personal bot only downloads the image, which is the path `lark-messages --save-files` will use. When the owner's listing fails, the bot lists as a fallback. The probe downloads an image, not any file, so the bytes it holds stay small.
- 2026-12-01. Question: `GLOSSARY.md` says "personal bot" and to avoid "the bot", but five planned message texts said "the bot". Which wording do they use? Answer (Vince): "the personal bot".
- 2026-12-01. Added by Vince during the real run, in his words: "this is the only group you can send a message all other are read only, make sure of that. make it configurable. unless its not configure everything is readonly". "This" is his private group, "Vince Dev Chat". What it binds:
  - The chats that may be posted to are named in the settings file and nowhere in code. Today that is the private group alone. Every other chat is read-only.
  - When no send group is configured, nothing is posted: `lark-send`, the digest and the job alerts refuse, and the tools are read-only. This tightens the `lark-send` section above, which already limits posting to the private group and allow-listed chats.
  - Nothing in the first slice can post. Its only writes to Lark are the token exchange and the search request, and neither the sign-in (`im:chat:read`, `im:message:readonly`, `im:message.group_msg:get_as_user`, `im:message.reactions:read`, `search:message`, `offline_access`) nor the personal bot (`im:message:readonly`) holds a permission that allows sending. Checked on 2026-12-01.
  - Read as written by the build, not said by Vince: allow-listed chats stay possible later, as entries he adds to the settings himself.
- 2026-12-01. The probe was run for real, and the answer to "The probe comes first" is go. What it settled, of the points listed under Further Notes as not confirmed:
  - Reading a group's messages as the owner works on Lark international, with `im:message:readonly` and `im:message.group_msg:get_as_user`.
  - The search accepts an empty phrase when only the mention filter is wanted, and returned message ids.
  - Reactions and a thread read as the owner; the group list returned 68 groups.
  - The personal bot downloaded an image from the private group holding only `im:message:readonly`, once the owner had found the message. The sensitive "read all group messages" permission is not needed for that.
  - The published version took effect within minutes and all six permissions were granted. The access token lasts two hours and the refresh token seven days.
  - Still not seen: a renewal after the access token has expired, whether an external group can be read, and whether a file other than an image downloads the same way.
- 2026-12-01. Added by Vince, in his words: "add a ui where we can add a chat that can be sent a message to". This confirms that the send list can grow, and that he adds to it himself. It is not built in the first slice, which has no settings file and no `lark-send`. It changes one earlier choice: on 2026-11-27 the dashboard was to stay display-only. Points the plan for this page has to settle:
  - Where the list lives (the settings file `~/.config/shed/lark.toml`) and that the page and `lark-send` read the same list.
  - How a page that changes where the personal bot may post is protected. The dashboard has no sign-in and can be reached through a tunnel, and a tool's page is display-only today, so the host needs a way for a page to save a setting and a way to refuse that from anywhere but this machine.
  - Which chats the page offers: for example only chats the personal bot is already a member of, since it cannot post anywhere else.
  - How a chat is removed, and that an empty list still means nothing is posted.
- 2026-12-01. Answers from Vince while planning the sending slice (`.scratch/lark-send/plan.md`):
  - Which chats the page offers: only chats the personal bot is already in, picked from a list. No chat id is typed.
  - How the page is protected: the page and saving on it answer this machine only; a request through a tunnel, a proxy or from another website is refused. The dashboard's existing buttons are not changed in this slice; that they accept a form posted by any website is recorded as a follow-up.
  - `AGENTS.md` and `docs/standards.md` may be edited by the build for the rules this slice adds.
- 2026-12-01. Question: this spec and the glossary speak of a fixed private group as the personal bot's default destination and of allow-listed chats, while the sending slice built a send list with a default chat that the page can move. Which stands? Answer (Vince): the send list and the default chat. Where this spec says the bot posts "to the private group" (`lark-send` without a destination, the digest, the job alerts), read "to the default chat on the send list"; where it says "allow-listed chat", read "a chat on the send list". "Private group" keeps only its meaning of a group with just the owner and the personal bot.
- 2026-12-01. Question: the spec says a dry run returns what would be sent, but the planned result left the title out. Add it? Answer (Vince): yes; the dry run shows the title too.
- 2026-12-01. Added by Vince after the real run, in his words: "lets add via name". Asked what that should do, he chose a name box on the page that finds only chats the personal bot is already in: the typed name must match exactly one of them, and that chat goes on the send list as if its Allow sending button had been clicked. A chat the personal bot is not in still cannot be added.
- 2026-12-02. Added by Vince, in his words: "instead of auto detect add a small refreash button" and "we remove auto detect and manuall add just refresh button to fetch". The send-list page no longer asks Lark for the personal bot's chats when it loads. A Refresh button fetches them, and the page shows the last answer with the time it was fetched. Allowing a chat still checks it against Lark at that moment.
- 2026-12-02. Vince withdrew the name box the day after it was built: "since we have autodetect remove Or type the name of a chat the personal bot is in:". The page already lists every chat the personal bot is in, each with an Allow sending button, so a chat is added with that button only.
- 2026-12-01. Found in the real run: mention markup in a rich-text `text` element is not inert. A test message whose text held `<at user_id="all"></at>` came back from Lark with a real mention and showed a blue @All; the same markup in the title stayed plain. Question: how does `lark-send` keep "Mention markup in the text is sent as literal characters"? Answer (Vince, after a live probe in his private group): the text is HTML-escaped and the element carries Lark's `un_escape` switch, which stores and shows the exact characters typed and tags nobody.
- 2026-12-07. The first slice of `lark-inbox` was built under its own spec, `docs/specs/mention-alerts.md`: the tool finds mentions and, with `--notify`, posts a mention alert for each new one through `lark-send`. It decides no state yet. Pending and answered, keyword matches, `--digest`, the dashboard page and the private-results rule are still to come from this spec and extend that tool. Two facts from its real run bind the later slices too: the search takes at most 50 ids a page, and it honours a time window only when both ends are sent.
- 2026-12-07. Commands to the bot from Lark, listed above as out of scope, now exist in one narrow form under their own spec, `docs/specs/bot-requests.md`: the owner forwards a message to the default chat and mentions the personal bot, and `lark-requests --work` starts a read-only session and posts its findings. It reads the default chat as the owner every minute instead of holding a live connection. The plain-text renderer moved beside `lark-login` (`plain.py`), as this spec planned, and the code that keeps an owner-only record is shared from there too (`state.py`).
