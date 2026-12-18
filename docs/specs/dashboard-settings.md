# Dashboard settings: one Settings page in the sidebar holding this machine's setup, the features, the job schedules, the theme and every tool's settings

Status: draft for Vince's review, written on 2026-12-18. On 2026-12-18 Vince asked: "create a settings and all setup and config related will be there". Test seams agreed the same day: the running dashboard (browser and `/api/ui`) for the page, plus each tool's settings tested directly beside the tool.

## Problem Statement

What this machine is set up with, and what each tool is told to do, is spread over the dashboard:

- **The Setup tab** holds what is installed and wired, the feature switches and the uninstall pop-up.
- **Lark messages** carries the send list as one of its tabs, next to the tracked list.
- **The Tracked tab** ends with the daily list's hours and days.
- **Meegle to-do** ends with its alert and reminder switches, its times, the weekly report's setting and the spaces it watches.
- **The job schedules** are shown one job at a time on each job's page.
- **The theme** is a button at the foot of the sidebar.

To change a setting, the owner has to remember which page it sits on, and on the tool pages the settings sit below working content (the tracked list, the to-do), so they are easy to miss and easy to confuse with that content. There is no one place that answers "how is this set up, and where do I change it?".

## Solution

The sidebar gets one **Settings** entry. It opens a Settings page with a tab for each kind of setting:

- **This machine**: everything the Setup tab shows today, with its "Set up this machine" button and its legend.
- **Features**: the feature switches and the uninstall pop-up.
- **One tab per feature whose tools have settings**, today **Lark** (the send list, the daily list's hours and days) and **Meegle** (alerts and reminder, times, the weekly report's setting, the spaces).
- **Jobs**: every scheduled job's tool, interval, arguments and state, and the file to change them in.
- **Appearance**: the theme as three plain choices.

The Setup entry leaves the sidebar, and its old address opens This machine. The tool pages keep only their working content (the tracked list, the to-do, the weekly report) and say in one line where their settings went. A tool that gains settings later appears under its feature's tab without any change to the dashboard itself.

## User Stories

### Finding settings

1. As the owner, I want one Settings entry in the sidebar, so that every setting has one home I don't have to remember.
2. As the owner, I want the Settings entry to show as the current page on every Settings tab, so that I know where I am.
3. As the owner, I want the Setup entry gone from the sidebar, so that setup and settings are not two places.
4. As the owner, I want the old `/setup` address to open Settings › This machine, so that bookmarks, links in notes and agents' instructions keep working.
5. As the owner, I want `/setup?uninstall=<feature>` to open Settings › Features with that feature's uninstall pop-up, so that the old link from a switch still works.
6. As the owner, I want each tab to have its own address, so that I can bookmark a tab and back and forward move between tabs.
7. As the owner, I want `/settings` to open This machine, so that the first thing I see is whether the machine is set up right.
8. As the owner, I want the status box on every Settings tab to show the setup headline the Setup tab shows today ("all N checks pass" or what needs attention), so that a problem is never hidden behind another tab.
9. As the owner, I want the tabs to stay usable at phone width, wrapping or scrolling sideways rather than overflowing the page, so that I can change a setting from a phone.

### This machine

10. As the owner, I want This machine to show every row the Setup tab shows today (the shed's own rows and each tool's setup rows), each problem with the command that fixes it and a copy button, so that nothing about setup is lost in the move.
11. As the owner, I want the "Set up this machine" button on This machine, doing what it does today, so that the one-press setup is still where the setup is.
12. As the owner, I want the legend of the setup states on This machine, so that I can still read ok, attention, missing and absent.
13. As the owner, I want a tool's setup section that fails to load to show as one failed row, as today, so that one broken tool does not hide the rest.

### Features

14. As the owner, I want the feature switches on the Features tab, each with its tools, its needs and its fix, so that switching a feature on or off is a setting like the rest.
15. As the owner, I want switching a feature off to offer the uninstall pop-up on the Features tab, keeping its ticked boxes through a refresh and blocking the build reload while it is open, so that the uninstall flow behaves as it does today.
16. As the owner, I want a feature that another switched-on feature needs to stay locked on, as today, so that I cannot break a feature by accident.
17. As the owner, I want a switched-off feature's settings tab to disappear, as its tools do, so that I only see settings for what this machine runs.

### Tool settings

18. As the owner, I want a Lark tab holding the send list (the chats the personal bot is in, with Refresh, Allow and Remove), so that the one setting that decides where the bot may post sits with the other settings.
19. As the owner, I want the daily list's hours and days on the Lark tab, so that every Lark setting is in one tab.
20. As the owner, I want a Meegle tab holding the alerts and reminder switches, the times, the weekly report's setting and the spaces the alerts cover, so that Meegle to-do's page is only the to-do.
21. As the owner, I want each tool's settings to save with the same checks, the same notice and the same refusals as today, a refused value writing nothing, so that moving them changes where they are and nothing else.
22. As the owner, I want a feature's tab to stack its tools' settings in tool order, each under its own heading, so that a feature with several tools still reads as one tab.
23. As the owner, I want a tool's settings that fail to load to show as one failed section naming the error, with the other sections still shown, so that one broken tool does not empty a tab.
24. As the owner, I want a half-typed setting to survive a refresh, as on tool pages today, so that the page never wipes what I am typing.
25. As the owner, I want a tool that ships settings later to get its section under its feature's tab with no change to the dashboard, so that the Settings page grows with the shed.

### The tool pages afterwards

26. As the owner, I want Lark messages to keep the address its sidebar link opens and show the tracked list itself, with "Track a message from Lark" still under the list, so that the page I use every day does not move.
27. As the owner, I want Lark messages to say in one line that the send list and the daily list's settings are in Settings › Lark, with a link, so that I find them where I used to look.
28. As the owner, I want Meegle to-do to keep the to-do, the weekly report and Check now, and to say in one line that its settings are in Settings › Meegle, with a link, so that the page shows work and points to settings.

### Jobs

29. As the owner, I want a Jobs tab listing every job in the schedule with its tool, its interval, its arguments and whether it is enabled, disabled or off because its feature is off, so that I can see the whole schedule in one table.
30. As the owner, I want the Jobs tab to name the schedule file it reads and say that the scheduler reads it on every tick, so that I know where a change goes.
31. As the owner, I want each job's name on the Jobs tab to link to that job's page, so that I can go from the schedule to the runs.
32. As the owner, I want a job's page to keep its settings card and link to Settings › Jobs, so that the job's own facts stay where its runs are.

### Appearance

33. As the owner, I want an Appearance tab with three choices (Follow the Mac, Light, Dark) showing which one is in force, so that I can pick a theme in one press without flipping through it.
34. As the owner, I want the sidebar's theme button to stay as a quick flip, and the Appearance choice and the button to stay in step, so that both always show the same theme.

### Safety

35. As the owner, I want the Settings page to answer this machine only, as the Setup tab and the tool pages do today, so that nobody reaching the dashboard through a tunnel can read or change a setting.
36. As the owner, I want every save on the Settings page to pass the same check the dashboard's other saves pass (its own origin, a body of at most 64 KiB), so that another site cannot change a setting through my browser.
37. As the owner, I want an unknown tab or tool address to answer Not found, so that a mistyped address says so instead of showing an empty page.

### Agents and scripts

38. As an agent, I want a refused `lark-send` to say the send list is in the dashboard's Settings › Lark, so that I send the owner to the right place.
39. As an agent, I want AGENTS.md to name Settings › Lark wherever it names the send list's page today, so that my instructions match the dashboard.
40. As an agent, I still never change a setting myself (never add a chat to the send list, never edit a config file), so that the owner stays in charge of every setting.

### Building tools

41. As a tool author, I want a documented optional settings module beside a tool (a title, a function that draws the settings and one that saves a form), in AGENTS.md beside the other optional modules, so that adding settings to a tool is as easy as adding a page.
42. As a tool author, I want a settings module to raise `ToolError` for a refused value and have the dashboard show it as the save's error, so that refusals work as they do on tool pages.
43. As a maintainer, I want the move covered by browser and `/api/ui` tests on a running dashboard, and each tool's settings tests to move with its settings, so that every behaviour above is pinned.

## Implementation Decisions

### The Settings page

- **Addresses.** `/settings` opens This machine. Each tab has its own address: `/settings/machine`, `/settings/features`, `/settings/jobs`, `/settings/appearance`, and `/settings/<feature>` for each feature tab (by the feature's folder name, titled from its manifest's title). An unknown tab answers Not found.
- **Old addresses.** `/setup` opens `/settings/machine`, keeping its query string, and `/setup?uninstall=<feature>` opens `/settings/features?uninstall=<feature>`. The Setup tab's three actions (the set-up button, a feature switch and the uninstall) keep their behaviour; the plan decides whether their addresses move, and every answer that sends the browser to a page sends it to the Settings tab it belongs to.
- **Order of the tabs.** This machine, Features, the feature tabs in the order the features are listed, Jobs, Appearance.
- **Drawn by the app.** The page, its heading, its tabs, This machine, Features, Jobs and Appearance are drawn by the app in the restyle's look. Each tool's settings section is embedded HTML, shown inside a feature tab the way tool pages are shown today, so its links, GET forms and POST forms work, and a refresh keeps a half-typed field and the open folds.
- **The sidebar.** One Settings link with a gear icon sits at the top of the sidebar's foot, above the version, the scheduler and the theme button. The Overview group loses Setup. The Settings link is marked current on every Settings tab.
- **The status box** shows the setup headline on every tab, as the Setup tab's status box does today.
- **The trail** reads Dashboard / Settings / <tab>.

### Tool settings: a new optional module

- **The hook.** A tool may ship an optional dashboard settings module beside its `tool.py`, with a `TITLE` (the section's heading), a function that draws the settings from the query as HTML, and a function that saves one form and returns the notice. A refused value raises `ToolError`, whose message the page shows as the save's error, and nothing is written.
- **Its name.** lark-send, lark-track and meegle-todo already keep a `settings.py` that reads and writes their config files, so the new module is `settings_page.py` (decided 2026-12-18), documented with the other optional modules.
- **Loading.** The module is loaded like `page.py` and `setup.py`: only for switched-on features, lazily, and a module that fails to import or raises while drawing becomes one failed section naming the error.
- **Grouping.** The Settings page groups the sections by feature, one tab per switched-on feature with at least one settings module, the sections in tool order. Host code names no feature or tool: the tab list, titles and sections all come from the tree and the manifests.
- **The app API.** The Settings data comes from the private `/api/ui` API: a GET for the tab list and the drawn tabs' data, and a GET per feature tab for its sections' HTML, each taking the local check. Each section's forms post to a per-tool address under `/api/ui/settings/`, which takes the save check (origin, and a body over 64 KiB refused before it is read). A tool without a settings module, or one whose feature is off, answers Not found.

### What moves

- **The Setup tab** becomes This machine (the shed's rows, each tool's setup sections, the set-up button, the legend) and Features (the switches, their notes, the uninstall pop-up). Nothing in its rows, its states or its fixes changes.
- **lark-send.** The send list, its Refresh and its Allow and Remove buttons leave Lark messages for a settings module, saved as today. lark-send's refusal messages and its description name Settings › Lark instead of the Lark messages page.
- **lark-track.** The daily list's hours and days leave the Tracked tab for a settings module, saved as today. The tracked list, its resolve and reopen buttons and "Track a message from Lark" stay on Lark messages.
- **meegle-todo.** The alerts and reminder switches, the times, the weekly report's setting and the spaces leave Meegle to-do for a settings module, saved as today. The to-do, the weekly report as last found, and Check now stay on the page.
- **A pointer line.** Each tool page that lost settings shows one line under its heading, "Settings for this page are in Settings › <feature title>", linking to that tab.
- **Lark messages without its own tab.** Lark messages is lark-send's page with the Tracked tab before it. Once the send list leaves, lark-send's page has nothing of its own to show, so (decided 2026-12-18) lark-track's page becomes Lark messages itself, at `/page/lark-track`, where the sidebar link already goes: it takes the title and icon, has no tab bar and no count beside a Tracked tab (its own Ongoing count stays), `/page/lark-send` answers Not found, and Lark posts that named "the Tracked tab of the dashboard's Lark messages page" name the dashboard's Lark messages page.

### The Jobs tab

- One table of every job in the schedule, read from the same data the Jobs page reads: name (a link to the job's page), tool, interval, arguments and state (enabled, disabled, or off with the feature that switched it off). It names the schedule file and says the scheduler reads it on every tick. It is read-only.
- A job's page keeps its settings card and adds a link to Settings › Jobs.

### The Appearance tab

- Three choices, Follow the Mac, Light and Dark, as a radio group, the one in force selected. Picking one sets the stored theme exactly as the boot script reads it (Follow the Mac removes the stored choice).
- The sidebar's theme button keeps its flip rule (each press shows the other look, and landing on the Mac's own look follows the Mac again). The two read and write the same stored choice, so each shows a change the other made.

### What does not change

- **Every saved value, file and format.** The send list, the daily list's settings, Meegle to-do's settings, the features file and the schedule stay where and how they are kept; only the page that shows them moves.
- **The rules.** The local check, the save check, framing, offline loading, live refresh and the build reload stay as they are. The send list still only lists chats the personal bot is in, and a chat is still allowed by picking it, never by typing an id.
- **Setup is only `shed update` and `shed start`.** Nothing here needs any other command.

### Documentation in the same change

- **README:** the dashboard paragraph (Settings and its tabs instead of the Setup tab; the send list in Settings › Lark), the features section's pointer to the Setup tab, and the tool page paragraph.
- **AGENTS.md:** the send-list line under "Using the shed from an agent", steps 7 and 8, and a new step for the settings module.
- **docs/DESIGN.md:** a dated entry recording why settings got one page, the hook and its name, and what moved.
- **GLOSSARY.md:** "Settings page" and its tabs; "Setup tab" now names This machine.
- **CHANGELOG:** a line under Unreleased for the Settings page, the moved settings and lark-send's new wording.

## Testing Decisions

- **What a good test is here:** it drives the dashboard the way the owner does (opening an address, pressing a tab, a switch or a button, typing in a field) and checks what the page shows or what was saved, never the app's components or state. Browser tests stay offline and deterministic with `page.clock`, wait with auto-waiting assertions, never sleep, and use roles and accessible names.
- **Seam 1, the running dashboard in a browser** (prior art: the restyle's Jobs, pages, shell and look tests):
  - the sidebar's Settings link, its current mark on every tab, and no Setup link;
  - `/settings` opening This machine, each tab's address, back and forward, and the trail;
  - `/setup` and `/setup?uninstall=<feature>` landing on their tabs;
  - This machine's rows, button and legend, and a failed tool setup section;
  - Features' switches, a locked feature, and the uninstall pop-up keeping its ticks and holding the build reload;
  - a feature tab stacking its tools' sections, a save's notice, a refused save writing nothing, a failed section, a half-typed field surviving a refresh;
  - a switched-off feature losing its tab;
  - Lark messages opening on Tracked with its pointer line and no send list, and Meegle to-do keeping its to-do with its pointer line;
  - the Jobs tab's rows, states and links, and the job page's link;
  - Appearance's three choices and the theme button staying in step both ways;
  - the status box's setup headline on every tab;
  - no sideways scroll at phone width.
- **Seam 1, the app API over HTTP** (prior art: the app API page tests):
  - the local check on every Settings GET, Forbidden over a tunnel;
  - the save check on every Settings POST (origin, a body over 64 KiB refused before it is read);
  - Not found for an unknown tab, a tool without a settings module, and a switched-off feature;
  - a settings module's `ToolError` answered as the save's error with nothing written.
- **Seam 2, each tool's settings module tested beside the tool** (prior art: the tools' existing page tests): lark-send's, lark-track's and meegle-todo's tests of their settings parts move with those parts to the new modules, calling the draw and save functions directly with fixture config files, as the page tests do today. Their page tests keep only what the pages still show.
- **The tree test's import rule** (a tool loads only tools of its own feature or of the features it needs) must also reach the new module; the plan checks that it does.
- Host tests pin the features file to a temp file, as every host test does, so they pass whatever this machine has switched on.

## Out of Scope

- Editing job schedules or arguments from the dashboard; the Jobs tab only shows them.
- Sign-in states (the Lark sign-in, the SLS sign-in, the browser profiles) as setup rows; a tool can add them later through its setup module.
- Editing credentials or secrets of any kind.
- Tunnels, which stay on their own page as things to start and stop.
- Porting the tools' settings sections from embedded HTML to app components.
- Search across settings.
- New settings that do not exist today.

## Further Notes

### Choices made while writing this spec

- **Tabs on one page rather than a sidebar group of settings pages**, matching how Lark messages already shows tabs and keeping the sidebar short. The layout mock-up (https://claude.ai/artifact/Fn9NgWEriYYWaXqY1CR7XL: This machine, Lark, and Appearance at phone width) was approved on 2026-12-18: the tabs as one bar under the status box, wrapping at phone width; the Settings link at the sidebar's foot; on a feature tab, one card per tool, each labelled with its tool; Appearance as three selectable cards.
- **One tab per feature, not per tool**, so Lark's two tools with settings make one Lark tab.
- **This machine first and the default**, because it carries the problems the status box warns about.
- **The Settings link at the foot of the sidebar**, where settings usually live, beside the theme button.
- **Tunnels stay out**: they are things the owner starts and stops, not settings.
- **The job page keeps its settings card**, since a job's interval and arguments belong beside its runs; the Jobs tab adds the whole schedule.
- **The theme button stays** alongside the Appearance tab, as a quick flip.

### Risks the plan must settle

- **Lark messages' hub.** A tab page today hangs off the parent tool's page, and Lark messages' own tab is the send list that moves. Settled on 2026-12-18: lark-track's page becomes Lark messages (above).
- **The module's name**: settled on 2026-12-18 as `settings_page.py`.
- **The Setup tab's actions and tests.** The set-up button, the feature switch and the uninstall post to `/setup/run`, `/setup/feature` and `/setup/uninstall` today, and many tests and documents name `/setup`; the plan lists every one and decides which move and which redirect.
- **The restyle ships first.** This builds on the restyled app on the `dashboard-restyle` branch, which is not shipped yet; the plan's base is that branch once it is.

### Constraints this keeps

- Every feature stays optional per machine, and host code names no feature or tool.
- Setup is only `shed update` and `shed start`; the built app is committed and Node is needed only to change it.
- The dashboard loads nothing from the network, binds to localhost and answers its settings to this machine only.
- Dense, scannable tables stay.
