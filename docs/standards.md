# Coding standards

These standards define what good code looks like in this repo. They are used when writing code (`dev-plan`, which carries them into the plan that `dev-build` implements) and when reviewing it (`code-review` and `dev-reviewer`).

- **Must** rules are required. Code review reports violations as must-fix.
- **Prefer** rules are the default choice. Code review reports deviations as suggestions.
- These rules override generic best practices. When the code and a rule disagree, follow the rule and flag the conflict.

## Linting and formatting

- Must: Ruff (lint and format) and pyright, configured in `pyproject.toml`, are the authority on anything they enforce. Run them using the commands in AGENTS.md; don't hand-apply or re-review their rules. <!-- src: pyproject.toml -->
- Must: New code introduces no new lint errors or type errors. <!-- src: default -->
- Must: Don't disable a lint rule or silence the type checker inline without a comment explaining why. <!-- src: default -->

## Naming

- Must: A tool's folder and its `name` are the same kebab-case string (`tools/dev/log-watch/` holds `log-watch`). Python modules, functions and variables are snake_case, classes PascalCase, module constants UPPER_CASE. <!-- src: code 51/51 tools, 3592/3595 functions (the 3 are http.server's do_GET and do_POST), 431/431 classes -->
- Must: `Input` fields and JSON result keys are snake_case. <!-- src: code 364/364 fields -->
- Prefer: Boolean inputs are bare flag names (`dry_run`, `strict`, `headed`), because each becomes a CLI flag. <!-- src: code 40/40 boolean fields -->
- Prefer: Names that describe intent over names that describe implementation. Avoid abbreviations except widely known ones (id, url, http, db). <!-- src: default -->
- Must: Use the project's terms consistently (tool, feature, group, skill, job, run record, view, seam; a feature is what the CLI and JSON call a group); don't introduce synonyms for existing concepts. <!-- src: docs/DESIGN.md -->

## File and folder structure

`src/shed/` is the host (CLI, MCP server, registry, scheduler, dashboard) and `src/shed/lib/` its small shared library. `tools/<feature>/<name>/` holds one tool per folder, inside one of the feature folders (each with a `feature.toml`): `tool.py`, `test_tool.py`, the optional dashboard modules (`view.py`, `page.py`, `settings_page.py`, `setup.py`), and that tool's helpers and fixtures. `skills/<feature>/<name>/SKILL.md` holds prose skills, `tests/` the host tests, `docs/` the design record and specs. <!-- src: AGENTS.md -->

- Must: Put new code where similar code already lives. Don't create new top-level folders or new structural patterns without a reason stated in the plan. <!-- src: default -->
- Must: Host code names no feature; the starter set and the needs live in each feature's `feature.toml`. A tool imports only tools in its own feature or in a feature its `feature.toml` needs (`tests/test_tree.py` checks this). <!-- src: AGENTS.md -->
- Must: Code only one tool needs stays in that tool's folder. A helper moves into `src/shed/lib/` only once a second tool needs it. A helper that only the tools of one feature share, and that knows that feature's service, stays in the feature beside the tool that owns it and is loaded through the registry (the Lark client beside `lark-approval`; the sign-in, the owner-only record and the plain-text renderer beside `lark-login`). A tool in a feature whose `feature.toml` needs another feature may load that feature's helpers through the registry too (meegle-todo loads the record store, the TOML writer and the batching from lark); only a helper that belongs to no feature moves into `src/shed/lib/`. <!-- src: docs/DESIGN.md sections 6 and 21 -->
- Must: Reach another tool's module through `shed.registry` (`load_tool`, `load_tool_module`), not by file path. <!-- src: docs/DESIGN.md section 11 -->
- Must: Tests live beside what they test: `tools/<feature>/<name>/test_<module>.py` for a tool's module (`test_tool.py`, `test_view.py`, `test_page.py`, `test_settings_page.py`, `test_setup.py`), `tests/test_<module>.py` for the host. Every tool folder has a `test_tool.py`. <!-- src: code 51/51 tools; 9/9 view, page, settings_page and setup modules -->
- Must: A skill holds prose only: no code and no copy of a tool's output format. <!-- src: AGENTS.md -->
- Prefer: One main concept per file. Split a file when it serves unrelated concerns. <!-- src: default -->

## Code design

- Must: A tool is one `TOOL = Tool(...)`. Its `run(params, ctx)` returns data (a pydantic model) and never prints; progress goes through `ctx.log()`. <!-- src: AGENTS.md; code 51/51 tools, 0 print calls -->
- Must: Every `Input` field has a `description`, and its type is one of str, int, float, bool, Literal of str, str Enum, lists of those, optionally `| None`. <!-- src: AGENTS.md; code 364/364 fields -->
- Must: Run external commands with `sh()` from `shed` (a program plus an argument list), never `subprocess` directly and never a shell string. A process that must outlive the run that starts it is started with `spawn_detached` from `shed.lib.shell`, which takes an argument list too. <!-- src: AGENTS.md; code 33 sh() calls, 0 direct subprocess calls in tools -->
- Must: Read credentials with `require_env` or `load_env_file` from `shed.lib.env`. Direct `os.environ` reads are for optional, non-secret overrides only (paths, endpoints, switches). <!-- src: code 9 tool files use the helpers; the 9 direct reads are all non-secret -->
- Must: Import heavy SDKs inside `run()` behind a seam (a `make_client` function or a module-level `transport`, `driver` or `probe` object), never at a tool module's top level. <!-- src: AGENTS.md -->
- Must: Resolve relative paths against `ctx.cwd`. <!-- src: AGENTS.md -->
- Must: Don't duplicate logic that already exists. Reuse it, or extract it if it's needed in more places. <!-- src: default -->
- Must: No dead code, commented-out code, or leftover debug output. <!-- src: default -->
- Prefer: Times shown to a person are Manila time, through `shed.lib.manila`. <!-- src: docs/DESIGN.md section 6; code 8 tool files -->
- Prefer: Small functions that do one thing, with early returns over deep nesting. <!-- src: default -->
- Prefer: Clear, explicit code over clever code. <!-- src: default -->
- Prefer: No abstractions, options or extension points that nothing uses yet. <!-- src: default -->
- Prefer: Existing dependencies and the standard library over a new dependency. A new one is added with `uv add`. <!-- src: default -->

## Size and complexity

Limits apply to new and changed code. Touching an oversized legacy file means not making it bigger, not refactoring it.

- Line length (110) is enforced by ruff; don't hand-review it. <!-- src: pyproject.toml -->
- Prefer: Files under 400 lines; split by responsibility when exceeded. <!-- src: user -->
- Must: No new file over 800 lines, test files included, and don't grow existing files past it. The three test files already over it are split by topic the next time each changes (see Repo decisions). <!-- src: user -->
- Prefer: Functions under 50 lines, nesting at most 3 levels deep. <!-- src: default -->
- Excluded from limits: test fixtures (`tools/*/fixtures/`), `uv.lock`, data files. <!-- src: default -->

## Error handling

- Must: Raise `ToolError` for expected failures, with a message that says what went wrong and what to do next. <!-- src: AGENTS.md; code 220 of 391 raises in tools -->
- Must: Never swallow errors silently. `except Exception` appears only at an isolation boundary (one source of a multi-source tool, the CLI, the MCP server, the scheduler, one tool's section of a dashboard page), with the failure recorded or reported, or around a step whose error it cleans up after or rewords and raises again. <!-- src: code 12 sites: 9 boundaries, 3 that re-raise; 0 bare except -->
- Must: Validate input at system boundaries: tool inputs through the pydantic `Input` model, and files, environment values and external responses before use. <!-- src: default -->
- Must: Handle the failure paths of I/O (network, subprocess, filesystem), not only the success path. <!-- src: default -->
- Prefer: A tool that spans several sources reports a result per source (ok, note, items) instead of failing the whole run, with a strict flag to restore fail-fast. <!-- src: docs/DESIGN.md section 11 -->
- Prefer: Error messages that include enough context to debug, and never include secrets or personal data. <!-- src: default -->

## Testing

- Must: Add or update tests for every change in behavior. <!-- src: default -->
- Must: Every bug fix includes a test that fails without the fix. <!-- src: default -->
- Must: A tool test loads the tool through `shed.registry` (`load_tool`, and `load_tool_module` for its module) and drives `run()` with a stub `ToolContext`. <!-- src: AGENTS.md; code 51/51 tool test files -->
- Must: Tests run offline: no network, no real home folder, no real credentials, no browser (the dashboard's own browser tests are the one exception, below). Replace the tool's seam with `monkeypatch`, use `tmp_path`, and point state at temporary folders with the environment overrides (`SHED_FEATURES_FILE`, `SHED_CRON_FILE`, `SHED_STATE_DIR`, `SHED_SKILLS_DIR`, `SHED_BROWSER_DIR`, `SHED_LARK_SESSION`, `SHED_LARK_SETTINGS`, `SHED_LARK_TRACK_SETTINGS`, `SHED_MEEGLE_SETTINGS`, `SHED_VAULT_DIR`, `CLAUDE_PROJECTS_DIR`). <!-- src: AGENTS.md; code 91 monkeypatch sites -->
- Must: Only the dashboard's tests (`tests/test_app_*.py`) drive a browser: headless Chromium through Python Playwright, against a dashboard on localhost, through the `browser_page` fixture, which fails any request that leaves the machine. Time in the page comes from `page.clock`; waits use Playwright's auto-waiting assertions or events, never a sleep; a missing Chromium fails the test with the command that installs it, never a skip. <!-- src: docs/specs/dashboard-spa.md; code tests/conftest.py -->
- Must: Tests are deterministic. Time comes from the tool's own seam (a `now` argument or a patched `now_manila`), never the real clock. <!-- src: default; code 5 files patch now_manila -->
- Must: Host tests pass whatever features this machine has switched on: they point `SHED_FEATURES_FILE` at a temp file (an autouse fixture does it). <!-- src: AGENTS.md -->
- Prefer: Assert on returned data and rendered text, not on how a helper parsed or classified something. <!-- src: docs/DESIGN.md section 8 -->
- Prefer: Test names are sentences that describe the behavior (`test_groups_an_error_into_a_timeline`). <!-- src: code -->

## Performance and scalability

Expected scale: one developer on one Mac. The dashboard is a localhost viewer, not a service. Tools read logs, transcripts and API responses up to tens of megabytes, and a scheduled job may run as often as once a minute. <!-- src: PRODUCT.md -->

- Must: No database queries or network calls inside loops when they can be batched. <!-- src: default -->
- Must: Bound unbounded work. A tool that lists things takes a limit, and external calls and subprocesses get a timeout. <!-- src: default -->
- Must: Don't load large files or datasets fully into memory when they can be streamed or read in part. <!-- src: default -->
- Must: Release what you acquire, on the error path too: files, clients, browser contexts, child processes. Give every cache a size or time bound. <!-- src: default -->
- Prefer: Cache only with a clear invalidation strategy. <!-- src: default -->

## Security

- Must: No secrets, keys or credentials in code or fixtures. Credentials live in `~/.config/*.env` files read through `shed.lib.env`. The two exceptions are sign-in sessions, each written owner-only by its sign-in tool: the SLS session in `~/.config/aliyun-sls-session.json` (`sls-login` writes it, `sls-logs` reads it) and the Lark session in `~/.config/lark-session.json` (`lark-login` writes and renews it, and tools that act as the owner read it through `lark-login`'s session module). <!-- src: docs/DESIGN.md sections 6, 16 and 17 -->
- Must: Never build shell commands, queries or file paths by concatenating untrusted input. `sh()` takes an argument list. <!-- src: default; code 0 uses of shell=True, eval or exec -->
- Must: Don't log, return or record secrets or tokens. A tool that returns log lines or other free text cuts or withholds lines that carry credentials. <!-- src: code (log-watch redaction, error-trace withheld lines) -->
- Must: The research tools never sign in on the user's behalf, never store or type a password, and never use a logged-in profile from a scheduled job. <!-- src: AGENTS.md -->
- Must: The dashboard binds to localhost only. <!-- src: docs/DESIGN.md section 10 -->
- Must: Every dashboard address answers the app's entry, which forbids framing (`X-Frame-Options: DENY`, `frame-ancestors 'none'`), since any page can hold an action. The app's data (`src/shed/ui_api.py`) and actions (`src/shed/ui_actions.py`) under `/api/ui` answer this machine only through `local_request` in `src/shed/ui.py`: `GET /api/ui/settings[/<tab>]` and `GET /api/ui/page/<tool>` take the local check (a loopback peer, a localhost `Host`, no forwarding header) before any data is built, and every `POST /api/ui/...` takes the save check, the dashboard's own `Origin` included, then refuses a body over 64 KiB before parsing it. A new local-only page joins `_PAGES` in `ui_api.py`, a new action `_ACTIONS` in `ui_actions.py`. Agent events pass the local check without requiring an `Origin` (a hook sends none), but refuse one that is not the dashboard's own. <!-- src: docs/DESIGN.md section 10; docs/specs/dashboard-spa.md; code -->
- Must: Nothing posts a message to Lark except `lark-send`, and only to a chat on the send list in `~/.config/shed/lark.toml`. Anything else that needs to post a message goes through `lark-send`, and nothing takes a chat id as a destination. <!-- src: docs/DESIGN.md section 18 -->

## Comments and documentation

- Prefer: Comments explain why, not what. <!-- src: default -->
- Must: A change to a tool's inputs or result shape bumps that tool's `version` and adds a line under `## [Unreleased]` in `CHANGELOG.md`. Every user-visible change is listed there. <!-- src: AGENTS.md -->
- Must: Changing a convention updates `docs/DESIGN.md` and `tools/_template/` in the same change. <!-- src: AGENTS.md -->
- Must: Update `README.md` when a change affects how something is used or configured, including the feature table when a tool is added or moved. <!-- src: default -->
- Prefer: A module docstring says what the tool does; functions get a one-line docstring when the name does not say enough. <!-- src: code 950 one-line docstrings against 229 multi-line in src/shed and tools -->
- Prefer: A new tool sets its `version` explicitly. <!-- src: code 43/51 tools -->

## The dashboard app (TypeScript)

`web/` holds the React app the dashboard serves: `web/src/pages/` one component per host page, `web/src/kit/` the pieces pages share, `web/src/components/ui/` the shadcn/ui components (with `web/src/lib/utils.ts` and `web/src/hooks/`), `web/src/api.ts` the types of the `/api/ui` answers and the helpers that fetch them, `web/src/app.css` Tailwind and the theme tokens, and `web/src/embedded.css` the old stylesheet, applied only inside the embedded tool views and pages. `pnpm build` is the authority for lint, format and types (Biome with `biome.json`, strict `tsc` with `tsconfig.json`) and writes `src/shed/static/app/`. <!-- src: package.json, tsconfig.json, biome.json, components.json; docs/DESIGN.md section 10 -->

- Must: Change `web/src/api.ts` in the same change as the `/api/ui` answer it mirrors in `src/shed/ui_api.py`, `src/shed/ui_data.py`, `src/shed/ui_settings.py` or `src/shed/ui_actions.py`. <!-- src: code -->
- Must: Text from the server is rendered as React text. HTML the server built and escaped (an embedded page, a tool page's heading) reaches the page only in `Embedded.tsx`, and each `dangerouslySetInnerHTML` carries a `biome-ignore` that says so. <!-- src: code (Embedded.tsx only) -->
- Must: Nothing is loaded from the network: no CDN and no remote font (`tests/test_app_build.py` and the browser tests check it). <!-- src: docs/DESIGN.md section 10 -->
- Prefer: Component files in PascalCase (`Layout.tsx`, `pages/Jobs.tsx`), other modules in camelCase (`actions.ts`, `time.ts`). The shadcn/ui files in `web/src/components/ui/` and `web/src/hooks/` keep the kebab-case names the shadcn CLI gives them. <!-- src: code 24/24 hand-written files, 17/17 shadcn files; components.json -->
- Must: New drawn UI adds no global CSS: it uses the components in `web/src/components/ui/`, Tailwind utilities and the theme tokens in `web/src/app.css`. `web/src/embedded.css` changes only to keep the embedded tool views and pages working until they are ported. <!-- src: docs/specs/dashboard-restyle.md; docs/DESIGN.md section 10 -->
- Prefer: A new component comes from `pnpm exec shadcn add <component>`, which writes it into `web/src/components/ui/`, rather than being written by hand. <!-- src: docs/specs/dashboard-restyle.md; README.md -->

## Repo decisions

- File limits are 400 lines preferred and 800 required, test files included. The `src/shed/ui.py` exemption ended when the file was down to 702 lines. `tests/test_ui.py` (853), `tools/lark/lark-inbox/test_summary.py` (831) and `tools/sls/proposal-logs/test_tool.py` (825) are over 800 and are split by topic the next time each changes. (decided 2026-11-23; exemption dropped and test files confirmed 2026-12-21) <!-- src: user -->
- Protected paths are `uv.lock`, the root `DESIGN.md`, `src/shed/static/inter.woff2`, `src/shed/static/app/` and `pnpm-lock.yaml`; AGENTS.md lists them with the reason for each. (decided 2026-11-23; the last two added 2026-12-17) <!-- src: user -->
