# Vault tools: graphsidian's installation moves into the shed

Status: plan approved by Vince, 2026-11-25. Triage: ready-for-agent. No issue tracker is configured for this repo, so this file is the spec.

## Problem Statement

The Obsidian vault that gives Claude Code and Codex memory across sessions (the graphsidian repo, cloned to `~/Obsidian/Claude`) carries its own tooling: the `ovault` CLI, six `obsidian-*` skills, the note format standard, the version registry and the setup runbook. A machine therefore needs two repos with two installers (`shed update` for the shed, an agent-run bootstrap for the vault), two ways of shipping skills (links from the shed, copies from the vault) and two recall tools that parse the same hub (`ovault recall` and `shed vault-recall`).

The vault folder also mixes private notes with tooling. The tooling cannot be updated without touching the folder the notes live in, and the notes cannot live anywhere else, because `ovault` recognises a vault by finding the format standard beside the notes and finds it by looking around its own location.

## Solution

The installation moves into tool-shed and the vault becomes a folder of notes only.

- Every `ovault` command becomes a `shed vault-*` tool in a new optional group, `vault`, on the CLI and over MCP like every other tool. The `ovault` command is retired with no shim.
- The six skills ship from the shed and are linked by `shed skills link`.
- The format standard, the version registry, their histories and the setup runbook live in the shed, and nowhere else.
- The vault (`Projects/`, `Home.md`, Obsidian's own settings) lives wherever the machine keeps it. The tools find it from a flag, a setting or the default path, and no longer need any tooling file inside it.

A new machine is set up by cloning tool-shed, running `shed update` and following the runbook; a project is still wired with `/obsidian-setup`.

## User Stories

Finding the vault
1. As Vince, I want the vault tools to use the vault at `~/Obsidian/Claude` with nothing configured, so that this machine keeps working after the move.
2. As Vince, I want to keep the vault somewhere else by writing its path once in a settings file, so that the terminal, MCP servers and scheduled jobs all find the same vault.
3. As an agent, I want `--vault <path>` on every vault tool, so that I can point one run at another vault.
4. As an agent, I want a clear error when the vault path has no `Projects/` folder, naming the setting and the way to create a vault, so that a wrong path is not mistaken for an empty vault.
5. As Vince, I want a folder to count as a vault because it holds `Projects/`, so that the vault needs no tooling file inside it.

Reading
6. As an agent, I want `shed vault-projects` to print the vault path and each project with its note count, status and repo, so that I can see what is there.
7. As an agent, I want `shed vault-recall --query "<keywords>"` run from a project's repo to list that project's matching note hooks, ranked, including parts routed through index notes, so that recall costs a few hooks.
8. As an agent, I want `--type`, `--limit`, `--project` and `--all` on recall, so that I can narrow or widen the search.
9. As an agent, I want recall to say plainly when nothing matches or the project has no hub, so that I stop searching the vault.
10. As an agent, I want `shed vault-open --slug <slug>` to print one note with its path, accepting `[[slug]]`, `slug.md` and `type/slug`, so that I read exactly one note.
11. As an agent, I want the current folder mapped to its project the way `ovault` did (inside the vault, by the hub's `repo:`, then by folder name), so that I rarely pass `--project`.

Writing
12. As an agent, I want `shed vault-add` to create a note with stamped frontmatter, a title and a `See also:` line, and to add its router line to the hub or to a topic's index note, so that every note is linked when it is created.
13. As an agent, I want to pass the note body as `--body` text or as `--body-file <path>`, so that the same tool works from a shell and over MCP.
14. As an agent, I want `--dry-run` on every writing tool to show what would change and write nothing.
15. As Vince, I want add to refuse an existing slug, a bad slug, a missing hook, a tag that the type does not allow, a topic on a type that cannot nest, and an empty body (except an investigation, which gets the template), with nothing written.
16. As Vince, I want a note that was written to be removed again when its router line cannot be written, so that no orphan note is left.
17. As an agent, I want `shed vault-mark` to set a plan's or investigation's status and date and fix the `(done)` or `(open)` marker on its hub line.
18. As an agent, I want `shed vault-init` to create a project's seven type folders and its hub, stamped with the registry's versions, and never to overwrite a hub.
19. As Vince, I want `shed vault-init --create-vault` to create the vault folder with `Projects/` and a starting `Home.md` when there is none, and init without that flag to refuse, so that a mistyped path never creates a second vault silently.
20. As an agent, I want `shed vault-bump` to stamp hubs (and with `--notes`, notes) with the registry's versions.

Checking
21. As Vince, I want `shed vault-check` to lint hubs and notes with the same findings, codes and levels `ovault check` gave, so that the move changes no result on an existing vault.
22. As Vince, I want links from notes to the standard docs (`[[FORMAT]]`, `[[README]]`, the runbook) to keep passing the check even though those docs left the vault.
23. As Vince, I want `shed vault-status` to report where the shed's docs disagree with the version registry, each project's wiring (hub versions, repo, graph, commit hook, export age), whether the six skills are linked for each agent, and whether the two global directives are present.
24. As Vince, I want status to flag a Vault Recall directive that still names `ovault`, so that a machine that was not switched over is visible.
25. As an agent, I want `shed vault-hook` to add or retarget the Obsidian export in a repo's graphify post-commit hook, to say "already" when it is in place, and to stop without writing when the hook lacks the line it anchors on.
26. As Vince, I want commit hooks installed by `ovault hook install` to keep working untouched.

Skills, docs and setup
27. As Vince, I want the six `obsidian-*` skills to ship from the shed and call only `shed` commands, so that there is one install path.
28. As Vince, I want FORMAT.md, VERSIONS.md, the two histories, the runbook, the setup prompt and the overview to live in the shed with every command and path rewritten for the new layout.
29. As Vince, I want the runbook to set up a new machine from tool-shed alone (clone, `shed update`, Graphify, the vault folder, the directives), so that no machine needs the graphsidian repo.
30. As Vince, I want the runbook to carry a short section for moving an existing machine off the in-vault `ovault`.
31. As Vince, I want the version registry to record the change (a new FORMAT patch version and a new setup major version), so that hubs show as behind until they are re-stamped.
32. As an agent on a machine without the vault group, I want the rest of the shed to work unchanged.

## Implementation Decisions

### Group and tools

A new optional top-level group `vault`, registered by `shed update` as the MCP server `tool-shed-vault`. Ten tools:

| Tool | Replaces | Writes | Inputs beyond `--vault` |
|---|---|---|---|
| `vault-projects` | `ovault root`, `ovault projects` | no | none |
| `vault-recall` | `ovault recall`, and the `agent` group's `vault-recall` | no | `--query`, `--type`, `--limit`, `--project`, `--all` |
| `vault-open` | `ovault open` | no | `--slug`, `--project` |
| `vault-add` | `ovault add` | yes | `--type`, `--slug`, `--hook`, `--tag` (repeatable), `--title`, `--topic`, `--scope`, `--body`, `--body-file`, `--date`, `--dry-run`, `--project` |
| `vault-mark` | `ovault mark` | yes | `--slug`, `--state` (done, active, resolved, open), `--date`, `--dry-run`, `--project` |
| `vault-init` | `ovault init` | yes | `--project`, `--repo`, `--summary`, `--stack`, `--create-vault`, `--dry-run` |
| `vault-bump` | `ovault bump` | yes | `--all`, `--notes`, `--dry-run`, `--project` |
| `vault-check` | `ovault check` | no | `--all`, `--level` (error, warn, info), `--full`, `--project` |
| `vault-status` | `ovault status`, `ovault skills status`, `ovault hook status` | no | `--all`, `--project` |
| `vault-hook` | `ovault hook install` | yes | `--repo`, `--dry-run`, `--project` |

- The existing `vault-recall` moves from `agent` to `vault` and takes ovault's behaviour (ranking, index parts, `--all`). Its `--open` flag goes; `vault-open` replaces it. `sn-investigate` is updated to match.
- Not carried over: `ovault skills sync` (`shed skills link` links the skills; a link needs no sync), `check --strict` (the shed's exit code 1 means the tool failed; the result carries the error count), `hook status` as a separate mode (status covers it), running the tool straight from the vault folder, and `--json` handling of its own (the shed provides it).
- Text output keeps ovault's wording, with every hint naming the `shed` command (for example "Open exactly one: `shed vault-open --slug <slug>`").

### One library, ten thin tools

ovault's modules depend on each other, so they stay one package with typed imports between them. It lives in the `vault-recall` tool's folder, and the other nine tools reach it through the registry, the way the database tools reach `mongo-query`'s modules. Each tool only maps its inputs to a library call and returns the library's result. Vault errors are tool errors.

### Vault and docs are two places

- The vault path is, in order: `--vault` (relative to the current folder), `SHED_VAULT_DIR` from the environment or from the settings file `~/.config/shed/vault.env`, then `~/Obsidian/Claude`. A folder is a vault when it holds `Projects/`. The tool no longer looks around its own location, walks up from the current folder or probes common folders.
- The standard docs live in the shed under `docs/vault/` with their names unchanged, so the checks that read them and the wikilinks that name them work as before: `FORMAT.md`, `VERSIONS.md`, `versions/format.md`, `versions/setup.md`, `graphify-obsidian-setup.md` (the runbook), `How to Setup.md`, `README.md` (the overview), and `Home.md` (the page a new vault starts with).
- `vault-check` resolves a wikilink to a doc name in that folder or to a page at the vault's root.
- `vault-status` skill checks read link state (linked, missing, something else in the way) in `~/.claude/skills`, and in `~/.agents/skills` when `~/.codex` exists. `shed update` keeps linking Claude Code's folder only; the runbook gives the one command for Codex.

### Versions

The registry and its rules are unchanged. This change is FORMAT 2.9.1 (text only: the tool names) and setup 2.0.0 (new bootstrap, new commands). `How to Setup.md` mirrors 2.0.0. The shed's own CHANGELOG records the group; `vault-recall` becomes 0.2.0 and the nine new tools start at 0.1.0.

### Source and history

The code, tests, skills and docs are taken from the graphsidian working tree as it stood on 2026-11-25, including its uncommitted changes. Files are copied; graphsidian's git history is not imported. The graphsidian repo and the vault folder are not modified by the build.

## Testing Decisions

- A good test drives a tool's `run()` or a library function against a throwaway vault and a throwaway docs folder built in a temp directory, and asserts what was returned and what is on disk. No test reads the real home folder, the real vault or the shed's own skills links.
- Seams. Chosen by Vince on 2026-11-25: (1) each tool's `run()` loaded through the registry, one `test_tool.py` per tool, for flags, result shape, text and errors; (2) the library's functions, by porting ovault's 145 unittest cases to pytest functions beside the library. Added here: (3) one test that the docs and skills shipped in the shed agree with their own registry and name no retired command.
- ovault cases that tested what is dropped (skills sync, `--strict`, running from the folder, the real-home status run) are replaced by cases for what takes their place (link state, the error count, status with a patched home).
- Prior art: `tools/agent/vault-recall/test_tool.py` (throwaway vault, `SHED_VAULT_DIR`), `tools/core/database/mongo-index-diff/test_tool.py` (a sibling tool's module), `tools/core/agent-watch/test_*.py` (module tests beside a tool).
- Before the old command is removed from this machine, `vault-check --all` and `vault-recall` are compared by hand with `ovault check --all` and `ovault recall` on the real vault.

## Out of Scope

- Switching this machine over (uninstalling `ovault`, replacing the six copied skill folders with links, rewriting the Vault Recall directive in the global instruction files, removing the tooling files from the vault folder, re-stamping hubs). Vince chose a checklist walked after the build, each step confirmed.
- What becomes of the graphsidian repository once it only describes `Home.md`.
- `shed update` installing Graphify or linking skills for Codex.
- A dashboard page or scheduled job for vault health.
- Rewriting links in existing notes; Obsidian will show links to the standard docs as unresolved.
- `graph-query` and the Knowledge Graph directive, which do not change.

## Further Notes

- Graphify's post-commit hook calls Graphify with the vault's absolute path and never called `ovault`, so existing hooks are unaffected unless the vault moves; `vault-hook` retargets them.
- No note on this machine links to a standard doc by name (counted 2026-11-25; only generated `graphify-auto/` files do, and the check never reads those). Story 22 keeps the rule ovault had, for vaults whose notes do.
- `~/.claude/skills` on this machine holds the six skills as real folders copied by `ovault skills sync`, so `shed skills link` reports them as conflicts until they are moved aside in the switch-over.
