---
name: obsidian-setup
description: Use when the user types /obsidian-setup, or asks to set up / wire Graphify + Obsidian onto the current repository, or "create the Obsidian folder/vault for this project", or to re-scan an already-wired codebase to refresh its derived notes, or to continue a codebase scan that was interrupted. Per-project setup entry point — installs any missing software (uv, tool-shed, graphify, the /graphify skill, the Obsidian app), finds or creates the vault, links the vault skills + adds the global directives, builds the graph, installs the commit hook, creates the project's vault folder, and scans the whole codebase into the vault through a scan document (overview, then the repo sliced into chunks and units, every file accounted for) to write one spec note per unit, the findings, and the hub. NOT for capturing session knowledge from a work conversation — that's /obsidian-audit.
---

# Obsidian Setup — wire Graphify + Obsidian onto the current repo

One-word entry point to the full setup runbook. Run this **in the repository you want to wire**. You (the
agent) do all the work — discover, install, scaffold, and wire — and never hand the commands back to the user.
That includes installing missing software: install it, then list it in the final report. Only stop when an
install fails or needs elevation, or for the runbook's Step 8 approval of the scan map.

This skill is a thin wrapper: the authoritative, self-contained procedure is the runbook that ships with
tool-shed, `docs/vault/graphify-obsidian-setup.md`. This file just gets you to it correctly.

## 1. Find the runbook

This skill is linked from tool-shed's `skills/vault/` folder, so the runbook is in the same checkout:
`<tool-shed>/docs/vault/graphify-obsidian-setup.md`, where `<tool-shed>` is the folder that holds `skills/`. If you cannot resolve that, the
tool-shed checkout is the folder `shed` runs from (`shed --version` works anywhere once it is installed; the
usual place is `~/Desktop/Projects/tool-shed`). Ask the user only if neither gives you the file.

## 2. Bootstrap the machine

1. **tool-shed.** Check `uv` and tool-shed with its `vault` feature (`shed vault-projects --help`). If either
   is missing, install it the way the runbook's **Bootstrap** section says for this OS; a machine without
   tool-shed gets it with `git clone` and `uv run shed update`.
2. **Everything else: `shed vault-setup`.** On a machine that has the shed, run `shed vault-setup` (its
   `--dry-run` shows the plan first). It does the vault folder, Graphify and its `/graphify` skill, the Knowledge
   Graph and Vault Recall directives for each agent present, and the Obsidian app, each only when missing, and
   reports what it did with each piece. `shed update` runs it too, so after an update read its lines instead.
   Do not install these pieces by hand.
3. **A piece that failed.** Fix what its line names (a network error, a missing Homebrew) and run
   `shed vault-setup` again. If `graphify` or the `/graphify` skill still failed, stop the setup there and
   report it, because the graph needs both (the runbook's blocking rows); the Obsidian app never blocks. Never use `sudo`. If you are an agent other than Claude Code or Codex, the tool does not know
   your folders: follow the runbook's commands for the skill and the directives yourself.

## 3. Run the runbook

Follow the rest of the runbook **end to end** — it is self-contained and covers everything: resolving the
vault (`shed vault-projects`; a vault somewhere unusual is recorded once in `~/.config/shed/vault.env`),
linking the vault skills (`shed skills link`; the directives are already in place from section 2), tuning
the ignores, creating the project hub + folders (`shed vault-init`, with `--create-vault` on a machine that
has no vault yet), building the graph, wiring the commit hook's vault export (`shed vault-hook`), scanning the
codebase into the vault (Step 8), and verifying (`shed vault-status`, `shed vault-check`, `shed vault-scan`).

Project name = this repo's folder name unless the user says otherwise.

**The scan runs on its document.** Step 8 starts with `shed vault-scan --start`, which writes `scan.md` beside the
project's hub, and every later step is recorded there: the overview, the map of chunks and units with their
files, what is skipped and why, and the findings noticed along the way. Write into the document as you go and
keep nothing in your head; run `shed vault-scan` after each change, and read its Coverage section to see what is
left. Only the main agent edits the document; subagents work one chunk each.

**Resume:** if the project already has a scan document whose Coverage says it is not complete, the scan was
interrupted. Read the document and continue Step 8 from the unit its Coverage names under *Continue with* — don't
start over, and don't redo Steps 1–7.

**Re-scan only:** if the project is already wired and the user just wants the notes refreshed after the codebase
changed, run **Step 8's re-scan** alone (`shed vault-scan` lists the units whose files changed since the scan,
and the files no unit covers) — don't redo the bootstrap, graph build, hook, or skill links.

**Repair only:** if `shed vault-status` lists a problem on an already-wired project (hook no longer exports,
repo moved, a skill not linked), fix just that with the command it names — don't re-run the whole setup.

## 4. Report

When done, tell the user: anything installed or created on this machine (plus the one in-app click left for
them if the vault was created or the app installed — *Open folder as vault*), the vault folder created
(`<vault-root>/Projects/<project>/` with its subfolders + hub), the scan's totals (chunks, units, files covered
and skipped, findings) and where its document is, each note written, hub fields filled, hook status, and
anything skipped.
