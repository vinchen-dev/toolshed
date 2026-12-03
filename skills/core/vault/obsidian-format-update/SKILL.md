---
name: obsidian-format-update
description: Use when adding, renaming, or removing a note type/folder from the Obsidian vault format (FORMAT.md changes) — covers every file that must change, the version-bumping protocol, and the per-project migration steps. Do NOT use for one-off note creation or graphify wiring changes.
---

# Obsidian Vault Format Update

Adding a new note type touches more files than it looks like. Agents without this skill consistently miss the version changelogs, the setup docs, the vault tools' built-in types and per-project hub updates — while inventing changes to files that don't need touching (`_Index_of_*`, `.obsidian/` plugins, root-level directories).

**Everything on this checklist lives in tool-shed**, not in the vault: the standard docs in `docs/vault/`, the code in `tools/core/vault/`, the skills in `skills/core/vault/`. Only item 11 touches the vault. Work in the tool-shed checkout and follow its own rules (`AGENTS.md`): tests, types and lint pass before staging.

## When to Use

- Adding a new `type-folder/` with a new tag to the vault
- Removing or renaming an existing type folder
- Changing the Project Hub template structure
- Any other FORMAT.md structural change

**Not for:** note creation, graphify wiring, `obsidian-audit` capture runs.

## Version Protocol

| Change | Bump | Which doc |
|--------|------|-----------|
| New/removed folder, required frontmatter change | MINOR | FORMAT.md |
| The setup runbook's folder list / wiring steps change | MINOR | graphify-obsidian-setup.md |
| Wording/clarification only | PATCH | whichever doc changed |
| Breaking structural change | MAJOR | FORMAT.md |

Always bump FORMAT.md. Only bump the setup version if the setup runbook (`graphify-obsidian-setup.md`) actually changes.

## Complete File Checklist

Work top-to-bottom. Do not skip items. Paths are inside tool-shed unless they start with `Projects/` or `~`.

### 1. docs/vault/FORMAT.md ← start here
- Bump `format_version` + `updated` in frontmatter; update `# Project Format — vX.Y.Z` title
- Folder Layout block: add/remove the folder entry
- Note Types & Folders table: add/remove row (`folder | purpose | tag | ask`)
- Add a `## <Type> Notes` section with: permanence rules, hub-hook conventions, canonical note template, cross-link rules
- Project Hub template: add/remove the `### <Type> (\`<folder>/\`)` subsection
- Rules section: update "Atomic." exception if needed; update "Type-foldered." folder list; update nesting rule
- Atomic note tag comment: add/remove the new tag
- **Embedded template frontmatter**: the hub / atomic-note / investigation templates must keep
  `format_version` + `setup_version` as `"<current, from VERSIONS.md>"` placeholders — never hardcode a
  number there, or every new note gets stamped with a stale version
- Changelog section: add new version entry at the top

### 2. docs/vault/VERSIONS.md
- Registry table: bump FORMAT row (and setup row if the runbook changes)
- Bump frontmatter `updated`

### 3. docs/vault/versions/format.md
- Bump frontmatter `updated`
- Add changelog entry at the TOP:
  ```markdown
  ### X.Y.Z — YYYY-MM-DD
  - Added/removed `<folder>/` …
  - Additive / Breaking — …

  **Migration (X.Y.Z):**
  - [ ] <step>
  - [ ] Bump format_version to "X.Y.Z" on hubs/notes when convenient.
  ```

### 4. docs/vault/versions/setup.md (only if the setup runbook changed)
- Bump frontmatter `updated`
- Add changelog entry at the TOP (same pattern as above)

### 5. docs/vault/README.md
- Structure tree: add/remove the folder line
- Note Types table / any type-folder list: update

### 6. docs/vault/graphify-obsidian-setup.md (only if the folder set changed)
- Bump `doc_version` + `updated` in frontmatter
- **Step 4** names the type folders in prose — update that list (`shed vault-init` creates the folders from the library's `TYPES`, item 8)
- **Step 8** names the types the codebase scan may write — update if the new type is code-derivable
- Add `<folder>/` to any other folder list in the doc

### 7. docs/vault/How to Setup.md (only if the setup doc version changed)
- Bump `mirrors_setup` frontmatter to match the setup doc version

### 8. `tools/core/vault/` — the vault tools (whenever a type folder, tag, hub section or lifecycle field changes)
The tools write note frontmatter and hub sections and lint against these rules, so they carry FORMAT.md in code. The library is in `tools/core/vault/vault-recall/`:
- `model.py`: `TYPES`, `TITLES`, `TAGS`, `NESTABLE`, `KEEP_WHEN_EMPTY` — the Note Types & Folders table, which folders may nest a topic, and which hub subsection stays while empty
- `write.py`: `build_note` (the frontmatter it stamps), `STATES` (plan / investigation lifecycle); `project.py`: `build_hub` (the hub template)
- `check.py`: the rule that enforces the convention you changed
- The `NoteType` choices in `vault-recall/tool.py` and `vault-add/tool.py` list the type folders for `--type`; a test fails until they match `TYPES`. A changed choice list is a changed input: bump those tools' `version` and add a line under `## [Unreleased]` in tool-shed's `CHANGELOG.md`
- `tools/core/vault/conftest.py`: the fixture's FORMAT table, plus a test for the new behavior
- Run `uv run pytest tools/core/vault`, then tool-shed's whole gate

`shed vault-status` reports the mismatch between FORMAT.md's Note Types table and the tools' built-in types until the two agree.

### 9. `skills/core/vault/obsidian-audit/SKILL.md`
The agents load this file through a link, so an edit is live at once and there is nothing to sync.

**Embedded blocks — mandatory on every FORMAT.md change, even PATCH:** `/obsidian-audit` does not read FORMAT.md on routine captures — agents follow what is embedded in its SKILL.md: the **type table** (folder | holds | tag) and the **investigation body sections**. Whenever FORMAT.md's Note Types & Folders table or investigation template changes, re-sync those blocks to match exactly. (The note frontmatter and the hub template are not embedded there — the tools write them, item 8.)

- Description: add trigger if the new type needs capture behavior (recall wiring lives in ~/.claude/CLAUDE.md → Vault Recall and FORMAT.md → AI Agent Access, not in this skill)
- What to Save / Skip: update if capture rules differ for this type
- Workflow §3 type table: add row + any body template + rules
- Workflow §5: add `shed vault-add` guidance if the type needs a flag or a lifecycle

### 10. ~/.claude/CLAUDE.md (only if a new recall trigger is needed)
- Add a `# <Section>` directive for the new behavior (the user's own file: propose the text, don't edit it unasked)

### 11. Per-project folders and hubs (in the vault)
For each existing project in `Projects/` — or simply run **`/obsidian-migrate-projects`**, which applies this across every project:
- Create `Projects/<project>/<new-folder>/`
- Do **not** add an empty `### <Type> (\`<folder>/\`)` subsection to the hub — FORMAT.md omits a subsection with no notes, and `shed vault-add` creates it in template order with the first note of that type. (Only a type FORMAT.md says to keep while empty — today `### Preferences`, with `_None yet._` — is added up front; list it in `KEEP_WHEN_EMPTY`.)

## Verification

1. `shed vault-status --all` must report no problem with the standard docs (the versions agree in the registry, FORMAT.md's frontmatter and title, the runbook, How to Setup and both changelogs, and FORMAT.md's type table matches the tools) and every vault skill linked.
2. Every file that lists the type folders names the new one: `docs/vault/FORMAT.md`, `docs/vault/README.md`, `docs/vault/versions/format.md`, `docs/vault/graphify-obsidian-setup.md`, `skills/core/vault/obsidian-audit/SKILL.md` and `tools/core/vault/vault-recall/model.py`. Search tool-shed for the folder's name and compare against this list.
3. `uv run pytest tools/core/vault` passes, then tool-shed's whole gate.
4. `shed vault-check --all --level error` reports no errors, and `shed vault-check --all --full` lists no `missing-folder` finding, which means every project has the new folder.
5. In tool-shed, code is staged and `.md` files are left unstaged (the user's git rule).

## What NOT to Touch

These files look relevant but are not:
- `_Index_of_*` files — auto-generated, never edit manually
- `.obsidian/` plugin configs — unrelated to note type taxonomy
- `graphify-auto/` — machine-generated, rebuilt by hook
- A `<folder>/` at the vault's root — type folders live under `Projects/<project>/`, not the vault root
- tool-shed's root `DESIGN.md` and `uv.lock` — protected paths, unrelated to the vault format
