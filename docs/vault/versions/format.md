---
tags:
  - meta
  - changelog
tracks: FORMAT
updated: 2026-12-03
---

# FORMAT.md — changelog

Version history and per-version migration checklists for [[FORMAT]]. Registry: [[VERSIONS]].
[[FORMAT]]'s *Migrating* section points here.

### 2.10.0 — 2026-12-03
- **The scan document.** A project folder may hold `scan.md` beside the hub: the working document of the
  codebase scan (setup 2.2.0, Step 8) — Overview, a Map of chunks and units with their files, Skipped,
  Findings, and the Inventory and Coverage that `shed vault-scan` writes. It is not a note: the hub does not
  route it, recall never reads it, and `shed vault-check` no longer reports it as a stray entry. FORMAT.md
  gained a *Scan Document* section and a `scan.md` line in *Folder Layout*.
- **Index notes may group their parts under headings** (*Documenting a Multi-Part Feature*). A scan's smaller
  chunks become those headings, so slicing deeper than one topic level needs no nested folder.
  `shed vault-add --section <heading>` lists a part under one.
- **Index notes have no word budget**, the same rule the hub has had since 2.9.0: an index holds one router line
  per part and recall returns only the matching ones. A scanned chunk with sixty units gives a 1,200-word index;
  `shed vault-check` no longer flags it as oversize.
- Additive — MINOR.
- **Migration:** none. Existing notes and index notes stay valid; `shed vault-bump --all` re-stamps the hubs
  when convenient.

### 2.9.1 — 2026-12-02
- **Tool names only.** FORMAT.md → *AI Agent Access* and *Rules* name the shed's vault tools
  (`shed vault-recall --query`, `shed vault-open --slug`, `shed vault-add`, `shed vault-mark`,
  `shed vault-init`, `shed vault-check`) in place of the `ovault` commands, because the tooling moved out of
  the vault into tool-shed (setup 2.0.0). FORMAT.md itself now ships in tool-shed's `docs/vault/`.
- No folder, field or rule changed — PATCH.
- **Migration:** none. Hubs and notes stamped 2.9.0 stay valid; `shed vault-bump --all` re-stamps the hubs
  when convenient.

### 2.9.0 — 2026-11-24
- **Hub word budget replaced by a per-hook limit.** The ~400-word hub budget introduced in 2.4.0 was not
  achievable: every note needs a router line and `knowledge/` cannot nest, so the three real hubs measured 856,
  2,589 and 4,254 words (32, 88 and 151 entries; median hook 16–24 words). The budget existed to keep the
  recall step "read only the hub" cheap. `ovault recall` now reads the hub itself and returns only the matching
  hooks, so hub length no longer costs an agent tokens. FORMAT.md → *Rules*:
  - "Hub is a router, kept lean (≤ ~400 words…)" became **"Hub is a router: hooks only, no word budget"** — one
    router line per note or index, never content; length scales with the project.
  - "High-signal hooks" gained **"one line, ≤ ~30 words"** — a hook is a pointer, not a summary; when a note is
    extended its hook is rewritten, not appended to. (54 hooks exceeded the limit when it was introduced; the
    longest was 96 words, grown by appending a clause each time its note was extended.)
- **Named `ovault` as the way to follow the format.** *AI Agent Access* now states that the vault's CLI
  (`tools/ovault/`) runs the recall protocol in two calls (`ovault recall` → `ovault open`), writes notes and
  hub router lines in this format (`ovault add`, `ovault mark`, `ovault init`), and lints a project against the
  rules (`ovault check`). The four manual steps stay as the description of what the tool does and as the fallback.
- `ovault check` follows the rule: it no longer reports a hub as over budget, and reports `hook-long` for any
  hook over ~30 words. The 2.7.0 and 2.8.0 migration notes below that say "only if a hub is over its word
  budget" now read as "only if the hub has become hard to scan".
- A rule changed — MINOR. No existing note or hub becomes invalid.

**Migration (2.9.0):**
- [ ] Nothing mandatory.
- [ ] Trim hooks over ~30 words when you next touch their note — `ovault check --full | grep hook-long` lists
      them. Move the detail into the note; keep the hook to what the note answers.
- [ ] Bump `format_version` to `"2.9.0"` on hubs when convenient (`ovault bump --all`).

### 2.8.0 — 2026-09-30
- Added **`preferences/` human type folder** (tag: `preference`): repo working conventions an agent must follow when working in the project's repo — file/folder naming, where new files of a given kind go, directory-structure rules. Answers "How should this be organized / named / where does X go?". Not product decisions (`decisions/`), as-built behavior (`specs/`), or lessons (`knowledge/`); a convention's *why*, if worth keeping, stays a decision note that the preference links to.
- **Current-state semantics:** a preference note states the rule as it stands today — edited in place when the convention changes, deleted (with its hub entry) when retired. This is the opposite of `investigations/` and `plans/`, which keep history, because a stale convention actively misplaces files.
- **Capture bar:** record a convention only when the user stated or confirmed it, or the repo enforces it; never mirror what the repo's `CLAUDE.md`/`AGENTS.md` already carries. New optional `scope:` frontmatter field names the repo path a rule governs.
- Added the **Preferences Notes** section (permanence, hub hooks, recall rule, cross-links, canonical template) and a `### Preferences` hub subsection placed after `### Investigations`. It is kept with a `_None yet._` line while empty — the one exception to omitting empty subsections — so an agent checking it before placing files sees an explicit "nothing recorded".
- `/obsidian-audit` gained the type (save/skip rules, type-table row, embedded template, hub guidance, file-path row) in both skill copies (`~/.claude/skills/` and `Templates/skills/`). The setup runbook scaffolds the folder ([[graphify-obsidian-setup]] 1.11.0).
- `preferences/` stays flat. Additive — MINOR. No existing note becomes invalid.

**Migration (2.8.0):**
- [ ] Create `Projects/<project>/preferences/` in every existing project — an empty folder is expected.
- [ ] Add ``### Preferences (`preferences/`)`` to the hub's `## Notes` after `### Investigations` (before `### Not covered yet` / `### Graph`), holding a single `_None yet._` line until the first note lands.
- [ ] Nothing to move by default. If an existing `decisions/` or `knowledge/` note is really just an operative naming/placement rule with no rationale worth keeping, it may move to `preferences/` when next touched — keep any *why* in `decisions/` and cross-link. Don't copy conventions the repo's own `CLAUDE.md`/`AGENTS.md` already holds.
- [ ] Bump `format_version` to `"2.8.0"` on hubs/notes when convenient (`/obsidian-migrate-projects` handles this).

### 2.7.0 — 2026-09-21
- **Topic grouping extended to `plans/`.** `plans/<topic>/` (index + atomic parts, same pattern as `specs/<topic>/` and `decisions/<topic>/`) is now allowed when one theme grows past ~5 related notes. Previously only `specs/` and `decisions/` could nest, so a project accumulating a multi-phase roadmap had to route every phase as its own hub line — the same hub-budget pressure 2.6.0 resolved for ADRs, recurring for plans.
- `/obsidian-audit`'s grouping rule and File Path Reference table updated to match, in both skill copies (`~/.claude/skills/` and `Templates/skills/`).
- `knowledge/`, `reference/`, `investigations/` remain flat — unchanged.
- Additive — MINOR. No existing note becomes invalid.

**Migration (2.7.0):**
- [ ] Nothing mandatory. Flat `plans/` notes stay valid indefinitely.
- [ ] **Only if a hub is over its word budget:** regroup that project's largest `plans/` theme into `plans/<topic>/` — move the notes, write a `<topic>-00-index.md` (the phase list/order plus any intro prose lifted out of the hub), and replace the flat hub lines with one index line. Keep each plan's `status:`/`completed:` frontmatter and its `(done)` hub marker intact; re-point inbound `[[wikilinks]]` if any break.
- [ ] Bump `format_version` to `"2.7.0"` on hubs/notes when convenient (`/obsidian-migrate-projects` handles this).

### 2.6.0 — 2026-08-02
- **Topic grouping extended to `decisions/`.** `decisions/<topic>/` (index + atomic parts, same pattern as `specs/<topic>/`) is now allowed when one theme grows past ~5 related notes. Previously only `specs/` could nest, so an ADR-heavy project had to route every ADR as its own hub line — `hike-ph` carried 14 flat `infra-*` lines plus an introductory prose paragraph, putting its hub at 620 words against a ~400 baseline. Grouping collapses that to one `[[<topic>-00-index]]` router line, and the introductory prose moves into the index note where content belongs.
- **Clarified "don't pre-create empty folders"** — the rule governs optional `<topic>/` nesting, not the six standard type folders, which [[graphify-obsidian-setup]] Step 4 scaffolds at setup. Resolves a direct contradiction between FORMAT and the setup runbook (an empty `investigations/` on a new project is expected, not a defect).
- `knowledge/`, `reference/`, `plans/`, `investigations/` remain flat — unchanged.
- **Fixed stale version stamps in FORMAT.md's own embedded templates.** The hub, atomic-note, and investigation
  templates hardcoded `format_version: "2.2.0"` / `"2.3.0"` and `setup_version: "1.3.0"` — four versions behind,
  despite a comment claiming they were current. An agent copying a template verbatim stamped the wrong version
  onto every new note. They are now `"<current, from VERSIONS.md>"` placeholders, matching the style
  `obsidian-audit` already used, so they cannot drift again. Added a checklist line to `obsidian-format-update`
  forbidding hardcoded numbers there.
- Additive — MINOR. No existing note becomes invalid.

**Migration (2.6.0):**
- [ ] Nothing mandatory. Flat `decisions/` notes stay valid indefinitely.
- [ ] **Only if a hub is over its word budget:** regroup that project's largest `decisions/` theme into `decisions/<topic>/` — move the notes, write a `<topic>-00-index.md` (list + any cross-cutting rules, plus the intro prose lifted out of the hub), and replace the flat hub lines with one index line. Re-point inbound `[[wikilinks]]` if any break.
- [ ] Bump `format_version` to `"2.6.0"` on hubs/notes when convenient (`/obsidian-migrate-projects` handles this).

### 2.5.0 — 2026-07-06
- **Plan notes gained a lifecycle:** frontmatter `status: active | done` + `completed: <YYYY-MM-DD>` when done. Completed plans keep their hub entry with a `(done)` marker appended; active plans stay unmarked. `/obsidian-audit` proposes the flip in its confirm step when a session explicitly shows a plan was completed — never inferred, no sweeping of other active plans.
- Added **Plan Notes** section to [[FORMAT]] (lifecycle, hub marker, flip rule). `obsidian-audit` and `obsidian-recall` skills updated across all four setups (Templates, `~/.claude`, `~/.codex`, `~/.agents`).
- Additive — no structural change to folders or required frontmatter.

**Migration (2.5.0):**
- [ ] Nothing mandatory. Existing plan notes gain `status:` (and `completed:` if applicable) the next time they are touched.
- [ ] Append `(done)` to hub entries of plans already known to be completed, when convenient.
- [ ] Bump `format_version` to `"2.5.0"` on hubs/notes when convenient (obsidian-migrate-projects handles this later).

### 2.4.0 — 2026-07-04
- **Hub budget scales for large projects:** baseline ≤ ~400 words; +~1 router line per additional routed `…-00-index`/topic beyond the baseline. Hard rule unchanged — the hub holds hooks, never content.
- Added optional `### Not covered yet` hub subsection (between Investigations and Graph): routes to a note listing deliberately deferred domains.
- Additive/wording — no structural change to folders or required frontmatter.

**Migration (2.4.0):**
- [ ] Nothing mandatory. Hubs already using `### Not covered yet` (PMS2.0_PH) are now standard-compliant as-is.
- [ ] Bump `format_version` to `"2.4.0"` on hubs/notes when convenient (obsidian-migrate-projects handles this later).

### 2.3.0 — 2026-07-02
- Added **`investigations/` human type folder** (tag: `investigation`): permanent issue-investigation notes recording symptom → hypotheses ruled out → root cause → resolution, so a recurring issue recalls how it was fixed. `status: open | resolved`; symptom-first titles and hub hooks; `(open)` marker for unresolved. Named exception to atomic rule. Distilled lessons still go to `knowledge/`/`decisions/` and cross-link.
- Added `### Investigations` subsection to Project Hub template.
- Additive — no structural change to existing type folders.

**Migration (2.3.0):**
- [ ] Nothing mandatory. Create `investigations/` when a project's first investigation lands.
- [ ] Bump `format_version` to `"2.3.0"` on hubs/notes when convenient.

### 2.2.0 — 2026-06-24
- Added **`plans/` human type folder** (tag: `plan`): implementation plans, feature plans, roadmaps. Distinct from `specs/` (as-built behavior) and `decisions/` (why we chose X).
- Added **`graphify-auto/` machine-generated folder**: post-commit auto-rebuilt code graph, sentinel convention (`<!-- @generated -->`/`<!-- @user -->`), and recall guidance (use `graphify query` — not vault recall — for code-structure questions).
- Added `### Plans` and `### Graph` sections to the Project Hub template.
- Additive — no structural change to existing type folders.

**Migration (2.2.0):**
- [ ] Add `plans/` folder to any project with implementation plans to store.
- [ ] Add `### Plans` subsection to hub `## Notes` (omit if empty).
- [ ] Add `### Graph` with `<!-- @generated -->` sentinel to hub if project uses graphify.
- [ ] Bump `format_version` to `"2.2.0"` on hub and all notes.

### 2.1.0 — 2026-06-22
- Added the **AI Agent Access (recall) protocol** — the minimal, no-exploration read path (1 hub + 1 note) an agent follows.
- Added rules that keep recall cheap: **hub is a lean router (≤ ~400 words)**, **high-signal hooks** (each says what its note answers), ignore `_Index_of_*`.
- Additive — no structural change.

**Migration (2.1.0):**
- [ ] Trim any hub over ~400 words (move content into notes). Sharpen vague note hooks to say what each note answers.
- [ ] Bump `format_version` to `"2.1.0"`.

### 2.0.0 — 2026-06-22
- **Type folders.** Notes are now separated by purpose into `specs/`, `decisions/`, `knowledge/`, `reference/` (was: flat notes + ad-hoc topic folders). Added the Note Types & Folders taxonomy.
- Multi-part topics now live under `specs/<topic>/`. `decisions/`, `knowledge/`, `reference/` stay flat.
- Tag set aligned to folders: `spec`, `decision`, `gotcha`, `pattern`, `api-quirk`, `bug`, `reference`.
- Hub `## Notes` is now grouped by the four type subsections.

**Migration (2.0.0):**
- [ ] Create the type folders that apply; move each note into the folder matching its purpose.
- [ ] Move multi-part topic folders under `specs/` (e.g. `audit-report/` → `specs/audit-report/`).
- [ ] Retag notes to the aligned tag set (e.g. a config/endpoint note tagged `api-quirk` → `reference`).
- [ ] Regroup the hub `## Notes` into Specs / Decisions / Knowledge / Reference subsections.
- [ ] Wikilinks resolve by basename, so moves don't break links — only update links when renaming.
- [ ] Bump `format_version` to `"2.0.0"` on every migrated note + the hub.

### 1.4.0 — 2026-06-22
- Added **Decisions vs Spec**: stakeholder/business decisions live in a project `decisions/` folder (tagged `decision`), separate from feature spec folders, and are linked from the spec note they affect.

### 1.3.0 — 2026-06-22
- Added **filename ordering** for multi-part topics: zero-padded numeric prefixes (`00-index`, `01..NN`); cross-cutting notes stay unnumbered and group at the end.

### 1.2.0 — 2026-06-22
- Added the **Documenting a Multi-Part Feature** pattern (index + atomic parts + shared cross-cutting notes).

### 1.1.0 — 2026-06-22
- Added **Topic Grouping**: a project area with many notes can live in a one-level subfolder with its own index note.

### 1.0.0 — 2026-06-22
- Initial format: `Projects/<project>/` with a hub + flat atomic notes; frontmatter + `See also:` link rule; semantic versioning + migration process.

<!--
TEMPLATE for future entries:

### X.Y.Z — YYYY-MM-DD
- <what changed>

**Migration (X.Y.Z):**
- [ ] <step per affected note type>
- [ ] Bump format_version to "X.Y.Z" on migrated notes + the Registry row in VERSIONS.md
-->
