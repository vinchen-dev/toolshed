# Optional features: every tool group is optional per machine, grouped by feature

Status: approved by Vince on 2026-12-07. Covers the scope, the ten feature folders, choosing per machine, the starter set, the five test seams, and the Setup tab's switches and uninstall pop-up (mock-up: https://claude.ai/artifact/Gyb7jaK9UGV5Q5yggyq3kg). Triage: ready-for-agent. No issue tracker is configured for this repo, so this file is the spec.

## Problem Statement

Vince wants every tool to be optional, so that each machine carries only the features it uses. Today that isn't possible:
- **`core` can't be turned off.** Its seven tools, the thirteen vault tools and the Agents page are registered, linked and set up on every machine. Each `shed update` also runs the vault's setup step, which installs graphify and the Obsidian app.
- **The other groups can be dropped only by deleting their folders.** In a git clone, the deleted folders show up as deletions in `git status`, and a pull that touches them is refused. So in practice every machine keeps everything: the home machine registers the SN, Lark and autorunner MCP servers and links the work skills, like the work machine does.
- **Nothing can be undone.** No command removes what a group set up (its MCP registrations, skill links, event hooks, scheduled jobs). Retiring one means editing two agent configs and a skills folder by hand.
- **The groups mix theme and company.** `core` holds git, HTTP, log reading, the Agents page and the whole vault. `SN` holds the SLS tools, Meegle and `deployed-version` side by side. `agent` holds Claude Code transcripts next to the graphify graph. "Only Lark" or "no vault" doesn't map onto any folder.

## Solution

**Features.** The 46 tools and their skills are regrouped into ten flat **features**, one top-level folder each:

| Feature | Tools | Needs | On by default |
|---|---|---|---|
| git | git-context, branch-diff, version-stamp | | yes |
| dev | api-call, log-watch, npm-deps-check | | yes |
| database | mongo-query, mongo-index-diff, redis-get | | yes |
| research | browser-fetch, product-search, social-search | | yes |
| vault | the 13 vault tools, graph-query | | yes |
| agents | agent-watch, session-stats, transcript-digest | | yes |
| sls | sls-login, sls-logs, sls-csv, error-trace, deployed-version | | no |
| lark | the 9 lark tools | sls | no |
| meegle | meegle-search, meegle-item | | no |
| autorunner | bdo-incidents | sls | no |

Skills move with their feature:
- agent-status → agents;
- the six obsidian skills → vault;
- product-research and social-research → research;
- sn-investigate → sls;
- bdo-incident-report → autorunner.

**Choosing per machine.** Each machine keeps the list of features it has switched on in `~/.config/shed`. Nothing in the clone is deleted, and no feature is special.
- A machine that hasn't chosen gets the **starter set**: git, dev, database, research, vault and agents.
- Switching on a feature that needs another (lark or autorunner) brings sls along.

**A switch disables or enables a feature at once.** There is nothing to save. A feature that is switched off:
- is left out of `shed list`, and `shed <tool>` refuses its tools, saying how to switch the feature back on;
- has its scheduled jobs skipped, and its dashboard pages and Setup sections hidden;
- has its MCP server, if registered, offer no tools;
- has no update step run by `shed update`.

What it installed stays (MCP registrations, skill links, event hooks, scheduled jobs), so switching it back on brings everything back at once. A feature that was never set up needs "Set up this machine" (or `shed update`) after it is switched on, because only a run in Terminal can register it with Claude Code and Codex.

**Uninstall.** When a feature that has something installed is switched off on the Setup tab, a pop-up offers to uninstall it too:
- It lists what is there: its MCP server in Claude Code and Codex and its skill links (both ticked), its event hooks (ticked), and its scheduled jobs (not ticked; run history always stays).
- **Keep it installed** closes the pop-up. **Uninstall in Terminal** opens Terminal on `shed features uninstall <feature>`, the same command the terminal offers, which removes the ticked pieces.

**Seeing and changing the choice.**
- `shed features` lists every feature and its state.
- `shed features on <name>…`, `shed features off <name>…` and `shed features uninstall <name>…` change it.
- The Setup tab shows the same list, with a switch per feature. The existing "Set up this machine" button registers what is switched on with Claude Code and Codex.

**MCP servers.** Each feature is served by its own server, `tool-shed-<feature>`. `shed update` registers the features that are on. It removes registrations only for groups that no longer exist: the retired `tool-shed`, `tool-shed-sn` and `tool-shed-agent`, and registrations still pointing at an old group path.

## User Stories

Grouping
1. As Vince, I want tools grouped by what they are for (git, dev, database, research, vault, agents, sls, lark, meegle, autorunner), so that switching a feature on or off matches how I think about them.
2. As Vince, I want each feature in one flat folder, holding its tools, with its skills in the matching skills folder, so that I can see everything a feature brings in one place.
3. As Vince, I want graph-query in vault, so that the graphify graph sits with the vault setup that builds it.
4. As Vince, I want sn-investigate in sls and bdo-incident-report in autorunner, so that each skill arrives with the tools it calls.
5. As Vince, I want each feature to say in one line what it is for, so that I can decide whether I want it on.

Choosing
6. As Vince, I want to choose per machine which features are on, so that the home machine doesn't carry the work tools.
7. As Vince, I want a machine that hasn't chosen to start with git, dev, database, research, vault and agents, so that a fresh clone is useful without a choice.
8. As Vince, I want sls, lark, meegle and autorunner off until I switch them on, so that the work features appear only on the work machine.
9. As Vince, I want `shed features` to list every feature with its state ("on", "on, needed by lark", "off", or "off, still installed"), its tool count and its description, so that I can see the choice in a terminal.
10. As Vince, I want `shed features` to say when no choice has been saved and the starter set applies, so that I know where the current state comes from.
11. As Vince, I want `shed features on lark` to switch lark on and bring sls along, so that a feature never runs without what it needs.
12. As Vince, I want to switch several features on or off in one command, for example `shed features on sls lark meegle autorunner`, so that setting up a machine is one line.
13. As Vince, I want `shed features off sls` refused while lark is on, with the message naming lark, so that I can't break a feature by switching off what it needs.
14. As Vince, I want `shed features off lark` to switch sls off too when I never chose sls myself and nothing else needs it, so that a feature's needs leave with it.
15. As Vince, I want an unknown feature name refused with the list of features, so that a typo doesn't silently do nothing.
16. As Vince, I want `shed features on` to tell me when a feature still has to be registered with Claude Code and Codex (`shed update`, then `shed start`), and `shed features off` to tell me what stays installed and how to uninstall it, so that I know what each change left to do.
17. As Vince, I want my choice kept in one small file in `~/.config/shed`, next to the cron and Lark settings, so that it survives pulls and I can read it.
18. As Vince, I want a name in that file that no longer matches a feature (one renamed or removed) reported, not treated as an error, so that a pull never breaks the shed.
19. As Vince, I want a features file that can't be read reported everywhere it is used, and `shed update` and `shed features on|off|uninstall` refused until it is fixed, so that a typo in the file never acts on the wrong features.

Switched off
20. As Vince, I want switching a feature off to take effect at once, with nothing to save and nothing to run, so that disabling a feature is one flip.
21. As Vince, I want a switched-off feature's tools left out of `shed list` and `shed list --json`, so that agents never discover tools I switched off.
22. As Vince, I want `shed <tool>` for a tool in a switched-off feature refused with "<tool> is in the <feature> feature, which is off on this machine. Switch it on with `shed features on <feature>`.", so that I know exactly how to get it back.
23. As Vince, I want a switched-off feature's MCP server, if still registered, to start and offer no tools, so that Claude Code and Codex don't show a failed server while the feature is off.
24. As Vince, I want a scheduled job whose tool is in a switched-off feature skipped, without a failed run recorded, so that switching a feature off never fills the run history with failures.
25. As Vince, I want `shed cron` and the dashboard's Jobs page to show such a job as off, with the command that switches its feature on, so that I can see why it isn't running.
26. As Vince, I want forcing such a job to run, from the CLI, the dashboard or the job tools over MCP, refused with the same message as running the tool, so that off means off everywhere.
27. As Vince, I want a switched-off feature's dashboard pages (like the Agents page and the Lark sending page) gone from the nav, and their addresses saying the feature is off, so that the dashboard shows only what this machine uses.
28. As Vince, I want the Tools page to list only the features that are on, each with its MCP server name, and point to the Setup tab for the others, so that it describes this machine.
29. As Vince, I want `shed update` to skip the update step of a switched-off feature's tools, so that the vault's setup (graphify, Obsidian, the global directives) runs only where vault is on.
30. As Vince, I want what a feature installed to stay while it is switched off, so that switching it back on brings everything back at once, without a setup run.

Applying the choice
31. As Vince, I want `shed update` to register one MCP server per feature that is on, named `tool-shed-<feature>`, plus `tool-shed-jobs`, so that each feature can be registered with the agents separately.
32. As Vince, I want `shed update` to remove the registrations of groups that no longer exist (the retired `tool-shed`, `tool-shed-sn` and `tool-shed-agent`, and any still pointing at an old group path), in Claude Code and Codex, so that I never clean up by hand after the move.
33. As Vince, I want `shed update` to leave a switched-off feature's registrations, skill links and event hooks as they are, so that only an uninstall I asked for removes them.
34. As Vince, I want `shed update` to leave alone every MCP server, skill and hook that isn't the shed's, so that my other servers and skills are safe.
35. As Vince, I want `shed update` to link the skills and install the event hooks only of features that are on, so that a switched-off feature never gets set up by an update.
36. As Vince, I want `shed update --dry-run` to list the registrations it would remove, so that I can check before it changes anything.

Uninstalling
37. As Vince, I want a pop-up when I switch off a feature that has something installed, offering to uninstall it too, so that I decide right there whether it was a pause or a removal.
38. As Vince, I want no pop-up for a feature with nothing installed, so that switching off a feature I never set up is a single flip.
39. As Vince, I want the pop-up to list only what is actually there (the MCP server and which agents have it, each skill, the event hooks, each scheduled job), so that I see exactly what would go.
40. As Vince, I want the MCP server, skills and event hooks ticked and scheduled jobs unticked by default, so that the usual uninstall keeps my job settings unless I choose otherwise.
41. As Vince, I want "Keep it installed" to close the pop-up and leave the feature switched off, so that pausing a feature costs nothing.
42. As Vince, I want "Uninstall in Terminal" to open Terminal on the same command the terminal offers, so that the removal runs where `claude` and `codex` are found, like the setup button.
43. As Vince, I want `shed features uninstall <name>…` to switch the feature off if it is on (with the same needs check), then remove its MCP registrations, skill links and event hooks, so that I can uninstall from a terminal.
44. As Vince, I want `--remove mcp|skills|hooks|jobs` on that command to choose what goes, with jobs only when I ask, so that the pop-up's ticks map onto the command.
45. As Vince, I want an uninstalled job removed from the cron file with the rest of the file, comments included, left as I wrote it, and its run history kept, so that an uninstall never damages my settings.
46. As Vince, I want uninstall never to touch a feature's own data (the vault notes folder, sign-ins, the Lark send list, credentials, run history), so that removing a feature never loses work.
47. As Vince, I want the uninstall to report each piece it removed and any it couldn't, and exit with failure when one failed, so that I know it is clean.

The Setup tab
48. As Vince, I want a Features section on the Setup tab with a switch per feature, its state, its description, what it needs or what needs it, and its tool count, so that I can see and change this machine's choice on the page.
49. As Vince, I want a flip to take effect when I make it, with no save button, so that the page behaves like a switchboard.
50. As Vince, I want a feature that another switched-on feature needs shown on, its switch locked, with "needed by <feature>", so that the page can't make a choice the CLI would refuse.
51. As Vince, I want a feature I just switched on, but which isn't registered with the agents yet, to say "Claude Code and Codex get it at Set up this machine", so that I know the button is still needed.
52. As Vince, I want a switched-off feature that is still installed to say so, with the uninstall command, so that a paused feature is told apart from one I never set up.
53. As Vince, I want a switched-off feature shown with the "off" pill and not counted as missing, so that the status strip still says "Everything is set up" when I switched things off on purpose.
54. As Vince, I want flipping a switch and uninstalling to work only from this machine, under the same check as a tool page's save, so that no other site or tunnel can change what my machine runs.
55. As Vince, I want sections that tools add to the Setup tab (like the vault's) shown only when their feature is on, so that the page doesn't report on features I don't use.
56. As Vince, I want the MCP rows to expect exactly the servers of the features that are on, mention registrations of switched-off features without counting them as problems, and flag registrations of retired groups as needing attention with `shed update` as the fix, so that only real leftovers stand out.
57. As Vince, I want a features file that can't be read, or that names an unknown feature, shown as a row needing attention with what is wrong, so that I find the problem on the page.

Developing tools
58. As Vince, I want `shed new <feature>/<name>` to scaffold a tool inside an existing feature, and refuse with the list of features when the feature doesn't exist or none is given, so that every tool belongs to a feature.
59. As Vince, I want the shed to refuse to load a tool that sits outside a feature folder or one level too deep, naming the folder, as it does today for duplicate names, so that the layout can't drift.
60. As Vince, I want a test that fails when a tool loads a tool from a feature that is neither its own nor one its feature needs, so that a feature never breaks on a machine where the other feature is off.
61. As Vince, I want a test that fails when a tools or skills folder at the top level is not a feature with a valid description, so that every feature can be listed and switched on.
62. As Vince, I want the test suite to give the same result whatever features this machine has on, so that switching features off never fails a test.
63. As an agent working in this repo, I want the agent rules and the design record to describe features, the starter set, the needs rule and uninstall, so that a new tool lands in the right place.

Moving this machine
64. As Vince, I want the move to keep every tool's name, inputs and results unchanged, so that scheduled jobs, skills and my habits keep working.
65. As Vince, I want to switch on sls, lark, meegle and autorunner on this Mac in one command before the first `shed update` after the change, so that the bdo-session job and the work servers carry on without a gap.

## Implementation Decisions

Features and their folders
- **What a feature is.** A top-level folder of the tools tree that holds a small TOML manifest:
  - a title and a one-line description;
  - whether it is in the starter set;
  - the features it needs.

  Its tools sit directly inside it, one level deep. Its skills sit in the skills folder of the same name, also one level deep. The skills folder has no manifest of its own.
- **Layout problems.** These raise an error naming the folder, like today's duplicate-name error:
  - a `tool.py` directly in the tools tree or nested deeper than a feature's folder;
  - a top-level tools folder with tools but no manifest.

  Tool names stay unique across the whole tree.
- **The mapping.** It is the table in the Solution. Starter: git, dev, database, research, vault, agents. Needs: lark needs sls, because lark-inbox reads error-trace's rule; autorunner needs sls, because bdo-incidents runs sls-logs. The one-line descriptions start from the wording in the mock-up.
- **The import rule.** A tool loads only tools in its own feature or in a feature its manifest needs. It replaces "a tool imports only tools in its own group tree" and "the host depends on core only".
- **The host names no feature.** The starter set and the needs live in the manifests. Feature order everywhere (Tools page, Setup sections, `shed mcp groups`) is alphabetical by feature name; the "core first" rule goes away.
- **Words.** "Group" stays the word in the CLI and in JSON (the `--group` flags, `shed mcp groups`, the `group` field in `shed list --json`), and each feature is a group. Changing those names would break every existing registration and agent prompt for no gain. The glossary gains a **Feature** entry that says so; its "Group" entry already means a Lark chat.

The features module (new, deep)
- **One module answers "which features are on" and "what is installed".** It reads the manifests and this machine's features list. For each feature it returns:
  - its name, title, description, starter flag, needs and tools;
  - its state: on (chosen), on (starter default, no list saved), on (needed by named features), or off.

  It also returns the problems it found: an unreadable list, unknown names in it.
- **Changing the list.** The module switches features on and off by writing the list. Everything else asks it; nothing else reads the list or the manifests.
- **The list.** It lives in `~/.config/shed/features.toml`, overridable through `SHED_FEATURES_FILE` (as `SHED_CRON_FILE` does for the cron file), and holds the names Vince chose.
  - No file means the starter set.
  - A file means exactly the chosen names, plus what they need.
  - The first change writes the starter set plus or minus the change, so from then on the machine has an explicit choice. A feature added to the clone later is off on a machine that has chosen, until it is switched on; the Setup tab shows it as off.
- **Switching on.** It adds the names; their needs come on as needed, not as chosen. An unknown name is a usage error (exit 2) that lists the features.
- **Switching off.** It removes the names. It refuses with "sls is needed by lark, which is on. Switch lark off first, or both at once: `shed features off lark sls`." when a feature still needed by one that stays on would go off. Several names are applied together, so `off lark sls` works. A needed feature that was never chosen goes off with the last feature that needs it, and the output says so.
- **Unknown names in the list.** They are ignored for what is on, and reported by `shed features` and on the Setup tab. `shed features off <name>` removes one.
- **A list that can't be read.** It is reported by `shed features` and on the Setup tab. While it is broken:
  - listing, running, serving, the scheduler and the dashboard fall back to the starter set;
  - `shed update` and `shed features on|off|uninstall` refuse, naming the file and the problem, so a broken file is never overwritten or acted on.
- **What a feature has installed.** These pieces count, read the same way the Setup tab already reads them (files, not the agents' commands):
  - **MCP registration:** the shed registration of its server in each agent, Claude Code's user config and Codex's config.
  - **Skill links:** the links the shed owns (symlinks into the shed's skills folder) for each of its skills in Claude Code's skills folder.
  - **Event hooks:** the hooks the shed wrote for its tools in Claude Code's settings.
  - **Scheduled jobs:** the jobs for its tools in the cron file.

  A feature with none of these has nothing installed.

Where off applies, and where it doesn't
- **Surfaces that apply it:**
  - `shed list`, `shed help <tool>` and `shed <tool>`;
  - `shed mcp` (with or without `--group`) and `shed mcp groups`;
  - the scheduler, `shed cron` and the job tools over MCP;
  - the dashboard: nav, view and page routes, the Tools page, the Setup tab, and the agent event endpoint;
  - `shed update`'s registrations, skill links, event hooks and update steps.
- **Places that don't:** a tool loading another tool by name (lark-inbox loading error-trace keeps working because sls comes on with lark), and the tests, which load every tool in the clone.
- **Refusal wording.** Running, helping or forcing a tool in a switched-off feature is a usage error (exit 2): "<tool> is in the <feature> feature, which is off on this machine. Switch it on with `shed features on <feature>`."
- **Serving a switched-off feature.** `shed mcp --group <off feature>` starts and offers no tools, so a registration kept while the feature is off never shows as a failed server. `shed mcp` without `--group` serves only the features that are on, plus jobs. `shed mcp groups` lists every feature and marks the ones that are off.
- **The event endpoint.** It treats a tool in a switched-off feature as it treats a tool with no scheduled job today.
- **Skills of a switched-off feature** stay linked until uninstalled. A skill that calls a switched-off tool gets the refusal above, which names the switch.

`shed features` (new CLI command)
- **`shed features`** prints one line per feature: name, state, tool count and description. The state is "on", "on, needed by <feature>", "off" or "off, still installed". When no list is saved, the first line says the starter set applies. Problems with the list follow the table.
- **`shed features on <name>…` and `shed features off <name>…`** print the resulting on and off sets.
  - After `on`, for any feature not registered with an agent that is present: "Run `shed update` so Claude Code and Codex pick this up, then `shed start`."
  - After `off`, for any feature with something installed: "<feature> is still installed (<pieces>). `shed features uninstall <feature>` removes it."

  They don't run `shed update` themselves.
- **`shed features uninstall <name>… [--remove mcp|skills|hooks|jobs]…`** switches each named feature off if it is on (with the same needs refusal), then removes the pieces named by `--remove`. Without `--remove`, it removes `mcp`, `skills` and `hooks`; `jobs` goes only when named.
  - **MCP:** each agent CLI present removes the feature's registration, with the same remove command `shed update` uses. A missing agent CLI is reported and skipped, as in `shed update`.
  - **Skills:** removes only the links the shed owns for the feature's skills; anything else at those paths stays.
  - **Hooks:** rewrites Claude Code's settings without the shed's hooks for the feature's tools, every other hook and key kept, with the same backup and atomic write as `shed update`.
  - **Jobs:** removes each job's table from the cron file as text, so the rest of the file, comments included, stays as written. Run history is kept.

  It prints one line per piece (removed, not there, or failed with the reason) and exits 1 when any piece failed. It never removes a feature's own data or anything a feature's own setup step installed: the vault notes folder, graphify, the Obsidian app, the global directives, sign-ins, the Lark send list, credentials, run history.

MCP registrations and `shed update`
- **Server names.** Each feature's server is `tool-shed-<feature>`, and the job tools stay `tool-shed-jobs`. The bare `tool-shed` name is retired, and server names need no clash logic, since features are flat and unique. The registered command stays `shed mcp --group <feature>`.
- **What it registers.** The servers of the features that are on, plus jobs, in each agent CLI present, as today.
- **What it removes.** It reads the registrations each agent has, as the Setup tab does. It removes every registration named `tool-shed` or `tool-shed-<anything>` that runs `shed mcp` with a `--group` that is neither a feature in the clone nor `jobs`. That covers `tool-shed` (`core`), `tool-shed-sn` (`SN`), `tool-shed-agent` (`agent`), and registrations of a name that stays (like `tool-shed-lark`) but still points at an old path (`SN/lark`), which are re-added with the new path when the feature is on. Registrations that aren't the shed's are never touched, and neither are switched-off features' registrations. A dry run lists the removals.
- **Skills.** It links the skills of features that are on, as today, and leaves every other link alone, switched-off features' included.
- **Event hooks.** Hooks come from scheduled jobs whose tool's feature is on. The shed's hooks already present for a switched-off feature's tools are kept, so an update never uninstalls them.
- **Update steps.** It runs a tool's update step only when its feature is on.
- **A broken list.** It refuses before running any step.
- **Not filtered by feature.** `uv sync`, the global reinstall, Chromium and cloudflared stay as they are; see Out of Scope.

The scheduler
- **A job whose tool's feature is off** is not run and gets no run record. `shed cron` and the Jobs page show it as off, with `shed features on <feature>` as the fix.
- **Forcing it** (`shed cron run`, the dashboard's Run now, `job-run` over MCP) gets the refusal above.
- **A job whose tool doesn't exist** behaves as it does today.

The dashboard
- **Nav and pages.** The nav drops the views and pages of tools in switched-off features. Their `/view/<job>` and `/page/<tool>` addresses answer 404 with a page saying the feature is off and giving the command.
- **Tools page.** It lists the features that are on, one section each, headed by the feature name, its server and its tool count, with a line pointing to the Setup tab for the features that are off.
- **The Setup tab's Features section** comes right after the status strip, as in the mock-up, under the existing "Set up this machine" button. Its note now says the button runs `uv run shed update`, the one sudo step if needed, then `shed start`, "so Claude Code and Codex pick up the switches below". The section has one row per feature:
  - **a switch:** on or off, locked on with "needed by <feature>" when a switched-on feature needs it;
  - **state:** "on" (ok pill) or "off" (off pill, the existing absent state, which never counts as missing). An "on" feature not yet registered with an agent that is present adds the hint "Claude Code and Codex get it at Set up this machine". An "off" feature with something installed adds "still installed: <pieces>" and `shed features uninstall <name>`;
  - **tools:** the tool count;
  - **what it is for:** the description;
  - **needs:** the features it needs;
  - **fix:** `shed features on <name>` for an off feature.

  A list that can't be read, and unknown names in it, each add a row needing attention.
- **Flipping a switch.** Each switch is its own submit control (a button styled as a switch, so it works without script). It posts the feature and the new state to a new local-only route, under the same check as a tool page's save, then redirects back to `/setup`.
  - The change goes through the features module; a refusal or an unknown name comes back as a notice on the page.
  - Switching off a feature that has something installed redirects to the Setup tab with the uninstall pop-up open for it.
- **The uninstall pop-up** is drawn as in the mock-up: a title "<feature> is off. Uninstall it too?", a line saying what stopped and that switching it back on brings everything back, and one box per piece present:
  - the MCP server, naming the agents that have it;
  - each skill;
  - the event hooks;
  - each scheduled job.

  The MCP server, skills and hooks are ticked; jobs are not. "Keep it installed" is a link back to `/setup`. "Uninstall in Terminal" posts the ticked pieces to a second new local-only route. That route writes an uninstall script beside the setup button's, with `shed features uninstall <feature>` and one `--remove` per ticked piece, opens it in Terminal the way the setup button does, and comes back with the notice "Opened Terminal to uninstall <feature>. When it says Done, reload this page." A post naming an unknown feature or piece is refused with a notice and opens nothing.
- **Other Setup sections:**
  - sections added by tools (`setup.py`) appear only for tools in features that are on;
  - the MCP rows expect exactly the servers of features that are on, plus jobs. Registrations of switched-off features are named in the detail ("also registered, switched off: …") and are not problems. Registrations of groups that no longer exist are flagged as attention, fixed by `shed update`;
  - the skills row expects the links of features that are on; links of switched-off features are named in the detail, not counted.

Scaffolding
- **`shed new <feature>/<name>`** requires an existing feature. With no feature, an unknown feature or a deeper path, it refuses with the list of features. A new feature is made by hand: a folder and its manifest.
- **The tool template doesn't change.** A feature is a folder property, not a tool property. The design record notes this, since changing a convention normally updates the template too.

The move
- Every tool and skill folder moves with history kept (`git mv`). The group-level files move with their feature: the vault's shared test conftest. Tool code that names its old group path changes with it: the vault doctor's skill group, the vault tests' path and server-name checks, and an error message that names the old path.
- No tool's inputs or results change, so no tool version is bumped.
- **CHANGELOG:**
  - a Changed entry, marked breaking, for the MCP server names;
  - an Added entry for `shed features` (with `uninstall`) and the Setup tab's switches and pop-up;
  - a Changed entry for the regrouping.
- **The design record** gets a new section with the reasons and the rejected alternatives:
  - deleting folders (refused pulls, deletions in `git status`);
  - keeping the work features under an SN parent folder;
  - keeping `core` as a required group;
  - a switch that uninstalls (switching back on would need a setup run every time);
  - removing a switched-off feature's registrations in `shed update` (it would uninstall what Vince only paused).

  It also reverses the earlier rejection of a per-device list, because "leave it unregistered or delete the folder" didn't make features optional in practice. The design record's group sections, the agent rules, the README, the glossary and the setup guide are updated in the same change.

## Testing Decisions

- **What a good test is here.** It sets up a features list, a tools tree and fake agent configs, then checks what a user or agent sees: commands' output and exit codes, the update's planned steps, the files an uninstall leaves, the pages' HTML. It never checks how the module stores things. Expected values are literal feature names and messages from this spec.
- **Isolation.** Every test pins the features list through `SHED_FEATURES_FILE`, pointing at a temp path; an autouse fixture does it for the host tests. The suite then gives the same result whatever this machine has chosen. Host tests may keep using real tools from the clone (for example git-context), since the clone always holds every feature.
- **Seam 1, the features module (new).** Fake trees with manifests, a temp list and fake agent configs. Covers:
  - the starter default when no list exists;
  - needs coming on with the feature that needs them;
  - refusing to switch off a needed feature, and `off lark sls` together;
  - a needed-only feature going off with the last feature that needs it;
  - unknown names on the command line (refused) and in the file (reported, ignored);
  - a broken file;
  - the first change writing an explicit list;
  - what counts as installed, from each of the four pieces, and nothing installed.

  Prior art: the cron file tests and the update's settings tests.
- **Seam 2, the CLI (existing: the CLI and MCP tests, run in a subprocess).** Covers:
  - `shed features`, `on` and `off`, with their output, hints and exit codes;
  - `shed features uninstall` with and without `--remove`: registrations removed through fake agent CLIs, the shed's links and hooks removed with others kept, a job's table removed with the cron file's comments kept, an on feature switched off first, the needs refusal, and a failed piece giving exit 1;
  - `shed list` and `--json` leaving out a switched-off feature;
  - `shed <tool>` and `shed help <tool>` refusing it with the message;
  - `shed mcp --group <off feature>` offering no tools, and `shed mcp groups` marking it;
  - `shed new` refusing without a feature.
- **Seam 3, `shed update --dry-run` (existing update tests with fake agents).** Covers:
  - registrations for on features plus jobs only;
  - removal of registrations of groups that no longer exist (retired names and old paths), while switched-off features' registrations and other servers stay;
  - links only for on features' skills, with switched-off features' links kept;
  - event hooks from on features, with a switched-off feature's existing hooks kept;
  - update steps only from on features;
  - refusal on a broken list.
- **Seam 4, dashboard routes (existing: the Setup report and dashboard route tests, with a test dashboard).** Covers:
  - the Features section's switches, pills and hints, with the strip not counting off features;
  - flipping a switch: local-only, an unknown name refused, a locked needed feature, the change taking effect on the next page;
  - the pop-up: shown only for a feature with something installed, listing only the pieces present with the default ticks;
  - the uninstall route: local-only, the script's command matching the ticks, unknown pieces refused, Terminal opening through the patched seam;
  - Setup sections from tools in off features hidden;
  - MCP and skills rows: switched-off registrations named but not counted, retired ones flagged;
  - the Tools page and nav for off features, and a view or page address of an off feature;
  - a scheduled job of an off feature shown as off and not run, with Run now refused.
- **Seam 5, the tree check (new, over the real tree).** Every top-level tools and skills folder is a feature with a valid manifest, and every skills folder matches a tools feature. Every name a tool passes to the registry's loaders resolves to a tool in its own feature or in one its manifest needs. Prior art: the CLI test that lists every tool from the real tree.
- **The move.** Every existing tool test passes from its new folder.

## Out of Scope

- **Switching single tools on or off.** The feature is the unit for now, as Vince said ("for now group them by feature").
- **Uninstalling what a feature's own setup step installed:** the vault's graphify, Obsidian app, global directives and Codex skill links, plus sign-ins, the Lark send list and credentials. They may be offered as unticked boxes later. The vault notes folder is never offered.
- **Installing dependencies per feature.** One `pyproject.toml` and `uv sync` still install every Python dependency, and Chromium is still installed whenever Playwright is.
- **The host's own features.** The dashboard, the scheduler, the Tunnels page and the job tools are always present.
- **Carrying over this Mac's old registrations into the list automatically.** Vince switches the work features on once (see Further Notes).
- **Renaming the `--group` flags, the `group` field or `shed mcp groups`.**
- **Feature folders inside feature folders.**
- **Moving the transcript reader out of the shared library.** agent-watch and session-stats are now in the same feature, but moving it is a separate tidy-up.

## Further Notes

- **Order on this Mac.** The bdo-session job (bdo-incidents, now autorunner) and the agents job (agent-watch) are scheduled here. Before the first `shed update` after the change, run `shed features on sls lark meegle autorunner`, then `shed update` and `shed start`, or switch them on on the Setup tab and press the button. Otherwise the starter set applies, the bdo-session job pauses, and `shed update` removes the old `tool-shed-sn`, `tool-shed-lark` and `tool-shed-autorunner` registrations, since they point at old group paths.
- **Permission rules.** Claude Code permission rules that name the old servers (`mcp__tool-shed__…`, `mcp__tool-shed-sn__…`, `mcp__tool-shed-agent__…`) need the new names. The plan checks the user's Claude Code settings and lists any to change; the shed doesn't edit them.
- **Starting point.** The build should start from a clean tree, after the currently staged work (the Setup tab, the setup button, the Lark inbox) is committed. The move is then a reviewable commit of renames.
- **Vault notes.** The tool-shed notes name the old folder paths. After the move is committed, run `shed vault-scan` so the notes follow, and `shed vault-check` to confirm.

## Decisions during build

- 2026-12-07: The uninstall pop-up shows one box per kind of piece, not one per piece. Question: the pop-up was to list each skill and each job separately, but `shed features uninstall --remove` works per kind (`mcp`, `skills`, `hooks`, `jobs`), so a single skill could not be kept. Answer (Vince): one box per kind. The skills box and the jobs box name every skill and job they cover.
- 2026-12-07: The agent rules are updated in this build. Question: AGENTS.md and docs/standards.md still described the old groups, and the build process leaves those two files to dev-init. Answer (Vince): edit them in this build's fix round.
