# Dashboard restyle: the app shell and the six drawn pages in shadcn/ui, with a sidebar, a status box and a dense Jobs table that shows each job's last 24 runs

Status: draft for Vince's review, written on 2026-12-17. On 2026-12-17 Vince asked for a free UI library to make the dashboard look better. From a canvas comparing shadcn/ui, Mantine and Tremor on the real Jobs page, he picked option A, shadcn/ui (mock-up: the "Main" board of https://claude.ai/artifact/TNaZsT8NrkX7Phrbu8Vjhw). He left out the ⌘K search the mock-up showed, and approved the test seam: the running dashboard server, reached over HTTP and by headless Chromium. The work happens on branch `dashboard-restyle`, made from the SPA commit 41e349e. Triage: ready-for-agent. No issue tracker is configured for this repo, so this file is the spec. Owner, feature and switched off are used as `GLOSSARY.md` defines them, as are app shell, embedded page and ported. Job, run, tool view, tool page, tab, notice and the local check are used as `docs/DESIGN.md` section 10 uses them. "Drawn page" means a page the app draws itself from data: Jobs, a job's page, a run's page, Tools, Tunnels and Setup.


## Problem Statement

The dashboard is now a single-page app, but it still wears the stylesheet the server-built pages had.

- **The nav is one bar of text links.** It holds four fixed pages, one link per tool view and one per tool page, plus the version, the scheduler pill, the refresh clock and the theme button. It already holds eight links, and it grows with every tool that ships a view or a page. At phone width its right-hand cluster wraps to a second row.
- **The Jobs page shows a card per job, with only its latest run.** To compare jobs the owner reads seven cards. A job that failed 9 of its last 24 runs but passed the latest one looks as healthy as a job that never failed: meegle-todo on 2026-12-17 is that case.
- **The visual system is flat.** Hierarchy comes only from weight, because nothing may be set above 18px. No icons help the eye find a page.
- **Every interactive piece is hand-built CSS on plain elements:** the switch, the uninstall pop-up, the segmented control and the folded blocks. Their keyboard and screen-reader behaviour is only as good as each one's hand-written rules. Every new interaction would need another such piece.


## Solution

The app shell and the six drawn pages are restyled with shadcn/ui, a free (MIT) set of React components built on Tailwind CSS and Radix primitives. Its components are copied into the repo and owned there, so they can be edited freely. The look follows the chosen mock-up:

- **A left sidebar replaces the top nav.**
  - Its header holds the house mark, "tool-shed" and the version.
  - Its links come in three groups: Overview (Jobs, Tools, Tunnels, Setup), Views (one per tool view) and Pages (one per tool page). Each link has an icon.
  - Its footer holds the scheduler badge and the theme button.
- **A header bar above each page** shows where the owner is ("Dashboard / Jobs") and when the page was last refreshed, and how often it refreshes.
- **A status box replaces the health strip.** It carries the same headline and stats, as the first thing under the page heading. On a tool view it sits above the view instead, because the view's heading is part of the HTML the server builds, until that view is ported (Vince, 2026-12-18).
- **The Jobs page** opens with four summary cards (Jobs, Failing, Running, Next run). Below them, one dense "Scheduled jobs" table has a row per job. Each row shows the job's status, a strip of its last 24 runs (green ok, red failed), its last run, its next run, its latest result and a Run now button.
- **The other drawn pages** (a job, a run, Tools, Tunnels, Setup) keep their content, order and behaviour. They are drawn with the same components: bordered cards, dense tables, badges, buttons, switches, a dialog and collapsible blocks.
- **Embedded pages keep their old look**, unchanged, inside the new shell. That means each tool view and tool page until its tool is ported. The old stylesheet applies inside them and nowhere else, and the new styles never reach into them.

Everything else holds as it is: addresses, live refresh, actions, the local check, the theme's three states, phone width, offline operation, and `shed update` and `shed start` needing no Node. The only data change is that the Jobs page's data carries each job's last 24 runs. Once the restyle ships, the root `DESIGN.md` is regenerated with Impeccable from the shipped app.


## User Stories

### Finding my way

1. As the owner, I want a sidebar on the left with every page I can open, so that the page list has room to grow without wrapping.
2. As the owner, I want the sidebar's links grouped as Overview (Jobs, Tools, Tunnels, Setup), Views and Pages, so that I can tell a host page from a tool view from a tool page at a glance.
3. As the owner, I want each sidebar link to carry an icon, so that my eye finds a page before I read its name.
4. As the owner, I want a tool view or tool page whose tool declares an icon to show that icon, and any other to show its group's default icon, so that a new tool never breaks the sidebar.
5. As the owner, I want a group with no links (no tool views configured, say, or an unreadable cron file) to be left out, so that the sidebar never shows an empty heading.
6. As the owner, I want the Jobs link to show how many jobs there are, so that a missing or extra job stands out.
7. As the owner, I want the link of the page I am on marked, and the parent tool page's link marked while one of its tabs is open, so that I always know where I am.
8. As the owner, I want the sidebar's header to show the house mark, "tool-shed" and the shed version, so that I can tell which build is running.
9. As the owner, I want the sidebar's footer to show whether the scheduler is on, as a green "scheduler on" or a muted "scheduler off" badge, so that a stopped scheduler is visible from every page.
10. As the owner, I want the theme button in the sidebar's footer, so that it is in the same place on every page.
11. As the owner, I want a header bar above every page with a trail that starts at "Dashboard" and ends with the page's name, so that I know where I am even when the sidebar is closed.
12. As the owner, I want the trail on a job's page to read Dashboard / Jobs / the job, and on a run's page Dashboard / Jobs / the job / the run, with each middle step a link, so that I can step back up in one click.
13. As the owner, I want the header bar to show "refreshed HH:MM:SS · every N s", so that I can tell the dashboard itself is alive.
14. As the owner, I want sidebar links and trail links to switch pages without a full page load, as the nav's do today, so that the dashboard stays immediate.

### Seeing health first

15. As the owner, I want every page to show a status box under its heading (above the content on a tool view not yet ported) with the same headline and stats the health strip shows today ("All healthy", "N failing: …", the job count, the last run, the next run), so that "is anything failing?" is still answered before anything else.
16. As the owner, I want the status box's icon and colour to follow its state (green healthy, red failing, amber running, muted when there are no jobs), so that the state reads before the words.
17. As the owner, I want the Setup tab's status box to show the Setup headline and stats instead, as its strip does today, so that the Setup tab still says what is missing.
18. As the owner, I want the status box to update with every refresh and its countdown to tick every second, so that it is always true.

### The Jobs page

19. As the owner, I want the Jobs page heading to say where the jobs come from ("Scheduled from <the cron file>"), so that I know which file to edit.
20. As the owner, I want a "Jobs" summary card with the number of jobs, and under it "all N enabled", or how many are enabled, disabled and switched off, so that I see the schedule's size and any job that will not run.
21. As the owner, I want a "Failing" summary card with how many jobs' latest run failed, naming them, or "by each job's latest run" when none failed, so that failures are counted where I look first.
22. As the owner, I want a "Running" summary card with how many jobs are running now, naming them, or "nothing in progress", so that I can tell the scheduler is busy.
23. As the owner, I want a "Next run" summary card counting down to the soonest next run, naming the job or jobs due then, or showing "nothing scheduled", so that I know when the next result lands.
24. As the owner, I want one "Scheduled jobs" table with a row per job, so that I compare jobs down a column instead of across cards.
25. As the owner, I want each row to name the job, linked to its page, with its tool, its interval and a link to its tool view when it has one, so that everything that identifies the job is in one cell.
26. As the owner, I want each row's status badge to read ok, failed, running or never run, in the same colours as everywhere else, so that the status words do not change.
27. As the owner, I want each row to show a strip of the job's last 24 recorded runs, oldest on the left, green for ok and red for failed, so that a job that fails on and off is visible even when its latest run passed.
28. As the owner, I want a job with fewer than 24 runs to show only the runs it has, and a job with none to say "no runs yet", so that the strip never invents history.
29. As the owner, I want the strip to be announced as "N of M runs ok" and each bar to show its run's time and outcome on hover, so that the strip is readable without colour and without a mouse.
30. As the owner, I want each row to show the last run as "8 min ago" with its duration beneath, and the next run as a ticking countdown, so that I see recency and cadence at once.
31. As the owner, I want a row whose feature is switched off to show "off: feature <f> is off" with the command that switches it on, and a disabled job to show "disabled", in the Next column, so that the reason a job will not run is in its row.
32. As the owner, I want each row to show the latest result's summary, cut to two lines, with the full text on hover, so that the table stays dense and nothing is lost.
33. As the owner, I want each row's Run now button to start the job, show it running and then show its result without leaving the page, and a refused run-now to show its notice, so that a manual run behaves exactly as today.
34. As the owner, I want the page to list run folders of jobs no longer configured, and to show how to add a first job when there are none, so that both cases still explain themselves.

### The other drawn pages

35. As the owner, I want a job's page to show its heading with its status badge, its settings, its latest result, its run history with a link per run, and its Run now button, in the same order as today, so that nothing moves.
36. As the owner, I want a run's page to keep its error, CLI text, tool log and raw JSON, each folded and each with a copy button, so that I can still lift any of them into a chat or a ticket.
37. As the owner, I want the generic result view (facts and tables built from a result) drawn as dense tables and fact lists in the new style, so that every tool's result reads like the rest of the page.
38. As the owner, I want the Tools page to keep one folded block per tool under its feature, opened by a `#tool-<name>` link and kept open or closed across refreshes, so that deep links and my open blocks still work.
39. As the owner, I want the Tunnels page's form, rows, controls, copy button and self-tunnel warning to behave as today in the new style, so that tunnel work is unchanged.
40. As the owner, I want the Setup tab's feature switches to stay switches I can toggle with the keyboard, each named for what it does ("Switch <feature> off"), so that switching a feature is still one press.
41. As the owner, I want the uninstall pop-up to be a proper dialog that keeps the boxes I ticked while the page refreshes behind it, and that blocks a reload to a new build while it is open, so that a refresh or an update never resets my choice.
42. As the owner, I want notices to show as a calm box and errors as a red box, each read out by a screen reader when it appears, so that an action's outcome is never missed.
43. As the owner, I want Not found, Forbidden (with the local address) and Error to show in the new style inside the shell, so that a problem page still has the sidebar.

### Embedded pages keep their look

44. As the owner, I want every tool view and tool page that is not ported yet (Agents, BDO sessions, Price watch, Lark messages with its Tracked tab, Meegle to-do) to look exactly as it does today, inside the new shell, so that the restyle breaks none of them.
45. As the owner, I want an embedded page to follow the theme I chose, as it does today, so that a dark second screen stays dark on every page.
46. As the owner, I want an embedded page's links, forms, countdowns, copy buttons and folds to keep working as today, so that the restyle changes the frame, not the tool.

### Theme, phone and accessibility

47. As the owner, I want the theme button to keep cycling through system, light and dark, to remember my choice under the same key, and to never flash the wrong theme while loading, so that my preference carries over.
48. As the owner, I want "system" to follow my Mac's appearance, and a light or dark choice to win over it, so that the theme behaves as it does today.
49. As the owner, I want the new look's colours to come from the mock-up, neutral greys with state colour only where it means something (green ok, red failed, amber running), in both themes, so that colour still carries meaning and nothing else.
50. As the owner, I want the dashboard at phone width to hide the sidebar behind a menu button in the header bar, open it as a panel over the page, and close it when I pick a link, so that the page keeps the screen.
51. As the owner, I want the Jobs table at phone width to scroll sideways inside its card, never squeezing columns or widening the page, so that the dense table stays dense.
52. As the owner, I want every control reachable with the keyboard, with a visible focus ring, so that I can drive the dashboard without a mouse.
53. As the owner, I want body text, muted text and every badge to keep at least 4.5:1 contrast in both themes, so that the accessibility bar in `PRODUCT.md` still holds.
54. As the owner, I want the running badge's pulse and any other motion to stop when my Mac asks for reduced motion, so that the dashboard respects that setting.
55. As the owner, I want the dashboard to keep using the self-hosted Inter font and to load nothing from the network, so that it works offline and leaks nothing about what I run.

### Live behaviour that must not change

56. As the owner, I want every page to keep refreshing every 30 seconds, every 3 seconds while busy, and within about 3 seconds of a job recording a run, so that the cadence I rely on is unchanged.
57. As the owner, I want a refresh to leave a field I am typing in, an open fold, an open dialog and my scroll position as they were, so that the restyle brings back none of the old refresh problems.
58. As the owner, I want every address, deep link, reload, and back and forward to land on the same page as today, so that bookmarks and links in Lark messages keep working.

### Agents and scripts

59. As an agent, I want `/health`, `/api/stamp`, `/api/jobs` and its per-job routes, `/api/tools`, `/api/tunnels` and the MCP job tools to answer exactly as before, so that nothing reading them breaks; the run strip's data lives in the app's own API only.

### Building and changing the dashboard

60. As someone changing the app, I want the UI components to live in the repo as files I can edit, with a documented command to add another, so that the library never locks a component's look or behaviour.
61. As someone changing the app, I want `pnpm build` to keep failing on a lint or type error and `uv run pytest` to keep failing on a stale build, including when only a new style or component config file changed, so that the build gate still covers everything the build reads.
62. As someone porting a tool, I want the shared-pieces module a tool component imports from to offer the new components (badge, table, card, button and the existing pieces), so that a ported tool takes the new look by using them.
63. As someone adding a tool view or tool page, I want to give it an icon by setting one constant beside its title, so that the host code still names no tool.
64. As someone writing new UI, I want the old stylesheet confined to embedded pages and deleted when the last tool is ported, so that there is one style system for drawn pages from now on.
65. As the owner, I want `shed update` and `shed start` to keep needing no Node and nothing fetched, so that setting up a machine is still only those two commands.


## Implementation Decisions

### The library and where it lives

- **shadcn/ui on Tailwind CSS v4 and Radix**, with lucide icons, all MIT licensed and installed as dev or app dependencies through pnpm. Tailwind compiles at build time through its Vite plugin, so the built app is still static files with nothing fetched at runtime.
- **The components are copied into the app's source folder** by the shadcn command-line tool and owned by the repo, edited like any other app file. Its configuration file joins the files the build reads. The freshness hash rule changes in the build and in the Python test in the same change, so a change to that file alone makes the committed build stale.
- **Components used:**
  - Sidebar, plus Sheet for phone width, as the shell;
  - Breadcrumb in the header bar;
  - Card for the summary cards and every bordered section;
  - Table for every dense table;
  - Badge for status and the scheduler;
  - Button, Input and Label for forms and actions;
  - Switch for the feature switches;
  - Dialog for the uninstall pop-up;
  - Collapsible for folded blocks;
  - Alert for the status box, notices and errors;
  - Tooltip, or the native title, for the run bars and the clamped result.

  The plan may drop any that the existing markup serves better, but adds none beyond this list without asking.
- **Inter stays** the one typeface, self-hosted at its current address, with its `cv11` and `ss01` features and tabular numerals on changing numbers.

### Two style systems, kept apart

- **Drawn pages and the shell use only the new styles.** The old stylesheet no longer applies to anything the app draws.
- **Embedded pages use only the old stylesheet.** Its rules, custom properties and both themes apply inside an embedded page's container and nowhere else. Tailwind's reset (preflight) and the new styles do not reach into it. Embedded HTML is inserted into the same document, not a frame, so the separation is done in CSS alone. The plan chooses the mechanism, such as nesting the old rules under the embedded container, `@scope` or cascade layers.
- **The old stylesheet is deleted** when the last embedded page is ported. A ported tool's component uses the new components and takes the new look. This supersedes the SPA spec's story 38, under which a ported tool kept its old look.

### Theme

- **The theme keeps its three states:** system, light and dark. It keeps the `shed-theme` storage key, the `data-theme` attribute on the root element and the inline boot script that runs before the stylesheet.
- **When dark applies:** Tailwind's dark variant applies when `data-theme` is `dark`, or when there is no `data-theme` and the system prefers dark. `data-theme="light"` wins over a dark system. The old stylesheet inside embedded pages follows the same rule.
- **Colours** follow the mock-up:
  - zinc neutrals, with a near-black primary in light and a near-white primary in dark;
  - green, red and amber for state only (ok, failed, running);
  - the house mark keeps its three fixed colours.

  The plan sets the exact token values from the mock-up and checks every text pair against 4.5:1 in both themes. The indigo accent of the current `DESIGN.md` is not carried over.

### The shell

- **The sidebar groups are built from the shell's data as today**, with no change to how views and pages are chosen:
  - the fixed pages;
  - each tool view per job, labelled by its view's title;
  - each tool page with its tabs folded under its parent.

  The Jobs link's count comes from the shell's job count. A group with no links is not drawn.
- **Icons:**
  - Fixed pages have fixed icons from lucide.
  - A tool's `view.py` or `page.py` may set an `ICON` constant beside `TITLE`, naming one of a small set of lucide icons the app bundles. The plan lists the set: at least the icons the mock-up used for Agents, BDO sessions, Lark messages and Meegle to-do, plus one for Price watch.
  - The shell data carries the icon name each tool declares, as declared. The app shows the group's default icon for a missing name or one it does not bundle, so the set is kept in the app alone and the app bundles only that set (Vince, 2026-12-18). Host code names no tool.
  - The five tools with a view or page today each get an `ICON`. That changes neither their inputs nor their result shape, so no tool version bump.
- **The header bar:**
  - The trail starts with "Dashboard" (plain text), then the page's ancestors as links, then the page's own name:
    - Jobs: Dashboard / Jobs.
    - A job: Dashboard / Jobs / the job.
    - A run: Dashboard / Jobs / the job / the run's id.
    - Tools, Tunnels and Setup: Dashboard / the page.
    - An embedded page: Dashboard / its title.
  - The refresh line reads "refreshed HH:MM:SS · every N s", from the page's last answer and its `refresh_s`.
  - At phone width, the header bar starts with the menu button.
- **Phone width** is the sidebar component's own breakpoint (768px). Below it, the sidebar opens as a sheet from the menu button and closes on navigation.
- **Collapsing the sidebar** to icons at desktop width is not offered.
- **The status box** draws the shell's health data (or, on the Setup tab, the Setup strip data) as an Alert under the page heading on every page:
  - it shows the same headline and the same stats as the strip it replaces;
  - its state sets the icon and the colour;
  - it keeps the countdown;
  - on a tool view it sits above the view's HTML, whose heading the app cannot reach.

### The Jobs page and its data

- **New field in the Jobs page data** (`GET /api/ui/`, the app's own API only). Each job gains `recent`: its last recorded runs, at most 24, oldest first, each as `{"started": <ISO time>, "ok": <bool>}`. The field is added where the Jobs page data is built. The shared job summary used by `/api/jobs` and the MCP `jobs-status` tool does not change, so the documented API's shape stays pinned.
- **Reading cost:**
  - **Measured on this machine's store on 2026-12-17:** 67 ms to read 24 runs for each of 7 jobs (up to 1,441 kept runs per job, records up to 68 KB), against 54 ms for what the Jobs data reads today. The Jobs data is fetched every 30 s, or every 3 s while busy.
  - **Plan:** no cache is required. Run files never change once written, so the plan may add a cache keyed by file name if a test shows a need.
- **Summary cards are derived in the app from the Jobs data**, so they always agree with the table:
  - Jobs: the count, then "all N enabled", or the non-zero parts of "E enabled · D disabled · O off".
  - Failing: jobs whose latest run failed, named, or "by each job's latest run" when there are none.
  - Running: jobs running now, named, or "nothing in progress".
  - Next run: the soonest next run among enabled jobs whose feature is on, as a ticking countdown ("due now" for a job never run), naming the job or jobs due then; "—" and "nothing scheduled" when there is none.
- **The table's columns:**

  | Column | Content | Width |
  |---|---|---|
  | Job | the row header: name linked to the job's page, then tool, interval and view link | 17% |
  | Status | the status badge | 8% |
  | Last 24 runs | the run strip, announced as "N of M runs ok", with each bar titled with its time and outcome | 15% |
  | Last run | "ago" with the duration beneath | 11% |
  | Next | countdown, or the switched-off text and command, or "disabled" | 11% |
  | Latest result | the summary, clamped to two lines, with the full text as its title | 28% |
  | (Action, named for screen readers only) | Run now | 10% |

  The table sits in a card headed "Scheduled jobs", with "last 24 runs, oldest on the left" beside it, and scrolls sideways inside that card when narrow.
- **Run now** keeps its address, its action and its notice. Only its look changes, to an outline button with a play icon.

### What does not change

- **The app's structure stays as it is:** addresses, the `/api/ui` rule, page data shapes (except the new `recent` field and the shell's icon names), actions and their answers, the local check, framing, the stamp poll, refresh intervals, the build-id reload and the embedded page handling.
- **The new-build reload stays blocked while a dialog is open.** Today the reload and the embedded refresh check for an open `dialog` element. A Radix Dialog is not one, so both checks must also recognise an open Radix dialog (`role="dialog"`) and a focused Radix control that takes typing.
- **The tool component boundary** stays as the SPA spec set it: a tool component imports only the app's shared-pieces module, React, its own folder and the features its `feature.toml` needs. The shared-pieces module re-exports the new components a tool may use, so a tool never imports a component file directly.

### Documentation in the same change

- **Root `DESIGN.md`** is regenerated with Impeccable from the shipped app, not edited by hand. Its 18px ceiling, single-accent and no-icon rules go. The visual-match criterion of the SPA plan (row 32) is superseded by this spec.
- **`PRODUCT.md`**'s stale "no framework, no build step" line is refreshed in the same Impeccable pass. "Dense, scannable tables must stay" stays.
- **`docs/DESIGN.md` section 10** gets a dated entry:
  - why shadcn/ui, with Mantine and Tremor rejected and why;
  - the two style systems and when the old one goes;
  - the theme rule;
  - `ICON`;
  - the Jobs data's `recent` field.

  It records that the restyle supersedes the styling decision in the SPA spec (`docs/specs/dashboard-spa.md`): "no Tailwind, no CSS-in-JS, no component library" (corrected 2026-12-18 at Vince's word).
- **`docs/standards.md`:**
  - new drawn UI uses the components and Tailwind utilities, and adds no global CSS;
  - the old stylesheet is touched only to keep embedded pages working;
  - how to add a component.
- **AGENTS.md:**
  - the command that adds a shadcn component;
  - `ICON` in steps 6 and 7 of "Adding or changing a tool".
- **The template:** `tools/_template/` holds no view or page stub, so it does not change.
- **README and CHANGELOG:** the README's dashboard section, and a CHANGELOG line under Unreleased.


## Testing Decisions

### What makes a good test

A good test drives the dashboard the way the owner and agents do and asserts what they see or receive: the JSON an address answers, the text, role and accessible name of what is on the page, a computed style where the look itself is the behaviour. It never reaches into React state or component internals. Tests find elements by role, accessible name and visible text, not by CSS class, because classes are now Tailwind utilities that change with the look. Test names are sentences that describe the behaviour.

### The one seam: a running dashboard server

Vince approved it on 2026-12-17. It is the same seam the SPA uses: a real dashboard server on a temporary port, with temporary cron, state and features files, fake jobs and recorded runs. There are two ways in: HTTP for data, and headless Chromium through Python Playwright for what the owner sees. There are no screenshot comparisons and no second test runner.

### HTTP tests

- The Jobs page data gives each job its last runs, at most 24, oldest first, with `started` and `ok`. The cases:
  - a job with 30 runs gives the 24 newest;
  - a job with 3 runs gives 3;
  - a job with none gives an empty list;
  - a failed run gives `ok: false`.
- `/api/jobs` and the MCP `jobs-status` answer exactly as before. The documented API's pinned-shape test and the existing `jobs-status` tests keep passing unchanged.
- The shell data carries the declared icon name for a view or page whose tool declares one, and none when none is declared. In the browser, a name the app does not bundle shows the group's default icon.

### Browser tests

- **The sidebar:**
  - it shows the three groups with their links and icons, and the Jobs link's count;
  - it marks the current page, and the parent tool page while one of its tabs is open;
  - it leaves out an empty group;
  - its links navigate without a new document load (the existing window-marker test, pointed at the sidebar).
- **The header bar:** the trail reads as specified on a job's page and a run's page, its links navigate, and the refresh line shows the interval.
- **The status box:** it shows the headline and stats for a healthy, a failing and a running fixture. On the Setup tab, it shows the Setup headline.
- **The Jobs page:**
  - The summary cards show the specified values and captions for a fixture with a failing, a running, a disabled and a switched-off job.
  - The table has a row per job with the status words.
  - The run strip's announced text and its bar count are right for 30, 3 and 0 runs.
  - Last run, Next and the clamped latest result are right.
  - The countdown ticks under Playwright's clock.
  - Run now shows running and then the result, and a refused run-now shows its notice.
- **Phone width (390px):**
  - the sidebar is hidden, and the menu button opens it;
  - picking a link navigates and closes it;
  - the Jobs table scrolls inside its card while the page does not scroll sideways.
- **Theme:**
  - the button cycles system, light and dark, and the choice survives a reload;
  - with no choice and an emulated dark system, the dark look applies;
  - a light choice wins over a dark system.
- **Embedded pages keep their look.** On a fixture tool's embedded view and page, in both themes, computed styles of a heading, a data table header, a primary button and an ok pill equal values pinned from today's stylesheet. On a drawn page, the old rules do not apply.
- **Accessibility:**
  - body text, muted text and each status badge reach 4.5:1 in both themes, computed from the page;
  - Tab reaches the sidebar links, the theme button and Run now, each with a visible focus indicator;
  - under emulated reduced motion, the running badge does not animate.
- **Offline:** the browser tests fail on any request to a host other than the test server.
- **Behaviour carried over.** These SPA tests keep passing, re-pointed from classes to roles and text:
  - typing survives a refresh;
  - folds stay open;
  - `#tool-<name>` opens its block;
  - the feature switch;
  - the uninstall dialog keeps its ticked boxes and blocks the build reload while open;
  - tool page saves show their notice once.

### Guards

- **The build is fresh:** the freshness test's file rule matches the build's, including the component configuration file.
- **Feature boundaries:** no test checks tool component imports yet, because no tool is ported. The SPA spec's guard arrives with the first port, and this spec adds nothing to it beyond the re-exports.

### Prior art

- the dashboard's browser tests for the shell and the drawn pages, and their headless-Chromium launcher, which fails rather than skips when Chromium is missing;
- the `/api/ui` page-data tests;
- the build freshness test.


## Out of Scope

- **Search:** ⌘K search and a command palette (Vince's decision, 2026-12-17).
- **The look of the embedded pages:** porting the six tool views and tool pages, and restyling them. Each port takes the new look in its own change.
- **Layout changes on the job, run, Tools, Tunnels and Setup pages** beyond drawing their current content with the new components. A layout change there needs a mock-up first.
- **New content anywhere except the Jobs page.** On the Jobs page only the summary cards and the run strip are new.
- **Run-bar links:** clicking a run bar to open that run.
- **Table features:** sorting, filtering and column choice.
- **Sidebar options:** collapsing to icons, resizing, remembering the sidebar's state.
- **Charts and Tremor-style visualisations.**
- **Other test approaches:** screenshot comparisons and component tests in Vitest.
- **A strict Content-Security-Policy.** It is still blocked by the embedded pages' inline handlers.
- **Unchanged systems:** the documented JSON API, the MCP job tools, the scheduler, the run store, tunnels and agent events, beyond the new `recent` field in the app's own API.
- **Server push** in place of the stamp poll.


## Further Notes

### Suggested order for to-tickets

1. **Foundation.** Tailwind, shadcn's configuration and the first components. Confine the old stylesheet to embedded pages and apply the theme rule to both systems. Add the sidebar and header bar with the status box. This is the tracer bullet: every page still renders, embedded pages look exactly as before, and the build and freshness gates pass.
2. **The Jobs page.** The `recent` field and its HTTP tests, the summary cards, the table and the run strip.
3. **The job and run pages**, with the generic result view.
4. **Tools, Tunnels and Setup**, with Switch, Dialog and Collapsible, and the dialog-aware refresh and reload checks.
5. **`ICON`** on the five tools and the shell's icon names.
6. **Documentation:**
   - root `DESIGN.md` and `PRODUCT.md` through Impeccable;
   - the `docs/DESIGN.md` entry;
   - `docs/standards.md`, AGENTS.md, README and CHANGELOG.

### Choices made while writing this spec

These were not discussed with Vince, and are open to change at review:
- the status box on every page (the mock-up showed only Jobs), mirroring the strip it replaces;
- Tailwind v4 through its Vite plugin;
- the zinc palette with a near-black primary, replacing the indigo accent;
- `ICON` in `view.py` and `page.py`, from a bundled set with a group fallback;
- the trail's wording, and "Dashboard" as plain text;
- the summary cards' captions;
- a title on each run bar;
- 768px as the phone breakpoint (the old system used 640px);
- no collapsing of the sidebar at desktop width.

### Risks the plan must settle

- **The cascade.** The old stylesheet styles bare elements (`button`, `h1`, `a`, `table`, `pre`). Left unlayered and global, it would beat every Tailwind utility, because unlayered CSS outranks layered CSS whatever its specificity. Tailwind's preflight would strip the embedded pages. The confinement must hold both ways, and the embedded-look browser test is its proof.
- **Radix renders dialogs, sheets and tooltips in a portal at the end of `body`**, outside `main`. The scoping must not assume the new styles live only under the shell's container, and the embedded scope must not catch a portal.
- **The old stylesheet's custom properties** (its colours per theme) must still resolve inside embedded pages once they are confined.
- **The shadcn command-line tool expects its own project layout.** The app's Vite root is a subfolder, while the package manifest and TypeScript config sit at the repo root, so its path aliases must resolve in Vite, in TypeScript and in the tool.
- **The "busy" checks** that hold back a refresh or a build reload look for a `dialog` element and native inputs. Radix uses neither for its dialog, switch or select.
- **The 26px summary values and 22px heading** break the current `DESIGN.md`'s 18px ceiling on purpose. Review must judge them against the regenerated `DESIGN.md`, not the old one.

### Constraints this keeps

- Every feature stays optional per machine, and host code names no feature or tool.
- Setup is only `shed update` and `shed start`; the built app is committed and Node is needed only to change it.
- The dashboard loads nothing from the network, binds to localhost and answers its actions to this machine only.
- Dense, scannable tables stay.

## Decisions during build

- 2026-12-18: Where does the status box go on a tool page without tabs (today Meegle to-do), whose own HTML writes its heading? Answer (Vince): above the page, as on a tool view; story 15's exception covers every embedded page that writes its own heading.
- 2026-12-18 (after the build): The theme button needed two presses to change the look, because its cycle (follow the Mac, light, dark) passes through a state that looks the same. What should a press do? Answer (Vince): each press shows the other look, and a press that lands on the Mac's own look follows the Mac again; the three states stay.
