---
name: obsidian-setup
description: Use when the user types /obsidian-setup, or asks to set up / wire Graphify + Obsidian onto the current repository, or "create the Obsidian folder/vault for this project", or to re-scan an already-wired codebase to refresh its derived notes. Per-project setup entry point — installs any missing software (uv, tool-shed, graphify, the /graphify skill, the Obsidian app), finds or creates the vault, links the vault skills + adds the global directives, builds the graph, installs the commit hook, creates the project's vault folder, and scans the codebase to populate specs/, knowledge/, reference/ and the hub. NOT for capturing session knowledge from a work conversation — that's /obsidian-audit.
---

# Obsidian Setup — wire Graphify + Obsidian onto the current repo

One-word entry point to the full setup runbook. Run this **in the repository you want to wire**. You (the
agent) do all the work — discover, install, scaffold, and wire — and never hand the commands back to the user.
That includes installing missing software: install it, then list it in the final report. Only stop when an
install fails or needs elevation, or for the runbook's Step 8 note-proposal approval.

This skill is a thin wrapper: the authoritative, self-contained procedure is the runbook that ships with
tool-shed, `docs/vault/graphify-obsidian-setup.md`. This file just gets you to it correctly.

## 1. Find the runbook

This skill is linked from tool-shed's `skills/vault/` folder, so the runbook is two folders up from the real
location of this file: `<tool-shed>/docs/vault/graphify-obsidian-setup.md`. If you cannot resolve that, the
tool-shed checkout is the folder `shed` runs from (`shed --version` works anywhere once it is installed; the
usual place is `~/Desktop/Projects/tool-shed`). Ask the user only if neither gives you the file.

## 2. Bootstrap the machine

Read the **Bootstrap** section at the top of the runbook and carry it out: check `uv`, tool-shed and its
`vault` group (`shed vault-projects --help`), the `graphify` CLI, the `/graphify` skill registration and the
Obsidian app, and install whichever is missing with the commands it gives for this OS. Its rules apply — a
failed install of a blocking piece stops the run, the Obsidian app is non-blocking, and you never use `sudo`.

## 3. Run the runbook

Follow the rest of the runbook **end to end** — it is self-contained and covers everything: resolving the
vault (`shed vault-projects`; a vault somewhere unusual is recorded once in `~/.config/shed/vault.env`),
linking the vault skills (`shed skills link`) + global directives (adapt to whichever agent you are), tuning
the ignores, creating the project hub + folders (`shed vault-init`, with `--create-vault` on a machine that
has no vault yet), building the graph, wiring the commit hook's vault export (`shed vault-hook`), scanning the
codebase to populate the vault (Step 8, notes written with `shed vault-add`), and verifying
(`shed vault-status`, `shed vault-check`).

Project name = this repo's folder name unless the user says otherwise.

**Re-scan only:** if the project is already wired and the user just wants the derived notes refreshed after the
codebase changed, run **Step 8 alone** — don't redo the bootstrap, graph build, hook, or skill links.

**Repair only:** if `shed vault-status` lists a problem on an already-wired project (hook no longer exports,
repo moved, a skill not linked), fix just that with the command it names — don't re-run the whole setup.

## 4. Report

When done, tell the user: anything installed or created on this machine (plus the one in-app click left for
them if the vault was created or the app installed — *Open folder as vault*), the vault folder created
(`<vault-root>/Projects/<project>/` with its subfolders + hub), each note written, hub fields filled, hook
status, and anything skipped.
