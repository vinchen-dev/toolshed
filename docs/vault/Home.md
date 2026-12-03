---
tags:
  - home
---

# Claude Second Brain

On-demand knowledge store across projects. Nothing here loads into an agent session automatically — notes are read only when relevant, and written when there's something worth keeping.

This folder holds notes only. How it is structured, the tools that read and write it and the setup steps all ship with tool-shed, in its `docs/vault/` folder: `README.md` (how it works), `FORMAT.md` (the structure every project follows) and `graphify-obsidian-setup.md` (the setup runbook).

## Projects

Projects live in `Projects/` — each machine has its own set. List the ones on this machine with `shed vault-projects`, or browse `Projects/` in the file explorer; every project folder opens on its hub note.

## Capture

Run `/obsidian-audit` at the end of a session to persist what's worth keeping.
