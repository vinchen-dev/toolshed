# Vault setup in `shed update`: a new machine is ready for the vault from the shed's one setup command

Status: plan approved by Vince, 2026-12-03. Triage: ready-for-agent. No issue tracker is configured for this repo, so this file is the spec. Follows `docs/specs/vault-tools.md` (merged to `main` on 2026-12-03 as `59e4fd8`).

## Problem Statement

After the vault tools moved into the shed, a new machine still needs the vault side set up by hand or by an agent following the runbook: the vault folder, Graphify and its `/graphify` skill, the two global directives (Knowledge Graph, Vault Recall) and the Obsidian app. `/obsidian-audit` and `/obsidian-recall` set none of this up; they stop and point at `/obsidian-setup`. A machine set up the old way also keeps a Vault Recall directive that names the retired `ovault` command until someone rewrites it.

## Solution

A new tool, `shed vault-setup`, does the machine-level vault setup and does each piece only when it is missing. `shed update` runs it at the end of every update, through a general convention: a tool can declare that it runs on update, and `shed update` runs every such tool on the machine. The host code keeps depending on `core` only. `/obsidian-setup` and the runbook call the same tool instead of their manual bootstrap steps. Per-project wiring (hub, graph, commit hook, notes) stays with `/obsidian-setup`.

## User Stories

1. As Vince, I want `shed update` on a new machine to leave it ready for the vault, so that setup is one command.
2. As Vince, I want `shed vault-setup` to create the vault folder (`Projects/` and a starting `Home.md`) at the path the tools resolve (`SHED_VAULT_DIR`, else `~/Obsidian/Claude`) when no vault is there, and never to touch an existing vault.
3. As Vince, I want the vault created at that path even when a vault exists somewhere else; a vault kept elsewhere is named in `~/.config/shed/vault.env` before the update (decided 2026-12-03).
4. As Vince, I want Graphify installed (`uv tool install graphifyy`) when the `graphify` command is missing.
5. As Vince, I want the `/graphify` skill installed for Claude Code, and for Codex when `~/.codex` exists, when it is missing.
6. As Vince, I want the Knowledge Graph and Vault Recall directives added to `~/.claude/CLAUDE.md` (and `~/.codex/AGENTS.md` when Codex is present) when missing, with every other section left exactly as it was.
7. As Vince, I want a Vault Recall directive that still names `ovault` replaced with the current text, so a machine set up the old way is switched over by the next update.
8. As Vince, I want a Vault Recall or Knowledge Graph directive I have worded myself, without `ovault`, left alone.
9. As Vince, I want the previous content of an instruction file kept beside it before it is changed, so a wrong edit can be undone.
10. As Vince, I want the directive text to come from the runbook's Step 2, so there is one copy of it.
11. As Vince, I want the Obsidian app installed on macOS with Homebrew when it is missing, and a failed or impossible install not to block the rest.
12. As Vince, I want `shed vault-setup` to report each piece as already there, done, would be done, skipped or failed, with a reason.
13. As Vince, I want `--dry-run` (and `shed update --dry-run`) to show what would happen and run no install and write no file.
14. As Vince, I want a failed install reported without failing `shed update`, as the cloudflared install already is, and a vault-setup that cannot run at all reported as a failed update.
15. As an agent running `/obsidian-setup`, I want to call `shed vault-setup` instead of following the bootstrap rows and Step 2 by hand.
16. As Vince, I want a machine without the `vault` group to run `shed update` exactly as before.
17. As Vince, I want the six copied `obsidian-*` skill folders left alone; moving them aside stays a step of the switch-over (decided 2026-12-03).

## Implementation Decisions

- New tool `vault-setup` in the `vault` group (0.1.0). Inputs: `--dry-run`, `--vault`. Its logic stays in its own folder; it reuses the vault library (vault path, `create_vault`, the agent table and home seam, the instruction-file section finder, the docs folder).
- Pieces, in order: vault folder; `graphify` command; `/graphify` skill per agent present; directives per agent present; Obsidian app. Each piece checks first and acts only when missing.
- Convention: a tool module that sets `ON_UPDATE = True` is run by `shed update` with `dry_run` passed and every other input at its default, after the skills are linked and the event hooks set. Its rendered text is printed under its name. An exception from it fails the update; a piece it reports as failed does not.
- Graphify's skill file is `~/.claude/skills/graphify/SKILL.md` for Claude Code and `~/.codex/skills/graphify/SKILL.md` for Codex (read from graphifyy 0.8.39 on 2026-12-03). `graphify install --platform claude` also writes its own `# graphify` block into `~/.claude/CLAUDE.md`; that is Graphify's doing and is left to it.
- Directives: a missing section is appended; a Vault Recall section that names `ovault` is replaced in place; nothing else in the file changes. The file is written atomically with a one-deep `.bak` beside it, only when it changes.
- The runbook (setup version 2.1.0, a MINOR change: the bootstrap gains one command) says `shed update` does rows 3 to 6 and Step 2, and warns that a vault kept elsewhere must be named in `vault.env` before the update. `How to Setup.md`, `versions/setup.md` and `VERSIONS.md` follow; `obsidian-setup` names the tool.

## Testing Decisions

- Seams: the `vault-setup` tool's `run()` through the registry, with commands, `which`, the platform check, the home folder and the docs folder replaced; the host's `run_update` with a temporary tools tree holding a fake tool that declares `ON_UPDATE`. No test runs a real install or touches the real home folder.
- Prior art: `tests/test_update.py` (recorder of commands, temporary tools tree, event hooks merged into a settings file), `tools/vault/conftest.py` (throwaway vault, docs, skills and home).

## Out of Scope

- Moving the copied `obsidian-*` skill folders aside, uninstalling `ovault`, re-stamping hubs (the switch-over checklist).
- Finding a vault kept somewhere other than the resolved path.
- Per-project wiring.
- Installing the Obsidian app anywhere but macOS with Homebrew.
- Linking skills for Codex in `shed update`.

## Decisions during build

- 2026-12-03: Is the vault tooling an optional group? Answer (Vince): no — "this is a core feature also". The vault tools move into core as the nested group `core/vault` (`tools/core/vault/`, `skills/core/vault/`), like `core/database`: on every device, MCP server still `tool-shed-vault`, so `shed update` runs `vault-setup` on every machine. Done as the first task of this build. Story 16 now reads: the host code still names no vault tool, and the host tests pass with `tools/core/vault` set aside.

