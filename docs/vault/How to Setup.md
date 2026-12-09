---
tags:
  - meta
  - howto
format_version: "2.2.0"
mirrors_setup: "2.2.0"     # human mirror of graphify-obsidian-setup.md (this doc has no independent version; keep in step)
updated: 2026-12-03
---

# How to Setup — Graphify + Obsidian on a New Project

> [!tip] Two ways to run this
> - **Machine already set up?** Just open your agent in the new repo and type **`/obsidian-setup`** — the skill runs everything below. This is the fast path for every project after your first.
> - **First project on this machine, or an agent without skills?** Paste [the prompt](#the-prompt) below — it bootstraps everything: gets tool-shed if it isn't here, installs any missing software, and links the `/obsidian-setup` skill for next time.

**One prompt. Give it to any agent (Claude Code, Codex, …) opened in the repo you want to wire.** The agent
reads the self-contained runbook [[graphify-obsidian-setup]] and does everything: gets tool-shed, installs any
missing software, links the vault skills, adds the global directives, finds (or creates) the vault, builds the
graph, wires the commit hook, creates the project hub, and populates it. You don't run a pile of commands — you
paste this and let the agent work.

> [!important] The only thing you install by hand is the agent
> Claude Code or Codex has to exist before it can do anything. Everything else — `uv`, tool-shed (which carries
> the vault tools, the skills and these docs), `graphify`, `graphify install` and the Obsidian app — the agent
> checks and installs itself, then lists what it installed in its final report. One click inside the Obsidian
> app stays with you and never blocks setup: **Open folder as vault**. The [[README]] manual install is only
> the fallback for when an automatic install fails.

---

## The prompt

Open **any** agent in the project repo (`claude`, `codex`, or another), then paste this **verbatim** — it works
no matter which agent you're using or where your vault lives, and you don't need to know the vault path:

```
Set up Graphify + Obsidian for THIS repository. Do all of it yourself — discover, install, scaffold, and
wire — don't hand commands back to me, and don't ask before installing missing software.

1. Get tool-shed, which carries the vault tools, the skills and the runbook. If `shed --version` works, run
   `shed list` and find its checkout (the folder holding `docs/vault/`); pull it and run `uv run shed update`
   there. If there is no `shed`, install `uv` if it is missing, then:
   `git clone https://github.com/vinchen-dev/toolshed.git ~/Desktop/Projects/tool-shed`, and inside it
   `uv run shed update`. If that folder already exists but isn't tool-shed, or the clone fails, stop and ask
   me — never clone over an existing folder.

2. Read `docs/vault/graphify-obsidian-setup.md` in that checkout and follow it end to end, starting with its
   Bootstrap section: check uv, tool-shed, graphify, the /graphify skill and the Obsidian app, and install
   whichever is missing yourself. It is self-contained and tells you how to find or create my vault, which
   skills and global directives to set up, and how to wire this project.

3. Adapt to whichever agent you are: link the skills and add the directives in YOUR own user-level locations
   (Claude Code → ~/.claude/…, Codex → ~/.codex + ~/.agents/skills, or another agent's equivalent). If you
   have no skill mechanism, tell me the exact files to add instead.

Project name: this repo's folder name unless I say otherwise. Stop only if an install fails or needs
sudo/admin rights, or when the runbook tells you to wait for my approval of the proposed notes. When done,
report what you installed or created on this machine, anything you skipped, and any step left for me to do
in the Obsidian app.
```

The prompt is self-bootstrapping: the agent gets tool-shed when the machine has none, installs whatever
software is missing, finds the vault through the shed (`shed vault-projects`) or creates it, and adapts to
whichever agent runs it.

---

## What the agent will do (so you know what "done" looks like)

Driven entirely by [[graphify-obsidian-setup]]:

1. **Bootstrap the machine** — install whichever of `uv` and tool-shed is missing; `shed update` then runs
   `shed vault-setup`, which adds whatever else is missing (the vault folder, `graphify`, the `/graphify` skill,
   the global directives, the Obsidian app) — and **resolve the vault root** (`shed vault-projects`; a vault that lives
   somewhere unusual is recorded once in `~/.config/shed/vault.env`).
2. **Link the six vault skills** (`obsidian-setup`, `obsidian-audit`, `obsidian-recall`,
   `obsidian-format-update`, `obsidian-migrate-projects`, `obsidian-maintenance`) into the agent's user skill
   directory with `shed skills link`, and ensure the global graph-first + vault-recall directives are present.
   Idempotent — already-current pieces are skipped.
   (After this, `/obsidian-setup` is available for your next project.)
3. **Wire the current project**: gitignore + `.graphifyignore`, create the project hub + folders
   (`shed vault-init`, which also creates the vault on a machine that has none), build the graph
   (`/graphify`), make the post-commit hook re-export into Obsidian (`shed vault-hook`), and scan the whole
   codebase into the vault. The scan first writes a scan document (`scan.md` beside the hub, `shed vault-scan`)
   with an overview and a map that slices the repo into 1–3 chunks and on down to single units, every file
   accounted for. It asks for your approval of that map, then writes one spec note per unit, the findings
   worth a note, and the hub's summary, stack and Key Paths (`shed vault-hub`). An interrupted scan continues
   from the document.
4. **Verify** with `shed vault-status`, `shed vault-check`, `shed vault-scan` and a test commit, then report
   back — including anything it installed and the in-app click left for you.

---

## After setup — daily use

| You want… | Do this |
|-----------|---------|
| "What calls X? / trace flow through Y" | `graphify query "<question>"` (in the repo) |
| Keep the graph fresh (your own work) | nothing — every commit auto-updates it (zero tokens) |
| Resync after `git pull` (teammate's code) | `graphify update .` — free AST rebuild |
| Refresh after editing **docs** (`.md`) | run `/graphify` again (code is automatic; doc concepts aren't) |
| Persist a decision / gotcha / plan | `/obsidian-audit` |
| Recall before debugging / deciding | `/obsidian-recall` — or directly: `shed vault-recall --query "<keywords>"`, then `shed vault-open --slug <slug>` |
| See where the vault is and which projects it holds | `shed vault-projects` |
| Check the setup is healthy (versions, hooks, graph export, linked skills) | `shed vault-status` |
| Lint a project's notes (frontmatter, links, hub routing) | `shed vault-check` |
| Pick up new tools, skills and docs | `git pull` in tool-shed, then `shed update` |
| Repair a commit hook that stopped exporting to the vault | `shed vault-hook` (in the repo) |
| Browse the graph | open `graphify-out/graph.html`, or `graphify-auto/` in Obsidian |
| Add a new note type / folder to the vault format | invoke the `obsidian-format-update` skill |
| Bring existing projects up to date after a format/setup version bump | `/obsidian-migrate-projects` |
| Check whether a project's notes are still true (weekly/monthly) | `/obsidian-maintenance` |
| Refresh the vault after big code changes | ask `/obsidian-setup` to re-scan; `shed vault-scan` lists the units whose files changed |
