# Setup page: what this machine has installed and wired, on the dashboard

Status: scope, placement, read-only behaviour, layout (mock-up), the tool contract and the test seams approved by Vince on 2026-12-07. No issue tracker is configured for this repo, so this file is the spec. Mock-up: https://claude.ai/artifact/PowyXLuhN7abXyzmax7E9q

## Problem Statement

Nothing shows in one place whether a machine is fully set up for the shed and the vault. Vince has to run several commands and piece their output together:
- `shed update --dry-run` lists the commands it would run, not what is missing.
- `shed vault-setup --dry-run`, `shed vault-status` and `shed vault-projects` each cover part of the vault side.

Some setup facts no command reports at all:
- **Dashboard agent.** Whether the launchd agent that keeps the dashboard and scheduler running will start again after a reboot. On this machine it won't: `~/Library/LaunchAgents` belongs to root, so the agent runs from its fallback location. The only sign was one line of `shed start` output.
- **MCP in Codex.** Whether the shed's MCP servers are registered in Codex as well as Claude Code, and whether any left over from a removed group are still registered.
- **Chromium.** Whether the Chromium each Playwright install expects is present. The global shed and the repo venv can need different builds.
- **Event hooks.** Whether the Claude Code event hooks are current.

The dashboard is always running, but has no view of any of this. Someone setting up a new machine from the setup guide has no single page that says what is missing and what to run.

## Solution

A read-only **Setup** tab on the dashboard at `/setup`, next to Jobs, Tools and Tunnels, laid out as in the approved mock-up:

1. **Status strip** under the nav, showing one of: "Everything is set up", "N things need attention", or "N things are missing".
2. **Shed section.** Each piece that `shed update` and `shed start` set up:
   - the global shed, `uv`, and Chromium for the global shed and the repo venv;
   - `cloudflared`, Claude Code and Codex;
   - the MCP servers registered in each agent, the skills linked into Claude Code, the agent event hooks, and the dashboard agent.
3. **Sections added by tools.** The vault adds two:
   - **Vault:** the vault folder, graphify, the `/graphify` skill per agent, the two global directives per agent, the vault skills per agent, the Obsidian app, and whether the vault docs agree with their version registry.
   - **Vault projects:** one row per project with its notes, repo, versions, last graph export, codebase scan progress and wiring problems.

Every row shows the following:
- **State**, as a pill:
  - *set up*;
  - *attention*: it works now but won't last, or doesn't match;
  - *missing*;
  - *not here*: not used on this machine.
- **Detail** saying what was found and where.
- **Fix:** the exact command to run, with a copy button.

The page changes nothing on the machine and never runs an install. It reads files rather than calling the `claude` or `codex` commands. Like a tool page, it answers only requests from this machine.

Any tool can add sections through a `setup.py` beside it, the same way `view.py` and `page.py` add dashboard pages. That way the host knows nothing about the vault, and the optional groups can add their own setup rows later.

## User Stories

Seeing the state
1. As Vince, I want a Setup tab on the dashboard, so that I can see at a glance whether this machine is fully set up.
2. As Vince, I want a status strip at the top of the Setup page, so that the answer comes before the detail:
   - "Everything is set up";
   - "N things need attention";
   - "N things are missing".
3. As Vince, I want every piece to show one of four states (set up, attention, missing, not here), so that I can tell a broken piece from one that is merely unused on this machine.
4. As Vince, I want every piece that is not set up to show the exact command that fixes it, with a copy button, so that I can paste it into a terminal without looking it up.
5. As Vince, I want a piece that this machine does not use to show as "not here" and not count as a problem, for example Codex rows when Codex is not installed.
6. As Vince, I want the detail of each piece to say what was found and where, with home-folder paths shortened to `~`, so that I can check it myself.
7. As Vince, I want the page to check again each time it refreshes, so that it reflects a fix as soon as I have run it.
8. As Vince, I want rows that need attention tinted, so that they stand out in a long table.
9. As Vince, I want the Setup tab to look like the other dashboard pages (the same pills, tables, light and dark themes), so that it reads as part of the dashboard.

Shed pieces
10. As Vince, I want to see whether the global `shed` is installed and where. The dashboard and the scheduled jobs run that copy, not the repo's venv.
11. As Vince, I want to see whether `uv` is installed, since `shed update` and every install depend on it.
12. As Vince, I want to see whether the Chromium build each Playwright install expects is present, for the global shed and for the repo venv separately, so that a research tool or a sign-in does not fail on a missing browser. The fix is `shed update`.
13. As Vince, I want the Chromium rows to show as "not here" when Playwright is not installed, so that a machine without the research group shows no false problem.
14. As Vince, I want to see whether `cloudflared` is installed, since the Tunnels page needs it.
15. As Vince, I want to see whether Claude Code and Codex are present on this machine, judged by their home folders. Their commands may sit outside the dashboard's PATH, as they do here under nvm.
16. As Vince, I want each agent to show how many of the shed's MCP servers it has registered out of how many `shed update` would register, so that a group added since the last update shows up.
17. As Vince, I want a registered server that runs something other than `shed mcp --group <its group>` shown as needing attention, so that a stale or hand-edited registration is caught.
18. As Vince, I want a registered `tool-shed` server whose group no longer exists shown as needing attention, with the command that removes it. `shed update` re-adds the servers it wants but never removes old ones.
19. As Vince, I want to see whether every skill is linked into Claude Code's skills folder. A missing link points to `shed skills link`, and something else sitting at a skill's path is a conflict.
20. As Vince, I want to see whether the agent event hooks in Claude Code's settings are what `shed update` would write, so that the Agents page keeps following sessions live.
21. As Vince, I want to see whether the dashboard agent is installed and where:
    - in `~/Library/LaunchAgents` is set up;
    - in the fallback location needs attention, because it won't start again after a reboot; the fix is `sudo chown $(whoami) ~/Library/LaunchAgents && shed start`;
    - not installed is missing, with `shed start` as the fix.
22. As Vince, I want the dashboard agent row to show as "not here" on a machine that is not a Mac.

Vault pieces (added by the vault tools)
23. As Vince, I want to see whether the vault folder exists and where, so that I know which vault the tools use.
24. As Vince, I want to see whether graphify is installed, and whether it is installed but not on PATH.
25. As Vince, I want to see, for each agent present, whether the `/graphify` skill is installed.
26. As Vince, I want to see, for each agent present, whether both global directives (Knowledge Graph, Vault Recall) are in that agent's instruction file.
27. As Vince, I want to see whether the Obsidian app is installed.
28. As Vince, I want to see, for each agent present, how many of the vault skills are linked, with the link command for that agent.
29. As Vince, I want to see whether the vault docs agree with their version registry (`VERSIONS.md`), with each disagreement listed.
30. As Vince, I want every missing vault piece to point to `shed vault-setup`, which installs exactly those pieces.

Vault projects
31. As Vince, I want a table of the vault projects already set up, so that I know which repos have notes.
32. As Vince, I want each project row to show its note count, repo folder, format and setup versions, and when its graph was last exported.
33. As Vince, I want each project's wiring problems shown with their fix, so that a broken project stands out:
    - versions behind the registry;
    - repo moved;
    - commit hook not exporting;
    - stale or missing graph export.
34. As Vince, I want each project's codebase scan progress shown as units with notes out of units in the map, with the last check's result and the commit the notes describe, so that I can see which scans are unfinished.
35. As Vince, I want a project with no scan document shown as a neutral note, not a problem, because projects set up before setup 2.2.0 have none.
36. As Vince, I want a project folder without a hub shown as missing, so that a half-created project is visible.
37. As Vince, I want the projects table to load quickly even for a large repo, so that the page can refresh every 30 seconds. It reads the scan document and does not rescan the repo's files.

Safety
38. As Vince, I want the Setup page to answer only requests from this machine, refusing one through a tunnel, a proxy or another site, because it shows paths in my home folder and how my agents are configured.
39. As Vince, I want the page to read nothing from the agents' configuration files except MCP server names, commands and arguments, and never show environment values or tokens, because those files can hold secrets.
40. As Vince, I want the page never to install, link, register or write anything, so that opening it is always safe.
41. As Vince, I want a check that cannot read its file (unreadable JSON or TOML, a permissions error) to show "attention" with the reason, while the rest of the page still renders.
42. As Vince, I want a tool's section that raises an error to show as one row naming the tool and the error, not as an error page, so that one broken tool does not hide the rest.

Tools adding sections
43. As a tool author, I want to add a `setup.py` beside my tool that returns sections of rows, so that my tool's setup state appears on the Setup page without any change to the host.
44. As a tool author, I want rows to be plain data (name, state, a short label for the pill, detail cells, fix), so that my section looks the same as the others and its problems count in the status strip.
45. As a tool author, I want the text I return escaped by the page, with words in backticks shown as code, so that I can never inject HTML by accident.
46. As an agent changing the shed, I want the `setup.py` convention described next to `view.py` and `page.py` in the tool guide and the design record, so that I find it where the other dashboard hooks are described.

## Implementation Decisions

**The setup report (new host module)**
- It owns the data types that tools also use, exported from `shed`:
  - **Row:** a name, a state, a short label for the pill (such as "installed", "9 of 9", "not permanent", "wired"), detail cells keyed by column title, and an optional fix command.
  - **Section:** a title, a one-line note, the titles of its detail columns, a title for its state column, and its rows.
  - **States:** `ok`, `attention`, `missing`, `absent`.
- It builds the Shed section and collects the sections tools add. The first section is Shed; tool sections follow in the dashboard's group order (core first), each tool's sections in the order that tool returns them.
- **Machine description.** The machine is passed in explicitly as one value: the home folder, PATH, shed root, tools folder, skills folder, state folder, the dashboard agent's permanent location, the cron file, and Claude Code's settings file.
  - The request handler builds it from the real environment for each request; tests build a fake one.
  - Every path is worked out at call time, never when a module is imported. The shed already has constants fixed at import (the cron, state and skills paths), and the vault note `import-time-env-paths` records that gotcha.
- **The status strip:** missing rows make it red, attention rows alone make it amber, otherwise it is green. It shows both counts and the total number of checks.

**The Shed section's checks** (each states its fix)
- **Global shed:** the same lookup `shed start` uses, which skips the repo's venv copy. Fix: `uv tool install --editable .` in tool-shed, or `shed update`.
- **uv:** looked up on PATH. Fix: the uv install line from the setup runbook's Bootstrap section.
- **Chromium, global shed and repo venv:**
  - Each environment's Playwright install lists the Chromium revision it expects. The check confirms that revision's folder exists in Playwright's browser cache, honouring `PLAYWRIGHT_BROWSERS_PATH`.
  - The row is "not here" when that environment has no Playwright. It needs attention when the revision cannot be read: this relies on Playwright's package layout, so it degrades rather than lies.
  - Fix: `shed update`.
- **cloudflared:** the lookup the Tunnels page uses. Fix: `brew install cloudflared`, or the Tunnels page's install button. When there is no Homebrew, the fix names Cloudflare's install page.
- **Claude Code and Codex:** present when their home folder exists (the vault doctor's rule), otherwise "not here". Their commands are never called: the dashboard runs under launchd with a fixed PATH, and on this machine both live under nvm, outside it.
- **MCP servers, per agent present:**
  - The expected set is exactly what `shed update` registers: one server per group on this machine plus the job tools, with the same names.
  - Claude Code's user-scope servers come from the top-level `mcpServers` of its user config. Codex's come from the `mcp_servers` tables of its config.
  - A server is registered when its command is `shed` and its arguments are `mcp --group <group>`.
  - Missing servers make the row missing (fix: `shed update`). A wrong command or arguments, or a leftover `tool-shed` server, makes it need attention; the fix for a leftover is that agent's remove command.
  - Only names, commands and arguments are read.
- **Skills in Claude Code:** each shed skill's link state (linked, missing, conflict), using the same rules as the vault doctor. A missing link is missing with the fix `shed skills link`. A conflict needs attention and names the path that is in the way.
- **Agent event hooks:** current when merging the wanted hooks into the settings file would change nothing, using the same wanted set and merge that `shed update` uses. If not, the row needs attention and the fix is `shed update`. A file that can't be parsed also needs attention, with the reason. When no tool needs hooks and none are written, the row is set up ("none needed").
- **Dashboard agent:**
  - property list in the permanent location: set up;
  - in the fallback location: attention, with the chown fix;
  - neither: missing, with the fix `shed start`;
  - not a Mac: "not here".

**The tool contract: `setup.py`**
- It lives beside a tool's `tool.py`, found the way `view.py` and `page.py` are. It exposes `sections()`, which takes no arguments and returns a list of sections.
- The module is looked up once per dashboard process, but `sections()` is called on every request.
- A `sections()` that raises becomes one attention row in a section titled after the tool, carrying the error text.
- Cells are plain text: the page escapes everything and shows backticked words as code.

**The vault's contribution** (one `setup.py` in the vault group, beside `vault-status`)
- **Vault section:**
  - Built from `vault-setup`'s dry run: the vault folder, graphify, the `/graphify` skill per agent, the directives per agent, and the Obsidian app.
  - Its states map as follows:
    - already → set up;
    - would → missing (fix `shed vault-setup`);
    - skipped → "not here" for the Obsidian app off a Mac, missing otherwise, with the reason;
    - failed → missing, with the reason.
  - Plus the vault skills per agent from the vault doctor, with that agent's link command, and the docs' agreement with the version registry.
- **Vault projects section:**
  - One row per project folder, combining the existing project listing (notes, repo, versions) with the doctor's wiring check (last export, problems).
  - The state is "wired" when there are no problems; a project with problems needs attention, with the first problem's command as the fix; no hub is missing.
  - Scan progress comes from the project's scan document without taking an inventory: how many map units have a note, the last check's recorded "Complete" result and time, and the commit the notes describe.
- The vault group adds no input or result change, so no vault tool's version changes.

**The route and the page**
- GET `/setup` goes through the same local-only check as tool pages, with a 403 that names the local URL. It is sent with framing refused, like the other local-only pages. There is no POST and no JSON API.
- The nav gets a fixed "Setup" link after Tunnels, marked current on that page.
- Each section is a heading with its note, then a table: name, state pill, the section's detail columns, then fix with a copy button using the dashboard's existing copy script. Attention and missing rows are tinted.
- The state column sits second in every table. The mock-up's projects table had it last; it moves so every table reads the same way.
- The page uses the standard refresh, and its checks are cheap file reads plus three quick `git` calls per vault project (the doctor's wiring check).

**Docs, in the same change**
- `docs/DESIGN.md`: the dashboard section and the new convention.
- The tool guide in `AGENTS.md`: a `setup.py` item next to `view.py` and `page.py`.
- The README: the dashboard section.
- `CHANGELOG.md`: an Added line.
- The tool template stays unchanged, as it carries none of the optional dashboard files.

## Testing Decisions

- A good test checks behaviour from outside: given a machine in a known state, which rows appear, with which state, label and fix. It never checks how a file was parsed or which helper ran.
- **Seam 1, the setup report:** built against a fake machine under a temp folder. Cases:
  - **Home folder:** with and without the agents' home folders.
  - **MCP configs:** a Claude Code user config and a Codex config with complete, missing, wrong-command, leftover and unreadable registrations.
  - **Event hooks:** a settings file whose hooks are current, out of date, or unparseable.
  - **Skills:** linked, missing and conflicting.
  - **PATH:** a folder holding fake `uv`, `cloudflared` and global `shed` executables.
  - **Dashboard agent:** a state folder with and without the fallback property list, and the permanent location present or absent.
  - **Chromium:** a Playwright browsers list with and without its cache folder.
  - **Tool sections:** a tools folder with one tool whose `setup.py` adds a section and one whose `setup.py` raises.
- **Seam 2, GET `/setup` on the test dashboard:** using the existing test server fixture.
  - A local request gets 200, with the Setup nav link marked current, rows, pills, fix commands and the strip's counts.
  - A request through a tunnel header or with another Host gets 403.
  - A tool's section is shown.
- **Seam 3, the vault's sections:** in the vault group, against a temp vault and fake home, patching the doctor's home folder and `vault-setup`'s Mac and app checks as its tests already do. Cases:
  - each dry-run state's mapping;
  - project rows that are wired, have problems, or have no hub;
  - scan progress read from a scan document;
  - a project with none.
- **Prior art:**
  - the dashboard's tool-page and tunnel local-only tests;
  - the event-hook merge tests for `shed update`;
  - the `vault-setup` and `vault-status` tool tests with their temp vault and fake home.
- The full gate passes before staging: `uv run pytest`, `uv run pyright`, `uv run ruff check .` and `uv run ruff format --check .`.

## Out of Scope

- Per-row fix buttons, or anything that installs, links or registers from the dashboard process itself. (One setup button that opens Terminal was added afterwards; see the addendum.)
- A CLI command, MCP tool or JSON API for the same report. `shed update --dry-run` and the vault tools stay the command-line route.
- Sections from the optional groups, such as a saved SLS sign-in, a Lark sign-in, the Lark send list or saved browser sessions. The contract allows them later.
- Whether the running dashboard has the latest code (the `shed start` after an update).
- Whether the repo venv is in sync with the lock file, dependency versions, and network reachability.
- Collapsing passing rows so only problems show.

## Further Notes

- On this machine today the page would show 21 of 22 checks passing. The exception is the dashboard agent, which needs attention because it runs from the fallback location (the mock-up shows this).
- The dashboard's launchd PATH is `~/.local/bin`, Homebrew's and the system folders. That is why the checks prefer files over commands, and why graphify, uv and cloudflared are still found by lookup.
- The page changes the dashboard module, which already mixes another session's staged agent-watch work, so Vince stages that file by hand.

## Addendum, 2026-12-07: one setup button

Vince asked for a one-button setup, and chose Terminal over a background run.
- **The button:** "Set up this machine" on the Setup tab posts to `/setup/run`. That route takes the same local-only check as a tool page's save, `Origin` included.
- **What a click does:** it writes `setup.command` into the state folder and opens it in Terminal. The script:
  1. installs uv if it is missing (Homebrew, else the runbook's install script);
  2. runs `uv run shed update`;
  3. runs `sudo chown` on `~/Library/LaunchAgents` only when that folder is not writable (Terminal asks for the password);
  4. runs `shed start`.
- **The answer:** the tab shows "Opened Terminal to set up this machine. When it says Done, reload this page." once.
- **Off a Mac:** the button says to run `uv run shed update` and `shed start` in the tool-shed folder instead.
- **Why Terminal:** the user's shell finds `claude` and `codex` for the MCP registrations, can ask for the sudo password, and can restart the dashboard. The dashboard's own process can do none of these.
- **Not covered:** per-project vault problems still need `/obsidian-setup` (or the command in their row) in each repo.
- **Tests:**
  - `tests/test_setup_button.py` runs the script against fake `uv`, `brew` and `sudo` commands, and checks how the button writes and opens it;
  - `tests/test_setup_report.py` covers the button on the page, the redirect with its one-time notice, and the refusals (no `Origin`, another site, through a tunnel).
