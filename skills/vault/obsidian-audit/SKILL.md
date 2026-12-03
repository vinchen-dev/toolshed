---
name: obsidian-audit
description: Use ONLY when the user types /obsidian-audit — persists what's worth keeping from the conversation (decisions, gotchas, API quirks, patterns) as atomic notes in the Obsidian second-brain vault, written through the shed's vault tools. Capture runs only on explicit /obsidian-audit invocation. Do NOT load this skill for recall or pre-debug lookup — use obsidian-recall for that.
---

# Obsidian Audit (Capture to Second Brain)

Persist durable knowledge from this session into the Obsidian second-brain vault.

**The vault tools.** All vault access goes through the shed's vault tools (`shed vault-*`). They find the vault themselves; they map the current folder to its project; and they write the mechanical parts of a note for you — frontmatter, the current `format_version`, the `See also:` line and the hub's router line. So for a routine capture you do **not** read `VERSIONS.md`, `FORMAT.md` or the hub. Read tool-shed's `docs/vault/FORMAT.md` (source of truth; wins on any conflict) only when (1) using the multi-part pattern (`specs/<topic>/` or `decisions/<topic>/`) for the first time in a project, or (2) something here conflicts or you are unsure how to structure a note.

## Core Principle

The vault is **on-demand**: small atomic notes, one concept each, linked from a project hub. Capture only what is worth recalling later and would otherwise be re-derived. When in doubt, leave it out.

**Capture for cheap recall.** Notes are read back with `shed vault-recall`, which ranks each note's **hub hook** against the question and opens one note. So every note must be (a) in the right type folder, (b) atomic, and (c) carry a **high-signal hook that states what the note answers** — specific enough to pick without opening anything else, and short: one line, under ~30 words. A hook is a pointer, not a summary; the detail lives in the note.

## What to Save vs Skip

**The bar is high.** Default to skipping. Only save a note if it passes ALL three tests:
1. **It was explicitly discussed in this session** — not assumed, inferred, or reconstructed. If you didn't read it or the user didn't say it, don't write it.
2. **It would cost real effort to re-derive** — not obvious from reading the code, CLAUDE.md, or git history.
3. **A future agent would actually need it** — it changes a decision, prevents a mistake, or answers a non-obvious "why".

If a candidate note fails any one of these, skip it.

**Save** (each becomes its own atomic note, or extends an existing one):
- A decision + its explicit reasoning from this session ("chose X over Y because…") → `decisions/`
- An API quirk or undocumented behavior actually encountered → `knowledge/`
- A reusable pattern that concretely emerged, with evidence → `knowledge/`
- A bug's root cause identified this session (the *why*, not the fix — fix is in git) → `knowledge/`
- A non-obvious constraint explicitly stated ("never do X because…") → `decisions/` or `knowledge/`
- How a feature/system behaves as built, when that behavior is surprising or non-obvious → `specs/`
- A finalized PRD, plan, or roadmap — what was decided and how → `plans/`
- An issue investigated this session — symptom, ruled-out hypotheses, root cause, resolution (or current state if open) → `investigations/`
- A repo working convention the user stated or confirmed this session — file/folder naming, where new files of a given kind go, directory-structure rules — or one the repo enforces (test, lint rule, CI check) → `preferences/`

**Skip:**
- Anything not explicitly stated in this session — no filling gaps, no reasonable assumptions, no "probably" or "likely"
- Obvious facts any developer would infer from reading the code
- In-progress / half-finished state — but a finalized PRD, plan, or roadmap document is *not* "half-finished"; it belongs in `plans/` (exception: an unresolved investigation is savable as `status: open`)
- Anything already in the repo's CLAUDE.md or git history — including conventions already written in the repo's `CLAUDE.md`/`AGENTS.md`; don't mirror them into `preferences/`
- A naming or placement pattern merely observed in the code, never stated or confirmed by the user — a pattern is not a mandate
- Mechanical steps documented elsewhere
- Ephemeral conversation detail (debugging attempts, intermediate outputs, throwaway commands)
- Code structure graphify already captures (function signatures, call graphs, imports, route handlers) — query `graphify-out/graph.json` instead
- Anything representable as a `graphify-auto/` node — the graph is the source of truth for code shape
- Generic software engineering knowledge not specific to this project

## Anti-Hallucination Rules

These are hard rules. Violating them corrupts the vault.

- **Only write what was said.** Every sentence in a note must trace back to something explicitly discussed in the session. No filling gaps with plausible-sounding detail.
- **No reconstructed reasoning.** If the user stated a decision but not the reason, write the decision only — do not invent a rationale.
- **No inferred API behavior.** If an API quirk wasn't directly observed or stated, don't write it as fact.
- **No vague notes.** A note like "LLM analysis may have edge cases" adds no value and pollutes the vault. Skip it.
- **When uncertain, omit.** A missing note is recoverable. A wrong note misleads future agents.

## Workflow

### 1. Identify the project
Run from the project's repo; the vault tools map the folder to its project (`shed vault-projects` lists them, `--project <project>` overrides). If the project has no hub yet, creating it is part of what you propose in step 4:
```bash
shed vault-init --project <project> --repo <path-to-code> --summary "<one paragraph>" --stack "<tech · tech>"
```

### 2. Check what is already there
For each candidate, look before you write — a twin note splits the knowledge:
```bash
shed vault-recall --query "<the candidate's keywords>"
```
If a note already covers the topic, **extend it** (step 5) instead of adding another. The tool also refuses a slug that already exists.

### 3. Shape each candidate
One concept per note. **Pick the type folder by purpose:**

| Folder | Holds | Tag |
|--------|-------|-----|
| `specs/` | how a feature/system behaves as built | `spec` |
| `decisions/` | stakeholder rulings, architectural decisions/constraints, "why X" | `decision` |
| `knowledge/` | reusable lessons | `gotcha` `pattern` `api-quirk` `bug` |
| `reference/` | external lookup facts (endpoints, creds, pricing, links) | `reference` |
| `plans/` | PRDs, implementation plans, feature plans, roadmaps | `plan` |
| `investigations/` | Issue investigations | `investigation` |
| `preferences/` | repo working conventions: file/folder naming, where new files go, directory rules | `preference` |

For each: a slug (2–4 kebab-case words), a title, the hook, and the body — the knowledge itself, concise, with callouts for emphasis:
```markdown
> [!warning] Constraint
> <the rule that must not be broken>
```

If it's a **multi-part feature** (report sections, API endpoints, pipeline stages), follow FORMAT.md's *Documenting a Multi-Part Feature* pattern under `specs/<topic>/`: numbered index + one atomic note per part + shared cross-cutting notes — don't write one big note. Decisions never go in a spec folder — put them in `decisions/` and link. The same grouping applies to **many related ADRs** and to **many related plans**: once one theme in `decisions/` or `plans/` passes ~5 notes, group them under `decisions/<topic>/` or `plans/<topic>/` with a `<topic>-00-index`, so the hub carries one router line instead of many. `specs/`, `decisions/`, and `plans/` are the only folders that may nest — `knowledge/`, `reference/`, `investigations/`, `preferences/` stay flat.

**Investigation notes** use these sections as the body (a deliberate chronological trail — do not split it). The title and hook are the **observable symptom**, not the solution:
```markdown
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

**Preference notes** use these sections as the body (FORMAT.md → *Preferences Notes*). The title is the convention stated as a rule — e.g. "Tests sit beside the file they test as `<name>.test.ts`". The hook names the placement/naming question the rule settles and the path it governs, so an agent about to add a file can match on the path:
```markdown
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

Rules for preference notes:
- Current-state: a changed convention is edited in place (bump `date:`), never kept beside the old rule. A retired convention is removed — propose deleting the note and its hub entry in the confirm step; any history worth keeping goes to `decisions/`.
- One convention per note — a single rule, or one rule set governing one path. The rationale, if any, lives in a `decisions/` note linked as `Why: [[decision-slug]]`, and that decision gains `See also: [[preference-slug]]`.
- No status markers — every listed preference is in force.

### 4. Confirm before saving
Before writing anything, present the full proposed list to the user:
- Each candidate note: slug, type folder, hook, and a one-line summary of what it captures
- Each existing note you would extend, and with what
- Any status flips (plan → done, investigation → resolved), each with the session evidence for it
- Any preference notes to remove because their convention was retired, each with the session evidence
- Anything you're deliberately skipping and why

**Wait for explicit user approval before creating or editing any file.** Do not write speculatively and report after — the user decides what gets saved. (`shed vault-add … --dry-run` previews a note without writing it, if the user wants to see one first.)

### 5. Write the approved notes
**New note** — write the body to a file, then:
```bash
shed vault-add --type <type> --slug <slug> --hook '<what the note answers>' --title '<Title>' --body-file <file>
```
- Single-quote the hook and title, so backticks and `$` in them reach the tool untouched.
- `knowledge/` needs its tag: `--tag gotcha` (or `pattern`, `api-quirk`, `bug`). Other types default theirs.
- Multi-part: `--topic <topic>`. Add the index first (`<topic>-00-index`, routed from the hub); each part is then routed from that index, not the hub.
- Plans start `status: active`; investigations start `status: open` and their hub entry is marked `(open)`.
- `preferences/` takes `--scope '<repo-relative path the rule governs, or / for repo-wide>'`. The hub keeps `### Preferences` with a single `_None yet._` line while it is empty; the tool replaces that line with the first entry.
- `--body-file` is read against the current folder; delete the draft file once the note is written. A body of a line or two can go straight in `--body '<text>'` instead.

The tool creates the file with stamped frontmatter and adds `- [[slug]] — hook` under the right hub section. Heed any `note:` line it prints (an over-long hook, or an index that routes by table and needs its row added by hand).

**Extend an existing note** — `shed vault-open --slug <slug>` prints its path and content; edit that file directly. If the edit changes what the note answers, **rewrite** its hook line in the hub — never append another clause to it; the hook stays one line under ~30 words. If what you are adding is a second concept rather than more of the same one, it is a new note that links to this one, not an extension.

**Status flips:**
```bash
shed vault-mark --slug <slug> --state done        # a plan this session explicitly showed was completed
shed vault-mark --slug <slug> --state resolved    # an investigation whose root cause and fix are confirmed
```
This sets `status` and the `completed:` / `resolved:` date and fixes the hub marker (`(done)` appended; `(open)` removed). Session evidence only: never infer completion, and do not sweep the project's other active plans looking for candidates. On resolving an investigation, first fill its Root cause and Resolution sections, and cross-link any lesson you distilled into `knowledge/` or `decisions/` both ways.

**Retire a preference** (approved in step 4) — delete the note file and its hub line by hand; if it was the last one, put the single `_None yet._` line back under `### Preferences`.

### 6. Verify and report
```bash
shed vault-check
```
It should report no new errors (broken links, orphans, missing targets) and no `preferences-placeholder` warning. Then tell the user: each note created or updated (path + hook), each status flipped, and anything skipped.

## If a vault tool fails

- **`shed` is not on PATH:** run the same tool as `uv run shed <tool> …` from the tool-shed folder, and tell the user `uv run shed update` there puts `shed` on PATH for next time.
- **"No vault at …":** the vault is somewhere else on this machine, or there is none. Stop and say so — `/obsidian-setup` finds or creates it; never guess a path or create a vault here.
- **No shed at all:** write by hand from the templates in tool-shed's `docs/vault/FORMAT.md` (note template, hub section) with the version from `docs/vault/VERSIONS.md`.
