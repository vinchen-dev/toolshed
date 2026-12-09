# Vault scan: a systematic, resumable codebase scan for /obsidian-setup

Status: approved by Vince, 2026-12-03. No issue tracker is configured for this repo, so this file is the spec.

## Problem Statement

Step 8 of the setup runbook (the codebase scan that `/obsidian-setup` runs, formerly `/obsidian-init`) fills the vault from the code. Today it is a reading list written for web servers (`server.js`, routes, controllers, models) followed by a three-test bar for each note. On tool-shed (2026-12-03, 240 files, 43 tools) it produced one note. Nothing records which files were read. An agent that loses its context half way, or a later session, cannot tell what was covered. Nothing checks that the whole codebase was looked at. The hub's summary, stack and Key Paths are then filled by editing the hub file by hand, because no tool writes them once the hub exists.

## Solution

The scan becomes a top-down slicing of the repo, driven by a **scan document** that is written first and kept current, and checked by a tool:

1. `shed vault-scan --start` lists every file the scan must account for and creates `Projects/<project>/scan.md` in the vault.
2. The agent writes the **Overview** (what the whole codebase is), then the **Map**: the repo sliced into 1–3 large chunks, each chunk sliced into smaller ones, and so on until each piece is one unit that one atomic note can describe. Every unit lists its files. Files that deserve no note go under **Skipped** with a reason.
3. `shed vault-scan` checks the document against the repo and reports any file no unit covers, any file in two units, any listed path that matches nothing, and any unit large enough that it should be sliced further. The agent iterates until the map is complete, then asks Vince to approve it.
4. Every unit gets a spec note in its chunk's topic folder. After each note, `shed vault-scan` ticks the unit. Anything worth a knowledge or reference note goes under **Findings** the moment it is noticed, so it is not lost.
5. `shed vault-hub` writes the hub's summary, stack and Key Paths.
6. `shed vault-scan --finish` records the commit the notes now describe. A later re-scan, and `/obsidian-maintenance`, start from the units whose files changed since that commit.

An agent that loses its context, a subagent, or a new session reads `scan.md` and continues from the first unchecked unit.

## User Stories

Scan document
1. As Vince, I want every scan to start by writing a document in the vault that lists the whole codebase, so that the scan does not depend on what the agent remembers.
2. As an agent, I want `shed vault-scan --start` to create `scan.md` with the project's file inventory (tracked and untracked files, minus what `.gitignore` and `.graphifyignore` exclude), grouped by folder with file and line counts, so that I slice from the real file list.
3. As Vince, I want the document to hold an Overview, the Map (chunks → smaller chunks → units, each unit with its files and its planned note), Skipped files with reasons, and Findings, so that I can read the plan in Obsidian.
4. As an agent, I want `shed vault-scan` to tick each unit whose note exists and each finding whose note exists, so that progress is recorded on disk and not in my context.
5. As an agent resuming a scan, I want the document to say where to continue (the first unchecked unit), so that a new session picks up without rereading the code already covered.
6. As Vince, I want `--start` to refuse when a scan document already exists, so that a scan in progress is never overwritten.

Nothing left behind
7. As Vince, I want `shed vault-scan` to report every inventory file that is in no unit and not skipped, so that nothing in the repo is silently left out.
8. As Vince, I want a file listed in two units (or in a unit and Skipped) reported, so that each file has exactly one owner.
9. As an agent, I want a listed path that matches no file reported, so that a typo or a deleted file is caught.
10. As an agent, I want a unit whose files exceed a line limit (default 1000, test files not counted, since a note describes the code and not its tests) reported as a candidate to slice further, so that slicing stops at units one note can describe.
11. As an agent, I want the Map checked for its shape: 1–3 top-level chunks, every unit under a chunk, unit slugs kebab-case and unique, a reason on every skipped path, so that the document stays machine-readable.
12. As an agent, I want each chunk reported as missing its index note until `specs/<chunk>/<chunk>-00-index` exists.
13. As an agent, I want the check's result written into the document's Coverage section and returned as data, so that both the next agent and I see the same state.

Notes in the right place
14. As an agent, I want `shed vault-add --section <heading>` to list a part under that heading of its topic's index note, so that a chunk index mirrors the Map's smaller chunks instead of one flat list.
15. As an agent, I want `--section` to refuse a heading the index does not have and name the headings it does have, so that a typo does not create a misplaced entry.

Hub fields
16. As an agent, I want `shed vault-hub --summary/--stack/--key-path` to set an existing hub's summary paragraph, stack line and Key Paths table, so that no step edits the hub file by hand.
17. As Vince, I want `vault-hub` to change only the fields it is given and leave the hub's Notes router untouched.

Re-scan and maintenance
18. As an agent, I want `shed vault-scan --finish` to record the repo's current commit once every unit is ticked and every file is covered, and to refuse while either is not true.
19. As an agent re-scanning, I want `shed vault-scan` to list the units whose files changed since the recorded commit, and new files that no unit covers, so that a re-scan updates only what moved.
20. As Vince, I want `/obsidian-maintenance` to start its sweep from those changed units when the project has a scan document.

## Implementation Decisions

### The scan document

`Projects/<project>/scan.md`, beside the hub. It is a working document, not a note: it has no hub entry, `vault-recall` never routes to it, and `vault-check` accepts it in the project folder instead of reporting a stray entry. It lives in the vault, so it shows in Obsidian and is backed up with the notes.

```markdown
---
project: tool-shed
repo: /Users/vince/Desktop/Projects/tool-shed
commit: 47c0f9f            # the commit the notes describe; set by --start, updated by --finish
started: 2026-12-03
checked: 2026-12-03 17:40  # Manila time of the last `shed vault-scan`
---

# Scan: tool-shed

Working document of the codebase scan. Read this first; continue from the first unchecked unit.

## Overview
<What the whole codebase is and does. Written before the Map.>

## Map
### host — the shed program: CLI, MCP server, registry, scheduler, dashboard
#### Running a tool
- [ ] host-01-cli-dispatch — how `shed <tool>` parses flags and runs a tool · `src/shed/cli.py` `src/shed/args.py`
- [x] host-02-registry — how tools are found and loaded · `src/shed/registry.py`

## Skipped
- `docs/vault/` — the vault's own standard docs; the vault documents itself through them

## Findings
- [ ] knowledge/local-http-server-bind — why local HTTP servers override server_bind

## Inventory
<written by the tool>

## Coverage
<written by the tool>
```

- **Who writes what.** The agent writes Overview, Map, Skipped and Findings. The tool rewrites the frontmatter, Inventory and Coverage on every run, and flips only the checkboxes in Map and Findings. It never changes any other line the agent wrote.
- **Map.** `###` headings are the top-level chunks; the first word is the chunk's slug and becomes the topic folder `specs/<chunk>/`. `####`–`######` are the smaller chunks, as deep as the slicing goes (up to three levels below a chunk); their text is the heading the chunk's index note uses. A unit line is `- [ ] <slug> — <hook> · <paths>`: the slug of its planned note, the hook its index line will carry, and backticked paths (a file, a folder ending in `/`, or a glob where `*` may cross folders). A unit is ticked when a note with that slug exists anywhere in the project, so an existing note can stand for a unit on a project that already has notes.
- **Findings.** `- [ ] <type>/<slug> — <hook>` lines, ticked when that note exists. Anything else under Findings is left as written.
- **Inventory.** `git ls-files -c -o --exclude-standard` in the repo, minus `git ls-files -c -o -i --directory --exclude-from=.graphifyignore` (measured on tool-shed: 240 files, 17 ms). Files are counted in lines; a file with a NUL byte in its first 8 KB counts as binary with no lines. Shown as folders down to three levels with file and line totals. A repo whose inventory exceeds 20,000 files is refused with a message to tighten `.graphifyignore`.
- **Coverage.** Counts (units done/total, files covered/total), then each problem with up to `--limit` paths (default 50): uncovered files, overlaps, unmatched paths, oversized units, shape problems, chunks without an index, open findings, and units changed since `commit` (`git diff --name-only <commit>` against the working tree).

### Tools

| Tool | Version | Inputs beyond `--project`, `--vault`, `--dry-run` | Writes |
|---|---|---|---|
| `vault-scan` (new) | 0.1.0 | `--start`, `--finish`, `--max-lines` (default 1000), `--limit` (default 50) | `scan.md` |
| `vault-hub` (new) | 0.1.0 | `--summary`, `--stack`, `--key-path 'path=purpose'` (repeatable; replaces the table) | the hub |
| `vault-add` | 0.1.0 → 0.2.0 | adds `--section <heading>` | as before |

- `vault-scan` returns the check as data (counts, each problem list, `complete`) and renders a short text summary. Without `--start` or `--finish` it checks and rewrites the document; `--dry-run` checks without writing.
- `vault-hub` replaces the paragraph between the hub's `# <project>` heading and its `**Stack:**` line (or the next `## ` heading), the `**Stack:**` line (added after the summary when missing), and the rows of the `## Key Paths` table (the section is added after the Notes router when missing). At least one field is required. It refuses a hub without a `# ` title.
- `vault-add --section` matches the index's headings by their text (case-insensitive, and the part before ` — `), inserts after the last bullet under that heading or right after its intro lines, and is refused for a note that is not a part.
- The library code goes where the vault library already lives (`tools/core/vault/vault-recall/`): a new `scan.py` with its own tests, and the hub edit in `project.py`. Each new tool is a thin `tool.py` over it, like the other vault tools.
- `vault-check`'s layout rule accepts `scan.md`.

### Runbook Step 8, rewritten

1. **Start the document.** `shed vault-scan --start`.
2. **Overview first.** Read the graph summary (`graphify-out/GRAPH_SUMMARY.md`), the entry points and the repo's own docs; write the Overview.
3. **Slice.** Split the repo into 1–3 chunks, then each chunk into smaller ones, until every unit is one concept one note can describe. Record every unit with its files, and every file that deserves no note under Skipped with its reason. Run `shed vault-scan` after each round and fix what it reports. Stop when nothing is uncovered, overlapping or unmatched.
4. **Approve.** Show Vince the Overview, Map and Skipped, and wait for approval before writing any note.
5. **Write, chunk by chunk.** For each chunk: write `<chunk>-00-index` (the chunk's overview, cross-cutting rules, and its smaller chunks as headings), then one spec note per unit with `vault-add --topic <chunk> --section <heading>`. Read every file of the unit before writing its note. Anything that deserves a knowledge or reference note goes under Findings right away. Run `shed vault-scan` after each note.
6. **Subagents.** At most one subagent per chunk at a time, so each index note has one writer. A subagent gets its chunk's part of the document and writes that chunk's notes. Only the main agent edits `scan.md` and runs `vault-scan`; it adds the findings a subagent reports as soon as the report arrives. A subagent that runs out of context is replaced by a new one, which resumes from the document.
7. **Findings, hub, finish.** Write the Findings notes; set the hub fields with `shed vault-hub`; run `shed vault-scan --finish`.

The anti-hallucination rules stay as they are (only what was read, no invented reasons). The three-test bar now applies to knowledge and reference notes only; every unit gets a spec note. A unit note's body covers what the unit does, its entry points, inputs and outputs, what it depends on and what uses it, all read from its files.

**Re-scan** (`/obsidian-setup` on a wired project, when asked to refresh): run `shed vault-scan`. If there is no scan document, start one; existing notes can stand for units by slug. Otherwise update the notes of the changed units, add units for uncovered files, then `--finish`.

### Versions and docs

- FORMAT 2.9.1 → 2.10.0 (MINOR): the project layout gains `scan.md`, and an index note may group its parts under headings. No note needs migrating.
- Setup 2.1.0 → 2.2.0 (MINOR): the new Step 8 and the two tools. `How to Setup.md` `mirrors_setup` follows. Wired projects need no re-wiring; a re-scan is optional.
- `VERSIONS.md`, `versions/format.md`, `versions/setup.md`, `FORMAT.md` (layout and a short *Scan Document* section), the runbook (Steps 4, 8 and 9, *Daily use*), `obsidian-setup` (re-scan and resume), `obsidian-maintenance` (start from the changed units), `README.md`, `docs/DESIGN.md` and `CHANGELOG.md`.

## Testing Decisions

- Library: `test_scan.py` beside `scan.py`, against a throwaway git repo and vault in `tmp_path`. It covers inventory (gitignored, graphify-ignored, untracked, binary), Map parsing, coverage (uncovered, overlap, unmatched, oversized, shape problems), ticking units and findings, rewriting only the tool-owned sections, changed-since-commit, `--finish` refusal, and the 20,000-file refusal (with a small patched limit).
- Tools: `vault-scan/test_tool.py` and `vault-hub/test_tool.py` drive `run()` through the registry, the same way the other vault tools' tests do; `vault-add` and `vault-check` tests gain the `--section` and `scan.md` cases.
- The existing docs-agree-with-registry test covers the version bumps.
- A dry run on tool-shed itself (`--start --dry-run`) is checked by hand before the build is reported done.

## Out of Scope

- Scanning tool-shed or any other project for real. The build ships the tools and the procedure; Vince runs `/obsidian-setup` afterwards.
- A separate `/obsidian-init` skill. Setup and init are the same entry point.
- A `sources:` field on notes; the scan document is the one record of which files a unit covers.
- Nested topic folders; the format keeps one topic level, and the deeper slicing lives in index headings.
- A dashboard view of scan progress.
