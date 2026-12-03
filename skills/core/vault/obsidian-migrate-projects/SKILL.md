---
name: obsidian-migrate-projects
description: Use when the user types /obsidian-migrate-projects, or when FORMAT.md or graphify-obsidian-setup.md has just been bumped and existing projects in Projects/ need bringing up to date. Uses `shed vault-status` to find every project hub behind the registry, applies the migration checklist to those, and stamps them with `shed vault-bump` — covering which files to touch per change type, what to skip, and how to verify. Do NOT use for structural vault changes (use obsidian-format-update for that first).
---

# Obsidian — Update / Migrate Existing Projects (`/obsidian-migrate-projects`)

Bring existing projects up to date after a vault **format** or **setup** version bump. `shed vault-status` compares
every hub's `format_version` / `setup_version` against the registry in tool-shed's `docs/vault/VERSIONS.md`; apply the migration
checklist to any hub that is behind. A hub already at target is done — **skip it**. If the user is in one
project's repo and only wants that one updated, target just its hub (`--project <project>`).

The migration checklist in `docs/vault/versions/format.md` (or `versions/setup.md`) says WHAT changed — this skill says HOW
to apply it without creating noise.

**REQUIRED BACKGROUND:** if the format/setup docs haven't been bumped yet, run `obsidian-format-update` first
(it changes the structural vault docs). This skill is the per-project follow-through.

## The vault tool

All vault access goes through the shed's vault tools (`shed vault-*`). They find the vault themselves (`shed vault-projects` prints it — that is `<vault>` below). If `shed` isn't on PATH, `uv run shed <tool>` from the tool-shed folder runs the same tool; if a tool says there is no vault, stop and say so.

## Critical Rules — Read Before Touching Anything

**MINOR (additive) FORMAT change — new folder/tag added:**
- ✅ Bump `format_version` on **hubs only** (`<project>.md`) — `shed vault-bump` does exactly this
- ✅ Create the new `<folder>/` dir in each project
- ❌ Do NOT add an empty `### <Type>` subsection to the hubs — FORMAT.md omits a subsection that has no notes, and `shed vault-add` creates it (in template order) with the first note of that type. **One exception:** `### Preferences (\`preferences/\`)` stays in every hub, holding a single `_None yet._` line while empty; `shed vault-check` reports a hub that lacks it (`preferences-placeholder`)
- ❌ Do NOT bulk-bump `format_version` on individual notes — they already follow the format correctly; bumping them is noise until the note itself is next edited

**PATCH FORMAT change — wording only:**
- ✅ Nothing to migrate. `shed vault-status` does not list a patch-only gap as behind; `shed vault-bump` stamps it whenever you next run it.

**MAJOR FORMAT change — folder renamed, frontmatter restructured:**
- ✅ Bump `format_version` on **hubs AND every affected note** (`shed vault-bump --notes`)
- ✅ Apply structural changes to each affected note (rename, move, reformat)
- ✅ Create/remove folders as directed by the migration checklist

**Setup version bump (graphify-obsidian-setup.md):**
- ✅ Bump `setup_version` on **hubs only** — notes don't carry `setup_version`
- ✅ Apply any new wiring steps the changelog lists (re-run hook, new ignore file, etc.)
- ❌ Do NOT re-run full setup (`/obsidian-setup`) on an existing project unless the changelog says to — apply the discrete migration steps instead

**Both bumped at once (e.g., format 2.3.0 + setup 1.4.0):**
- Apply both sets of rules in one pass per hub — one edit touches both `format_version` and `setup_version`

## Steps

### 1. See what is behind

```bash
shed vault-status --all
```

It names the registry's target versions (FORMAT + setup) and, for each project, its hub's versions and every
problem it found. A project it does not report as behind is done — **skip it**. A hub at an intermediate
version still needs every migration between its version and the target, applied in order. If it reports a
problem with the standard docs themselves, they disagree with the registry — finish `obsidian-format-update`
first.

### 2. Read the migration checklists

Open tool-shed's `docs/vault/versions/format.md` and `docs/vault/versions/setup.md` and read the **Migration checklist** of every
entry between the oldest hub version and the target. That list is the contract — do exactly what it says, no more.

### 3. Per project: apply the checklist

Work through the checklist items in order — create a new `<type>/` folder, re-apply a wiring step, and so on.
Two of the commonest setup steps are one command each:

```bash
shed vault-hook --project <project>  # the commit hook must (re-)export the graph into the vault
shed skills link                     # the vault skills must be linked on this machine (Codex: add ~/.agents/skills)
```

Do NOT edit notes unless a MAJOR migration checklist explicitly names them.

### 4. Stamp the versions

Only after the checklist is applied:

```bash
shed vault-bump --all            # hubs only: format_version + setup_version -> the registry's values
shed vault-bump --all --notes    # MAJOR FORMAT change only: every note's format_version too
```

`--dry-run` shows what would change first. `--project <project>` instead of `--all` targets one project.

### 5. Verify

```bash
shed vault-status --all     # no project should still be listed as behind
shed vault-check --all      # the migration must not have left broken links, orphans or missing hub sections
```

The vault holds only notes, so hub and note edits are not part of any repo here — there is nothing to stage
for them. Changes to the standard docs (tool-shed's `docs/vault/`) follow the user's git rule in that repo.

## Common Mistakes

| Mistake | Why it's wrong | What to do instead |
|---------|---------------|-------------------|
| Bumping `format_version` on all notes for a MINOR change | Creates a massive noisy diff; notes already comply | Bump hub only; notes pick up the new version when next edited |
| Forgetting `setup_version` on hubs | Hub shows stale setup, triggering false "needs re-wiring" audits | `shed vault-bump` stamps both fields in one pass |
| Re-running full setup (`/obsidian-setup`) on existing projects | Redoes the graph build and note scan for nothing; `shed vault-init` refuses to touch an existing hub, so the run stops there anyway | Only run full setup on new projects; apply discrete migration steps to existing ones |
| Hand-adding an empty `### <Type>` subsection to every hub | FORMAT.md omits subsections with no notes; empty headings are router noise | Create the folder only; `shed vault-add` adds the subsection with the first note. Only `### Preferences` is kept while empty, with `_None yet._` |
| Skipping a project at an intermediate version | A hub at 2.2.0 with target 2.3.0 still needs the 2.3.0 migration | Check each hub's actual version; apply each skipped migration in order |
| Using a hardcoded vault path | Breaks on machines where the vault lives elsewhere | Let the tools find the vault; `shed vault-projects` prints it |
| Stamping versions before applying the checklist | The hub claims a migration that never happened | `shed vault-bump` is the **last** step, after the checklist |
