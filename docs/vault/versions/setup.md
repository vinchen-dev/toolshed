---
tags:
  - meta
  - changelog
tracks: graphify-obsidian-setup
updated: 2026-12-03
---

# graphify-obsidian-setup.md — changelog

Version history for [[graphify-obsidian-setup]]. Registry: [[VERSIONS]].

### 2.2.0 — 2026-12-03
- **Step 8 is a systematic, resumable scan.** It used to be a reading list written for web servers and a
  three-test bar per note, with nothing recording what had been read. It now starts by writing the scan
  document (`shed vault-scan --start` → `<VAULT>/scan.md`), writes the Overview, then slices the repo into
  1–3 chunks and each chunk further until every unit is one concept one note can describe. Every file
  belongs to one unit or to Skipped with a reason, and `shed vault-scan` checks this against the repo's real
  file list. Vince approves the map; then every unit gets a spec note in its chunk's topic folder, listed
  under its smaller chunk's heading (`shed vault-add --section`), and the box is ticked from the note on
  disk. Anything worth a knowledge or reference note goes under Findings when it is noticed. Subagents work
  one chunk each; only the main agent edits the document. `shed vault-scan --finish` records the commit the
  notes describe.
- **The hub fields have a tool.** `shed vault-hub` sets the summary, the stack line and the Key Paths table,
  so Step 8 no longer edits the hub file by hand; Step 4 says so.
- **Re-scan** runs Step 8 against the existing document: the units whose files changed in commits since
  the recorded one, and the files no unit covers yet. `/obsidian-maintenance` starts from the same list.
- **Step 9** also expects `shed vault-scan` to report the scan complete.
- MINOR: a rewritten step and two new tools; wired projects stay valid.
- **Per project:** nothing to re-wire. A project scanned under the old Step 8 can be scanned again with
  `/obsidian-setup` (re-scan); its existing notes stand for units by slug. `shed vault-bump --all` re-stamps
  the hubs' `setup_version` when convenient.

### 2.1.0 — 2026-12-03
- **`shed update` sets up the machine's vault side.** It ends by running the new `shed vault-setup`, which
  creates the vault folder at the resolved path when there is none, installs Graphify and its `/graphify` skill
  for each agent present, writes the Knowledge Graph and Vault Recall directives (replacing a Vault Recall that
  names `ovault`) and installs the Obsidian app on a Mac with Homebrew — each only when missing. Bootstrap
  rows 3 to 6 and Step 2 now come with row 2; Step 2's blocks are the text the tool writes.
- **The vault tools are core.** They moved from the optional `vault` group to `core/vault` (`tools/core/vault/`,
  `skills/core/vault/`), so every machine with the shed has them.
- **Step 0** warns that a vault kept elsewhere must be in `vault.env` before `shed update`, which otherwise
  creates an empty one at `~/Obsidian/Claude`.
- MINOR: one more step in the bootstrap, nothing to redo. **Per project:** nothing changes; `shed vault-bump
  --all` re-stamps the hubs' `setup_version` when convenient.

### 2.0.0 — 2026-12-02
- **The tooling left the vault and now ships with tool-shed.** The vault is a folder of notes only
  (`Projects/`, `Home.md`, Obsidian's settings). The CLI became the shed's `core/vault` group: `shed vault-projects`,
  `vault-recall`, `vault-open`, `vault-add`, `vault-mark`, `vault-init`, `vault-bump`, `vault-check`,
  `vault-status` and `vault-hook`, on the command line and over MCP (`tool-shed-vault`). The `ovault` command
  is retired with no shim. The six skills moved to tool-shed's `skills/core/vault/`, and FORMAT, VERSIONS, both
  histories, this runbook and How to Setup to its `docs/vault/`.
- **Bootstrap** is now: `uv`, tool-shed (`git clone` + `uv run shed update`), Graphify, the `/graphify` skill,
  the Obsidian app, the vault folder. The vault is no longer cloned, and enabling the Obsidian CLI is no
  longer asked for.
- **Step 0** resolves the vault with `shed vault-projects`. The tools find it from `--vault`, then
  `SHED_VAULT_DIR` (environment or `~/.config/shed/vault.env`), then `~/Obsidian/Claude`; a folder is a vault
  when it holds `Projects/`. A machine with no vault gets one in Step 4 (`shed vault-init --create-vault`).
- **Step 1** links the skills (`shed skills link`, and `shed skills link ~/.agents/skills` for Codex) instead
  of copying them; a link needs no sync after an update.
- **Step 2** — the Vault Recall directive names `shed vault-recall --query` and `shed vault-open --slug`.
- **Steps 4, 6–9 and Daily use** — every command is the shed's; a note body is passed as `--body` or
  `--body-file` (the shed reads no stdin). Not carried over: `skills sync`, `check --strict`, `hook status`
  as a separate mode, and running the tool straight from the vault folder.
- **New section** — *Moving a machine off `ovault`* lists the one-time switch for a machine set up before
  2.0.0.
- MAJOR: the bootstrap and every command changed, so a machine set up at 1.x must be switched once.
- **Per project:** nothing in the repo changes. Commit hooks written at 1.x keep working, because the hook
  calls graphify with the vault's path and never called the old CLI. Re-stamp the hubs with
  `shed vault-bump --all` after the machine is switched.

### 1.13.0 — 2026-11-24
- **Added `ovault`, the vault's own CLI (`tools/ovault/`), and wired the runbook and all six skills to it.** A
  stdlib-only Python tool that lives in the vault, so it knows the vault root from its own location. Bootstrap
  row 6 puts it on PATH (`uv tool install --editable "<VAULT-ROOT>/tools/ovault"`); with nothing installed it
  still runs as `python3 "<VAULT-ROOT>/tools/ovault" …`.
- **Runbook steps that became one command each:** Step 0 gains the `ovault root` shortcut · Step 1 installs and
  refreshes the bundled skills with `ovault skills sync` (replaces the per-OS `cp` loops) · Step 4 scaffolds the
  folders + hub with `ovault init` (replaces the bash/PowerShell `mkdir` and the hand-built hub; it never
  overwrites a hub) · Step 6 wires the hook's Obsidian export with `ovault hook install` (the hand patch remains
  as the fallback) · Steps 7–8 write notes with `ovault add` (frontmatter, version stamp and hub line included)
  · Step 9 verifies with `ovault status` + `ovault check`.
- **The vault copies of the skills are now the source of truth.** Installed copies are refreshed from
  `Templates/skills/`; `ovault status` reports any that drifted. (Before, the runbook called the installed
  copies "live" and the vault copies "snapshots", and nothing detected drift.)
- **Skills no longer carry the 4-step vault-discovery block.** `obsidian-recall` runs `ovault recall` →
  `ovault open` instead of reading the whole hub; `obsidian-audit` writes with `ovault add` / `ovault mark` and
  no longer reads `VERSIONS.md` or the hub; `obsidian-maintenance` starts with `ovault check`;
  `obsidian-migrate-projects` uses `ovault status` + `ovault bump`; `obsidian-format-update` gains a checklist
  item for the tool's built-in types.
- **Step 2's Vault Recall directive no longer names a path.** It tells the agent to run `ovault recall`, so the
  same text is right on every machine (the old one hardcoded `~/Obsidian/Claude/…`).
- **Step 4 no longer adds a bullet to `Home.md`.** `Projects/` is not in git, so a project list in that
  tracked file is right on one machine and wrong on the next; `ovault projects` lists the projects actually
  present. Existing bullets are left alone.
- **`ovault` implements [[FORMAT]] 2.7.0 and 2.8.0** — `plans/<topic>/` may nest, `preferences/` is the
  seventh type folder (`ovault add preferences … --scope <path>`), and `ovault init` writes the hub with
  `### Preferences` holding `_None yet._`, which the first preference replaces. `ovault check` reports a hub
  whose Preferences subsection is missing or out of step (`preferences-placeholder`).
- Additive — MINOR. Existing wiring keeps working; nothing has to be re-run on already-wired projects.

**Migration (1.13.0):**
- [ ] Install the CLI once per machine: `uv tool install --editable "<vault>/tools/ovault"`.
- [ ] Refresh the installed skills: `ovault skills sync`.
- [ ] Replace the `# Vault Recall` block in your global instruction file with the Step 2 text (optional but
      recommended — the old block makes the agent read the whole hub).
- [ ] `ovault status --all` — fix whatever it lists per project (a hook that stopped exporting:
      `ovault hook install -p <project>`; a moved repo: correct the hub's `repo:`).
- [ ] Projects that never got [[FORMAT]] 2.8.0: create `preferences/` and add the hub's `### Preferences`
      subsection with `_None yet._` (`ovault check` lists them as `missing-folder` / `preferences-placeholder`).
- [ ] `ovault bump --all` to stamp hubs with `setup_version: "1.13.0"`.

### 1.12.0 — 2026-11-19
- **The agent now bootstraps the machine itself.** The "Prerequisites — the user installs these by hand"
  section became **Bootstrap**: the agent checks `uv`, the `graphify` CLI, the `/graphify` skill registration
  (`graphify install --platform <agent>`) and the Obsidian app, and installs whichever is missing with the
  per-OS command, instead of stopping and pointing at `README.md`. Install-then-report: no confirmation
  before installing; everything installed is listed in the final report.
- **Step 0 clones the vault as a last resort.** When the Obsidian CLI, the common-location probe and the
  bounded search all find nothing, the agent clones `https://github.com/vinchen-dev/graphsidian.git` to
  `~/Obsidian/Claude` and creates its (gitignored) `Projects/` folder, instead of asking for a path. It still
  stops and asks if that folder exists but isn't a vault, or the clone fails.
- **Guard rails.** Vault / `uv` / `graphify` / skill registration are blocking — a failed install stops the
  run with the command and error. The Obsidian app is non-blocking (wiring is filesystem-only) and is skipped
  when the OS package manager is absent. Never `sudo`. The two in-app clicks (*Open folder as vault*, enable
  the CLI) stay with the user and are reported, not waited on.
- **Unchanged:** Step 8 still waits for explicit approval before writing derived notes.
- `obsidian-setup` skill, the [[How to Setup]] prompt and `README.md` updated to match; the only manual
  install left is the agent itself. `README.md`'s clone URL corrected to the real origin.
- Additive — MINOR. Existing wiring is untouched; nothing to re-run on already-wired projects.

**Migration (1.12.0):**
- [ ] Refresh the `obsidian-setup` skill in your agent's skill dir from `Templates/skills/obsidian-setup/`
      (the per-project setup does this when the installed copy is stale).
- [ ] Bump hub `setup_version` to `"1.12.0"` when convenient — no wiring changes needed.

### 1.11.0 — 2026-09-30
- **Step 4 scaffolds a seventh type folder, `preferences/`** ([[FORMAT]] 2.8.0) — added to both the bash `mkdir -p` brace list and the PowerShell array. Step 9's expected-folder listing updated to match.
- **Step 8 skips `preferences/`** in the initial codebase scan: a convention is a rule the human sets — a pattern visible in code isn't one — and conventions already in the repo's `CLAUDE.md`/`AGENTS.md` are loaded from there, not mirrored.
- Hub creation still reads the Project Hub template from [[FORMAT]], so new hubs pick up the `### Preferences` subsection (with its `_None yet._` placeholder) from there.
- Bumped `aligns_with_format` 2.7.0 → 2.8.0.
- Additive — MINOR. Hooks, export, and ignore files are unaffected; no re-wiring.

**Migration (1.11.0):**
- [ ] Create `<VAULT>/preferences/` on already-wired projects — the same step as [[FORMAT]] 2.8.0's migration; do it once.
- [ ] Bump hub `setup_version` to `"1.11.0"` when convenient — no wiring changes needed.

### 1.10.1 — 2026-09-21
- **Topic-grouping reference updated for [[FORMAT]] 2.7.0.** The note-grouping guidance now reads `specs/<topic>/`, `decisions/<topic>/`, or `plans/<topic>/`; it previously named only the first two.
- Bumped `aligns_with_format` 2.6.0 → 2.7.0 (layout references match current FORMAT).
- Wording only — PATCH. No wiring, folder, or step change; existing setups need nothing re-applied.

### 1.10.0 — 2026-08-03
- **Added a sixth bundled skill, `obsidian-maintenance` (`/obsidian-maintenance`).** A per-project, manually-run
  maintenance sweep (weekly/monthly) that re-checks whether a project's `specs/`, `reference/`, and
  `knowledge/` notes still match the current code, and proposes fixes for drifted or obsolete notes.
- **Graph-first by claim type.** Existence and structure/flow claims are settled via
  `graphify explain`/`path`/`affected`; behaviour/value/threshold claims — which the structure graph can't
  see — are confirmed by reading the graph-*located* source; string-literal `reference/` claims are checked
  by grepping source; external-system claims (Lark codes, bank UI, 3rd-party quirks) are routed to the user
  as "not code-checkable" rather than given a fabricated verdict.
- **Stateless + propose-and-confirm.** No per-note frontmatter, no ledger, no FORMAT change — each run emits
  an ephemeral report and proposes edits (or rewrite-or-remove for obsolete notes), writing only on user
  confirm; it never rewrites or deletes a note unprompted. Explicit-invocation-only, like `obsidian-audit`.
- Step 1 bundled-skill list five → six; the install loops and prose updated to include `obsidian-maintenance`.
  `How to Setup.md` daily-use table + "what the agent does" list updated to match.
- Additive — MINOR. Existing setups keep working; install the new skill (the per-project setup does this
  idempotently) and bump hub `setup_version` to `"1.10.0"` when convenient. No re-wiring.

**Migration (1.10.0):**
- [ ] Ensure `obsidian-maintenance` is present in your agent's skill dir (the per-project setup installs all six
      bundled skills idempotently; or copy `Templates/skills/obsidian-maintenance/` yourself).
- [ ] Bump hub `setup_version` to `"1.10.0"` when convenient — no wiring changes needed.

### 1.9.0 — 2026-08-03
- **Step 2 (global directives) trimmed to two behavioural directives.** The global instruction file now carries
  only (1) the graph-first *Knowledge Graph* directive and (2) a new *Vault Recall* directive that fires
  `obsidian-recall` before investigating/debugging or re-deriving a decision. The three per-skill `/`-trigger
  blocks (`obsidian-setup`, `obsidian-audit`, `obsidian-migrate-projects`) were **removed** — every bundled skill
  is auto-discovered from its `SKILL.md` `description` (installed Step 1), so the trigger blocks were redundant.
- **Graph-first directive refreshed** to read `GRAPH_SUMMARY.md` first (fall back to `GRAPH_REPORT.md`) and to
  cover the full set of structure-dependent tasks, matching the current canonical wording.
- Additive / simplification — MINOR. Existing global files keep working; drop the stale trigger blocks and add
  the Vault Recall directive when convenient.

### 1.8.0 — 2026-08-02
- **Restructured into the single self-contained agent runbook.** [[graphify-obsidian-setup]] is now the sole
  document an agent needs: the machine-level pieces that used to live in [[How to Setup]] (installing the
  bundled `obsidian-*` skills into the user skill dir; adding the global graph-first + trigger directives) are
  folded in as Steps 1–2, and the old "Skip map" / back-references to the manual scaffolder were removed.
- **Setup responsibility split clarified.** Manual software install (Obsidian + CLI, `uv` + `graphify`,
  `graphify install`) is now owned entirely by `README.md`; per-project wiring is a single agent prompt in
  [[How to Setup]] that points here. The agent does all skill/directive/project setup itself.
- **`/graphify` skill sourcing corrected.** It is registered by `graphify install` (Graphify's own installer),
  **not** bundled in `Templates/skills/`. Docs no longer reference a bundled `graphify` skill; the real bundled
  set is `obsidian-setup`, `obsidian-audit`, `obsidian-recall`, `obsidian-format-update`, and
  `obsidian-migrate-projects` (below). Removed the broken instruction to copy a bundled `graphify` skill out of
  the vault.
- **Hardened for any agent + any vault location.** The handoff prompt in [[How to Setup]] is now
  self-bootstrapping — it discovers the vault by **content** (`FORMAT.md` + `Projects/`) via the Obsidian CLI,
  common paths, or a recursive filesystem search, so the user never needs to know the vault path. Step 0 gained
  an explicit bounded recursive-search fallback and a note that the vault folder may be named anything. Steps
  1–2 are now agent-neutral: identify which agent you are and install into *its* user-level locations, with a
  "tell the user which files to add" fallback for agents that have no skill mechanism.
- **Added a bundled `obsidian-setup` skill (`/obsidian-setup`)** as a one-word entry point that reruns this
  runbook — brings the bundled-skill count to **five**. The pasted prompt remains the bootstrap for the first
  project on a machine / agents without skills; `/obsidian-setup` is the fast path thereafter. Added
  top-of-README + top-of-How-to-Setup quickstarts pointing at both paths.
- **`obsidian-migrate-projects` made portable, trigger matches its name.** It was previously invoke-by-name with
  hardcoded `/Users/vince/Obsidian/Claude/...` paths that broke on any other machine. It now resolves the vault
  by content (Step 0), carries bash **and** PowerShell command variants, references `/obsidian-setup` instead of
  the retired `graphify-obsidian-init` scaffolder, and is registered as an `/obsidian-migrate-projects` trigger
  block in Step 2 — trigger and skill name are the same, no alias to remember. This is the one-word way to bring
  an outdated vault's projects up to date after a format/setup bump.
- **Merged `obsidian-init` into `obsidian-setup`.** The codebase-scan procedure (what to scan, what to fill,
  anti-hallucination rules, three-test bar, note template, confirm-before-saving) moved verbatim into the
  runbook's **Step 8**, so both entry points get it: the `/obsidian-setup` skill and the pasted prompt.
  `/obsidian-init` no longer exists as a separate trigger — setup now populates the vault itself. A **re-scan
  mode** preserves the one capability that would otherwise be lost: run Step 8 alone to refresh derived notes
  after big code changes, without redoing the graph, hook, or skill installs.
- **Deleted the retired `Templates/bin/graphify-obsidian-init` scaffolder** (and its now-empty `bin/` dir), and
  cleaned its dangling references out of the `obsidian-format-update` skill. The agent-driven runbook creates the
  folders + hub directly, so the separate 0-token scaffolder script was dead weight.
- Additive/clarifying — no change to correctly-wired projects. Bump hub `setup_version` to `"1.8.0"`
  opportunistically; nothing to re-wire.

**Migration (1.8.0):**
- [ ] Re-run manual install Step 4 (`graphify install`) if you previously relied on a copied bundled `graphify`
      skill that no longer exists.
- [ ] Ensure the five bundled skills (`obsidian-setup`, `obsidian-audit`, `obsidian-recall`,
      `obsidian-format-update`, `obsidian-migrate-projects`) are present in your agent's skill dir (the
      per-project setup installs them, idempotently).
- [ ] Delete any installed `obsidian-init` skill folder and its `/obsidian-init` trigger block — it is merged
      into `obsidian-setup`.
- [ ] If you installed an earlier preview of this version, delete any installed `setup-project` skill folder
      and rename its trigger block to `obsidian-setup`; likewise rename the `obsidian-migrate-projects` trigger
      from `/update-project` to `/obsidian-migrate-projects`.
- [ ] Bump hub `setup_version` to `"1.8.0"` when convenient — no wiring changes needed.

### 1.7.1 — 2026-07-12
- Updated the bundled `obsidian-audit` skill to classify finalized PRDs as active `plan` notes under
  `plans/`.
- Updated the bundled `obsidian-recall` skill to route PRD requirement questions through the hub's
  `### Plans` subsection rather than `### Specs`, which remains reserved for behavior as built.
- Clarification only — the existing vault layout and note frontmatter already support PRDs as plan notes;
  no project migration or rewiring is required.

### 1.7.0 — 2026-07-12
- Added Codex as a fully supported setup agent alongside Claude Code.
- Machine setup now covers Codex CLI installation, global instructions in `~/.codex/AGENTS.md`, and user
  skills in `~/.agents/skills/`, while retaining Claude Code's `~/.claude/CLAUDE.md` and
  `~/.claude/skills/` paths.
- Phase 2 and the AI setup template now use agent-neutral instructions and support semantic extraction
  through subagents from either Claude Code or Codex.
- Additive — existing Claude Code installations remain valid; Codex users only need to install the same
  skills and global graph-first directive in the Codex-specific locations.

**Migration (1.7.0):**
- [ ] If using Codex, copy the bundled skills to `~/.agents/skills/` and add the graph-first and trigger
      blocks to `~/.codex/AGENTS.md`.
- [ ] Bump hub `setup_version` to `"1.7.0"` after verifying the chosen agent setup.

### 1.6.0 — 2026-07-05
- **`$CLAUDE_VAULT` env var fully deprecated** (1.5.0 had demoted it to an optional first probe). The vault
  root is now resolved from the **running Obsidian instance via the obsidian CLI**:
  `obsidian vault="Claude" eval code="app.vault.adapter.basePath"` (strip the leading `=> `; verify
  `FORMAT.md` exists in the result). Discovery order is now: (1) obsidian CLI, (2) filesystem search,
  (3) ask the user. Never read or set `$CLAUDE_VAULT`.
- `graphify-obsidian-init` no longer honors `$CLAUDE_VAULT`: it resolves `VAULT_BASE` via the obsidian CLI
  and falls back to `~/Obsidian/Claude` if Obsidian isn't running.
- The three vault skills (`obsidian-recall`, `obsidian-audit`, `obsidian-init`) resolve the vault the same
  way — see their "Locating the vault" sections; template copies re-synced from `~/.claude/skills/`.
- Additive — correctly-wired projects need no re-wiring (the hook's export path was already hardcoded at
  scaffold time).

**Migration (1.6.0):**
- [ ] Remove any persisted `CLAUDE_VAULT` env var (`[Environment]::SetEnvironmentVariable("CLAUDE_VAULT", $null, "User")` on Windows).
- [ ] Bump hub `setup_version` to `"1.6.0"` when convenient — no wiring changes needed.

### 1.5.0 — 2026-07-05
- **Cross-platform / portability pass** (template was macOS-centric). Changes:
  - **Vault root is no longer hardcoded** to `~/Obsidian/Claude`, and no longer hinges on an env var. Added
    `<VAULT-ROOT>` as a placeholder resolved by a **discover-first protocol**: (1) use `$CLAUDE_VAULT` only if
    already set and valid, (2) else search common locations for the folder holding `FORMAT.md` + `Projects/`
    (POSIX + PowerShell snippets given), (3) else **ask the user** — never guess or create a new vault. Known
    roots listed as hints only (macOS `~/Obsidian/Claude`; a Windows box `C:\Users\vince\Desktop\Claude`).
  - Added a **Platform / shell** note: bash blocks are macOS/Linux; Windows uses PowerShell/Git Bash;
    embedded absolute paths get the *resolved* `<VAULT>`, not a literal `~/Obsidian/...`.
  - Added a **Husky / `core.hooksPath`** warning (Step 3): `graphify hook install` can error on a
    Windows-style `core.hooksPath`, hooks live in `.husky/` not `.git/hooks/`, how to detect an
    already-installed block, how to install into `.husky/` without disabling Husky's own hooks, and that
    graphify's block coexists with lint-staged.
  - **Step 4** now says to patch `.git/hooks/post-commit` **or `.husky/post-commit`** (whichever holds the
    `graphify-hook-start` marker), and the embedded export path carries a Windows example + a note that the
    hook runs detached so `$CLAUDE_VAULT` can't be relied on — hardcode the resolved path.
  - **Step 1** gained a PowerShell variant (brace-expansion `mkdir` isn't supported there).
  - Bumped `aligns_with_format` 2.2.0 → 2.4.0 (layout references — incl. `investigations/` — match current FORMAT).
- Additive/clarifying — no change to correctly-wired projects. A project already at 1.4.0 stays valid; bump
  its hub `setup_version` to `1.5.0` opportunistically (nothing to re-wire unless it uses Husky and was
  missing the `.husky/` hook or the Obsidian export patch).

**Migration (1.5.0):**
- [ ] No action for POSIX projects wired correctly at 1.4.0 — bump hub `setup_version` to `"1.5.0"` when convenient.
- [ ] If a project uses Husky/`core.hooksPath`: confirm the graphify rebuild block lives in `.husky/post-commit`
      (not `.git/hooks/`) and that the **Obsidian export patch** (Step 4) is present in it.

### 1.4.0 — 2026-07-02
- Init script now creates `investigations/` alongside the other type folders (`mkdir -p …{specs,decisions,knowledge,reference,plans,investigations}`).
- Hub heredoc now includes a `### Investigations (\`investigations/\`)` subsection in `## Notes`.
- Additive — no wiring change; re-run on older projects to pick up the new folder.

**Migration (1.4.0):**
- [ ] Run `mkdir investigations/` in any existing project vault folder to match.
- [ ] Add `### Investigations (\`investigations/\`)` to hub `## Notes` when convenient.
- [ ] Bump hub `setup_version` to `"1.4.0"`.

### 1.3.0 — 2026-06-26
- Moved the **graph-first `CLAUDE.md` directive from per-project to a global, conditional directive** in
  `~/.claude/CLAUDE.md` (fires only when the repo has a `graphify-out/`). Removed the per-project paste step
  from both guides; documented the global block as a one-time-per-machine prerequisite in [[How to Setup]]
  → *Machine setup* (so it can be reproduced on a new PC). The init script is unchanged on this point (it
  never touched `CLAUDE.md`).
- Net: a new project no longer needs a `CLAUDE.md` step — graph-first is inherited from the global directive.
- Migration for existing projects: optional — you may delete the now-redundant per-project `## Knowledge
  Graph` section from a repo's `CLAUDE.md` once the global directive is in place. Bump hub `setup_version` to `1.3.0`.

### 1.2.1 — 2026-06-26
- Clarification only (no new requirement): name **post-checkout** alongside post-commit as a hook
  `graphify hook install` creates, restate that neither fires on `git pull`, and (in [[How to Setup]]) note
  the init script stamps both `format_version` + `setup_version` on the hub. No migration — projects at
  1.2.0 are already compliant.

### 1.2.0 — 2026-06-26
- Added **`.graphifyignore`** to setup: create a corpus-tuning ignore file (exclude `node_modules/`, `dist/`,
  `build/`, `public/`, logs, generated source) before the first build so the graph indexes signal, not noise.
- Added a **`CLAUDE.md` graph-first directive** step: a "Knowledge Graph" section telling the assistant to
  read `GRAPH_REPORT.md` / `graphify query` before crawling files — the durable replacement for the fragile
  PreToolUse hook. Mirrored into [[How to Setup]] (now Steps 1–5; new Step 4).
- Additive — existing wiring still valid; re-run these two on older projects to reach 1.2.0.

### 1.1.0 — 2026-06-26
- Added daily-use guidance for **`git pull`**: the post-commit/checkout hook does not fire on a fast-forward
  pull, so the graph (and its Obsidian export) stay stale until the next commit. Run `graphify update .`
  (0 tokens, AST-only) to resync. Mirrored into [[How to Setup]].
- Additive — no change to the setup steps.

### 1.0.0 — 2026-06-24
- Initial setup template: output-location table (engine state at repo root, `graphify-auto/` in the vault),
  6-step wiring (hub → build → export + hook install → patch the Obsidian export into the hook → hub Graph
  section → verify), and daily-use guidance. Aligns with [[FORMAT]] 2.2.0.

<!--
TEMPLATE for future entries:

### X.Y.Z — YYYY-MM-DD
- <what changed>
- Bump doc_version in graphify-obsidian-setup.md frontmatter + the Registry row in VERSIONS.md
-->
