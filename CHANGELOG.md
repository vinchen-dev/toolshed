# Changelog

All notable changes to tool-shed. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); the
version is the latest `v*` git tag (see "Versioning" in README.md). Each tool also carries its own `version`
in its `TOOL` definition; bump it here when its inputs or result shape change.

## [Unreleased]

### Changed

- `lark-track` 0.3.0: a resolved message leaves the list 7 days after it was resolved, instead of 30. The
  Lark messages page shows "Resolved in the last 7 days", and the result's `resolved_30d` is now
  `resolved_7d`.

## [0.14.1] - 2026-12-21

### Changed

- `lark-inbox`: a mention alert carries a suggested reply only when the messages ask the owner something or
  ask them to look into something, and starts an investigation only when they ask for one. The summary
  session says which (an `ASKED:` line in its answer, in any language), and the tool keeps or drops the reply
  and the investigation by it; an answer without it gets the summary alone. A bot's message gets a summary,
  and its logs when `--logs` is on, but never a reply or an investigation. The `--reply` and
  `--investigate` descriptions say so.

### Fixed

- `lark-inbox`, `lark-track`: one person's private messages are one tracked item again. An alert that went
  through a summary lost its private flag, so it was saved as a mention ("Mention in Private chat"), a new
  message in the chat alerted again while the first waited for an answer, and each alert added a tracked
  item. Entries saved that way are read as private again, and `lark-track` folds the extra items into one
  per person, with a note on the run that does it.

## [0.14.0] - 2026-12-18

### Changed

- The dashboard has a Settings page (`/settings`, linked at the foot of the sidebar) that holds this machine's
  setup and every setting, a tab each: This machine (the old Setup tab; `/setup` still opens it), Features, a
  tab per switched-on feature whose tools have settings (Lark, Meegle), Jobs (every scheduled job with its
  interval, arguments and state, read-only) and Appearance (Follow the Mac, Light or Dark). The status box
  warns about this machine on every tab. A tool adds its settings as a card there with a `settings_page.py`
  beside its `tool.py`. The setup and uninstall scripts end by pointing to the This machine and Features tabs.
  Changing tab keeps the heading, the status box and the tabs on screen and swaps only the tab's content.
- The dashboard shows pulsing grey bars while a page or a Settings tab loads (only when it takes longer than
  150 ms), and the page fades in when it arrives; with reduced motion the bars stay still and nothing fades.
- `lark-send`: the send list is a card on the Lark tab of Settings instead of a tab of Lark messages. A refused
  send and the tool's description name that tab.
- `lark-track`: Lark messages is now its own page (`/page/lark-track`), the tracked list with Resolve and Reopen
  and how to track a message from Lark, without tabs. The daily list's hours and days moved to the Lark tab of
  Settings. The daily list, "Already tracked" and the other posts that named the Tracked tab now say "the
  dashboard's Lark messages page".
- `meegle-todo`: the switches, the reminder time, the untouched threshold, the weekly report and the spaces
  moved from its page to the Meegle tab of Settings. The page keeps the to-do, the weekly report's status and
  Check now, and its send list link opens the Lark tab of Settings.
- The dashboard is a single-page app (React, Vite and TypeScript, served by the same `shed ui`): moving
  between pages, a view's selectors and saving no longer reload the page, and a refresh keeps a half-typed
  field, open folds and the scroll position. Addresses and the documented `/api/*` are unchanged;
  the app's own data and actions are under `/api/ui`. Tool views and tool pages are embedded for now.
- The dashboard has a new look, built on shadcn/ui: a sidebar with an icon per page, a header with the trail
  and the refresh time, and a status box under each heading (above a tool view or a tool page without tabs,
  which write their own). The Jobs page opens with four summary cards and shows one table with a strip of
  each job's last 24 runs; at phone width the sidebar opens from a menu button. Tool views and tool pages
  keep their look. A `view.py` or `page.py` may set `ICON` to name its sidebar icon. The theme button
  switches the look on every press and follows the Mac again when it lands on the Mac's own look.
- `lark-track`: private messages are one tracked item per person, keyed by the 1:1 chat. A later alert from
  the same person moves that item to the new messages instead of adding another, and reopens it when you
  had resolved it; a Done reaction on the newest alert is the one that resolves it.

### Fixed

- `lark-track`: a mention that someone later started a thread on is one item with that thread. A mention in
  the thread, or a post after yours there, used to add a second item with the same link; it now joins the
  first, which is kept by the thread from then on.

## [0.13.2] - 2026-12-15

### Added

- `lark-requests`: findings that rest on SLS logs end with an "Open the logs in SLS" button. The session
  names the search its findings rest on, in an `SLS:` line holding the `console` link the tool returned;
  only a link to a search in the SLS console becomes a button, and the line itself is not shown.
- `sls-logs` 0.3.0: the result carries `console`, a link to the same search in the SLS console over the same
  window (`SLS_CONSOLE` names another console's host).
- `error-trace` 0.2.0: `--env uat` searches PMS's UAT logs (`platform-uat-aliyun-logs` /
  `platform-pms-uat`). The result carries `console`, the same search in the SLS console, and the text
  ends with it.
- `proposal-logs` 0.2.0: `--env uat`.
- `lark-inbox`: with `--notify`, private messages get a mention alert too, "Message from <name>": one alert
  for one person's messages since you last wrote in that 1:1 chat, with up to the last ten, none once you
  have answered there and none while that alert waits for your answer. A bot's private messages are left
  out. Summaries, drafted replies, logs, investigations and the buzz work on them as on mentions. A plain
  run still lists mentions only. Reading them needs `im:message.p2p_msg:get_as_user` on the personal bot;
  without it the run says so in a note and the mention alerts go on.
- `lark-track` 0.2.0: tracks the private messages `lark-inbox` alerted, as kind `direct` ("messaged you",
  in "Private chat"); the result carries `direct`, the count of ongoing ones, and the counts line shows
  "private".
- `lark-login`: the sign-in also asks for `im:message.p2p_msg:get_as_user`. Enable it on the personal bot
  and publish a version before signing in again, or the sign-in fails with error 20027.
- `lark-requests`: an investigation handed over from private messages is named the investigation of "the
  13:47 message" and takes "the messages and what was said before them".

### Fixed

- `lark-inbox`: a mention that asks for a UAT proposal's logs gets them from UAT. The mention's session
  could name only QAT or PROD, so it read QAT, found no line and linked the QAT search.

## [0.13.1] - 2026-12-15

### Changed

- `meegle-todo`: an assignment alert sent on its own opens its work item from a View Details button, as a
  mention alert does, instead of an "Open link" line. A combined alert still lists each link.
- `lark-track`: on the Tracked tab, "Open in Lark" is a button like Resolve and Reopen, and opens the
  conversation in a new tab instead of leaving the dashboard. A link styled as a button on the dashboard
  now has a button's shadow and hover.

### Fixed

- `lark-track`, `lark-inbox`, `lark-requests`: a link to a reply inside a thread opens its group at the
  thread's first message instead of only the group: a tracked thread, a mention alert's View Details and a
  tracked reply. Lark places a thread's replies in the chat only through that first message, so the link
  reads it once.

## [0.13.0] - 2026-12-14

### Added
- `lark-attendance` (lark): lists your Lark attendance, read by the personal bot: each day's clock-in and
  clock-out in Manila time, what Lark made of each (Normal, Late, Lack, NoNeedCheck, Todo), the supplement
  that explains one (Travel, Leave), the shift's end, the time worked, and the days without a clock-out. With
  `--notify`, for a scheduled job, it reminds you to clock out, in the default chat with a buzz: 30 and 5
  minutes before today's shift ends, when it ends, and a last time 5 minutes after (`--before`, `--after`),
  each only while Lark has no clock-out. No reminder when a request covers the clock-out or Lark
  needs none. Lark is asked only when something may be due, so the job can run every minute. The personal
  bot needs `attendance:task:readonly` and `contact:user.employee_id:readonly`; when Lark refuses the read it
  says once that clock-out reminders have stopped.
- `lark-send` 0.5.0: `--buzz` also buzzes you on the message, which Lark keeps on your screen until you open
  it. Only the owner is buzzed. It needs the bot permission `im:message.urgent`; a buzz that Lark
  refuses leaves the message sent, and the result says why (`buzzed`, `note`).
- `lark-send` 0.4.0: a `table: {…}` part adds a table to a card. Its JSON gives the columns (text, a link
  written `words | https://…`, or one coloured tag) and the rows; ten rows show at a time, and a card holds
  at most five tables.
- `lark-send` 0.3.0: `--update <message id>` (with `--card`) replaces a card the personal bot sent earlier,
  in place, and posts no new message.
- `lark-inbox` 0.5.0: `--buzz` (beside `--notify`) buzzes you on each mention alert, single or combined, through
  `lark-send --buzz`. An alert whose buzz Lark refuses is still posted and announced, and the run says why in
  a note, once per reason.
- `lark-inbox` 0.4.0: `--investigate` (beside `--summary`) hands a mention that can only be answered by looking
  into code, logs or data to the personal bot's investigations. The mention's session says what has to be
  found out; the alert shows it under "Investigating"; `lark-requests` works it in its queue, within its
  limits, and posts the findings with a suggested reply based on them.
- `lark-inbox` 0.3.0: `--logs` (beside `--summary`) lets the session of a mention read a PMS proposal's logs
  when the mention asks for them. The session may call `proposal-logs` and no other tool of the shed, for the
  id in the message, in the environment the message or the group's name states (PROD and then QAT when
  neither says), by the `pms-proposal-logs` skill. The alert says what the logs show in a section of its own,
  "From the logs": every line to and from the merchant, as SLS stores it (`proposal-logs --raw`), in one
  code block.
  An "Issues" section follows with what went wrong as the session read it and the lines that report a
  failure, then a button that opens the same search in the SLS console. A drafted reply is based on what
  the session read. A machine without `proposal-logs` says so in a note.
- `proposal-logs` (sls): the log trail of one PMS proposal from SLS. Give it a proposal id and it returns
  the lines PMS logged for it in time order, each tagged with a stage read from its wording: `request` (the
  cash-in or cash-out sent to the merchant and its answer), `query` (status checks), `callback`, `token` or
  `other`. A plain run shows the traffic with the merchant and counts the rest; `--stage` picks others or
  `all`. A line that repeats, as a polled query does, is one row with its count and latest text; PMS's own
  `merchantPaymentEvent` records read as `event:` rows with outcome, duration and error fields. A trail
  longer than `--limit` is read from both ends, so its start and its latest state are kept. It lists the
  trace ids of the API requests that named the proposal, for `error-trace`, and cuts lines that mention
  credentials. A row that reports a failure is marked and listed under "issues", whatever its stage: PMS
  logged it as a warning or an error, or its label says so (error, failed, invalid, timeout and the like).
  The result carries a link to the same search in the SLS console (`SLS_CONSOLE` names the console's host).
  A record that joins several lines is read line by line. `--raw` shows each line as SLS stores it, with
  the scheduler's prefix or the API pod's JSON wrapper, in place of the line the app wrote. It looks back 30 days unless told otherwise. The new `pms-proposal-logs` skill says when to
  run it and how to report.
- `sls-logs` 0.2.0: `--newest-first` reads the newest lines first, so a pull that stops at `--limit` keeps
  the latest lines instead of the earliest.
- `lark-inbox` 0.2.0: `--summary` adds to each mention alert two or three lines on what is being asked of you,
  written by a short Claude Code session that reads only the message and what led to it (its thread, or the
  fifteen messages before it), on a small model (`--model`, default haiku). The alert waits for it, a few
  seconds as a rule and never more than three minutes; more than three new mentions at once still go out
  combined, without summaries. The link in an alert now opens the group at the message when Lark gives the
  message's position.
  `--card` posts each single alert as a card laid out like Lark's own preview of a message: who and when,
  the message, then the summary with its key phrases in bold and a View Details button that opens the group
  at the message. Mentioning yourself in the default chat now raises an alert, as a way to try one; your
  own mentions elsewhere are still left out. `--reply` adds a draft of the reply you could send, in a section of its own and shown as a
  quoted passage; it is written by the rules of the dev-reply skill when that skill is installed.
- `lark-send` 0.2.0: `--card` sends a card with the title as its header and the text as its body, where
  `**double asterisks**` make bold and nothing else is markup; each `--part` adds what follows, in order:
  `text: …`, `plain: …` (shown exactly as typed), `quote: …` (a quoted passage), `block: …` (a code block),
  `note: …`, `rule` or `button: words | https://…`. The card is sent in Lark's 2.0 card form. Seen
  live: a card whose parts held tag markup tagged nobody.
- `meegle-todo` (meegle): lists your Meegle to-do (the work items whose current node or state you own) space
  by space, with each item's step, last change, link and whether it is untouched. With `--notify`, for a
  scheduled job, it posts an assignment alert to the default chat when a work item is assigned to you or taken
  off you, and a morning list of your open work items with the untouched ones marked (09:00 on weekdays by
  default); `--remind-now` sends
  the reminder at once. Its dashboard page, "Meegle to-do", shows the to-do and holds the settings
  (`~/.config/shed/meegle.toml`) and the spaces to watch. It reads Meegle through the claude.ai Meegle
  connector in a short, read-only Claude Code session (no plug-in or env file needed); run it every 15 minutes.
  Work items in a step whose name says Done (Dev Done, Testing Done, Done) are left out; a node-flow work item
  that Meegle also lists for a node ahead you own, such as its end node Done, is kept at its current step. A **Weekly report**
  setting on the page picks a space and work item type: that space is left out of alerts and the reminder,
  and each reminder morning the job posts when last week's report is not created or not done, and on Friday
  when this week's is not created, with both weeks' reports and their steps, which the page also shows. The page's **Check now**
  button runs the job at once.
- `lark-track` (lark): keeps the conversations you are in until you resolve them: the mentions whose
  mention alert was posted, the threads where someone else posted after you, and the messages you add from
  the default chat with `@personal bot track` (a message link with your words, a reply, or what you
  forwarded just before). It lists them with who, the group, when and a link, never anyone else's text.
  With `--work`, for a job every five minutes, it keeps the list, resolves one when you give the personal
  bot's message about it a Done reaction, and posts a daily list card at 09:00 and 17:00 on weekdays when
  something is ongoing. Its dashboard page, the Tracked tab of Lark messages, lists them with Resolve and Reopen and sets the list's
  hours and days (`~/.config/shed/lark-track.toml`, `SHED_LARK_TRACK_SETTINGS`). Resolved ones leave after 30
  days; ongoing ones never do.

### Changed
- The dashboard: a tool page can be a tab of another tool's page, by setting `TAB_OF` in its `page.py`,
  under one nav link. Lark messages opens on the Tracked tab (`lark-track`), beside its Send list tab.
- `lark-requests` 0.2.0: a request whose words begin with `track` starts no investigation; it hands the
  message to `lark-track` and the personal bot confirms "Tracking: …", "Already tracked: …", "Nothing to
  track", "Nothing new to track" (a reply to one of its own messages, since mentions are tracked by
  themselves) or "Tracking is not running". A request's state can be `tracked` or `untracked`.
- `lark-inbox`: a mention alert posted on its own keeps the id of the message that carries it, so a Done
  reaction on it resolves that mention on the tracked list.
- `meegle-todo`: the morning reminder is a table per space, under the space's name: the work item as a link,
  its type and step, and how long it has lain untouched as an orange tag. It lists up to five spaces, and the
  closing line counts the items of any others with those past the fifteenth.
- `lark-send` 0.5.0: every message is a card, so every message of the personal bot is one (mention alerts,
  requests, the Meegle to-do). The title is the header and the text the body: it shows as typed, `**double
  asterisks**` make bold and an address becomes a link. `--card` is no longer needed and `--part` and
  `--update` work without it.
- `agent-watch`: a session that was cut off mid-turn (`gone`) leaves the list, and the count of sessions that
  need attention, an hour after its last sign of life. Ended sessions still stay for `--retain`, a day by
  default.
- `lark-requests`: a session at work is announced by a card, and what becomes of it (findings, a failure or
  the time limit) replaces that card in place; when it cannot be replaced, a new message is posted. Findings
  are a card: a summary of two or three sentences, a suggested reply as a quoted passage when one was asked
  for, then the details with quoted log lines in code blocks, and the line that continues the session.
- `lark-requests`: a mention of you that the mention alerts hand over is investigated like a request of your
  own. Its start is not announced a second time, and messages about it name it as a mention.
- `lark-send`: a card's `block` part holds up to 12,000 characters, so it can carry a log; other parts keep
  their 1,500. Lark took a card with a 10,000-character block.
- `lark-requests`: an investigation session may also use `proposal-logs`, so a request such as "check logs of
  proposal …" can be answered from the logs.
- Dashboard: the "Lark sending" page is now named "Lark messages" (its address, `/page/lark-send`, is unchanged), and the messages that point to it say so.
- The meegle feature needs lark, so switching it on brings lark and sls.
- The alert batching moved from `lark-inbox` to sit beside `lark-send`, and `lark-send`'s settings module
  gained `write(path, document, name)`, so other tools reuse them; mention alerts are unchanged.

### Fixed

- `lark-requests`: a session is given only the read-only tools of switched-on features, so `--check` no
  longer names a switched-off feature's tools as ones it cannot see.

## [0.12.0] - 2026-12-09

### Added
- Optional features: every tool group can be switched on or off per machine. `shed features` lists the ten
  features and whether each is on; `shed features on|off <feature>...` switches them (a feature brings the ones
  it needs: lark and autorunner bring sls) and `shed features uninstall <feature>...` also removes what the shed
  set up for it (its MCP server in Claude Code and Codex, its skill links, its event hooks, and with
  `--remove jobs` its scheduled jobs; never its own data). The choice is kept in `~/.config/shed/features.toml`;
  a machine without one gets the starter set (git, dev, database, research, vault, agents). A switched-off
  feature's tools leave `shed list` and are refused by `shed <tool>`, its jobs are skipped, its dashboard pages
  hide, and its MCP server offers no tools.
- Dashboard: the Setup tab has a Features section with a switch per feature that takes effect at once, and
  switching off a feature that is still installed opens a pop-up whose button uninstalls it in Terminal.
- Dashboard: a Setup tab (`/setup`) that shows what this machine has installed and wired, read-only, with the
  command that fixes each gap: the global shed, uv, Chromium for the global shed and the repo venv, cloudflared,
  Claude Code and Codex with the shed's MCP servers and skills, the agent event hooks, and whether the dashboard
  agent survives a reboot; the vault adds its pieces and a table of the vault projects with their wiring and
  codebase scan progress. Its **Set up this machine** button opens Terminal on a script that runs `uv run shed
  update`, the `sudo chown` that makes the dashboard agent permanent (only when needed) and `shed start`. It answers
  this machine only. A tool adds rows of its own with a `setup.py`.
- `vault-setup` (vault): sets up the vault side of a machine, each piece only when it is missing: the vault
  folder at the resolved path, Graphify (`uv tool install graphifyy`) and its `/graphify` skill for Claude Code
  and Codex, the Knowledge Graph and Vault Recall directives in `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md`
  (a Vault Recall that names `ovault` is replaced; the old file is kept as `.bak`), and the Obsidian app on a Mac
  with Homebrew. `--dry-run` changes nothing.
- `shed update` ends by running every tool that sets `ON_UPDATE = True` (today `vault-setup`), with its dry run
  when the update is one. A tool that raises fails the update; a failed install inside it does not.
- Dashboard: a tool can define `recheck(result)`; after each run of its job the dashboard asks it how many
  seconds until the next run, and schedules that run through the event coalescing (still at least ten seconds
  apart). `agent-watch` asks for 15 seconds while a session has waited on you for under ten minutes, so the
  Agents page drops "needs-input" within about 20 seconds of your answer instead of at the next event or the
  five-minute scan (up to ten minutes today). A longer wait is left to the scan.
- `vault` (a new feature, in the starter set; MCP server `tool-shed-vault`): the Obsidian vault's own
  tooling moved into the shed
  from the graphsidian repo, and the `ovault` command is retired. Nine new tools: `vault-projects` (where the
  vault is and what it holds), `vault-open` (print one note), `vault-add` (create a note and its hub line; body
  from `--body` or `--body-file`), `vault-mark` (flip a plan's or investigation's status), `vault-init` (scaffold
  a project; `--create-vault` also starts the vault), `vault-bump` (stamp hubs with the registry's versions),
  `vault-check` (lint against FORMAT.md), `vault-status` (docs, wiring, linked skills, directives) and
  `vault-hook` (make graphify's commit hook export into the vault).
- The vault is found from `--vault`, then `SHED_VAULT_DIR` (environment, or `~/.config/shed/vault.env`), then
  `~/Obsidian/Claude`. It holds only notes; nothing in it is tooling.
- `docs/vault/`: the vault's standard docs (FORMAT 2.9.1, the version registry, the setup runbook 2.1.0, the
  setup prompt, the overview, the starting `Home.md`), rewritten for the `shed` commands. The runbook has a
  section for moving a machine off `ovault`. Setup 2.1.0: `shed update` covers the vault bootstrap.
- Six skills in `skills/vault/`: `obsidian-setup`, `obsidian-audit`, `obsidian-recall`, `obsidian-format-update`,
  `obsidian-migrate-projects` and `obsidian-maintenance`, linked by `shed skills link` like the others. A machine
  that still has the copies `ovault skills sync` made must move those six folders aside first.
- `vault-scan` (vault): the codebase scan's working document, `Projects/<project>/scan.md`. `--start` writes it
  from the repo's file list (tracked and untracked files, minus `.gitignore` and `.graphifyignore`); each run
  checks the document's map of chunks and units against the code, reports files no unit covers, files in two
  places, paths that match nothing and units too large for one note, ticks the units and findings whose notes
  exist, and writes its Inventory and Coverage into the document. `--finish` records the commit the notes
  describe; later runs list the units whose files changed since.
- `vault-hub` (vault): sets an existing hub's summary paragraph, stack line and Key Paths table
  (`--key-path 'path=purpose'`, repeatable), leaving its router alone.
- `lark-inbox` (lark): lists the messages that mention you in the Lark groups you are in (who, where and
  when, no message text), read as the signed-in owner. With `--notify`, from a job that runs every minute, the
  personal bot posts a mention alert to the default chat on the send list for each new mention, once: one
  message each for up to three, ten to a message beyond that. The first run announces nothing that is already
  there, a message Lark refuses to show is read again by the next run before it is announced as one that
  could not be read, and a missing or ended Lark sign-in is said once in the default chat. Spec:
  `docs/specs/mention-alerts.md`.
- `lark-requests` (lark): requests to the personal bot from Lark. Forward a message to the default chat and
  mention the bot there; with `--work`, from a job that runs every minute in a project folder, the tool starts
  one read-only Claude Code session for the request (file reading and the shed's read-only tools, no shell
  and no edits) and posts its findings to the default chat, with the line that continues the session. One
  investigation at a time, a time limit (`--minutes`), a spending limit (`--budget`) and at most 20 a day;
  `--check` shows whether a session can start from where the scheduler runs. Spec:
  `docs/specs/bot-requests.md`.

### Changed
- **Breaking:** the tools are regrouped into ten flat feature folders (`tools/<feature>/`, each with a
  `feature.toml`): git, dev, database, research, vault (with graph-query), agents, sls, lark, meegle and
  autorunner; skills moved with them. The `core`, `SN` and `agent` groups are gone, and no tool's name, inputs
  or results changed.
- **Breaking:** each feature is served as its own MCP server, `tool-shed-<feature>`; the bare `tool-shed` name is
  retired. `shed update` registers the switched-on features and removes the registrations of groups that no
  longer exist (`tool-shed`, `tool-shed-sn`, `tool-shed-agent`, and any still serving an old folder), and leaves a
  switched-off feature's registrations, skill links and hooks alone. Switch the work features on
  (`shed features on sls lark meegle autorunner`) before the first `shed update` on a machine that uses them.
- `shed new` takes `<feature>/<name>` and refuses a tool outside an existing feature.
- `jobs-status` 0.2.0: each job's summary has `off_feature` (the switched-off feature its tool belongs to, or
  null), and `next_due` is null while that feature is off. `shed cron --json` and the dashboard's `/api/jobs`
  carry the same field.
- `lark-app-access` 0.3.0: `--user` runs two more probes as the owner, reading one message by its id
  (`user-read-message`) and one group's member list (`user-members`).
- `lark-login` asks for one more permission by default, `im:chat.members:read`, which `lark-inbox` uses to name
  who mentioned you. Enable it on the personal bot and publish a version before signing in again, or Lark's page
  shows error 20027.
- `vault-add` 0.2.0: `--section <heading>` lists a topic part under that heading of the topic's index note.
- `product-search` 0.2.0: listings no longer carry a `shop` field. Neither marketplace page gives a shop name, so
  it was always empty; the description and the product-research skill no longer promise one.
- `vault-check` accepts `scan.md` beside a project's hub, and no longer flags a long index note as oversize: an
  index is a router like the hub.
- Vault docs: FORMAT 2.10.0 adds the scan document and index notes that group parts under headings; setup 2.2.0
  rewrites Step 8 as a systematic, resumable scan: write the document first, slice the repo into 1–3 chunks
  and on down to units, have the map approved, write one spec note per unit, fill the hub with `vault-hub`,
  then `vault-scan --finish`. `obsidian-setup` and `obsidian-maintenance` follow it.
- `vault-recall` 0.2.0 moved from the `agent` group to the `vault` feature and now ranks the way `ovault recall` did: parts
  behind an index note are found, a lone common word no longer drags in noise, and `--all` searches every
  project. `--open` is gone (use `vault-open --slug`), the result is `{query, type, results}` with one entry per
  project, and from a folder that maps to no project it searches all of them instead of assuming the folder's
  name. It is served by `tool-shed-vault`, no longer by `tool-shed-agent`; rerun `shed update`.
- `sn-investigate` opens a matched note with `shed vault-open`.
- Agents page: sessions that need attention still come first; every other session now follows by most recent
  activity instead of by state and name. A subagent or command leaves its session's block as soon as it is over:
  done, failed, or a command whose process is gone. A gone command no longer flags its session; its session's
  counts and Recent changes still include it.

### Fixed
- `vault-setup --dry-run` says what it would do ("would create …", "would add the Knowledge Graph …") instead of
  the past tense a real run uses.
- Dashboard: the Run now button and the Tunnels page's forms answer this machine only, through the same check a
  tool page uses (loopback peer, localhost Host, no forwarding header, the dashboard's own Origin). Before, any
  website could post them, and so could anyone reaching the dashboard through a tunnel to its own port. The job
  list, each job page and the Tunnels page can no longer be shown in another site's frame.
- `sls-login` 0.2.0: `--minutes` stops at 60, the role's own limit; STS refused anything longer, including the
  240 the tool's own example asked for.
- `social-search`: with `--cursor`, the first run records every post it fetched, as its description says, so a
  post it hid as older than `--since` no longer comes back as new on the next run.
- `browser-fetch --url ... --site <site>` on a site with no login (lazada, threads, duckduckgo, tiktok-trends)
  reads the page in a throwaway browser with that site's wall checks, instead of failing with "no saved session".
- Dashboard: agent events (`POST /events/<tool>`) are refused when they come through a tunnel or proxy, or carry
  another site's Origin; an agent's own hook (from this machine, with no Origin) is answered as before.
- `sls-login`: with no `--minutes`, the length the sign-in offers is also held to the role's 60 minutes, so a
  sign-in that offers more no longer asks STS for a length it refuses.
- `lark-attachments` closes its Lark client when it is done, as the other Lark tools do.

## [0.11.1] - 2026-12-02

### Added
- Agent events: Claude Code sessions tell the dashboard when something changes, so the Agents page follows them
  within seconds instead of only at the scan. `shed update` installs one HTTP hook per lifecycle event (session
  or subagent start, prompt, stop, permission, notification, session end) in `~/.claude/settings.json` pointing
  at the dashboard's `/events/agent-watch`, keeping every other hook and key and a `.bak`, and removing them
  when no `agent-watch` job remains. Each event asks for one coalesced snapshot (a burst becomes one run; runs
  start no closer than a minimum gap, so events never cost more than six snapshots a minute); a stopped
  dashboard refuses the post at once, so a session is never delayed, and the posted body is discarded, never
  stored. The scan stays, for hangs, crashes, background commands and Codex, and the `agents` cron job can drop
  to `every = "5m"`. `shed update --dry-run` prints what hooks it would set.

### Changed
- SLS sign-in (`sls-login`): the self-renewal now revives a lapsed portal login on its own. It was windowless
  only, which worked while the IDaaS portal login held but failed every morning once that short-lived login
  died overnight, so a tool said the sign-in expired and someone had to run `shed sls-login` by hand. The
  renewal is still windowless while the login holds; when it has lapsed, a brief visible window opens for up to
  `REVIVE_TIMEOUT_S` to let the enterprise (SASE) sign-on re-mint the login with no typing, then closes. A
  person is needed only when that enterprise sign-on has also ended. The renewal keeps the known-good Log On
  link and no longer risks saving a transient callback page from the revival. Inputs and result are unchanged.
- Agents page: the Sessions list shows every active session and only the five idle ones used most recently,
  with a link to the idle filter, which lists them all. A subagent is no longer listed once its job is done;
  its session's counts still include it. Recent changes shows the ten newest instead of two hundred.

## [0.11.0] - 2026-12-02

### Added
- `lark-send` (SN/lark): post a text, with an optional title, to your Lark as the personal bot. It only reaches
  a chat on the send list in `~/.config/shed/lark.toml`: with no `--to` it posts to the list's default chat,
  and a chat id, a person or a chat that is not on the list is refused before anything is sent. With nothing
  on the list, nothing is sent. A message cannot tag anyone, and `--dry-run` shows what would go where.
- Dashboard: the "Lark sending" page (`/page/lark-send`) edits the send list. Its Refresh button
  fetches the chats the personal bot is in from Lark; the page never asks by itself. Each fetched chat has
  Allow sending, and a listed one has Make default and Remove; a chat is allowed by picking it, never by
  typing an id.
- Dashboard: a tool can ship `page.py` (`TITLE`, `page(query)`, `submit(form)`) for a page of its own at
  `/page/<tool>`, linked in the nav. It needs no scheduled job and can save a setting, so it answers this
  machine only: a request through a tunnel, a proxy or from another website gets 403.

### Changed
- Dashboard: a page is no longer refreshed while the cursor is in a field on it, so a half-typed entry, such as
  a tunnel address, is not wiped by the 30-second refresh or by a job recording a run.

## [0.10.0] - 2026-12-01

### Added
- `lark-login` (SN/lark): sign in to Lark as yourself, in your own browser, so tools can read what you can read.
  The session is saved owner-only in `~/.config/lark-session.json` and renews itself; `--status` shows who is
  signed in and until when. It signs in through a personal bot whose app id and secret are in
  `~/.config/lark-personal.env`, read from that file only and never through the process environment.

### Changed
- `lark-app-access` 0.2.0: new `--user`, `--group` and `--private-group`. With `--user` it runs as the personal
  bot and adds six probes for the Lark message tools: list your groups, read one, search your mentions, read a
  message's reactions and open a thread as you, then download one image from your private group as the
  personal bot.
  Without `--user` nothing changes.

## [0.9.0] - 2026-11-25

### Added
- `agent-watch` 0.2.0: each session in the result carries `started`, the time its process began, or its first
  record once no process holds it.
- Dashboard: an open page shows a newly recorded run within about three seconds instead of waiting for its
  30-second refresh. Each page carries the stamp of the runs it was built from and polls `/api/stamp`.

### Changed
- Agents page: a session shows its folder, what runs it and when it started, and every subagent and command
  shows its start time in a new Started column. The Agent column is gone; its content moved under the name.
- Agents page: each session is a block with the subagents, commands and sessions it started listed under it, and
  a block folds. The separate "Needs attention" table is gone: sessions that need attention, or have something
  under them that does, come first and carry a marker, and every row shows how long it has held its state.

### Fixed
- Scheduled `agent-watch` snapshots had no listening-port information: the dashboard's launchd agent runs
  without `/usr/sbin` on its PATH, so `lsof` was not found and a command that only serves a port could not read
  `serving` on the Agents page. The tool now finds `lsof` where the system keeps it.
- `agent-watch` called a subagent "unreadable" when a snapshot ran in the instant it was started. It is now
  left out of that snapshot without a note and appears in the next one.

## [0.8.0] - 2026-11-25

### Added
- `sls-login` (SN): sign in to Alibaba Cloud SLS through the company single sign-on. It opens a browser window
  where you sign in, exchanges the SAML response for temporary credentials (STS AssumeRoleWithSAML) and saves
  them, owner-only, in `~/.config/aliyun-sls-session.json`. Needs `SLS_LOGIN_URL` in `~/.config/aliyun-sls.env`
  or `--url`. Never scheduled: it needs a person at the screen. The sign-in's cookies are kept, owner-only, in
  `~/.config/shed/browser/sls-login/state.json`, so the single sign-on stays signed in between runs.

### Changed
- `sls-logs`, and with it `error-trace`, `deployed-version` and `bdo-incidents`, use the `sls-login` session
  instead of an AccessKey pair, because Alibaba Cloud access moved to single sign-on and the key no longer
  exists. When the session runs out (the role allows 60 minutes) the tool renews it by itself with a windowless
  browser, for as long as the single sign-on keeps you signed in; a failed renewal is not tried again for ten
  minutes. Without a session, or when it cannot be renewed, they stop with a message that says to run
  `shed sls-login`. The AccessKey route is kept and switched off; `SLS_AUTH=key` in `~/.config/aliyun-sls.env`
  turns it back on. Inputs and results are unchanged.
- Tunnels stay on until you stop them. cloudflared now runs detached from the dashboard, so `shed start` and
  `shed update` leave a tunnel running with the same public URL and the new dashboard picks it up; before, every
  restart stopped it. A tunnel that was on is started again, with a new URL, when the dashboard starts and its
  process is gone, as after a reboot. `shed start` names the tunnels that kept running, and `shed cron
  uninstall` stops them.

### Fixed
- `shed update` also installs Chromium for the global `shed`, through that install's own Playwright. Before, only
  the project venv got it, so a global `shed` that had resolved a newer Playwright could not open a browser
  ("Executable doesn't exist"), which stopped `sls-login` and the research tools when run as `shed`.

## [0.7.0] - 2026-11-25

### Added
- `agent-watch` (core): one snapshot of every Claude Code and Codex session on the machine with its subagents and
  background commands, the model each runs on, and a state checked against evidence (transcript writes, output
  files, CPU, listening ports), so a session that says it is busy but has stalled is flagged, one waiting on you
  reads `needs-input`, and one whose process died mid-turn reads `gone`. Sessions that ended stay listed for a
  day. Ships a dashboard page, Agents, for jobs that run it. Read-only. `--tail` adds the last lines of a
  background command's output to the result and the text output, with lines that set or send a credential
  withheld.
- `agent-status` skill (core): when to run `agent-watch` and how to report stalled and waiting sessions.

### Changed
- The Claude Code transcript reader moved from `session-stats` into `src/shed/lib/transcripts.py`, so that a `core`
  tool can use it. `session-stats` and `transcript-digest` take the same inputs and return the same results. The
  reader can now read only the tail of a transcript, and also reports turn ends, each reply's stop reason and
  model, background task ids, task notifications and the session title.

## [0.6.0] - 2026-11-11

### Added
- `error-trace` (SN): one error text or trace id traced through SLS for PMS, finance-ai or the autorunner: count,
  first and last seen, count per hour and per container, distinct messages with ids masked, the source files and
  lines named in stack traces, and optionally every line around the latest occurrence (`--around`). Read-only;
  lines that mention credentials are cut or withheld.
- `sn-investigate` skill (SN): the fixed order for investigating an error in those three projects (vault, deployed
  version, logs, code through graphify when the repo has a graph, data, recent commits) and how to report it.

## [0.5.0] - 2026-11-11

### Added
- `lark-bitable` (SN/lark): read records from a Lark Base table by link or token with a view, a filter formula and a
  field list, list its tables, or add/update one record behind the explicit `--create` / `--update` flags.
- `lark-app-access` (SN/lark): report the Lark app's token, name and status plus one read probe per capability
  (approval, docx, Drive, wiki, Base), each classified as ok, scope-missing or error.
- `mongo-query` (core/database): read-only find/count/aggregate on one collection, or list collections, with
  Extended JSON in and out, from a `~/.config/mongo.toml` profile or a repo's `.env` (`--env-file`, `--url-var`).
- `mongo-index-diff` (core/database): per-collection index comparison between two databases, or against a JSON
  snapshot (`--snapshot-out` / `--snapshot-in`).
- `redis-get` (core/database): type-aware read of one key with its TTL, or a key scan with types and TTLs, from a
  `~/.config/redis.toml` profile or a repo's `.env`; never writes.
- `session-stats` (agent): token and tool usage per Claude Code session from `~/.claude/projects`, with `--since`,
  `--session` and `--all-projects` filters.
- `transcript-digest` (agent): one session condensed into prompts, replies, tools, files touched, commands and
  errors, with Manila times, as input for note-taking.
- `graph-query` (agent): graphify query/explain/path/affected and the graph summary for the nearest `graphify-out/`.
- `vault-recall` (agent): Obsidian hub-based recall for a project: rank the hub's note hooks by keywords and open
  one note, following the vault's protocol.
- `LarkClient` gained `post` and `put` for the Base writes (no tool contract change).
- `meegle-search` (SN): search Meegle work items in a space or across spaces by name, id, type, state, person,
  dates, priority or tag, or list spaces and work item types. Read-only, as the plug-in user (`x-auth-mode: 1`).
- `meegle-item` (SN): one Meegle work item with its fields, state history, nodes, owner, description, comments and
  optional change log, user_keys resolved to names. Read-only.
- `deployed-version` (SN): the PMS release running on QAT and PROD from the start-up lines in SLS, with Node
  version, container count, a mixed-version warning and a comparison with the local checkout.
- `branch-diff` (core): commits, changed files with line counts, ahead/behind and authors between two refs, for PR
  descriptions and release notes.
- `version-stamp` (core): bumps package.json/package-lock.json, a static pyproject.toml version or the latest `v*`
  tag, rolls CHANGELOG.md's Unreleased section into a dated release, optional git tag, never commits.
- `npm-deps-check` (core): outdated packages and audit findings by severity through npm or pnpm, read-only.

### Changed
- `mongo-query`, `mongo-index-diff` and `redis-get` reach their drivers only through read-only views
  (`tools/core/database/mongo-query/readonly.py`): any operation outside the read allow-list, and any `$out` or
  `$merge` stage, fails before a command is sent, so the tools cannot write even by mistake.
- Dashboard: the Tools page is sectioned by group folder, each heading naming the group's MCP server, its
  `shed mcp --group` command and its tool count (core first, then the other groups alphabetically).
- Tool groups are themed (DESIGN section 14): `base` is now `core` (its MCP server is still `tool-shed`) and holds
  `core/database`; `PMS` is now `SN` (`tool-shed-sn`), with the four Lark tools under `SN/lark` (`tool-shed-lark`);
  `agent` is a new optional group (`tool-shed-agent`). Tool names and `shed <tool>` are unchanged. After pulling, run
  `shed update` and remove the stale registration once: `claude mcp remove --scope user tool-shed-pms` (and
  `codex mcp remove tool-shed-pms`).

## [0.4.0] - 2026-11-06

### Added
- Tunnels page: an unreachable row says why. It reports how long the Mac slept since the tunnel was last
  connected, detected from a wall-clock jump between two health checks, and shows cloudflared's latest
  error. A restart button makes a new quick tunnel in one click. A sleeping Mac drops the connection, and
  after a long sleep Cloudflare may refuse to take the quick tunnel back.

### Changed
- Dashboard: the shed version is a badge beside the "tool-shed" name instead of grey text at the far right,
  and the page's auto-refresh keeps it current after `shed start`.

## [0.3.0] - 2026-11-06

### Added
- `shed start`: starts the dashboard and scheduler, or restarts them so they run the code `shed update`
  installed. It waits for a running job to finish, waits until the new dashboard answers, prints its version,
  and names the tunnels the restart stopped. `shed update` now ends by pointing at it.
- The dashboard's `/health` also reports its process id and shed version.

### Fixed
- `shed cron install` failed now and then with "Bootstrap failed: 5: Input/output error" because launchd
  was still shutting down the old agent. It now waits for the old agent to exit and retries the bootstrap.

## [0.2.0] - 2026-11-06

### Added
- Dashboard `/tunnels` page: Cloudflare quick tunnels to local URLs, started and stopped from the UI, with
  live status and a one-click copy of the public address; installs `cloudflared` via Homebrew when missing
  (`shed update` does too). The status comes from cloudflared's own ready endpoint on a local metrics port: a
  tunnel reads `running` only while Cloudflare holds its connection and `unreachable` (red, with the time it
  dropped) when the connection is lost while the process is still alive.

### Changed
- `bdo-incidents` 0.2.0: each environment reports the session state (`state` up/down/unknown, `state_since`,
  `session_created`) from the last event that settles it: a saved login, a retry recovery or a page visit
  means up; an invalidation or a scraper stop means down; a failed relogin counts only while no session is
  alive. Every header line starts with it (`Down since …` with the duration, or `Logged in since …, session
  life …`), and events-only mode prints it after the events. The dashboard card is red only while the
  session is down (and says for how long), green with the session's life while it is logged in, and labels
  the window totals as totals.

### Fixed
- `bdo-incidents`: an incident whose retry recovery was followed by more invalidations or failed relogins
  was closed as "retry fixed it" with the outage cut at the retry (QAT showed 0m11s down and `ok` during a
  day-long outage). It now stays open with retry `Yes, then failed again`, and when a later retry does
  recover it the row keeps its failed attempts.
- `shed cron install` registers the global `shed`, never the repo's `.venv` copy that a shell inside the repo
  puts first on PATH; launchd cannot read a venv under Desktop or Documents, so that copy failed to start.

## [0.1.0] - 2026-11-04

### Added
- `research` group: `browser-fetch` (per-site browser sessions, one-time manual login), `product-search`
  (Lazada anonymous, Shopee with a saved login, price-history dashboard page) and `social-search` (YouTube,
  Threads, Bluesky, Hacker News, Google News, DuckDuckGo, TikTok trends; Facebook, Instagram, TikTok, X and
  Reddit with a saved login; watch mode by URL; cursor for "only what is new"). Skills `product-research` and
  `social-research`.
- `shed update`: one idempotent command for venv sync, global reinstall, Chromium, skills and MCP registration
  in Claude Code and Codex.
- Versioning: the version comes from git tags (hatchling + hatch-vcs); `shed --version`; every tool has a
  `version`; run records and the dashboard carry the shed and tool versions.
- `AGENTS.md` holds the repo's agent instructions; `CLAUDE.md` imports it.

### Changed
- Every tool group found on a machine is registered as its own user-scope MCP server (previously only `base`
  at user scope, the rest per project).
- Build backend is hatchling (was uv_build).

## Tool versions

| Tool | Version | Since |
|---|---|---|
| api-call, git-context, log-watch, sls-csv, lark-approval, lark-attachments, lark-doc, lark-files | 0.1.0 | first version |
| sls-logs | 0.3.0 | `console` in the result (0.2.0 added `--newest-first`; 0.1.0 was the first version) |
| bdo-incidents | 0.2.0 | session state in the result |
| browser-fetch, social-search | 0.1.0 | first version |
| product-search | 0.2.0 | no `shop` field (0.1.0 was the first version) |
| lark-bitable, mongo-query, mongo-index-diff, redis-get, session-stats, transcript-digest, graph-query, deployed-version, branch-diff, version-stamp, npm-deps-check, meegle-search, meegle-item | 0.1.0 | first version |
| error-trace | 0.2.0 | `--env uat` and `console` in the result (0.1.0 was the first version) |
| proposal-logs | 0.2.0 | `--env uat` (0.1.0 was the first version) |
| meegle-todo | 0.1.0 | first version |
| agent-watch | 0.2.0 | `started` on each session (0.1.0 was the first version) |
| sls-login | 0.2.0 | `--minutes` at most 60 (0.1.0 was the first version) |
| lark-app-access | 0.3.0 | the `user-read-message` and `user-members` probes under `--user` (0.2.0 added `--user`, `--group` and `--private-group`; 0.1.0 was the first version) |
| lark-login | 0.1.0 | first version |
| lark-send | 0.5.0 | `--buzz`, and every message is a card (0.4.0 added the `table` part; 0.3.0 added `--update`; 0.2.0 added `--card` and `--part`; 0.1.0 was the first version) |
| lark-inbox | 0.5.0 | `--buzz` (0.4.0 added `--investigate`; 0.3.0 added `--logs`; 0.2.0 added `--summary`, `--reply`, `--model` and `--card`; 0.1.0 was the first version) |
| lark-requests | 0.1.0 | first version |
| lark-attendance | 0.1.0 | first version |
| jobs-status | 0.2.0 | `off_feature` on each job (0.1.0 was the first version) |
| vault-recall | 0.2.0 | moved to `core/vault`; `--open` removed, `--all` added, result per project (0.1.0 was the first version) |
| vault-projects, vault-open, vault-mark, vault-init, vault-bump, vault-check, vault-status, vault-hook, vault-setup, vault-scan, vault-hub | 0.1.0 | first version |
| vault-add | 0.2.0 | `--section` (0.1.0 was the first version) |
