---
name: obsidian-recall
description: Use when about to answer a question, make a decision, or debug something in a project that has a vault hub — before re-deriving from scratch, check whether it was already decided, investigated, or documented. Triggers on "why did we choose X", "have we seen this bug/error before", "what's the plan for Y", "check the vault", or any recurring-issue report. Also handles explicit /obsidian-recall invocation. Do NOT use this to write or capture new knowledge — that's obsidian-audit.
---

# Obsidian Recall (Read from Second Brain)

Look up durable knowledge already captured in the Obsidian second-brain vault instead of re-deriving it, re-debugging it, or asking the user to repeat themselves.

## Core Principle

The vault's whole layout — hub + atomic notes with high-signal hooks — exists so recall costs **one ranked lookup + one note read**, regardless of project size. Never explore the vault like a filesystem. If no hook matches, the vault doesn't have it — say so and move on.

## Protocol

All vault access goes through the shed's vault tools. They find the vault themselves (`SHED_VAULT_DIR`, else `~/Obsidian/Claude`) and map the current folder to its project. Run them from the project's repo.

1. **Ask the hub.**
   ```bash
   shed vault-recall --query "<keywords from the question or the error>"
   ```
   It ranks every routed note's hook — including parts that sit behind a `…-00-index` — and lists the best few, each with its type, slug and hook. Use the nouns of the question: the error text, the feature, the entity (`"gcash split error"`, `"bdo relogin timeout"`).
   - `--type investigations` (or `decisions`, `plans`, `specs`, `knowledge`, `reference`, `preferences`) keeps one type.
   - `--project <project>` asks about a project other than the current folder's; `--all` searches every project; `shed vault-projects` lists them.
   - No `--query` lists everything of that scope (`shed vault-recall --type plans`).
2. **Open exactly one note** — the one whose hook answers the question:
   ```bash
   shed vault-open --slug <slug>
   ```
   Open a second note only when the first one points you to it.
3. **Never** read the hub file or a type folder wholesale, never open `_Index_of_*` files, never grep the vault. `shed vault-recall` already read the router for you; a whole hub can run to thousands of words.

If the first lookup returns nothing, try once more with different words for the same thing, then stop.

**Recurring issue / bug report:** `shed vault-recall --query "<symptom words>" --type investigations` first, and open the matched note before investigating from scratch. Resolved investigations (`status: resolved`) still carry the root cause and fix — they aren't deleted, so a recurrence recalls what happened last time. Entries marked `(open)` are unresolved.

**PRD and plan lookups:** PRDs are plan notes — `--type plans`, not `--type specs`; specs describe behavior as built, while PRDs describe intended behavior. Entries marked `(done)` are completed/historical (`status: done` in the note). For "what's the PRD/plan for X" prefer unmarked (active) plans; a `(done)` plan still answers "how was X built / what did the original PRD or plan require".

**Before placing files:** when about to create, name, or move files in the project's repo, run `shed vault-recall --type preferences` first — it lists the repo conventions the vault records (where a kind of file goes, how it is named). Open the one whose hook names the path or kind of file involved and follow it. "No preferences notes recorded" means the vault holds no conventions beyond the repo's own `CLAUDE.md`/`AGENTS.md`.

**Code-structure questions** ("what calls X", "trace the flow through Y") are out of scope here — query the graph instead: `graphify query "<question>"`. The vault tools never read `graphify-auto/` nodes.

## When nothing matches

`shed vault-recall` says so itself, and says not to search the vault further. Report plainly: "No vault note covers this" (or "closest is `[[note]]` but it's about Z, not this"). Do not pad the answer with reconstructed or inferred content to seem more helpful — a wrong recall is worse than no recall.

## Quick Reference

| Situation | Action |
|---|---|
| "Why did we pick X over Y?" | `shed vault-recall --query "X Y" --type decisions` → `shed vault-open --slug <slug>` |
| "Have we hit this error before?" | `shed vault-recall --query "<symptom>" --type investigations` → open the match |
| "What's the PRD/plan for Z?" | `shed vault-recall --query "Z" --type plans` → prefer entries without `(done)` |
| "How does feature F behave?" | `shed vault-recall --query "F" --type specs` → open the part it ranks, not the whole index |
| "Where does this new file go / how is it named?" | `shed vault-recall --type preferences` → open the convention for that path |
| "What calls/uses X in the code?" | Not this skill — `graphify query` instead |
| "No hub at …" for this project | Stop, report no notes exist — don't search elsewhere |

## If a vault tool fails

- **`shed` is not on PATH:** run the same tool as `uv run shed vault-recall …` from the tool-shed folder, and tell the user `uv run shed update` there puts `shed` on PATH for next time.
- **"No vault at …":** the vault is somewhere else on this machine, or there is none. Stop and say so — `/obsidian-setup` finds or creates it; never guess a path or create a vault here.
