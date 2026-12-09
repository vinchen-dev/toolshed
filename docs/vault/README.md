---
tags:
  - meta
---

# The Obsidian vault for Claude Code + Codex

An Obsidian vault that gives Claude Code and Codex persistent memory across sessions. It stores project knowledge — decisions, investigations, API quirks, and patterns — so agents recall context instead of re-deriving it, keeping token usage low. Graphify knowledge graphs sit beside it for semantic search and impact analysis of the code.

Each project gets its own folder with typed notes (specs, decisions, knowledge, investigations). The active agent reads only what it needs per session. At the end of a session, `/obsidian-audit` captures what's worth keeping as atomic notes linked from the project hub.

**Two places, on purpose.** The **vault** is a folder of notes and nothing else (`Projects/`, `Home.md`, Obsidian's own settings); it lives wherever the machine keeps it. Everything that reads, writes and checks it ships with **tool-shed**: the `shed vault-*` tools (`tools/vault/`), six skills (`skills/vault/`) and the standard docs in this folder. Updating the tooling is a `git pull` of tool-shed and never touches the notes.

> **New project, in a hurry?** If this machine is already set up, open your agent in the new repo and type **`/obsidian-setup`** — it finds your vault and creates + populates the project's folder for you, no commands to run by hand. First time on this machine? Install an agent ([step 1](#1-install-an-agent--the-only-manual-step)), then paste the prompt from [How to Setup.md](How%20to%20Setup.md) — the agent installs everything else.

---

## Setup at a glance

Setup is automatic. You do one thing by hand, then the agent does the rest:

1. **Install an agent** — Claude Code or Codex. This is the only manual install.
2. **Paste one prompt** — open the agent in the repo you want to wire and paste the prompt from [How to Setup.md](How%20to%20Setup.md). The agent then:
   - gets tool-shed if this machine has none and runs `shed update` (the vault tools, the skills and these docs come with it);
   - installs whatever else is missing — `uv`, Graphify, the `/graphify` skill (`graphify install`), the Obsidian app;
   - finds your vault, or creates one at `~/Obsidian/Claude` if this machine has none;
   - adds the global directives, builds the graph, wires the commit hook, and populates the project (it pauses once for your approval before writing the derived notes);
   - reports what it installed and created.
3. **One click in Obsidian** (only after the vault was created or the app installed; it never blocks setup): **Open folder as vault** → the vault folder.

Every project after the first is just **`/obsidian-setup`**.

---

## 1. Install an agent — the only manual step

Every `/graphify`, `/obsidian-audit`, and skill invocation happens inside one of these sessions.

```bash
npm install -g @anthropic-ai/claude-code   # Claude Code — or https://claude.ai/code
claude --version

npm install -g @openai/codex               # Codex — or https://developers.openai.com/codex/cli/
codex --version
```

Install both if you want the same vault + Graphify workflow available from either agent. Then go to [How to Setup.md](How%20to%20Setup.md) and paste the prompt.

---

## Manual install (fallback)

You only need this if an automatic install fails — the agent stops and shows you the command that failed — or if you prefer to install by hand. These are the same commands the agent runs.

Platform notes: **macOS/Linux** run the commands in a terminal; **Windows** use PowerShell 7+ (Graphify's git hooks run fine under Git for Windows).

### `uv` + tool-shed

`uv` installs and manages both the shed and Graphify.

```bash
# macOS
brew install uv
# Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

git clone https://github.com/vinchen-dev/toolshed.git ~/Desktop/Projects/tool-shed
cd ~/Desktop/Projects/tool-shed
uv run shed update        # global `shed`, MCP servers, skills linked into ~/.claude/skills
shed vault-projects       # prints `vault: <path>` once a vault exists
```

Rerun `uv run shed update` after every `git pull` of tool-shed. For Codex, also link the skills there: `shed skills link ~/.agents/skills`.

### The vault

- Install the Obsidian app: https://obsidian.md (macOS: `brew install --cask obsidian`; Windows: `winget install -e --id Obsidian.Obsidian`; Linux: `flatpak install -y flathub md.obsidian.Obsidian`)
- The vault is a plain folder. The tools look for it at `~/Obsidian/Claude` unless told otherwise: `--vault <path>` on one run, or `SHED_VAULT_DIR=<path>` in the environment or in `~/.config/shed/vault.env`. A folder is a vault when it holds `Projects/`.
- A machine with no vault gets one from the first project: `shed vault-init --project <name> --repo <path> --create-vault`. Then **Open folder as vault** in Obsidian.
- Claude Code and Codex read and write the vault over the **filesystem**, through the shed's tools — no Obsidian plugin required.

### Graphify

The PyPI package is **`graphifyy`** (double-y); the CLI is **`graphify`**.

```bash
uv tool install graphifyy
graphify --help          # confirm it's on PATH
graphify install --platform claude      # or: --platform codex — registers the /graphify skill
```

If `graphify` isn't found, run `uv tool update-shell` and restart your terminal (`uv tool dir --bin` prints the directory that must be on your PATH). Upgrade later with `uv tool upgrade graphifyy`.

> The `/graphify` skill comes from Graphify itself (this step), **not** from the shed. The shed carries six vault skills of its own (the `obsidian-setup` entry point + five other `obsidian-*` skills, listed under [Skills](#skills)).

### Extraction backend — optional config

Graphify's semantic pass (docs/PDFs) uses **subagents from the active Claude Code or Codex session by default**. If `GEMINI_API_KEY` / `GOOGLE_API_KEY` is set, it routes through Gemini instead; **unset it** to use the active coding agent (or `uv tool install 'graphifyy[gemini]'` if you deliberately want Gemini). The code (AST) pass is always local and 0-token regardless. No other configuration is required.

---

## Daily use

### Capture knowledge after a session

At the end of any Claude Code or Codex session:

```
/obsidian-audit
```

The agent synthesizes what's worth keeping into atomic notes and links them from the project hub. Use `/obsidian-recall` before debugging or deciding, to check what's already been figured out.

### Ask the vault yourself

From a project's repo:

```bash
shed vault-recall --query "gcash split error"     # ranked note hooks that match
shed vault-open --slug <slug>                     # the one note
```

### Use Graphify for codebase queries

If a project has a `graphify-out/` directory, the agent consults the knowledge graph before reading files — for architecture questions, impact analysis, and locating where something happens (`graphify query "<question>"`).

### Keep it healthy

```bash
shed vault-status     # versions, per-project wiring (hook, graph export), linked skills
shed vault-check      # lint notes: frontmatter, links, hub routing, hook length
```

Both are read-only. `shed vault-status` names the command that fixes each problem it finds.

---

## The vault tools

One group of tools for every way an agent (or you) touches the vault. Each maps the folder you run it from to its project (`--project <project>` overrides), takes `--vault <path>` and `--json`, and is also served over MCP by the `tool-shed-vault` server. `shed <tool> --help` lists every flag.

| Tool | What it does |
|---|---|
| `shed vault-projects` | Print the vault folder and list the projects |
| `shed vault-recall --query "<keywords>"` | Rank a project's hub hooks (and the parts behind its index notes) against the keywords; `--type <type>` filters (`--type preferences` lists the repo's conventions), `--all` searches every project |
| `shed vault-open --slug <slug>` | Print one note |
| `shed vault-add --type <type> --slug <slug> --hook '…'` | Create a note (body from `--body` or `--body-file`) with stamped frontmatter and add its router line to the hub, or with `--topic` to the topic's index note (`--section <heading>` puts it under that heading); `--dry-run` previews |
| `shed vault-mark --slug <slug> --state done\|resolved` | Flip a plan or investigation's status and fix its hub marker |
| `shed vault-init --project <project> --repo <path>` | Scaffold a project: seven type folders + hub (never overwrites); `--create-vault` also makes the vault |
| `shed vault-hub --summary '…' --stack '…' --key-path 'path=purpose'` | Set an existing hub's summary, stack line and Key Paths table, leaving its router alone |
| `shed vault-scan` | The codebase scan's document (`scan.md`): `--start` writes it from the repo's file list, each run checks its map of chunks and units against the code and ticks the units whose notes exist, `--finish` records the commit the notes describe |
| `shed vault-bump` | Stamp hubs with the registry's `format_version` / `setup_version` |
| `shed vault-check` | Lint hubs and notes against `FORMAT.md` |
| `shed vault-status` | Version docs, per-project wiring, linked skills, global directives |
| `shed vault-setup` | Set up this machine's vault side when missing: the vault folder, Graphify and its skill, the global directives, the Obsidian app; `shed update` runs it |
| `shed vault-hook` | Make a repo's graphify commit hook re-export the graph into the vault |

Skills are linked with `shed skills link`, like every other skill of the shed.

## Skills

Six skills ship **with the shed** (a seventh, `/graphify`, comes from `graphify install`, which the agent runs during setup). They live in `skills/vault/` — the source of truth — and `shed skills link` links them into `~/.claude/skills/` (Claude Code); `shed skills link ~/.agents/skills` does the same for Codex. `shed update` links the Claude Code ones for you, and a link needs no refreshing after a pull.

| Skill | Trigger | What it does |
|---|---|---|
| `obsidian-setup` | `/obsidian-setup` | Wires Graphify + Obsidian onto the current repo **and** scans the whole codebase into the vault through a scan document that slices it into chunks and units, every file accounted for — the one-word entry point to per-project setup. An interrupted scan resumes from the document; re-run it to refresh the notes after big code changes. |
| `obsidian-audit` | `/obsidian-audit` | Persists session knowledge as atomic notes in the vault |
| `obsidian-recall` | `/obsidian-recall` | Recall / investigation lookup before debugging or deciding |
| `obsidian-format-update` | invoke by name | Guides `FORMAT.md` changes — every file to update, version-bumping protocol, per-project migration |
| `obsidian-migrate-projects` | `/obsidian-migrate-projects` | Scans all projects and brings any that are behind up to date after a `FORMAT.md` or setup version bump |
| `obsidian-maintenance` | `/obsidian-maintenance` | Per-project weekly/monthly sweep — re-checks whether `specs`/`reference`/`knowledge` notes still match the current code (graph-first) and proposes fixes for drifted or obsolete notes |

## Where everything is

```
tool-shed/
├── docs/vault/
│   ├── README.md                    # this file
│   ├── FORMAT.md                    # versioned structure standard
│   ├── VERSIONS.md                  # version registry (FORMAT + setup); history in versions/
│   ├── graphify-obsidian-setup.md   # the setup runbook an agent follows
│   ├── How to Setup.md              # the one prompt that starts it
│   └── Home.md                      # the landing page a new vault starts with
├── skills/vault/               # the six obsidian-* skills
└── tools/vault/                # the shed vault-* tools

~/Obsidian/Claude/                   # the vault (or wherever SHED_VAULT_DIR points)
├── Home.md                          # landing page
└── Projects/                        # your notes
    └── <project>/
        ├── <project>.md         # hub: overview + index by type
        ├── specs/               # how features/systems work as built
        │   └── <topic>/         # optional: group a feature past ~5 notes
        ├── decisions/           # decisions, ADRs, constraints, "why X"
        │   └── <topic>/         # optional: group related ADRs past ~5 notes
        ├── knowledge/           # gotchas, patterns, API quirks, bug root-causes
        ├── reference/           # endpoints, pricing, doc links
        ├── plans/               # PRDs, implementation plans, roadmaps
        │   └── <topic>/         # optional: group a multi-phase plan past ~5 notes
        ├── investigations/      # issue trails: symptom → root cause → resolution
        └── preferences/         # repo conventions: naming, where new files go
```

Only `specs/`, `decisions/`, and `plans/` may nest one `<topic>/` level — it collapses many hub router lines into one index link, keeping recall at ~1 hub read + 1 note read.

## Note Types

| Type | Purpose |
|---|---|
| `specs/` | How a feature or system works as built |
| `decisions/` | Why a choice was made; ADRs and constraints |
| `knowledge/` | Gotchas, patterns, API quirks, bug root-causes |
| `reference/` | Endpoints, credentials, pricing, links |
| `plans/` | PRDs, implementation plans, feature plans, roadmaps (`active` → `done`) |
| `investigations/` | Symptom → root cause → resolution trails |
| `preferences/` | Repo working conventions — file/folder naming, where new files go, directory rules |

## How Recall Works

The agent finds the right note in two steps — no folder exploration:

1. `shed vault-recall --query "<keywords>"` — reads the project hub (`Projects/<name>/<name>.md`, which indexes every note by type with a one-line hook) and returns only the hooks that match, ranked.
2. `shed vault-open --slug <slug>` — opens the one note the hook points to.

So a lookup costs a handful of hooks plus one note, however large the project's hub has grown.
