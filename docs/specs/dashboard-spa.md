# Dashboard as a single-page app: the same pages, drawn in the browser by React from JSON, with no full page loads

Status: draft for Vince's review, written on 2026-12-17. Vince chose the stack on 2026-12-15: React, Vite and TypeScript, keeping the Python server and adding a JSON API. Tool views and tool pages move over incrementally, and the built files are committed. On 2026-12-17 Vince approved the test seam (a running dashboard server, reached over HTTP and by a headless browser) and a narrow exception to the "no browser" test rule for it. Triage: ready-for-agent. No issue tracker is configured for this repo, so this file is the spec. Words in this spec (owner, feature, switched off) are defined in `GLOSSARY.md`. Job, run, tool view, tool page, tab, notice and the local check are used as `docs/DESIGN.md` section 10 uses them. "App shell", "embedded page" and "ported" are new, and the build adds them to `GLOSSARY.md`.


## Problem Statement

The owner keeps the dashboard open on a second screen all day, opens it in a tab when something needs checking, and sometimes reads it on a phone. Today every click in the nav, every pick in a view's window or env selector, and every form save is a full page load. The server rebuilds the whole HTML document, the screen flashes, and scroll position and the open state of anything folded are lost. A save answers with a redirect and a page load before its notice shows.

The live refresh swaps the whole body of the page for a freshly built copy every 30 seconds, every 3 seconds while a job runs, and whenever a job records a run. It can only stay safe by not refreshing at all while the cursor is in a field or a pop-up is open. It has to restore folded blocks by hand after each swap.

Every page, table, pill and button is built as a Python string in one 2,000-line module, with the page script inside a Python string. Adding interaction (a table that sorts or filters, a button that acts without leaving the page, a state that updates in place) means more hand-escaped HTML and more string-held script, with no components, no types and no way to share a piece of UI except by calling a Python function that returns markup.


## Solution

The dashboard becomes a single-page app built with React, Vite and TypeScript. The same Python server serves it at the same address, `http://127.0.0.1:8765`, with the same pages at the same addresses.

- Moving between pages, changing a view's selectors and saving a form happen inside the page, with no full page load. A deep link, a reload, and back and forward all land on the right page.
- The app gets its data from JSON endpoints on the Python server. Live updates replace data, not HTML: a refresh changes only what changed, so a half-typed field, an open fold and the scroll position stay as they were.
- Every page looks as it does today. The visual system in the root `DESIGN.md` is unchanged, and the stylesheet keeps its class names.
- The local check, framing rules and every other safety rule hold exactly as before. The JSON endpoints behind the Setup tab and the tool pages answer this machine only, and every action takes the save check.
- The built app is committed with the code, so `shed update` and `shed start` still need nothing but themselves. Node is needed only to change the app.
- From the first release, every tool view and tool page works inside the app as an embedded page: the server still builds its HTML, and the app shows it, intercepts its links and forms, and refreshes it. Each tool is then ported on its own: its `view.py` or `page.py` returns data, and a React component beside its `tool.py` draws it.


## User Stories

### Moving around

1. As the owner, I want the nav links to switch pages without a full page load, so that the dashboard feels immediate on my second screen.
2. As the owner, I want every page to keep its current address (`/`, `/jobs/<job>`, `/jobs/<job>/runs/<run>`, `/tools`, `/tunnels`, `/setup`, `/view/<job>`, `/page/<tool>`), so that my bookmarks and the links in Lark messages and logs keep working.
3. As the owner, I want a reload or a pasted link to open that exact page, so that a deep link never lands me on the Jobs page instead.
4. As the owner, I want the browser's back and forward buttons to move between the pages and query selections I visited, so that the app behaves like the site it replaces.
5. As the owner, I want the nav to mark the page I am on (and the parent's link while a tab is open), so that I always know where I am.
6. As the owner, I want an address that names no page, job, run, view or tool page to show "Not found" inside the app, so that a typo is obvious and the nav is still there.
7. As the owner, I want the page title in the browser tab to name the page as it does today ("jobs - tool-shed", the job's name, the tool page's title), so that I can tell tabs apart.
8. As the owner, I want a link to a tool's folded block on the Tools page (`#tool-<name>`) to open that block, so that a deep link to one tool still works.

### Seeing state live

9. As the owner, I want a page to update within about three seconds of a job recording a run, so that a new result or a cleared failure shows without my doing anything.
10. As the owner, I want a page to refresh every 30 seconds, and every 3 seconds while a job runs or a tunnel is starting, unreachable or installing, so that the cadence I rely on today is unchanged.
11. As the owner, I want a refresh to leave a field I am typing in exactly as I left it, so that a half-typed URL or setting is never wiped.
12. As the owner, I want folded blocks (`details`) to stay open or closed across refreshes, even when the list reorders, so that what I opened stays open.
13. As the owner, I want my scroll position to stay put when a page refreshes, so that I can read a long table while it updates.
14. As the owner, I want the countdowns to the next run to tick every second, so that "in 4 min 12 s" is always current.
15. As the owner, I want the nav to show the shed version, whether the scheduler is on, and when the page was last refreshed and how often, so that I can tell at a glance the dashboard itself is alive.
16. As the owner, I want the health strip under the nav to update with every refresh, so that "all healthy" or "failing: …" is always true.
17. As the owner, I want a refresh that fails (the dashboard restarting during `shed start`) to leave the page as it was and try again on the next tick, so that a restart never blanks the screen.
18. As the owner, I want the app to load the new code after `shed update` and `shed start` change the dashboard, so that I am not left running an old app against a new server.

### Jobs, job pages and runs

19. As the owner, I want the Jobs page to show the health strip and one card per job with its status, last run and next run, exactly as today, so that the first glance still says failing or healthy.
20. As the owner, I want to start a job with its run-now button and see it switch to running and then show its result without leaving the page, so that a manual run is one click.
21. As the owner, I want a run-now that is refused (the scheduler's lock is held, or the job's feature is switched off) to show its reason as a notice on the job's page, so that a refusal is never silent.
22. As the owner, I want a job whose feature is switched off to show "off: feature <f> is off" with the command that switches it on, so that the state is explained where I see it.
23. As the owner, I want the Jobs page to name run folders of jobs that are no longer configured, and to show how to add a first job when there are none, so that both cases still explain themselves.
24. As the owner, I want a job's page to show its latest result as facts and tables, its run history with a link per run, and its settings, so that nothing the server-built page showed is lost.
25. As the owner, I want a run's page to show its error, its CLI text, its tool log and its raw JSON, each folded and each with a copy button, so that I can lift any of them into a chat or a ticket.

### Tools, Tunnels and Setup

26. As the owner, I want the Tools page to list each switched-on feature with its MCP server and command, each tool's flags and copyable examples, and a line naming the switched-off features, so that the catalogue is unchanged.
27. As the owner, I want to add a tunnel, start, stop, restart and remove it, install cloudflared, and copy its public address from the Tunnels page without a page load, so that tunnel work is quick.
28. As the owner, I want a tunnel to the dashboard's own port to stay flagged on its row, so that I still see the warning about exposing it.
29. As the owner, I want the Setup tab to show its sections, its feature switches, its uninstall pop-up and its "Set up this machine" button as today, so that setting up a machine is unchanged.
30. As the owner, I want flipping a feature's switch on the Setup tab to take effect at once and show the new state without a page load, so that a switch feels like a switch.
31. As the owner, I want the uninstall pop-up to keep the boxes I ticked while the page refreshes behind it, so that a refresh never resets my choice.

### Tool views and tool pages

32. As the owner, I want every tool view (Agents, BDO sessions, Price watch) and every tool page (Lark messages with its Tracked tab, Meegle to-do) to work inside the app from the first release, so that nothing is missing while the tools are ported.
33. As the owner, I want a view's window and env selectors and every link inside a view to change the view without a full page load, so that exploring a timeline is quick.
34. As the owner, I want saving a form on a tool page to show the tool's notice once, under the tabs, and then show the page as it now stands, so that I see what my save did.
35. As the owner, I want a refused save (from the tool's own check, or because the form is over 64 KiB) to show its reason instead of a notice, so that I know the save did not happen.
36. As the owner, I want a tool page's tabs, with their labels and counts, to sit under one nav link and one heading, so that Lark messages and its Tracked tab stay one place.
37. As the owner, I want a tool view or tool page whose feature is switched off to say so with the command that switches it on, so that the reason is on the page.
38. As the owner, I want a ported tool's page to look and behave as it did before the port, with refresh no longer interrupting my typing, so that a port is invisible except that it is smoother.

### Look and feel

39. As the owner, I want the theme button to keep cycling through system, light and dark and to remember my choice, so that my existing preference carries over.
40. As the owner, I want the page never to flash the wrong theme while it loads, so that a dark second screen stays dark.
41. As the owner, I want the dashboard to load nothing from the network (no CDN, no web font service), so that it works offline and leaks nothing about what I run.
42. As the owner, I want the dashboard to stay keyboard operable with visible focus, 4.5:1 text contrast in both themes, and reduced motion respected, so that the accessibility bar in `PRODUCT.md` still holds.
43. As the owner, I want the dashboard to keep working at phone width, so that checking it on my phone still works.

### Safety

44. As the owner, I want the Setup tab's data and every tool page's data to answer this machine only, so that a tunnel to the dashboard's own port still cannot read home-folder paths, agent setup or my Lark send list.
45. As the owner, I want every action the app takes (run-now, tunnel controls, feature switches, uninstall, setup, tool page saves) to take the save check, with the dashboard's own `Origin`, so that another website or a tunnel visitor still cannot press a button for me.
46. As the owner, I want the app to forbid being shown inside another site's frame on every address, so that a click through a frame can never carry the dashboard's own `Origin`.
47. As the owner, I want a request through a tunnel to the Setup tab or a tool page to show the same "this answers this machine only" message, naming the local address, so that I know why it was refused.

### Agents and scripts

48. As an agent, I want `/health`, `/api/stamp`, `/api/jobs`, `/api/jobs/<job>/latest`, `/api/jobs/<job>/runs`, `/api/jobs/<job>/runs/<run>`, `/api/tools` and `/api/tunnels` to answer exactly as before, so that `shed start`, the job tools and anything reading the documented API keep working.
49. As an agent, I want the app's own endpoints to sit apart from the documented API, so that the app can change them freely without breaking a reader of the documented ones.

### Building and changing the dashboard

50. As the owner, I want `shed update` and `shed start` to need no Node, no build and nothing fetched, so that setting up a machine is still only those two commands.
51. As someone changing the app, I want one command to build it and one to run it with live reload against the running dashboard, so that UI work has a fast loop.
52. As someone changing the app, I want `uv run pytest` to fail when the committed build does not match the app's source, with the command that fixes it, so that a stale build is never staged.
53. As someone changing the app, I want a type error in the app or in a tool's component to stop the build, so that the pytest gate also covers type checking of the app.
54. As someone adding a page to a tool, I want to write its component beside the tool's `tool.py` and have the app find it with no change to host code, so that features stay optional and host code names no tool.
55. As someone writing a tool's component, I want shared pieces (data table, pill, status pill, facts, time and countdown, copy button, notice, the generic JSON view, the segmented control) to import from the app, so that every tool page looks like the rest.
56. As someone porting a tool, I want to move it with its own change, after which its `view.py` or `page.py` returns data and its HTML builder is deleted, so that each port is small and reviewable.
57. As someone reviewing a change, I want a test to fail when a tool's component imports from another feature that its feature does not need, so that the feature boundary holds on the app side too.


## Implementation Decisions

### Architecture

- **One server, two kinds of answer.** The Python dashboard server stays the only process. It answers the app's file for every page address and JSON for everything else. The scheduler, run store, tunnels, agent events, the event coalescer and `recheck` are untouched.
- **The app is static.** Vite builds it into plain files (one HTML entry, hashed scripts and styles) that the Python server serves. There is no Node at runtime. Next.js was rejected because its static export cannot serve addresses for job names unknown at build time, and NestJS because it would duplicate the run store, features and tunnels and need Node under launchd.
- **Client routing** uses React Router. The routes mirror today's page addresses one to one, including query strings, which are passed through to the server unchanged.
- **Data fetching and polling** use TanStack Query. Each page's data is one query keyed by its address. A refresh is a refetch on the page's interval (30 s, or 3 s when the page's data says it is busy) and an invalidation when `/api/stamp` changes (polled every 3 s, as today). A failed refetch keeps the last good data on screen.
- **Styling stays global and class-based.** The dashboard's current stylesheet moves into the app as one plain CSS file with its class names and custom properties unchanged. That keeps the root `DESIGN.md` system intact, and embedded pages, which use those classes, look right without changes. No Tailwind, no CSS-in-JS, no component library. The Inter font stays self-hosted at its current address.
- **The theme** keeps its three states, its `localStorage` key (`shed-theme`) and its boot script, which runs inline in the HTML entry before the stylesheet so no wrong theme flashes.

### Addresses the server answers

- **Page addresses** (`/`, `/jobs/<job>`, `/jobs/<job>/runs/<run>`, `/tools`, `/tunnels`, `/setup`, `/view/<job>`, `/page/<tool>`) answer the app's HTML entry with status 200. Any other address outside `/api`, `/static`, `/health`, `/events` and the favicon answers the same entry with status 404, and the app shows Not found. The entry is sent with `Cache-Control: no-store` and with framing forbidden (`X-Frame-Options: DENY`, `frame-ancestors 'none'`) on every address, because every page of the app can now hold an action.
- **The app's built files** are served under the static prefix with long-lived immutable caching, since their names carry a content hash.
- **The documented API keeps its shapes**: `/health`, `/api/stamp`, `/api/jobs` and its per-job routes, `/api/tools` and `/api/tunnels`. `shed start` and the job tools read `/health` and `/api/tunnels`, and the README documents the rest.
- **Agent events** (`POST /events/<tool>`) are unchanged.

### The app's API

- **Its own namespace.** The app's data and actions live under `/api/ui`, apart from the documented API, so they can change with the app. The rule is mechanical: **the data for page address A is `GET /api/ui` + A** (query string included), and **an action that posted to address A posts to `/api/ui` + A**. Examples: `GET /api/ui/jobs/bdo-session`, `GET /api/ui/view/bdo-session?hours=24`, `POST /api/ui/jobs/bdo-session/run`, `POST /api/ui/page/lark-send`, `POST /api/ui/setup/feature`, `POST /api/ui/tunnels/<id>/restart`. Embedded pages rely on this rule: the app turns any form or link inside one into its `/api/ui` counterpart with no per-tool knowledge.
- **`GET /api/ui/shell`** returns what the nav and health strip need: the shed version, whether the scheduler is on, the nav's links (each tool view per job, and each tool page with its tabs folded under its parent, the same grouping as today), the health strip's data and the current stamp. An unreadable cron file leaves out the view links and the health strip rather than failing, as today.
- **Every page-data answer** carries `title` (for the browser tab), `refresh_s` (30 or 3, from the same busy rules as today) and `stamp` (the run-store stamp the data was built from).
- **Page data per host page.** Each carries what the server-built page shows today, as data rather than markup:
  - Jobs: job summaries, next-run times as instants for the countdowns, the view link per job, the off-feature per job, unconfigured run folders, and the sample config when there are no jobs.
  - Job page: settings, latest record, history entries, view link, off-feature and running state.
  - Run page: the record.
  - Tools: features with their server names and commands, tools with flags and examples, and the switched-off features.
  - Tunnels: rows with state, public URL, self-tunnel flag and last error, plus the install state.
  - Setup: sections and rows, the features table and its notes, and the uninstall pieces when the address asks for them.
- **Actions** take form-encoded bodies, as today, and answer JSON: `{"notice": …}` on success, `{"error": …}` with a 4xx status when the action is refused, and `{"location": …}` when the action moves the owner elsewhere. The one such case is switching off a feature that still has something installed, which opens the uninstall pop-up (`/setup?uninstall=<feature>`). There are no 303 redirects. Every action refuses a body over 64 KiB with 413 before parsing it. Today only tool page saves have that limit; extending it to every action is deliberate, since the app's actions share one route.
- **Notices.** The Setup tab's, the Tunnels page's and the tool pages' notices come back in the action's answer and are no longer stored on the server. A job's notice stays where it is, kept by the server per job and carried in the job page's data: a run-now refused because its feature is switched off, or a run that could not start because a tick holds the lock. The run goes on in its own thread after the answer has gone back, so its refusal can only arrive with a later refresh.
- **Failures are JSON.** A `ToolError` while building data answers 500 with `{"error": …}`. An unknown job, run, view or tool page answers 404 with `{"error": …}`. A switched-off feature's view or page answers 404 with the off message and the switch-on command.

### The local check and framing

- **One checker.** The rules are unchanged and still enforced by the one `local_request` checker:
  - `GET /api/ui/setup` and `GET /api/ui/page/<tool>` take the local check, as their pages do today.
  - Every `POST /api/ui/...` takes the save check, `Origin` included.
  - Everything that answered anyone before (Jobs data, job and run data, Tools, Tunnels data, views) still does. The Tunnels data and the job data keep answering anyone because their pages always did; only their actions are local.
- **A refused local-only request** answers 403 with `{"error": …, "local_url": …}`, and the app shows the same message the 403 page shows today.
- **The app's `fetch` sends the browser's own `Origin`** on every POST, so the save check needs no change. The app sets no Content-Security-Policy that forbids inline event handlers while any embedded page remains, because embedded HTML uses them for its copy buttons.

### Embedded pages

- **An embedded page** is a page whose HTML the server still builds: each tool view and tool page until it is ported, and the host pages too during the first slice only (see Further Notes). `GET /api/ui/view/<job>` and `GET /api/ui/page/<tool>` return `{"kind": "html", "html": …}` built by its existing `view()` or `page()`. A ported one returns `{"kind": "data", "data": …}`. The page data also carries the heading, subtitle and tabs (label, count, current), so the app draws the heading and tabs the same way for both kinds.
- **The app shows embedded HTML inside its main area.** It keeps the behaviours that HTML relies on:
  - the global copy-button handler;
  - opening a `details` named in the address's hash;
  - ticking `.countdown[data-due]` elements;
  - keeping `details` open by id (or position) across a refresh.
- **Inside embedded HTML, the app intercepts:**
  - same-origin link clicks, which navigate in the app;
  - GET forms, which navigate to their action with the form's fields as the query;
  - POST forms, which post to the `/api/ui` counterpart of their action and then show the notice or error and refetch.
- **The old refresh rule stays for embedded pages only:** an embedded page is not replaced while a field inside it has focus or a `dialog` is open. Pages the app draws itself do not need the rule, because React keeps the field.

### Porting a tool

- **What a port changes:**
  - A ported tool view's `view.py` keeps `TITLE` and gains `data(job, runs, now, query)`, which returns a pydantic model or JSON-ready data; its `view()` is deleted.
  - A ported tool page's `page.py` keeps `TITLE`, `TAB_OF`, `TAB`, `SUBTITLE`, `badge()` and `submit(form)` unchanged, and replaces `page(query)` with `data(query)`.
  - `submit(form)`, the notice it returns, and its tests stay as they are; only the address it is posted to moves under `/api/ui`.
- **The component sits beside the tool**, as `view.tsx` or `page.tsx` next to `view.py` or `page.py`. It default-exports a React component that receives the data, the query and a way to navigate. The app finds every tool's component at build time with a glob over the tools tree, keyed by tool name, so the host code names no tool and no feature. Every feature's component is in the bundle, because the clone holds every feature. A switched-off one is unreachable, because the nav leaves it out and its data answers 404.
- **Shared pieces.** The app exposes one module of shared pieces for tool components: data table, pill and status pill, facts list, time ("ago", "until", countdown, duration), copy button, notice and error, the generic JSON view, the segmented control and the tab head. A tool's component imports only that module, React, its own folder, and tool folders in features its `feature.toml` needs.
- **No tool version bump.** A port does not change a tool's inputs or result shape, so `version` stays. The CHANGELOG gets a line under Unreleased for each user-visible change.

### Building and delivering the app

- **Where it lives.** The app's source has its own top-level folder in the repo, outside the Python package. Its build output lands inside the package's static folder, where the wheel picks it up and the editable install serves it. The build output is committed and must not be git-ignored. `node_modules` is git-ignored, and the build output and `node_modules` are added to `.graphifyignore`.
- **What the build does.** It runs the TypeScript compiler in strict mode over the app and every tool component, then Vite. It also writes a build manifest holding a hash of everything the build read: the app's source, every tool component, the package manifest and lockfile, and the build configuration.
- **The pnpm lockfile is committed.**
- **Commands.** The repo gains a build command, which AGENTS.md's "build: none" becomes, and a dev command. The dev command runs the Vite dev server on localhost with live reload, proxying `/api`, `/health` and the static font to the dashboard on port 8765.
- **The dev proxy and the local check.** The proxy rewrites `Host` to the dashboard's own (`localhost:8765`) on every request, because the local check requires it on local-only reads too. It rewrites `Origin` to the dashboard's own only when the request came with the dev server's own origin, and passes any other `Origin` through unchanged. It adds no forwarding header, since the local check refuses those. Without that `Origin` rule, a website could post to the dev server and have it forged into a local save while the dev server runs. Vite's default `allowedHosts` check stays on, so a DNS-rebound name is refused at the dev server before its `Host` could be rewritten. (Corrected 2026-12-17 at Vince's word: the first draft rewrote only `Origin`.)
- **Picking up a new build.** The HTML entry names the current build, and `/api/ui/shell` returns the build id. When it differs from the one the app loaded with, the app does a full reload on its next navigation or refresh (story 18).

### Where the Python code goes

- The dashboard module keeps the server, the handler, the local check, the coalescer and the HTML helpers that embedded pages still use. It must not grow.
- The code that builds page data and the app's API routes goes in new modules beside it, within the size limits in `docs/standards.md`.
- The server-built host pages and the old page script are deleted once their app pages ship.
- The size exemption the dashboard module has stays until the last embedded page is ported, then is reviewed.

### Documentation in the same change

- `docs/DESIGN.md` section 10 gets a dated entry recording the app: why, what was rejected and why (htmx `hx-boost`, a hand-written router in the old script, Next.js, NestJS, building in `shed update`, Vitest), the `/api/ui` rule, embedded pages and the port contract. It replaces the sentence "no framework, no build step, no dependency, nothing fetched from the network" with what still holds, which is nothing fetched from the network.
- `docs/standards.md`:
  - a TypeScript section (strict mode, naming, file size limits, where components live);
  - the narrow browser-test exception (see Testing Decisions);
  - the security rule extended to the `/api/ui` routes;
  - the dashboard module's exemption, restated.
- AGENTS.md: the build and dev commands, and steps 6 and 7 of "Adding or changing a tool" for `data()` and the component beside the tool.
- The README's dashboard section and `GLOSSARY.md` (app shell, embedded page, ported).


## Testing Decisions

### What makes a good test

A good test drives the dashboard the way the owner and agents do and asserts what they see or receive: the JSON an address answers, the status and headers, the text on the page after a click. It never reaches into React state, component internals or the order of fetches. Test names are sentences that describe the behaviour, as elsewhere in the repo.

### The one seam: a running dashboard server

The tests for this change start a real dashboard server on a temporary port with temporary cron, state and features files. This is the existing server fixture in the dashboard tests, with fake jobs and recorded runs. There are two ways in:

- **HTTP**, as today, for the API, the local check, framing, fallbacks and caching.
- **A headless Chromium**, through Python Playwright's sync API, loading the committed build from that same server, for what the app does in a browser.

### Browser tests are allowed here, and only here

`docs/standards.md` says tests run offline with no browser. The build amends it narrowly:

- Only the dashboard's tests may drive a browser, only headless Chromium, and only against a server on localhost.
- They stay offline and deterministic. Time in the page comes from Playwright's clock control. Waits use Playwright's auto-waiting assertions, never sleeps.
- They run in the normal `uv run pytest`, so the gate before staging covers the app.
- A missing Chromium fails with the command that installs it, rather than skipping. `shed update` already installs it on every machine.

### HTTP tests

These extend the existing dashboard tests:

- Every page address answers the HTML entry with framing forbidden and `no-store`. An unknown address answers the entry with 404. The built files answer with immutable caching.
- Each `/api/ui` page-data answer carries the fields this spec lists, for a fake cron file with recorded runs, a running job and a switched-off feature.
- The documented API answers exactly as before. Its shapes are pinned, including the two `shed start` reads.
- `GET /api/ui/setup` and `GET /api/ui/page/<tool>` refuse a tunnel, a proxy header, another host or port, and a non-loopback peer.
- Every `POST /api/ui/...` refuses those, plus a foreign or missing `Origin`.
- Any action over 64 KiB answers 413 before it is parsed, so a tool page's `submit` never sees it. A save answers the tool's notice, or its refusal as an error. A `ToolError` while building data answers 500 JSON.
- A switched-off feature's view or page answers 404 with the switch-on command. An unreadable cron file leaves the shell without view links and strip rather than failing.

### Browser tests

- Nav clicks, a view's selector and back and forward change the page with no new document load. The test checks that a marker set on the window survives.
- A reload or a pasted deep link opens the same page.
- A job recording a run shows on the open page within the stamp poll.
- Text typed in a field survives a refresh on a ported page and on the Setup tab's uninstall pop-up. An embedded page is not refreshed while one of its fields has focus.
- An open fold stays open across a refresh that reorders the list.
- Run-now shows running and then the result. A refused run-now shows its notice.
- A tool page's save (an embedded page first, then each port) shows its notice once under the tabs and the page as it now stands.
- The theme cycles and is remembered across a reload. A countdown ticks under the controlled clock.
- A tool page's tab shows its count.

### Guards

- **The build is fresh.** A test recomputes the source hash in Python, with the same rule the build used, and compares it with the committed manifest. On a mismatch it fails naming the build command.
- **Feature boundaries.** The tree test grows to read each tool component's imports and fail when one reaches into a feature its `feature.toml` does not need, or into the app beyond its shared-pieces module.

### Tool ports

A ported tool's view or page test moves from asserting on HTML to asserting on `data()`, loaded through the registry as today. Each port also gets a browser test of its component on the running server.

### Prior art

- The dashboard tests' server fixture and their `get` and `post_form` helpers, for the HTTP tests.
- The tests for local requests, framing and oversized forms, for the safety tests.
- The tree test, for the import boundary.
- The stamp test, for live updates.


## Out of Scope

- **A visual redesign.** The root `DESIGN.md` is unchanged and protected. Visual changes go through Impeccable separately.
- **Exposure.** Authentication, binding beyond localhost, and any change to what tunnels expose.
- **Pushing updates from the server** (server-sent events or WebSockets). The `/api/stamp` poll stays. Push is a possible follow-up.
- **Changes to the documented JSON API, the MCP job tools, the scheduler, the run store, tunnels or agent events.**
- **New pages, new features on existing pages, and table sorting or filtering.** The app makes them easier later; this spec only moves what exists.
- **Server-side rendering, Next.js, NestJS, a Node process at runtime, and building the app during `shed update`.**
- **Component tests in Vitest or any second test runner.**
- **An offline install of the app (service worker) and a mobile app.**


## Further Notes

### Suggested order for to-tickets

1. The build pipeline, serving the entry and built files, the freshness test and the browser-test fixture. Then the app shell (nav, health strip, theme, polling, Not found) with every page shown as an embedded page. This includes the host pages, whose existing body HTML the server returns as `{"kind": "html"}` for the moment. The tracer bullet proves serving, routing, refresh, forms and the local check from end to end.
2. The host pages ported one per ticket: Jobs; the job page and run page with the generic JSON view; Tools; Tunnels; Setup. When the last of them ships, the server-built host pages and the old page script are deleted. That is the first delivery Vince asked for: the app shell and host pages in React, with tool pages embedded.
3. The tool ports, one per ticket: agent-watch, bdo-incidents, product-search, lark-send, lark-track and meegle-todo. Each deletes that tool's HTML builder.

### Choices made while writing this spec

These were not discussed with Vince, and are open to change at review:
- the `/api/ui` namespace and its address rule;
- TanStack Query for fetching and polling;
- pnpm as the package manager (installed on this machine);
- TypeScript types for the API written by hand and pinned by the HTTP and browser tests, rather than generated from the pydantic models;
- the Origin rule for the dev proxy;
- leaving the TypeScript lint and format tools to the plan.

### Risks the plan must settle

- **Tool components live outside the app's folder.** Module resolution (React must resolve to the app's one copy) and type checking must reach them. Either the package manifest sits at the repo root, or the build aliases React and includes the tools tree.
- **The freshness hash must be computed identically by the build and by Python.** That means one rule for which files count and how paths and contents are joined.
- **Inline event handlers in embedded HTML rule out a strict Content-Security-Policy** until the last tool is ported. After that, a strict policy can be added as a follow-up.
- **`PRODUCT.md` repeats the "no framework, no build step" constraint.** It was written by Impeccable, so it is refreshed there, or edited by hand with Vince's say-so.
- **The browser tests need Chromium to launch** wherever `uv run pytest` runs, sandboxed agent sessions included.

### Constraints this keeps

- Every feature stays optional per machine.
- Host code names no feature.
- Setup is only `shed update` and `shed start`.
- The dashboard binds to localhost and answers its actions to this machine only.
