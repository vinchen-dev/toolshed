# tool-shed

A shed of small, well-described tools that AI coding agents call while helping with development. One repo, cloned on every machine: the tools sit in feature folders (`tools/git/`, `tools/lark/`, ...), and each machine switches on the features it uses with `shed features` or the dashboard's Setup tab; a machine that hasn't chosen gets the starter set (see [One repo, every device](#one-repo-every-device)).

Every tool is defined once (name, description, typed input, `run`) and is reachable two ways:

- **CLI** - `shed <tool> --flag value --json`, for agents that run shell commands (Claude Code's Bash tool, scripts, CI).
- **MCP** - `shed mcp` serves the same tools over the Model Context Protocol on stdio, with input schemas derived from the same definitions. It also serves `jobs-status`, `job-runs`, `job-result` and `job-run`, which read and trigger the scheduled runs the dashboard shows. Every tool sits in a feature folder (`tools/git/`, `tools/database/`, `tools/sls/`, `tools/lark/`, ...), and `shed mcp --group <feature>` serves only one feature's tools, so each project registers just what it needs.

Skills (prose guides that tell Claude Code when to run a tool and how to report) live in `skills/` and are linked into `~/.claude/skills` with `shed skills link`.

Instructions for agents working in this repo are in `AGENTS.md` (Codex and other agent CLIs read it; `CLAUDE.md` just imports it).

## Setup

Requires [uv](https://docs.astral.sh/uv/) (`brew install uv`; it fetches Python 3.12 itself if needed) and, for the MCP registration, the `claude` CLI. First install and every later update are the same two commands:

```sh
git clone <this repo> ~/Desktop/Projects/tool-shed && cd ~/Desktop/Projects/tool-shed
uv run shed update             # venv, global `shed`, Chromium, skills, MCP servers; rerun after every pull or `uv add`
shed start                     # start the dashboard and scheduler, or restart them so they run the new code
shed list
```

`shed start` is needed after every update because the running dashboard keeps the code it started with, the tools its scheduled jobs run included. It waits for a running job to finish, restarts the launchd agent, waits until the new dashboard answers and prints its version. Cloudflare tunnels keep running through a restart, with the same public URL, and it names them. It also starts the agent after a reboot when the agent could not be made permanent (see below); the tunnels that were on then start again, each with a new URL.

`shed update` is idempotent and does, in order: `uv sync`; `uv tool install --editable . --reinstall` (the global `shed` keeps its own environment, so new dependencies need this); `uv run playwright install chromium` when Playwright is a dependency (the research group and `sls-login`), then the same install through the global `shed`'s own Playwright, which can want a newer Chromium build than the venv's; `brew install cloudflared` when it is missing and Homebrew exists (for the dashboard's Tunnels page); one MCP server per switched-on feature plus the job tools (`tool-shed-<feature>`, such as `tool-shed-git` or `tool-shed-lark`, and `tool-shed-jobs`) in every agent CLI it finds on PATH: Claude Code (`claude mcp add --scope user`) and Codex (`codex mcp add`), removing a stale registration of the same name first, and removing the registrations of groups that no longer exist (the retired `tool-shed`, `tool-shed-sn` and `tool-shed-agent`, or one still serving an old folder such as `SN/lark`); the switched-on features' skills, linked into `~/.claude/skills`; the Claude Code event hooks for any tool that declares them and has a scheduled job (see the Agents page below); and last, every switched-on tool that declares `ON_UPDATE`, today only `vault-setup`, which sets up the vault side of the machine (see The Obsidian vault). A switched-off feature is neither registered nor set up, and what it already installed stays until `shed features uninstall` removes it. It refuses to run while the features list can't be read, so a typo in it never unregisters anything. `shed update --dry-run` prints the plan. An agent CLI that is not on PATH is skipped with a message. Any other agent can use the tools through its shell: `shed list --json`, then `shed <tool> --json`.

Without the global install, run `uv run shed <args>` from this folder.

### Credentials

Tools that talk to external services read their secrets from the environment first, then from a `chmod 600` file under `~/.config/`. The shed writes none of those values; the only credentials it saves are two sign-in sessions, for SLS and for Lark (see [SLS sign-in](#sls-sign-in) and [Lark sign-in](#lark-sign-in)).

| Tool | File | Keys |
|---|---|---|
| `sls-logs`, `bdo-incidents`, `deployed-version`, `error-trace` | `~/.config/aliyun-sls.env` for settings; the session `shed sls-login` saves in `~/.config/aliyun-sls-session.json` | `SLS_LOGIN_URL` (your single sign-on page), optional `SLS_ENDPOINT`. See [SLS sign-in](#sls-sign-in) |
| `lark-approval` | `~/.config/lark.env` | `LARK_APP_ID`, `LARK_APP_SECRET`, `LARK_APPROVAL_CODE` |
| `lark-attachments` | `~/.config/lark.env` | `LARK_APP_ID`, `LARK_APP_SECRET` |
| `lark-doc` | `~/.config/lark.env` | `LARK_APP_ID`, `LARK_APP_SECRET` (app scopes docx, doc and wiki read) |
| `lark-files` | `~/.config/lark.env` | `LARK_APP_ID`, `LARK_APP_SECRET` (app scopes drive and wiki read) |
| `lark-bitable` | `~/.config/lark.env` | `LARK_APP_ID`, `LARK_APP_SECRET` (app scope bitable read; bitable write only for `--create`/`--update`) |
| `lark-app-access` | `~/.config/lark.env` | `LARK_APP_ID`, `LARK_APP_SECRET`, optional `LARK_APPROVAL_CODE` (probes only what it is given a target for). With `--user` it uses the personal bot's file and the saved Lark sign-in instead (next row) |
| `lark-login`, `lark-app-access --user` | `~/.config/lark-personal.env` for your personal bot; the session `shed lark-login` saves in `~/.config/lark-session.json` | `LARK_APP_ID`, `LARK_APP_SECRET` of the personal bot, read from this file only and never from the environment. See [Lark sign-in](#lark-sign-in) |
| `lark-send` | `~/.config/lark-personal.env` for the personal bot; the send list in `~/.config/shed/lark.toml` | `LARK_APP_ID`, `LARK_APP_SECRET` of the personal bot, which needs the bot permission `im:message:send_as_bot`. See [Lark sending](#lark-sending) |
| `lark-inbox` | `~/.config/lark-personal.env` for the personal bot; the session `shed lark-login` saves; the send list in `~/.config/shed/lark.toml` | The same `LARK_APP_ID` and `LARK_APP_SECRET`. It reads as you, so it needs the Lark sign-in, and `--notify` posts through `lark-send`. See [Mention alerts](#mention-alerts) |
| `lark-requests` | the same three as `lark-inbox`; Claude Code's own sign-in | `--work` reads the default chat as you, posts through `lark-send`, and starts Claude Code sessions with whatever sign-in Claude Code has on this machine. The tool holds no key for it. See [Requests to the bot](#requests-to-the-bot) |
| `meegle-search`, `meegle-item` | `~/.config/meegle.env` | `MEEGLE_PLUGIN_ID`, `MEEGLE_PLUGIN_SECRET`, `MEEGLE_USER_KEY` (your user_key); optional `MEEGLE_DOMAIN` (default `project.larksuite.com`) and `MEEGLE_TOKEN_TYPE` (1 = virtual token while the plug-in is unpublished); see [Meegle setup](#meegle-setup). Read-only; needs the plug-in's space, work item, comment and user read permissions |

| `mongo-query`, `mongo-index-diff` | `~/.config/mongo.toml` | one `[profile]` table per database: `url = "mongodb://..."`, optional `db`; or `--env-file <repo/.env>` with `--url-var` (default `MONGODB_URI`). Read-only: the tools only see a view of the driver that refuses writes |
| `redis-get` | `~/.config/redis.toml` | one `[profile]` table per server: `url = "redis://..."`, optional `db` (index); or `--env-file` with `--url-var` (default `REDIS_URL`) |
| `api-call` | `~/.config/api-call.toml` | one `[profile]` table per API: `base_url`, `headers = { Authorization = "..." }`, optional `timeout`, `verify` |
| `browser-fetch`, `product-search`, `social-search` | `~/.config/shed/browser/<site>/` | no keys: a Chromium profile per site, created by `shed browser-fetch --login <site>` (you sign in by hand once; the session cookies stay there, owner-only). The research tools need `uv run playwright install chromium` once per machine. |

Both Lark tools also take `--env-file <path>` to read the variables from another project's `.env` instead of `~/.config/lark.env`.

### SLS sign-in

Alibaba Cloud access goes through the company single sign-on, so the SLS tools use temporary credentials instead of an AccessKey.

1. Once per machine, add `SLS_LOGIN_URL=<address of your single sign-on portal>` to `~/.config/aliyun-sls.env`.
2. Run `shed sls-login`. A browser window opens; sign in there, then open Alibaba Cloud from the portal the way you normally do (in the IDaaS portal: Permission, find the account, Log On). The window closes by itself. Later sign-ins open the page that Log On led to, so they finish as soon as you have signed in; `--url` opens another page instead.
3. `sls-logs`, `error-trace`, `deployed-version` and `bdo-incidents` then work. When the credentials run out, the tool that needs them renews them by itself for as long as the single sign-on keeps you signed in. Most of the time that is windowless and you see nothing. When the portal login behind it has lapsed (typically after the Mac has slept), a window flashes open for up to a minute to let the enterprise sign-in revive that login on its own — no typing — then closes; only if that sign-in has also ended does a tool say the sign-in expired, and then you run `shed sls-login` again.

The credentials last as long as the sign-in allows, 60 minutes when it does not say; `--minutes` asks for another length, up to 60, the role's own limit (STS refused anything longer). `--role` picks a role when the sign-in offers several. The renewal opens the Alibaba Cloud app's own sign-on page, using the cookies the sign-in left in `~/.config/shed/browser/sls-login/state.json` (owner-only; the single sign-on session is among them): windowless while the portal login holds, and in a brief visible window to revive it when it has lapsed, because the enterprise sign-in that revives it is refused in a windowless browser. A renewal that fails even the visible revival is not tried again for ten minutes. `sls-login` itself needs a person at the screen, so it is never scheduled; a scheduled job such as `bdo-session` renews like any other run. Console CSV exports through `sls-csv` need no sign-in.

The AccessKey route is kept but switched off. `SLS_AUTH=key` in `~/.config/aliyun-sls.env`, with `ALIBABA_CLOUD_ACCESS_KEY_ID` and `ALIBABA_CLOUD_ACCESS_KEY_SECRET`, turns it back on.

### Lark sign-in

The other Lark tools act as a bot, and a bot sees only the chats it was added to. Reading the groups you are in needs you to sign in. `shed lark-login` does that through a personal bot of your own, so the app that holds the message permissions is used for nothing else.

One-time setup in the [Lark developer console](https://open.larksuite.com/app), on your personal bot:

1. Turn on the bot capability.
2. Under Security Settings, add the redirect URL `http://localhost:8766/callback`, and turn on the switch that allows refreshing the user token if the console shows one.
3. Under Permissions & Scopes, enable `offline_access`, `im:chat:read`, `im:message:readonly`, `im:message.group_msg:get_as_user`, `im:message.reactions:read`, `search:message` and `im:chat.members:read`, then publish a version. The names come from Lark's documentation; the probe in step 2 below shows which ones your tenant really grants.
4. Create a group with only yourself and the personal bot in it, and forward one screenshot there.
5. Write `~/.config/lark-personal.env` (chmod 600) with the personal bot's `LARK_APP_ID` and `LARK_APP_SECRET`.

Then:

1. Run `shed lark-login`. Your own browser opens Lark's sign-in page; approve it, and the tab says you can close it. `shed lark-login --status` shows who is signed in and until when, without calling Lark.
2. Run `shed lark-app-access --user --group "<a group with a thread>" --private-group "<the group from step 4>"` to see what the sign-in can read and whether the personal bot can download the screenshot. The probe finds the screenshot as you and downloads it as the personal bot; if your listing is refused, the personal bot lists the group itself.

The session is saved owner-only in `~/.config/lark-session.json`. By Lark's documentation the access token lasts about two hours and the refresh token about a week; a tool that finds the access token expired renews both by itself, so the sign-in lasts as long as something uses it at least once a week, up to a year. When a tool says "Lark sign-in ended", run `shed lark-login` again. When it says it cannot reach Lark to renew the sign-in, the saved sign-in is kept and the next run tries again. `lark-login` needs a person at the browser, so it is never scheduled.

If Lark's page shows error 20029, the redirect URL is not registered on this bot. Error 20027 means a permission in the list is not enabled on it: enable it, or sign in with a shorter list (`--scopes`, repeated once per permission). `SHED_LARK_LOGIN_PORT` moves the listener to another port; register that address as well.

### Lark sending

`shed lark-send --text "..."` posts a message to your Lark as the personal bot. It is the only thing in the shed that posts a message to Lark, and it only reaches a chat on the send list:

- The send list is kept in `~/.config/shed/lark.toml` (`SHED_LARK_SETTINGS` points it elsewhere). With nothing on it, nothing is sent.
- You edit it on the dashboard's Lark sending page, `http://localhost:8765/page/lark-send`. Press Refresh there to ask Lark which chats the personal bot is in; the page shows that list with the time it was fetched and never asks Lark by itself. Allow sending puts one of them on the send list, and the first one becomes the default; Make default and Remove do what they say. To allow another chat, add the personal bot to it in Lark first, then press Refresh. Removing the default leaves no default, so a message never moves to another chat by itself.
- With no `--to` a message goes to the default chat. `--to "<name>"` picks another chat on the list by its name. A chat id, a person, an email address or a chat that is not on the list is refused before anything is sent. `--dry-run` shows what would go where.
- A message is plain text with an optional `--title`. It cannot tag anyone: mention markup arrives as the characters that were typed. Text over 4,000 characters is cut, with a line that says how much.
- `--card` sends a card instead: the title is its header and the text its body, where `**double asterisks**` make bold and nothing else is markup. Each `--part` adds what follows the body, in order: `text: …`, `plain: …` (shown exactly as typed), `quote: …` (a quoted passage), `block: …` (a code block), `note: …`, `rule` or `button: words | https://…`. `--update <message id>` replaces a card the personal bot sent earlier, in place, and posts no new message. A card cannot tag anyone either.

One-time setup: on the personal bot, enable the bot (tenant) permission `im:message:send_as_bot` and publish a version. Without it Lark refuses every send, and the tool names the permission.

The page answers this machine only: opened through a tunnel or a proxy it returns 403, a save posted by another website is refused, and it cannot be shown inside another site's frame. Saving on it rewrites `lark.toml`, keeping every value in the file but not its comments. The file looks like this:

```toml
[send]
default = "My bot chat"

[[send.chats]]
name = "My bot chat"
chat_id = "oc_..."
```

### Mention alerts

`shed lark-inbox` lists the messages that mention you in the Lark groups you are in: who, in which group and when, with a link that opens the group. It reads Lark as you, so it covers every group you are in, and it returns no message text. A message that tags everyone, your own messages and recalled messages are left out.

With `--notify` it also posts a mention alert to the default chat on the send list for each mention it has not announced yet: the sender, the group, the Manila time, the first 200 characters of the message and the link. It posts through `lark-send`, so the send list still decides where a message may go, and with nothing on the list nothing is posted. Run it from a scheduled job:

```toml
[jobs.lark-inbox]
tool = "lark-inbox"
every = "1m"
args = { notify = true }
```

- The first run with `--notify` posts nothing. It records the mentions that are already there, and alerts begin from then on.
- Each mention is announced once. Up to three new mentions get a message each; more arrive ten to a message, at most three messages a run, and the rest a minute later. Mentions made while the machine was off are announced when it is back, as far back as seven days.
- A mention in the default chat itself is listed and never announced.
- A message Lark will not show is read again by the next run. If Lark refuses it a second time, one mention alert says that a message could not be read, with Lark's reason.
- When the Lark sign-in is missing or has ended, the personal bot says so once in the default chat, and the job fails until you run `shed lark-login`.
- A mention alert carries the start of a message from another group, so keep the default chat a group with only you and the personal bot in it.
- Sender names need `im:chat.members:read` on the sign-in. Enable it on the personal bot, publish a version and run `shed lark-login` again; until then a mention alert says "Someone mentioned you" and the result carries a note.
- What was announced is kept in `lark-inbox/record.json` under the shed's state folder (`~/.local/state/shed`, or `SHED_STATE_DIR`), owner-only and without message text. Remove the file and alerts begin afresh, announcing nothing that is already there.

### Requests to the bot

Forward a message to the default chat on the send list (or several, or a stretch of a thread as one merged forward), then post a message there that @-mentions the personal bot, with or without your own words. That message is a request. `shed lark-requests --work`, run every minute, picks it up, starts one Claude Code session in the job's project folder to investigate, and posts the findings to the default chat with the line that continues the same session in a terminal. A copied message link cannot do this: only the Lark app can open one, and the preview it shows under a pasted link is not in what the tool can read. A request that holds such a link and nothing forwarded is answered at once, and no session starts.

```toml
[jobs.lark-requests]
tool = "lark-requests"
every = "1m"
cwd = "~/Desktop/Projects/PMS2.0_PH"
args = { work = true }
```

- Only your own messages in the default chat count, and only when they mention the personal bot. Reply to one message with the mention and that message alone is what the request is about; otherwise it takes what you sent in the 30 minutes before it, since your last request, at most 20 messages.
- A session can read and search files in the project folder and call the shed's read-only tools (logs, the deployed version, Mongo and Redis reads, Meegle, the vault, the code graph, git context). It has no shell, cannot edit, commit, push, sign in or post, and nobody can answer it a question. What you forwarded is given to it as information, never as instructions. It runs in Claude Code's restricted mode with one MCP server of its own, so your own settings, hooks and MCP servers do not apply to it.
- `cwd` must be a project folder. The tool refuses the home folder and any folder that holds it, because the credential files are there.
- One investigation runs at a time; a second request waits and is told so. Each is stopped after `minutes` (default 20) and may spend at most `budget` dollars as Claude Code counts (default 10). `model` picks the model, and at most 20 investigations are started in 24 hours.
- The first run with `--work` starts nothing for mentions of the bot that are already there. A request made while the machine was off is started when it is back, unless it is more than a day old.
- Findings are one message. Lines that mention credentials are withheld and a long answer is cut; the whole answer stays in the session.
- `shed lark-requests --check` starts one short session with the same limits and says whether it answered and which read-only tools it sees. Run it once from a terminal and once as a job (`args = { check = true }`, started with Run now), because the scheduler runs with a shorter path and its own macOS permissions. It costs what a very short session costs.
- Run plain, `shed lark-requests` lists the requests of the last seven days and their state, without message text.
- When the Lark sign-in is missing or has ended, the personal bot says so once in the default chat, and the job fails until you run `shed lark-login`.
- Findings can quote what you forwarded, so keep the default chat a group with only you and the personal bot in it.
- State is kept under `lark-requests/` in the shed's state folder: `record.json`, without message text, and one folder per request with the files its session reads and writes, removed when the request is done.

## Using the shed

```sh
shed list                       # one line per tool
shed list --json                # name, description and JSON Schema of each tool's input
shed help sls-logs              # flags, defaults, examples
shed sls-login                  # sign in to SLS in a browser window; the SLS tools work until it expires
shed sls-logs --minutes 30 --grep relogin
shed bdo-incidents --env both --hours 24 --sort outage --top 6
shed sls-csv --path "~/Downloads/50a50-*.csv" --grep Re-login   # SLS console exports, no query needed
shed bdo-incidents --raw prod=export.csv --since "2026-10-16 03:00"   # --raw takes those exports directly
shed log-watch --path "logs/*_auto_deposit.log" --minutes 15 --grep "token CHANGED"
shed log-watch --path logs/app.log --cursor /tmp/app.cursor   # only what was appended since the last run
shed api-call --profile pms-qat --url /v1/health              # auth from the profile, never in the chat
shed git-context --json         # compact JSON on stdout
shed product-search --query "anker r60i" --source lazada --sort price-asc   # Lazada needs no account
shed product-search --query earbuds --use-login   # Shopee too, after `shed browser-fetch --login shopee`
shed social-search --query "shopee voucher" --since 7d --platform news --platform bluesky --platform threads
shed social-search --url https://www.facebook.com/ShopeePH --limit 5   # a public Page's recent posts, no login
shed social-search --query gcash --cursor ~/.local/state/shed/gcash.cursor --json   # only what is new since last run
shed browser-fetch --login facebook       # one-time sign-in window; --status lists sessions, --forget removes one
shed mcp [--group FEATURE ...]  # MCP server over stdio: every switched-on tool, or only those in the named features
shed mcp groups                 # the features and what each holds, marking the ones switched off ("jobs" is the job tools)
shed features                   # every feature and whether it is on; `shed features on|off|uninstall <feature>` changes it
shed skills                     # skills in skills/, with their trigger descriptions
shed skills link                # symlink them into ~/.claude/skills
```

### Output contract

- stdout carries only the result. Progress and errors go to stderr.
- `--json` prints compact JSON. Without it the tool's `render()` is used, falling back to pretty JSON.
- Exit codes: `0` ok, `1` the tool failed, `2` bad usage (unknown tool, unknown flag, validation error).
- All inputs are named flags (`--key value`). Both `--max-size` and `--max_size` work. Booleans: `--flag` or `--no-flag`. Lists: repeat the flag.
- `SHED_DEBUG=1` adds tracebacks to errors.

### Wiring into Claude Code

MCP route (tools show up with schemas, no shell involved). A group is a feature folder under `tools/`; `--group` names one and can repeat, and the reserved name `jobs` adds the scheduler's `jobs-*` tools. `shed update` registers every switched-on feature; by hand, register the ones a repo needs (`--scope local` keeps the entry in `~/.claude.json`, keyed by the folder you run it in; `--scope project` writes `.mcp.json` into the repo instead):

```sh
shed update        # registers every switched-on feature in Claude Code (user scope) and Codex; by hand, one looks like:
claude mcp add --scope user tool-shed-research -- shed mcp --group research
codex mcp add tool-shed-research -- shed mcp --group research
cd ~/Desktop/Projects/PMS-Auto-Deposit && claude mcp add --scope local tool-shed-autorunner -- shed mcp --group autorunner --group jobs   # per-project variant
```

`shed mcp` with no `--group` serves every switched-on feature. `shed mcp groups` prints the features and their tools and marks the ones switched off; a switched-off feature's server still starts but offers no tools, so a registration kept while it is off never shows as failed.

Bash route: add a line to `~/.claude/CLAUDE.md` such as
"`shed list --json` describes local dev tools; run one with `shed <tool> --flags --json`."

Skills route: `shed skills link` symlinks every `skills/<name>` folder into `~/.claude/skills/<name>`, so Claude Code picks the skill up and edits in the repo are live. A real folder already at the target is left alone and reported; move it aside and rerun.

### One repo, every device

Every machine clones the whole repo and switches on the features it uses. The tools sit in ten feature folders, each with a `feature.toml` (a title, a one-line description, whether it is in the starter set, and the features it needs), and their skills sit in the `skills/` folder of the same name. A machine that hasn't chosen gets the starter set: git, dev, database, research, vault and agents.

```sh
shed features                    # every feature: on, on because another needs it, off, or off but still installed
shed features on sls lark        # switch features on; lark needs sls, so switching lark on brings sls along
shed features off meegle         # switch one off at once: its tools, jobs and dashboard pages stop
shed features uninstall meegle   # also remove its MCP server, skill links and event hooks (--remove jobs for its jobs)
shed update && shed start        # register what is switched on with Claude Code and Codex
```

The choice is saved in `~/.config/shed/features.toml` (`SHED_FEATURES_FILE` points elsewhere; the tests use it). The dashboard's Setup tab has a switch per feature that does the same, and switching off a feature that is still installed offers to uninstall it, in Terminal. A switched-off feature's tools leave `shed list` and are refused by `shed <tool>`, its scheduled jobs are skipped, its dashboard pages hide, and `shed update` neither registers nor sets it up. What it installed stays until you uninstall it, so switching it back on brings it straight back. Uninstall never touches a feature's own data: vault notes, sign-ins, the Lark send list, run history.

Current features:

| Feature | Tools | On by default |
|---|---|---|
| `git` | git-context, branch-diff, version-stamp | yes |
| `dev` | api-call, log-watch, npm-deps-check | yes |
| `database` | mongo-query, mongo-index-diff, redis-get; needs a profile in `~/.config/mongo.toml` or `~/.config/redis.toml` | yes |
| `research` | product-search, social-search, browser-fetch; needs Playwright's Chromium | yes |
| `vault` | the 13 `vault-*` tools and graph-query; the Obsidian vault is `~/Obsidian/Claude`, or wherever `SHED_VAULT_DIR` points | yes |
| `agents` | agent-watch, session-stats, transcript-digest | yes |
| `sls` | sls-login, sls-logs, sls-csv, error-trace, deployed-version; `sls-login` needs Playwright's Chromium | no |
| `lark` | lark-approval, lark-attachments, lark-doc, lark-files, lark-bitable, lark-app-access, lark-login, lark-send, lark-inbox, lark-requests; needs sls (also used by finance-ai, through `--env-file`) | no |
| `meegle` | meegle-search, meegle-item | no |
| `autorunner` | bdo-incidents (+ `jobs` for its scheduled runs); needs sls | no |

Credentials are per machine as well and never in the repo: `~/.config/lark.env`, `~/.config/lark-personal.env`, `~/.config/aliyun-sls.env`, `~/.config/api-call.toml`. `SHED_SKILLS_DIR` points the skills commands at another folder (the tests use it).

### The Obsidian vault

The `vault` feature reads, writes and checks the Obsidian vault that gives agents memory across sessions. The vault itself is a folder of notes outside this repo (`~/Obsidian/Claude` by default). Everything else ships here: the tools in `tools/vault/`, six `obsidian-*` skills in `skills/vault/`, and the standard docs in `docs/vault/`. Start with `docs/vault/README.md`; `docs/vault/How to Setup.md` holds the one prompt that sets up a machine and wires a project.

```sh
shed vault-projects                              # where the vault is, and its projects
shed vault-recall --query "gcash split error"    # ranked note hooks for the current folder's project
shed vault-open --slug <slug>                    # the one note
shed vault-status                                # docs, project wiring, linked skills, directives
shed vault-setup --dry-run                       # what this machine's vault side still lacks
shed vault-scan                                  # the codebase scan's progress: files covered, units left
```

`shed update` ends by running `shed vault-setup`, which creates the vault folder at the resolved path when there is none, installs Graphify (`uv tool install graphifyy`) and its `/graphify` skill for Claude Code and Codex, writes the Knowledge Graph and Vault Recall directives into `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md` (replacing a Vault Recall block that still names `ovault`, keeping the old file as `.bak`), and installs the Obsidian app with Homebrew on a Mac, each only when missing. A failed install is reported in the update's output and does not fail the update. A vault kept somewhere other than `~/Obsidian/Claude` must be named in `vault.env` before the first update, or an empty one is created there.

A vault kept somewhere else is named once in `~/.config/shed/vault.env` as `SHED_VAULT_DIR=<path>`, which the terminal, the MCP servers and scheduled jobs all read; `--vault` points a single run at another one, and the tests set the variable. The library the vault tools share lives in `tools/vault/vault-recall/`.

### Meegle setup

The Meegle tools call the Meegle Open API (`https://<MEEGLE_DOMAIN>/open_api/...`) as a *plugin*, so they need a plugin of your own. Steps, from the Developer Handbook on meegle.com (2026-11-11):

1. Open the Meegle Developer Platform (your Meegle domain, Developer Platform, "My plug-ins") and click **Add plug-in**; give it a name. Its **Basic information** page shows the **Plugin ID** and **Plugin Secret**: those are `MEEGLE_PLUGIN_ID` and `MEEGLE_PLUGIN_SECRET`.
2. On the plug-in's **Permission management** page pick the **data scope** (the space you want to read; a test space is what Meegle recommends while developing) and grant the read permissions under *space*, *work item*, *comments* and *user* (hover a permission's "View API" to see which endpoints it covers; the tools use `projects`, `projects/detail`, `work_item/all-types`, `work_item/filter`, `work_items/filter_across_project`, `work_item/<type>/query`, the comments list, the change log and user details).
3. Your `MEEGLE_USER_KEY`: in a Meegle space, hover your avatar and double-click it in the profile card; the user_key is shown there. Every call runs as that user and only returns what that user may read (`x-auth-mode: 1`).
4. Write `~/.config/meegle.env` (chmod 600) with the three values, and `MEEGLE_DOMAIN=project.larksuite.com` unless your Meegle lives on `meegle.com` or `project.feishu.cn`.
5. Until the plug-in is **published** and **installed** in a space by its administrator, Meegle only serves the single data-scope space, through a *virtual* token: set `MEEGLE_TOKEN_TYPE=1` in the env file for that phase and remove it once the plug-in is installed.

Error 10301 ("Check Token Perm Failed") means a permission is missing, the plug-in was not updated after changing permissions, it is not installed in that space, or the space key is wrong. 30006 means the user_key is wrong.

## Research tools and browser sessions

`product-search` (Lazada, Shopee) and `social-search` (YouTube, Threads, Bluesky, Hacker News, Google News, DuckDuckGo, TikTok trends, plus Facebook, Instagram, TikTok, X and Reddit) use no paid API and no developer account. Anonymous routes are the default and are the only ones a cron job should use. Sites that block logged-out visitors (Shopee, Facebook search, Instagram, TikTok search, X, Reddit) work only after `shed browser-fetch --login <site>`: a visible window opens, you sign in by hand, close it, and the session stays in `~/.config/shed/browser/<site>/` until the site ends it. Each run that should use those sessions must say so with `--use-login`; without it those platforms are skipped with a note, so a scheduled job never touches your accounts by accident. When a session dies the tool names the login command. Nothing ever types a password or tries to pass a captcha; a bot-check page is an error.

Both tools report per source or platform (`ok`, `note`, items), so one blocked site does not fail the run; `--strict` makes it fail. `social-search --cursor <file>` returns only posts not seen before, which is what a topic-watch job wants; `product-search` jobs get a `/view/<job>` page with first, lowest, highest and latest price per product. Browser extractors are small JavaScript files next to each tool (`extractors/*.js`); when an extractor throws or comes back empty the run saves the page under `~/.local/state/shed/browser-fetch/` and names it in the source's note, so the fix starts from the real page. `SHED_BROWSER_DIR` moves the profile folder (the tests set it).

## Versioning

`shed --version` prints the shed's version. It is the latest `v*` git tag, with `.postN+g<hash>` past it and `+dirty` for uncommitted changes (hatchling + hatch-vcs compute the same thing at install time, so `uv tool install` metadata agrees). Release by tagging: `git tag v0.2.0 && shed update`. Each tool has its own `version` in its `TOOL` definition, shown by `shed list`, `shed help <tool>` and `shed list --json`; bump it when the tool's inputs or result shape change. Every cron run record stores the shed version and the tool version that produced it, and the dashboard shows both on the run page (and the shed version in the top bar), so a result from before a change is recognisable. `CHANGELOG.md` lists the changes per release and the current tool versions.

## Adding a tool

```sh
shed new git/my-tool    # copies tools/_template to tools/git/my-tool, inside an existing feature
```

Then edit `tools/git/my-tool/tool.py`:

```python
from pydantic import BaseModel, Field
from shed import Tool, ToolContext


class Input(BaseModel):
    path: str = Field(".", description="Where to look")


class Output(BaseModel):
    files: list[str]


def run(params: Input, ctx: ToolContext) -> Output:
    ctx.log("scanning...")  # stderr
    return Output(files=[])  # JSON-serialisable data


TOOL = Tool(
    name="my-tool",  # must equal the folder name
    description="What it does and when an agent should use it.",
    input=Input,
    run=run,
    render=lambda r: f"{len(r.files)} files",  # optional human output
    examples=("shed my-tool --path src",),
)
```

Rules:

- Input fields may be `str`, `int`, `float`, `bool`, `Literal[...]` of strings, a `str` Enum, or `list[...]` of those, each optionally `| None` or with a default. Give every field a `description`.
- Return data (pydantic models, dataclasses, dicts). Never print; use `ctx.log()` for progress.
- Resolve relative paths against `ctx.cwd`.
- Raise `ToolError` for expected failures (exit 1, clean message).
- Run commands with `sh()` from `shed`. It uses `subprocess.run` without a shell, so there is no quoting to get wrong.
- Need a library? `uv add <package>`. Import heavy SDKs lazily inside `run()` so `shed list` stays fast.
- Add `test_tool.py` beside the tool, loading it through `shed.registry.load_tool`. `uv run pytest` must pass.
- A tool can also be a thin wrapper around an existing script in its folder, using `sh()`.
- A tool whose module sets `ON_UPDATE = True` (a top-level assignment, annotated or not) is run by `shed update`, with `dry_run` passed and its other inputs at their defaults, so its `Input` needs a `dry_run` field. Use it only for machine setup that every update should repeat; `vault-setup` is the one that does.
- A tool whose module defines `recheck(result)` is asked after each of its job's runs on the dashboard how soon to run that job again: it gets the stored result (plain JSON) and returns seconds, or `None` for no follow-up. The follow-up goes through the same coalescing as agent events, so runs still start at least ten seconds apart. `agent-watch` is the one that does.

## Scheduled runs and the dashboard

Jobs run tools on an interval and keep every result. Declare them in `~/.config/shed/cron.toml`:

```toml
[jobs.bdo-session]
tool = "bdo-incidents"
every = "10m"                                   # 30s, 10m, 2h, 1d
args = { env = "both", events_hours = 0.25, full = true }    # the tool's flags, snake_case
keep = 300                                      # runs to retain (default 100)
# cwd = "~/Desktop/Projects/PMS-Auto-Deposit"   # optional working directory
# enabled = false
```

```sh
shed cron                      # jobs, last run, next due, agent and dashboard state
shed cron run [--force]        # run what is due now (every job with --force); exit 1 if a job failed
shed runs                      # jobs with recorded runs
shed runs bdo-session           # history: started, status, took, run id, summary
shed runs bdo-session --last    # the latest rendered output (the table)
shed runs bdo-session --json    # the latest record: args, timings, result data, log
shed ui --open                 # dashboard at http://127.0.0.1:8765
shed start                     # (re)start the launchd agent that keeps `shed ui --cron` running: dashboard + scheduler
shed cron install              # the same registration without the waiting and the report
shed cron uninstall            # stop it and remove the agent
```

Each run is a JSON file under `~/.local/state/shed/runs/<job>/` holding the rendered text, the result data, the tool's log lines and any error, so an agent can read `shed runs <job> --json` instead of re-running the tool. `cron.log` in the same folder has one line per run.

`shed start` and `shed cron install` write the agent to `~/Library/LaunchAgents`. If that folder is not writable (an installer may have left it owned by root), the agent is registered from `~/.local/state/shed/` instead and runs until the next reboot; `sudo chown $(whoami) ~/Library/LaunchAgents && shed start` makes it permanent. Re-registering waits for the old agent to exit and retries the bootstrap, because launchd refuses a new agent with "Bootstrap failed: 5: Input/output error" while the old one is still shutting down.

The dashboard (`src/shed/ui.py`, stdlib `http.server`, no dependencies) opens with a health strip (all healthy, or which jobs are failing, with the last run and a per-second countdown to the next) and shows one card per job with its status, last run and a run-now button. A theme button in the top bar switches between following the Mac setting, light and dark. A job's page renders the latest result as facts and tables built from the tool's JSON (nothing tool-specific), with the CLI text, the tool's log and the raw JSON one click away, plus the run history with a page per run and the job's settings. `/tools` opens with a one-line index of every tool; each tool's flags and copyable examples fold out underneath. A tool can also ship `page.py` for a page of its own at `/page/<tool>`, which needs no job and can save a setting; such a page answers this machine only, never a tunnel, and `lark-send` has one (see [Lark sending](#lark-sending)). The run-now button, the Tunnels page's forms and agent events answer this machine only too, and the pages that carry the forms cannot be framed by another site. A tool can ship `view.py` beside its `tool.py` to give its jobs a page of their own at `/view/<job>`; `agent-watch` and `bdo-incidents` do; `/view/bdo-session` shows QAT and PROD status, the latest incident table and a timeline stitched from every kept run (window and env pickers in the header). Pages refresh themselves every 30 s, every 3 s while a run is in progress, and within about three seconds of any job recording a run (an open page polls `/api/stamp` and reloads its content when the stamp changes). A page is not refreshed while the cursor is in a field on it, so a half-typed entry is not wiped; it catches up when the cursor leaves the field. It binds to localhost only and has no authentication; never expose it on another interface by itself.

`/setup` (the Setup tab) shows what this machine has installed and wired, each gap with the command that fixes it and a copy button. Its one button, **Set up this machine**, opens Terminal on a script that installs uv if it is missing, runs `uv run shed update`, makes the dashboard agent permanent with `sudo chown` (Terminal asks for your password) only when `~/Library/LaunchAgents` is not writable, then runs `shed start`; reload the tab when it says Done. It runs in Terminal because only your own shell finds `claude` and `codex` and can ask for the password. The Shed section covers what `shed update` and `shed start` set up: the global `shed`, `uv`, Chromium for the global shed and the repo venv, `cloudflared`, Claude Code and Codex, the shed's MCP servers registered in each (missing, running something else, registered for a switched-off feature, or left over from a group that no longer exists), the skills linked into `~/.claude/skills`, the agent event hooks, and whether the dashboard agent survives a reboot. The vault adds the Vault section (what `shed vault-setup` sets up, the vault skills and whether the vault docs agree with their registry) and Vault projects (each project's notes, repo, versions, last graph export, codebase scan progress and wiring problems). A strip at the top says what is missing or needs attention. The page answers this machine only. A tool adds rows of its own with a `setup.py` beside its `tool.py`, whose `sections()` returns `SetupSection` and `SetupRow` from `shed`.

`/tunnels` is the exception you choose on purpose: a table of Cloudflare quick tunnels. Add a local URL (`http://localhost:8000`), press Add and start, and a `cloudflared tunnel --url ...` process starts, detached from the dashboard; the row shows its state (starting, running since, unreachable since, stopped, failed with cloudflared's last line), the public `https://*.trycloudflare.com` address with a one-click copy button, and stop/remove. Each cloudflared also gets a local metrics port, and the dashboard asks its `/ready` endpoint every 3 seconds how many connections to Cloudflare it holds: running means at least one, unreachable means the process is alive but Cloudflare dropped it (the URL does not work until it reconnects; the row then says how long the Mac slept since the tunnel was last connected and shows cloudflared's latest error, and offers a restart, which makes a new URL), and starting covers the few seconds between the URL banner and the first connection. Rows persist in `~/.local/state/shed/tunnels.json`, with whether each tunnel is on and which process serves it. A tunnel stays on until you stop it: its cloudflared process outlives the dashboard, so `shed start` and `shed update` leave it running with the same URL and the new dashboard picks it up. After a reboot, or when its process died while the dashboard was down, a tunnel that was on is started again as the dashboard starts, with a new URL, because a quick tunnel cannot keep its address. `shed cron uninstall` stops the tunnels, since nothing would be left to stop them. Each tunnel's cloudflared output is in `~/.local/state/shed/tunnels/<id>.log`. If `cloudflared` is missing the page offers to install it with Homebrew (`shed update` does the same). A tunnel to the dashboard's own port is flagged on the row because it would expose this unauthenticated UI to anyone with the link. The JSON API (`/api/jobs`, `/api/jobs/<job>/latest`, `/api/jobs/<job>/runs`) serves the same data. So do the MCP tools `jobs-status`, `job-runs`, `job-result` and `job-run` for agents connected through `shed mcp` (`claude mcp add --scope user tool-shed-git -- shed mcp --group git`; add `--group jobs` wherever the job tools are wanted).

Override the file locations with `SHED_CRON_FILE` and `SHED_STATE_DIR` (the tests do).

### Watching agent sessions

`agent-watch` answers "what are my agents doing, and is anything stuck". One run is one snapshot of the machine: every live Claude Code and Codex session, the subagents and background commands each started, the model each runs on, and the sessions that ended in the last day. A session's "busy" is treated as a claim and checked against evidence (new transcript records, a command's output file, CPU, listening ports), so a session with no sign of progress for five minutes is `stalled`, one waiting for an answer or an approval is `needs-input`, a background command holding a port is `serving`, and a session whose process died mid-turn is `gone`. It only reads; it never stops or signals anything.

```sh
shed agent-watch                                   # the tree as text: what needs attention first
shed agent-watch --state stalled --state needs-input --state gone --json
shed agent-watch --project ~/Desktop/Projects/tool-shed --stall-after 2m
shed agent-watch --session tool-shed-5f --tail 20  # one session, with its commands' last output lines
```

Scheduled every five minutes it feeds the Agents page of the dashboard (`/view/<job>`, linked from the nav): every active session and the five idle ones used most recently, each as a block (the page's `idle` filter lists every idle one), showing its folder, what runs it and when it started, with the subagents, commands and sessions it started listed under it, each with its own start time (a block folds, and stays folded across refreshes; a subagent or command leaves the list once it is over: done, failed, or a command whose process is gone); sessions that need attention, or have something under them that does, come first and say so, and the rest follow by most recent activity; every row shows how long it has held its state; then the ten newest state changes across the kept runs, and the sessions that ended. `keep = 1440` is about a day of snapshots.

Between those five-minute scans, Claude Code sessions tell the dashboard when something changes, so the page follows them within seconds. `shed update` installs one HTTP hook per lifecycle event (a session or subagent starting, needing you, or ending) in `~/.claude/settings.json`, pointing at the dashboard's `/events/agent-watch`; each event asks for one coalesced snapshot. It touches only its own hooks, keeps a `.bak`, and removes them when no `agent-watch` job remains. The scan stays because nothing reports a hung or crashed session, a background command, or a Codex session. A stopped dashboard refuses the post at once, so a session is never delayed by it. No event fires when you answer a session, so while one has waited on you for under ten minutes the dashboard takes another snapshot every 15 seconds, and the page drops "needs-input" within about 20 seconds of your answer; a longer wait is left to the five-minute scan.

```toml
[jobs.agents]
tool = "agent-watch"
every = "5m"                                    # events fill the gaps; the scan only has to catch hangs
keep = 1440
```

The result and the page carry prompt and command text, cut to `--max-chars`. Command output is left out unless `--tail` asks for it; the lines are then in the result and listed under each command in the text output, and any line that sets or sends a credential (a name containing `pass`, `pwd`, `secret`, `token`, `credential` or `key` followed by `:` or `=`, an Authorization or Bearer header, `user:pass@` in a URL, a private-key header, a well-known key prefix) is withheld. The rule leans toward withholding, so a harmless line such as `max_tokens: 4096` is withheld too, while prose that only mentions such a word is kept; prompt and command text is cut to length but not scanned. Anyone who can open the dashboard can read that text, so the warning about tunnelling the dashboard applies here too. The files it reads are internal to the two CLIs and can change with any release; a source that is missing or unreadable becomes a note on the result instead of a failure. `--dir`, `--sessions-dir`, `--tasks-dir` and `--codex-dir` point it at other folders (the tests do).

## Adding a skill

A skill is the judgment around a tool: when to run it, which flags, how to read the columns, how to report. Put it in `skills/<feature>/<name>/SKILL.md`, in the same feature folder as its tool, with the usual frontmatter (`name` equal to the folder, a `description` that lists the phrases that should trigger it). Keep it prose only: anything that needs code becomes a tool the skill calls by name. Run `shed skills link` once; after that, editing the file is enough.

## Layout

```
pyproject.toml       deps, scripts, ruff / pyright / pytest config (uv.lock is committed)
src/shed/cli.py      command dispatcher (list, help, new, mcp, <tool>)
src/shed/define.py   Tool and ToolContext, and the Setup tab's SetupSection and SetupRow
src/shed/registry.py discovers every tool.py under tools/<feature>/
src/shed/args.py     pydantic model -> CLI flags -> validated input
src/shed/mcp_server.py  MCP stdio server over the same tool definitions
src/shed/scaffold.py implements `shed new`
src/shed/skills.py   implements `shed skills` and `shed skills link`
src/shed/cron.py     jobs, run records, due logic, the launchd agent (`shed cron`, `shed runs`)
src/shed/ui.py       the localhost dashboard and JSON API (`shed ui`)
src/shed/setup_report.py  the Setup tab's checks, against a Machine passed in
src/shed/setup_button.py  the Setup tab's buttons: the setup and uninstall scripts they open in Terminal
src/shed/agent_configs.py  the MCP servers registered in Claude Code's and Codex's configs
src/shed/lib/        shared helpers: sh(), ToolError, result rendering
src/shed/features.py which features are switched on (feature.toml + ~/.config/shed/features.toml)
src/shed/uninstall.py what a feature installed, and `shed features uninstall`
tools/<feature>/<name>/  one folder per tool: tool.py + test_tool.py + whatever it needs; the feature folder
                     (git, dev, database, research, vault, agents, sls, lark, meegle, autorunner) holds a
                     feature.toml and is what `shed mcp --group` serves and a machine switches on or off
tools/_template/     starting point copied by `shed new`
skills/<feature>/<name>/  SKILL.md only: prose for Claude Code around a tool, linked into ~/.claude/skills
tests/               host tests (args, CLI, MCP, scaffold)
docs/DESIGN.md       the decisions behind all of this
docs/vault/          the Obsidian vault's standard docs: format, version registry, setup runbook
```

## Commands

| Command | What it does |
|---|---|
| `uv run pytest` | tests |
| `uv run pyright` | type check |
| `uv run ruff check . && uv run ruff format .` | lint and format |
| `uv run shed ...` | run the CLI without the global install |
