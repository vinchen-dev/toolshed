# tool-shed

Collection of CLI + MCP tools for AI coding agents. Python 3.12, uv, pydantic, src layout.
Design decisions and their reasons: `docs/DESIGN.md`. Usage and conventions: `README.md`.

## Commands

- test: `uv run pytest`
- test-one: `uv run pytest <file>`
- lint: `uv run ruff check .`
- typecheck: `uv run pyright`
- build: `pnpm build`
- e2e: none
- format: `uv run ruff format .`
- format-one: `uv run ruff format <file>`

- `uv run pytest` tests, `uv run pyright` types, `uv run ruff check . && uv run ruff format .` lint/format. All three must pass before staging, and `pnpm build` too when `web/` changed: stage its output in `src/shed/static/app/` with the source (`tests/test_app_build.py` fails on a stale build).
- `pnpm dev` serves the dashboard app with live reload against the dashboard on port 8765. Node and `pnpm install` are needed only to change the app; the built files are committed, so `shed update` and `shed start` need no Node. `pnpm exec shadcn add <component>` adds a shadcn/ui component to `web/src/components/ui/`.
- `uv run shed <args>` runs the CLI from this folder (`shed` once installed with `uv tool install --editable .`).
- `uv run shed new <feature>/<kebab-name>` scaffolds `tools/<feature>/<name>/` from `tools/_template/` inside an existing feature. Every tool sits in one of ten flat feature folders (`git`, `dev`, `database`, `research`, `vault`, `agents`, `sls`, `lark`, `meegle`, `autorunner`), each with a `feature.toml` (title, description, `starter`, `needs`); a feature is what `shed mcp --group` serves (the CLI and JSON still call it a group), and a tool name must be unique across the tree.
- `uv add <package>` adds a dependency; commit `uv.lock`.
- `uv run shed skills link [--group <feature>]` symlinks every skill (or one feature's) into `~/.claude/skills`; `uv run shed skills` lists them. Skills sit in `skills/<feature>/`, beside their tools' feature.
- `shed features` lists the features and whether each is on for this machine; `shed features on|off <feature>...` switches them and `shed features uninstall <feature>...` also removes what the shed set up for one. The choice is kept in `~/.config/shed/features.toml` (`SHED_FEATURES_FILE` overrides it; host tests point it at a temp file); without one the starter set is on (git, dev, database, research, vault, agents). A switched-off feature's tools are hidden from `shed list` and refused by `shed <tool>`.
- `shed start` (re)starts the launchd agent that runs the dashboard and scheduler; run it after every `shed update`, because the running dashboard keeps the code it started with.
- `shed cron` / `shed runs <job> --json` / `shed ui`: scheduled jobs from `~/.config/shed/cron.toml`, their recorded results, and the localhost dashboard. Set `SHED_CRON_FILE` and `SHED_STATE_DIR` to keep tests away from the real files (`SHED_BROWSER_DIR` does the same for the research group's browser profiles). Over MCP the same records are the `jobs-status`, `job-runs`, `job-result` and `job-run` tools (`src/shed/job_tools.py`).
- `shed mcp --group <feature>` serves only that feature's tools (repeatable; `jobs` is the reserved name for the job tools); `shed mcp groups` prints them and marks the ones switched off. `shed update` registers every switched-on feature (plus `jobs`) as `tool-shed-<feature>` in Claude Code at user scope and in Codex, after reinstalling the global `shed`, installing Chromium and linking the switched-on features' skills, and removes registrations of groups that no longer exist; rerun it after a pull or `uv add`, and after switching features.

## Adding or changing a tool

1. Scaffold with `shed new <feature>/<name>`, then edit `tools/<feature>/<name>/tool.py`.
2. `TOOL = Tool(...)` with `name` equal to the folder name and a description that says what it does and when to use it.
3. Every `Input` field gets a `description`. Allowed types: str, int, float, bool, Literal of str, str Enum, lists of those, optionally `| None`.
4. `run(params, ctx)` returns data (pydantic models are ideal). It never prints; progress goes through `ctx.log()`.
5. Add or update `test_tool.py` beside it, loading the tool with `shed.registry.load_tool`.
6. Optional: `view.py` with `TITLE` and `view(job, runs, now, query) -> str` (HTML body) gives every job of that tool its own dashboard page at `/view/<job>`, linked from the sidebar. An optional `ICON` names that link's lucide icon; a name `web/src/icons.ts` does not bundle gets the default. `agent-watch`, `bdo-incidents` and `product-search` have one.
7. Optional: `page.py` with `TITLE`, `page(query) -> str` and `submit(form) -> str` gives the tool a dashboard page of its own at `/page/<tool>`, linked from the sidebar (`ICON` as in step 6), that needs no job; its settings go in a `settings_page.py` (step 8). The dashboard serves it to this machine only. `lark-track` and `meegle-todo` have one. A page that sets `TAB_OF = "<tool>"` shows as a tab of that tool's page instead of in the sidebar, before the parent's own tab (`TAB` labels it); the dashboard writes the h1 of such pages from the parent's `TITLE` and `SUBTITLE`, and an optional `badge() -> str` puts a count beside a tab. No tool's page is a tab today.
8. Optional: `settings_page.py` with `TITLE`, `ROUTE = "/settings/<feature>/<tool>"`, `section(query) -> str` and `submit(form) -> str` adds the tool's settings as a card on its feature's tab of the dashboard's Settings page (`/settings/<feature>`), a tab that shows once a switched-on tool has a card. Its forms post to `ROUTE`, and the dashboard serves it to this machine only. `lark-send`, `lark-track` and `meegle-todo` have one.
9. Optional: `setup.py` with `sections() -> list[SetupSection]` (rows are `SetupRow`, both from `shed`) adds the tool's setup state to the This machine tab of the dashboard's Settings: a name, a state (`ok`, `attention`, `missing`, `absent`), a short label, detail cells and the command that fixes it. It is read-only; a raised error shows as one failed row. `vault-status` has one.

## Adding or changing a skill

1. `skills/<feature>/<name>/SKILL.md` (same feature as the tool it describes), frontmatter `name` equal to the folder, `description` listing the trigger phrases.
2. Prose only: when to run which tool, with which flags, and how to report. Code the skill needs becomes a tool it calls as `shed <tool>`.
3. `shed skills link` once per machine; edits are live after that.

## Rules

- Run commands with `sh()` from `shed`, never a shell string.
- Raise `ToolError` for expected failures. Resolve paths against `ctx.cwd`.
- Import heavy SDKs lazily inside `run()` behind a seam function so tests can patch it and `shed list` stays fast.
- Keep `src/shed/lib/` small. Code only one tool needs stays in that tool's folder.
- Every feature is optional per machine, and the clone always holds every feature. Host code names no feature (the starter set and the needs live in the manifests), and host tests pin `SHED_FEATURES_FILE` to a temp file so they pass whatever this machine has switched on. A tool loads only tools in its own feature or in a feature its `feature.toml` needs (`lark` and `autorunner` need `sls`; `meegle` needs `lark`); `tests/test_tree.py` checks it. `SHED_SKILLS_DIR` overrides the skills folder for tests.
- A skill never holds code or copies of a tool's output format; it points at the tool.
- Changing a convention means updating `docs/DESIGN.md` and the template in the same change.
- Versioning: the shed's version is the latest `v*` git tag (`shed --version`); release by tagging. Each `TOOL` has a `version`; bump it and add a line under `## [Unreleased]` in `CHANGELOG.md` whenever a tool's inputs or result shape change, and list every user-visible change there.

## Using the shed from an agent

- Discover tools with `shed list --json` (name, description, input schema) and run one with `shed <tool> --flags --json`; results are on stdout, logs on stderr, exit 1 means the tool failed, 2 bad usage. Over MCP the same tools are served by `shed mcp --group <folder>` and registered by `shed update`.
- Judgment about when to run which tool and how to report lives in `skills/<feature>/<name>/SKILL.md`; read the matching one before using a tool it covers (`shed skills` lists them). Claude Code loads them automatically once linked; other agents read the file.
- The research tools (`product-search`, `social-search`, `browser-fetch`) are anonymous by default. Platforms that need a login are skipped unless the run has `--use-login`; never add that flag to a scheduled job, never try to sign in on the user's behalf, and when a note says "no saved session" tell the user to run `shed browser-fetch --login <site>` themselves.
- The SLS tools (`sls-logs`, `error-trace`, `proposal-logs`, `deployed-version`, `bdo-incidents`) need the session `shed sls-login` saves. When one says the SLS sign-in is missing or expired, ask the user to run `shed sls-login` (it opens a browser window where they sign in), then rerun; never add `sls-login` to a scheduled job.
- `proposal-logs` returns the SLS log lines of one PMS proposal, with the traffic to and from the merchant (request, query, callback, token) tagged by stage. A stage is read from the line's wording, so treat it as a reading aid; the `pms-proposal-logs` skill says how to read and report it.
- The tools that read Lark as the owner (`lark-app-access --user`, `lark-inbox`, `lark-requests --work`) need the session `shed lark-login` saves. When one says there is no Lark sign-in yet or that the Lark sign-in ended, ask the user to run `shed lark-login` (it opens their own browser, where they approve the sign-in), then rerun; never add `lark-login` to a scheduled job and never try to complete the sign-in on the user's behalf.
- `lark-inbox` lists the owner's recent mentions: who, in which group and when, never the message text. Run it plain, or read the `lark-inbox` job's last run. Its `--notify` flag posts mention alerts, and alerts for private messages sent to the owner, and belongs to the scheduled job: never pass it yourself.
- `lark-requests` lists the requests the owner made to the personal bot from Lark, and the mentions of the owner that the mention alerts handed over to be investigated, and their state, never the message text. Run it plain, or read the `lark-requests` job's last run. Its `--work` flag starts agent sessions and posts their findings, and `--check` starts a session too: both belong to the owner and the scheduled job, so never pass them yourself.
- `meegle-todo` lists the owner's Meegle to-do (the work items whose current step they own) with each item's step, last change and link. Run it plain, or read the `meegle-todo` job's last run. Its `--notify` and `--remind-now` flags post to Lark and belong to the scheduled job and the owner: never pass them yourself.
- `lark-track` lists the conversations the owner is in until they resolve them (alerted mentions and private messages, threads where someone posted after them, messages they added from Lark), with who, where, when and a link, never anyone else's text. Run it plain, or read the `lark-track` job's last run. Its `--work` flag keeps the list, resolves by the owner's Done reaction and posts the daily list, and belongs to the scheduled job: never pass it yourself, and never resolve one for the owner.
- `lark-attendance` lists the owner's Lark attendance: each day's clock-in and clock-out, what Lark made of each, the shift's end and the days without a clock-out, never where they clocked. Run it plain, or read the `lark-attendance` job's last run, which holds today only. When it names a permission the personal bot lacks, tell the user to enable it on the bot and publish a version. Its `--notify` flag posts clock-out reminders and buzzes the owner, and belongs to the scheduled job: never pass it yourself.
- `lark-send` is the only way to post a message to Lark, and it only reaches a chat on the owner's send list. Name a destination by its name on the list (`--to`), never by a chat id. Never add a chat to the send list and never edit `~/.config/shed/lark.toml` yourself: when a send is refused because nothing, or not that chat, is on the list, tell the user to open the Lark tab of the dashboard's Settings (`/settings/lark`). Its `--buzz` flag buzzes the owner on the message, which stays on their screen until they open it: pass it only when the owner asked to be buzzed.
- Before pulling live data for a topic a cron job already covers, read `shed runs <job> --last` (or the `job-result` MCP tool).

## Protected paths

- `uv.lock` — written by uv; change dependencies with `uv add` or `uv lock`, never by hand.
- `DESIGN.md` (repo root) — the dashboard's visual system, written by Impeccable; regenerate it there instead of editing it. `docs/DESIGN.md` is the hand-kept engineering record and is not protected.
- `src/shed/static/inter.woff2` — the binary font the dashboard serves.
- `src/shed/static/app/` — the dashboard app, written by `pnpm build`; change `web/` and rebuild, never edit it by hand.
- `pnpm-lock.yaml` — written by pnpm; change dependencies with `pnpm add`, never by hand.

## Standards

Coding standards live in docs/standards.md. Read them before writing or reviewing code.
