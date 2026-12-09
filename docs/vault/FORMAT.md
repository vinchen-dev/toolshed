---
tags:
  - meta
format_version: "2.10.0"
updated: 2026-12-03
---

# Project Format — v2.10.0

The **single source of truth** for how every project is structured in the vault. It ships with tool-shed (`docs/vault/`), not inside the vault, and the `/obsidian-audit` skill and the `shed vault-*` tools follow it. Change the format here, bump the version, log it in the [Changelog](#changelog), then migrate existing projects (see [Migrating](#migrating)).

Every project note carries a `format_version` matching the version of this file it was last built/migrated against — so you can tell at a glance what needs updating.

## AI Agent Access (recall) — read this first

The whole layout exists to let an agent recall knowledge **without exploring** — one router read, one note read. Protocol:

1. **Check the hub exists:** `Projects/<project>/<project>.md`. If not, the project has no notes — stop, don't search.
2. **Read only the hub.** Its `## Notes` is a router: every note listed as `[[note]] — hook`, grouped by type. The hook says what each note answers — enough to choose without opening anything else.
3. **Open exactly one note** whose hook matches the task. For a multi-part topic, open its `…-00-index` (a sub-router), then the one part you need.
4. **Never** read a folder wholesale, never read `_Index_of_*` files (auto-generated noise), never grep the vault when the hub answers it.

**Before placing files:** when about to create, name, or move files in the project's repo, the note to open is under the hub's `### Preferences` — scan those hooks first (see [Preferences Notes](#preferences-notes)).

This costs ~1 hub + 1 note per recall regardless of how big the project gets. The rules below (a hooks-only hub, short high-signal hooks, atomic notes) are what keep that true.

**The tools do this for you.** The shed's vault tools (the `vault` feature of tool-shed) run the protocol in two calls: `shed vault-recall --query "<keywords>"` reads the hub (and every `…-00-index` it routes) and returns only the hooks that match, ranked; `shed vault-open --slug <slug>` returns the one note. Use them instead of reading the hub file yourself — the agent then pays for a handful of hooks, not the whole router. For the *before placing files* check, `shed vault-recall --type preferences` lists the repo's conventions. The same group writes notes in this format (`shed vault-add`, `shed vault-mark`, `shed vault-init`) and lints a project against the rules below (`shed vault-check`). The four steps above are what they do, and the fallback when the shed is unavailable.

## Folder Layout

```
Projects/<project>/
  <project>.md          # hub — the only entry point; overview + index by type
  scan.md               # the codebase scan's working document — not a note (see Scan Document)
  specs/                # how features/system work AS BUILT (behavior reference)
    <slug>.md
    <topic>/            # multi-part feature → topic subfolder (see Multi-Part)
      <topic>-00-index.md
      <topic>-NN-<part>.md
  decisions/            # decisions, ADRs, architectural constraints, "why X"
    <slug>.md
    <topic>/            # many related ADRs → topic subfolder (see Multi-Part)
      <topic>-00-index.md
      <topic>-NN-<part>.md
  knowledge/            # reusable lessons: gotchas, patterns, api-quirks, bug root-causes
    <slug>.md
  reference/            # external lookup facts: endpoints, credentials, pricing, doc links
    <slug>.md
  plans/                # implementation plans, feature plans, roadmaps (human-authored)
    <slug>.md
  investigations/       # issue investigations: symptom → ruled-out → root cause → resolution
    <slug>.md
  preferences/          # repo working conventions: naming, where new files go, directory rules
    <slug>.md
  graphify-auto/        # machine-generated graph nodes (one .md per code entity)
                        # rebuilt automatically by post-commit hook — never edit manually
```

One project = one folder. Inside it, notes are separated by **type folder** (below).

**The seven standard type folders are scaffolded at setup** (see [[graphify-obsidian-setup]] → Step 4) — an empty one is expected on a new project and is not a defect. The "create it only when it has a note" rule applies to **optional nesting**: don't pre-create `specs/<topic>/` or `decisions/<topic>/` subfolders before they have notes. Tiny projects may keep a few notes flat beside the hub until a type accumulates enough to warrant its folder.

## Note Types & Folders

Every atomic note belongs to exactly one type folder, chosen by **purpose**:

| Folder | Holds | Tag | Ask |
|--------|-------|-----|-----|
| `specs/` | How our feature/system behaves as built | `spec` | "How does X work?" |
| `decisions/` | Stakeholder rulings, architectural decisions/constraints, "why we chose X" (dated, sourced) | `decision` | "Why is it this way / what did we agree?" |
| `knowledge/` | Reusable lessons not tied to one feature | `gotcha` `pattern` `api-quirk` `bug` | "What did we learn / what's the trap?" |
| `reference/` | External facts you look up, not derive | `reference` | "What's the URL / key / price?" |
| `plans/` | Implementation plans, feature plans, roadmaps — what we're building and how we'll build it | `plan` | "What's the plan for X / what are we building?" |
| `investigations/` | Issue investigations — symptom, hypotheses ruled out, root cause, resolution | `investigation` | "Have we seen this issue before / how was it fixed?" |
| `preferences/` | Repo working conventions an agent must follow — file/folder naming, where new files of a given kind go, directory-structure rules (not product decisions, specs, or knowledge) | `preference` | "How should this be organized / named / where does X go?" |

The note's primary tag matches its folder's domain. When a note could fit two folders, pick by the **question it answers** (the "Ask" column).

## Machine-Generated Folder — `graphify-auto/`

`graphify-auto/` is **not a human type folder**. It is rebuilt automatically by the post-commit git hook (`graphify --update`). Do not create, rename, or edit notes here manually.

**Contents:** one `.md` per code entity (function, route, service, model). Notes contain wikilinks to related nodes and appear in Obsidian Graph View alongside human notes.

**Sentinel convention:** If you annotate a generated node, wrap your addition in `<!-- @user -->…<!-- /@user -->`. The `<!-- @generated -->…<!-- /@generated -->` block is overwritten on every rebuild; only `<!-- @user -->` blocks survive.

**Recall:** for code-structure questions ("what calls X?", "trace the flow through Y"), query the graph — `graphify query "<question>"` — rather than reading `graphify-auto/` notes individually. The vault recall protocol (hub → one note) does not apply to `graphify-auto/`.

## Topic Grouping (multi-part features)

When one area of `specs/`, `decisions/`, or `plans/` grows past ~5 related notes, group them in a topic subfolder named for the feature or theme (e.g. `specs/audit-report/`, `decisions/infra/`, `plans/rollout/`). These are the **only** three places a second level of nesting is allowed: `specs/<topic>/`, `decisions/<topic>/`, and `plans/<topic>/`. Don't nest topics inside topics, and don't sub-folder `knowledge/`, `reference/`, `investigations/`, or `preferences/` — those stay flat.

Grouping exists to protect the hub: a topic subfolder collapses many router lines into **one** (`[[<topic>-00-index]] — <hook>`), so the hub stays a lean router as a project accumulates notes. Whatever prose you were tempted to add to the hub to introduce the group belongs in the index note instead.

### Documenting a Multi-Part Feature

When capturing something made of many parts — report sections, API endpoints, pipeline stages, config flags, state-machine states, or a set of related ADRs — use **index + atomic parts**:

1. **One index note** holds the *overview* — the full list/order of parts and rules spanning all of them. It links to each part.
2. **One atomic note per part**, holding only that part's rules — so reading one part loads ~one part's tokens, not the whole feature.
3. **Cross-cutting concerns get their own note**, referenced by `[[wikilink]]` from each part that touches them — never duplicated inline.

Read the index first, then open only the part you need.

An index may group its parts under headings — for example the smaller chunks a codebase scan sliced a topic into (see [Scan Document](#scan-document--projectscanmd)). Topic folders still nest one level; the headings carry any deeper grouping. `shed vault-add --topic <topic> --section <heading>` lists a part under one of them.

**Filename ordering** (so a human can browse the folder top-to-bottom):
- Ordered parts get a zero-padded numeric prefix: `<topic>-00-index.md`, then `<topic>-01-<part>.md … <topic>-NN-<part>.md` in order.
- Cross-cutting/supporting notes stay **unnumbered** (`<topic>-<name>.md`) so they group after the numbered parts.
- Result: `00 index → 01…NN parts in order → supporting notes`. If parts have no natural order, skip numbering.

> [!example] Pattern in practice
> `specs/audit-report/`: `audit-00-index` → `audit-01-risk … audit-13-unliquidated-advances` → unnumbered `audit-risk-floor`, `audit-report-modes` (shared rules). The completeness *decision* lives in `decisions/audit-completeness-fail-rule.md`, linked from the spec — not in the spec folder.

## Scan Document — `<project>/scan.md`

The working document of the codebase scan that `/obsidian-setup` runs (setup runbook, Step 8). It is written **first**, before any note, and kept current while the scan runs, so an agent that loses its context, a subagent or a later session continues from it instead of from memory. It is **not a note**: the hub does not route it, recall never reads it, and it has no `format_version`. `shed vault-scan` creates it (`--start`), checks it against the repo's files, and records the commit the notes describe (`--finish`).

| Section | Written by | Holds |
|---|---|---|
| frontmatter | the tool | `project`, `repo`, `commit` (what the notes describe), `started`, `checked` |
| `## Overview` | the agent | what the whole codebase is and does — written before the Map |
| `## Map` | the agent (the tool ticks the boxes) | the repo sliced into 1–3 chunks (`### <chunk> — …`), each sliced further (`####`–`######`) until every unit is one concept one note can describe |
| `## Skipped` | the agent | `` - `path` — why `` for each file or folder that gets no note |
| `## Findings` | the agent (the tool ticks the boxes) | `- [ ] <type>/<slug> — <hook>` for each note to write outside the Map, added the moment it is noticed |
| `## Inventory` | the tool | the repo's files by folder, with file and line counts |
| `## Coverage` | the tool | progress, where to continue, and every problem: uncovered files, files in two places, paths that match nothing, units too large for one note, chunks without an index, open findings, units changed since `commit` |

A unit line is `` - [ ] <slug> — <hook> · `path` `path/` `` — the slug and hook of its note, then its files: a file, a folder ending in `/`, or a glob whose `*` may cross folders. Each top-level chunk becomes the topic folder `specs/<chunk>/`, with `<chunk>-00-index` routing its units under the smaller chunks' headings. Every file of the repo (tracked, or untracked and not ignored, minus `.graphifyignore`) belongs to exactly one unit or to Skipped. A box is ticked when a note with that slug exists — never by hand.

## Investigation Notes

Investigation notes are **permanent** — they are never deleted on resolution. Set `status: open` when the investigation is in progress and `status: resolved` (plus `resolved: <YYYY-MM-DD>`) when the root cause and fix are confirmed. Resolved investigations stay in `investigations/` so a recurrence can recall what happened.

**Titles and hub hooks** are phrased as the observable symptom (e.g., "Not allowed to split, check setting on GCash deposit"), not as a solution headline. This lets an agent match a new symptom to an existing investigation without knowing the root cause.

**Hub marker:** while an investigation is open, append `(open)` to its hub hook so it is visually distinct at a glance. Remove `(open)` — but keep the entry — when resolved.

**Named exception to the atomic rule:** an investigation note intentionally spans multiple sections (Symptom → Context → Ruled out → Root cause → Resolution). This is a deliberate chronological trail, not a topic sprawl — do not split it.

**Cross-link rule:** once a resolution yields a reusable lesson, extract that lesson into `knowledge/` or `decisions/` and link both ways — `[[knowledge/lesson]]` from the investigation and `See also: [[investigation-slug]]` from the knowledge note.

**Recall rule:** when a recurring issue is reported, go to the hub, scan `### Investigations` hooks for a matching symptom, and open the matched note before investigating from scratch.

### Canonical investigation note template

```markdown
---
tags:
  - investigation
project: <project>
date: <YYYY-MM-DD>            # started
status: open                  # open | resolved
resolved:                     # <YYYY-MM-DD> when resolved
format_version: "<current, from VERSIONS.md>"
---

# <Symptom as title — e.g. "Not allow to split, check setting" on GCash deposit>

See also: [[<project>]]

## Symptom
<What was observed — exact error message, behavior, where it appeared.>

## Context
<Environment, entities involved (transaction/card/setting), how to reproduce.>

## Ruled out
- <Hypothesis> — <why ruled out (evidence)>

## Root cause
<The actual cause — filled when found.>

## Resolution
<What fixed it, step by step — the "do this if it happens again.">

## Links
<Optional: [[distilled-knowledge-note]] — lesson extracted from this investigation.>
```

## Plan Notes

Plan notes carry a **lifecycle** so a reader can tell current intent from history. Frontmatter (extends the atomic note template):

```markdown
status: active                # active | done
completed:                    # <YYYY-MM-DD> when done
```

Set `status: active` when the plan is written and `status: done` (plus `completed: <YYYY-MM-DD>`) once it has been implemented. Done plans are **kept, not deleted** — an active plan answers "what are we building?"; a done plan answers "how was X built?".

**Hub marker:** append `(done)` to a completed plan's hub hook — keep the entry. Active plans stay unmarked, so the Plans subsection reads as current intent at a glance.

**Who flips it:** `/obsidian-audit` proposes the flip (in its confirm-before-saving step) when a session *explicitly* shows a captured plan was completed — implemented, shipped, or stated by the user. Completion is never inferred.

## Preferences Notes

Preference notes record **how to work in the project's repo**: file and folder naming, where a new file of a given kind goes, directory-structure rules, and other repo-level working conventions an agent must follow. They answer "How should this be organized / named / where does X go?" — and nothing else. Product decisions stay in `decisions/`, as-built behavior in `specs/`, lessons in `knowledge/`. When a convention has a rationale worth keeping, the *why* is a decision note; the preference note holds only the operative rule and links to it.

**Current-state, not history.** A preference note always states the convention as it stands today. When a convention changes, edit the note in place and bump its `date:` — never keep the old rule beside the new one. When a convention is retired, delete the note and its hub entry: a stale rule actively misplaces files, unlike a resolved investigation or a done plan, which stay useful as history. If the change itself is worth remembering ("why we moved X"), record it in `decisions/`.

**Stated, not observed.** Record a convention only when the user stated or confirmed it, or the repo enforces it (a test, lint rule, or CI check). A pattern that merely shows up in the code is not a mandate — it may be an accident.

**Don't mirror the repo's own instructions.** A convention already written in the repo's `CLAUDE.md` / `AGENTS.md` (root or per-app) is loaded from there — don't copy it into `preferences/` (see *Capture, don't duplicate* in [Rules](#rules)). `preferences/` holds the conventions that otherwise live only in the user's head or in session history.

**Hub hooks** name the placement/naming question the rule settles and the path it governs — e.g. `[[test-file-placement]] — where tests go and how they're named (repo-wide: beside the source, as <name>.test.ts)` — so an agent about to add a file can match on the path. No status markers: every listed preference is in force.

**Empty subsection kept.** Unlike other types, keep `### Preferences` in the hub even while `preferences/` is empty, with a single `_None yet._` line. Agents check it before file-placing work; an explicit empty entry tells them the vault records no conventions beyond the repo's own instruction files, instead of leaving them to wonder whether the subsection was forgotten. Replace the placeholder with the first entry.

**Atomic and flat.** One convention per note — a single rule, or one rule set governing one path (e.g. a folder's by-kind layout as one table). `preferences/` never nests.

**Cross-link rule:** a preference established by a decision links to it (`Why: [[decision-slug]]` in its Source section) and the decision gains `See also: [[preference-slug]]`. Likewise for a `knowledge/` gotcha that motivated the rule.

**Recall rule:** before creating, naming, or moving files in the project's repo, go to the hub, scan `### Preferences` hooks for the path or kind of file involved, and open the matched note before choosing a location or name yourself.

### Canonical preference note template

```markdown
---
tags:
  - preference
project: <project>
date: <YYYY-MM-DD>            # recorded, or last changed
scope: <repo-relative path the rule governs — e.g. apps/web/lib/ — or / for repo-wide>
format_version: "<current, from VERSIONS.md>"
---

# <The convention as a rule — e.g. "Tests sit beside the file they test as <name>.test.ts">

See also: [[<project>]]

## Rule
<The convention, stated imperatively: what to name it, where it goes, how it's laid out. When it maps kinds of file to locations, use a table:>

| Kind | Goes in | Named |
|------|---------|-------|
| <kind of file> | `<path>/` | `<pattern>` |

## Exceptions
<Sanctioned exceptions, each with its reason — or "None.">

## Source
<Who set it and when (user, YYYY-MM-DD), any enforcement (test / lint rule / CI check path), and `Why: [[decision-slug]]` if a decision explains it.>
```

## Project Hub — `<project>/<project>.md`

```markdown
---
tags:
  - project
project: <project>
status: active            # active | paused | archived
repo: <absolute-path-to-code>
format_version: "<current FORMAT.md version, from VERSIONS.md>"      # which note structure this project follows
setup_version: "<current graphify-obsidian-setup.md version, from VERSIONS.md>"  # which wiring procedure built it
---

# <project>

<One-paragraph summary.>

**Stack:** <tech · tech · tech>

## Notes

### Specs (`specs/`)
- [[<topic>-00-index]] — <hook>

### Decisions (`decisions/`)
- [[<slug>]] — <hook>
- [[<topic>-00-index]] — <hook for a grouped ADR set, if the topic was foldered>

### Knowledge (`knowledge/`)
- [[<slug>]] — <hook>

### Reference (`reference/`)
- [[<slug>]] — <hook>

### Plans (`plans/`)
- [[<slug>]] — <hook>

### Investigations (`investigations/`)
- [[<slug>]] — <hook>

### Preferences (`preferences/`)
- [[<slug>]] — <hook>

### Not covered yet
- [[<slug>]] — <deliberately deferred domains, listed so an agent knows their absence is intentional, not an oversight>

### Graph (`graphify-auto/`)
<!-- @generated — rebuilt by graphify post-commit hook -->
Auto-generated code graph. Query via `graphify query "<question>"` rather than reading individual nodes.
<!-- /@generated -->

## Key Paths

| Path | Purpose |
|------|---------|
| `<path>` | <purpose> |
```

Omit a Notes subsection that has no notes yet — except `### Preferences`, which stays with a `_None yet._` line (see [Preferences Notes](#preferences-notes)). `### Not covered yet` is **optional**: include it only when the project deliberately defers documenting known domains (it routes to a note listing them — the list itself is content and lives in the note, not the hub).

## Atomic Note — `<type-folder>/<slug>.md`

```markdown
---
tags:
  - <tag>                 # spec | decision | gotcha | pattern | api-quirk | bug | reference | plan | investigation | preference
project: <project>
date: <YYYY-MM-DD>
format_version: "<current, from VERSIONS.md>"   # the FORMAT version this note follows
---

# <Title>

See also: [[<project>]]

<The knowledge — concise. One concept. Use callouts for emphasis:>
> [!warning] Constraint
> <the rule that must not be broken>
```

## Rules

- **Atomic.** One concept per note. If a note grows two topics, split it. *Exception: investigation notes are intentionally multi-section (see [Investigation Notes](#investigation-notes)) — do not split them.*
- **Type-foldered.** Every note lives in the type folder matching its purpose (`specs/` `decisions/` `knowledge/` `reference/` `plans/` `investigations/` `preferences/`). Decisions never live inside a spec folder — link them instead. Only `specs/`, `decisions/`, and `plans/` may nest one level (`<topic>/`); `knowledge/`, `reference/`, `investigations/`, and `preferences/` stay flat.
- **Hub is a router: hooks only, no word budget.** The hub holds one router line per note (or per `…-00-index`) and nothing else — never content. Its length scales with the project: `shed vault-recall` returns only the hooks that match a question, so a long hub costs an agent nothing. What is bounded is each line (next rule). Prose you are tempted to add to the hub belongs in a note or in an index note; grouping a theme under a `…-00-index` is still how the hub stays scannable for a human. An index note is a router too, so it has no word budget either (`shed vault-check` does not size it); its overview prose stays short.
- **High-signal hooks, one line, ≤ ~30 words.** Every hub entry's hook states what the note *answers* (`[[note]] — <the question/fact it resolves>`), specific enough that an agent picks the right note without opening others. Vague hooks ("misc notes") defeat cheap recall — and so do long ones: a hook is a pointer, not a summary. The detail (dates, counts, how the note grew) lives in the note. When a note is extended, **rewrite** its hook; don't append to it. `shed vault-check` flags hooks over the limit.
- **Always linked.** Every note has a `See also: [[<project>]]` line and is listed under the matching hub subsection. No orphan notes.
- **Hub first.** The hub is the only entry point — read it, follow the single relevant `[[wikilink]]`. Never bulk-load a folder. Ignore `_Index_of_*` (auto-generated).
- **Capture, don't duplicate.** Don't store what's already in the repo's CLAUDE.md or git history.
- **Versioned.** Every note's `format_version` reflects the FORMAT it follows; bump on every format change.
  The **project hub** additionally carries `setup_version` — which [[graphify-obsidian-setup]] version the
  project's graphify/Obsidian wiring was built against. When either standard doc bumps (see [[VERSIONS]]),
  a hub whose `format_version`/`setup_version` is behind flags a project that needs migrating/re-wiring.

---

## Versioning

Semantic versioning `MAJOR.MINOR.PATCH`:
- **MAJOR** — breaking structural change (folder layout, required frontmatter renamed/removed). Requires migrating every project.
- **MINOR** — additive (new optional field, new note type/folder). Existing notes still valid; migrate when convenient.
- **PATCH** — wording/clarification only. No migration needed.

## Migrating

When this file's version changes:
1. Read the entry for the new version in **[[versions/format]]** — it lists the exact migration steps.
2. For each `Projects/<name>/` folder, find notes whose `format_version` is behind.
3. Apply the steps, then bump each migrated note's `format_version` to match.
4. A project is fully migrated when its hub and all notes match the current version.

## Changelog

### 2.10.0 — 2026-12-03
- **Added the scan document, `<project>/scan.md`.** The codebase scan's working document — Overview, a Map of chunks and units with their files, Skipped, Findings, and the tool-written Inventory and Coverage — sits beside the hub. It is not a note; `shed vault-scan` writes and checks it. See [Scan Document](#scan-document--projectscanmd).
- **An index note may group its parts under headings**, which is where a scan's smaller chunks go; topic folders still nest one level only. `shed vault-add --section` lists a part under a heading.
- **An index note has no word budget**, like the hub: it holds one router line per part, and recall returns only the matching ones. `shed vault-check` no longer flags a long index as oversize.
- Additive — MINOR. No note becomes invalid.

### 2.9.1 — 2026-12-02
- **The tools that follow this format are now the shed's.** *AI Agent Access* and *Rules* name `shed vault-recall`, `shed vault-open`, `shed vault-add`, `shed vault-mark`, `shed vault-init` and `shed vault-check` in place of the `ovault` commands, and this file now ships with tool-shed (`docs/vault/`) instead of living in the vault.
- Wording only: no folder, field or rule changed — PATCH. No note needs migrating.

### 2.9.0 — 2026-11-24
- **The hub word budget is gone; the limit is per hook.** The ~400-word hub budget (2.4.0) could not be met — every note needs a router line and `knowledge/` cannot nest, so real hubs ran to 856, 2,589 and 4,254 words. The budget existed to keep "read only the hub" cheap, and `ovault recall` now returns just the matching hooks, so hub length no longer costs an agent anything. *Rules* now say: the hub holds hooks only, no word budget; each hook is one line of ≤ ~30 words, a pointer rather than a summary, rewritten (not appended to) when its note grows.
- **Named `ovault` as the way to follow this format.** *AI Agent Access* says the vault's CLI (`tools/ovault/`) runs the recall protocol (`ovault recall` → `ovault open`), writes notes and hub lines in this format (`ovault add` / `mark` / `init`) and lints a project against these rules (`ovault check`). The manual steps remain the fallback.
- A rule changed (a relaxed budget, an explicit hook limit) — MINOR. No note becomes invalid; trim long hooks when convenient.

### 2.8.0 — 2026-09-30
- Added **`preferences/` human type folder** (tag: `preference`): repo working conventions an agent must follow — file/folder naming, where new files of a given kind go, directory-structure rules. Answers "How should this be organized / named / where does X go?"; distinct from `decisions/` (why), `specs/` (as-built behavior), and `knowledge/` (lessons). Current-state notes — edited in place, deleted when retired. Conventions already in the repo's `CLAUDE.md`/`AGENTS.md` are not mirrored. New `scope:` frontmatter field names the path a rule governs.
- Added the **Preferences Notes** section and the `### Preferences` hub subsection — kept with a `_None yet._` line while empty, the one exception to omitting empty subsections. AI Agent Access gained a *before placing files* recall pointer to it.
- `preferences/` stays flat. Seven standard type folders are now scaffolded at setup ([[graphify-obsidian-setup]] 1.11.0).
- Additive — MINOR. No existing note becomes invalid.

### 2.7.0 — 2026-09-21
- **Topic grouping extended to `plans/`.** A `plans/<topic>/` subfolder (index + atomic parts, same pattern as `specs/<topic>/` and `decisions/<topic>/`) is now allowed when one theme grows past ~5 related notes — e.g. a multi-phase roadmap whose phases each warrant their own plan note. Previously only `specs/` and `decisions/` could nest, so a plan-heavy project pushed its hub over the word budget with one flat router line per plan — the same pressure 2.6.0 relieved for ADRs. `knowledge/`, `reference/`, `investigations/` remain flat.
- Additive — MINOR. Existing flat `plans/` notes stay valid; regroup a project only when its hub is over budget.

### 2.6.0 — 2026-08-02
- **Topic grouping extended to `decisions/`.** A `decisions/<topic>/` subfolder (index + atomic parts, same pattern as `specs/<topic>/`) is now allowed when one theme grows past ~5 related notes — e.g. 14 infra ADRs collapsing to a single `[[infra-00-index]]` hub line. Previously only `specs/` could nest, so ADR-heavy projects pushed the hub over its word budget with flat router lines plus introductory prose. `knowledge/`, `reference/`, `plans/`, `investigations/` remain flat.
- **Clarified the "don't pre-create empty folders" rule** — it applies to optional `<topic>/` nesting, not to the six standard type folders, which are scaffolded at setup. Resolves a contradiction with the setup runbook, which creates all six.
- Additive — MINOR. Existing flat `decisions/` notes stay valid; regroup a project only when its hub is over budget.

### 2.5.0 — 2026-07-06
- **Plan notes gained a lifecycle:** frontmatter `status: active | done` plus `completed: <YYYY-MM-DD>` when done. Completed plans keep their hub entry with a `(done)` marker appended; active plans stay unmarked. `/obsidian-audit` proposes the flip on explicit session evidence only.
- Added the **Plan Notes** section documenting the lifecycle, hub marker, and flip rule.
- Additive — MINOR; existing plan notes gain `status:` when next touched, no immediate sweep.

### 2.4.0 — 2026-07-04
- **Hub budget now scales:** baseline ≤ ~400 words; hubs routing many multi-part topics may add ~1 router line per additional `…-00-index`/topic beyond the baseline. Hard rule unchanged: hooks, never content.
- Added optional **`### Not covered yet`** hub subsection — routes to a note listing deliberately deferred domains, so an agent knows absence is intentional.
- Additive/wording — MINOR; no structural change, migrate when convenient.

### 2.3.0 — 2026-07-02
- Added **`investigations/` human type folder** (tag: `investigation`): permanent issue-investigation notes recording symptom → hypotheses ruled out → root cause → resolution, so a recurring issue recalls how it was fixed. `status: open | resolved`; symptom-first titles and hub hooks; `(open)` marker for unresolved. Named exception to atomic rule. Distilled lessons still go to `knowledge/`/`decisions/` and cross-link.
- Added `### Investigations` subsection to Project Hub template.
- Additive — no structural change to existing type folders.

The full version history and per-version migration checklists live in **[[versions/format]]**.
The vault-wide version registry is **[[VERSIONS]]** (it tracks this file and [[graphify-obsidian-setup]]).
When you change the format here, bump `format_version` in the frontmatter, update the [[VERSIONS]] registry
row, then add the entry to [[versions/format]].
