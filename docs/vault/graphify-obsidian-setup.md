---
tags:
  - meta
  - template
doc_version: "2.1.0"
aligns_with_format: "2.9.1"
updated: 2026-12-03
---

# Agent Runbook: Set up Graphify + Obsidian on a Project

**You are an agent (Claude Code, Codex, or equivalent). This document is the ONLY thing you need.**
It is self-contained: read it top to bottom and follow it to wire the two-layer knowledge system —
an Obsidian vault (human WHY: decisions, gotchas, plans) plus a graphify knowledge graph (machine
WHAT/HOW: code structure) — onto the repository the user pointed you at.

The user hands you one short prompt (see [[How to Setup]]); that prompt sends you here. Do not ask the
user to run a pile of commands — you run them, **including installing any missing software** (see
*Bootstrap* below). Only stop when this runbook explicitly says to (an install fails or needs elevation, or
the Step 8 note proposal needs approval).

See also: [[FORMAT]] (vault layout). Registry: [[VERSIONS]] · history: [[versions/setup]].

> This document is versioned independently — its own `doc_version` (above), tracked in [[VERSIONS]].
> `aligns_with_format` records which [[FORMAT]] version its vault-layout references match.

> **Where things live.** This runbook, [[FORMAT]], [[VERSIONS]] and the skills ship with **tool-shed** (these
> docs in `docs/vault/`, the skills in `skills/core/vault/`, the tools in `tools/core/vault/`). The **vault** is a separate
> folder that holds only notes: `Projects/`, `Home.md` and Obsidian's own settings. Nothing in the vault is
> tooling, and nothing in tool-shed is a note.

---

## Bootstrap — you install whatever is missing (once per machine)

The only thing the user installs by hand is the agent itself (you). Everything else you check and, if
missing, **install yourself, then list it in the final report** — don't ask first, don't hand the command
back. Run the checks in this order; each is idempotent, so a machine that is already set up passes straight
through.

| # | Piece | Check | If missing — install |
|---|---|---|---|
| 1 | `uv` | `uv --version` | macOS with Homebrew: `brew install uv` · macOS without Homebrew / Linux: `curl -LsSf https://astral.sh/uv/install.sh \| sh` · Windows: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 \| iex"` |
| 2 | tool-shed, with its `core/vault` group | `shed vault-projects --help` | Clone it and run its one setup command: `git clone https://github.com/vinchen-dev/toolshed.git ~/Desktop/Projects/tool-shed && cd ~/Desktop/Projects/tool-shed && uv run shed update`. On a machine that already has the clone: `git pull`, then `uv run shed update` |
| 3 | `graphify` CLI | `graphify --help` | `uv tool install graphifyy` (PyPI package is **`graphifyy`**, double-y; the CLI is `graphify`) |
| 4 | `/graphify` skill | a `graphify/SKILL.md` exists in your user skill dir (Step 1 table) | `graphify install --platform claude` or `--platform codex` (see `graphify install --help` for other agents) |
| 5 | Obsidian app | macOS: `/Applications/Obsidian.app` exists · Windows: `winget list --id Obsidian.Obsidian` · Linux: `command -v obsidian` or `flatpak info md.obsidian.Obsidian` | macOS: `brew install --cask obsidian` · Windows: `winget install -e --id Obsidian.Obsidian` · Linux: `flatpak install -y flathub md.obsidian.Obsidian` |
| 6 | The vault folder | `shed vault-projects` prints `vault: <path>` | Step 0 finds it, or Step 4 creates it |

**Rows 3 to 6 and Step 2 come with row 2.** `shed update` ends by running `shed vault-setup`, which checks the
vault folder, the `graphify` command, the `/graphify` skill for each agent present, the two global directives
and the Obsidian app, and does only what is missing. Read its lines in the update's output; rerun it alone with
`shed vault-setup` (`--dry-run` changes nothing). The commands in the table are what it runs, and the fallback
for an agent on a machine without the shed.

Rules:

- **PATH after an install.** A freshly installed `uv`/`shed`/`graphify` may not be on this shell's PATH yet.
  `uv`'s installer prints the directory it installed into (POSIX default `~/.local/bin`); `uv tool dir --bin`
  prints where `shed` and `graphify` landed. Prepend those to PATH for the rest of this session, run
  `uv tool update-shell` so new terminals get it too, and re-run the check before moving on.
- **Rows 1–4 are blocking.** If an install fails, **stop and report the exact command and its error** — never
  continue into a half-wired project.
- **Row 2 is one command.** `shed update` syncs the shed's environment, installs the global `shed`, registers
  its MCP servers (the vault tools are the server `tool-shed-vault`) and links the shed's skills into
  `~/.claude/skills`. Rerun it after every `git pull` of tool-shed. Without the global install, every
  `shed <tool>` in this runbook also runs as `uv run shed <tool>` from the tool-shed folder.
- **Row 5 is non-blocking.** You read and write the vault through the shed's tools, so wiring works without
  the app. If the package manager for this OS is absent (e.g. no Homebrew, no `winget`, no `flatpak`), don't
  install a package manager just for this — skip, and tell the user to get the app from https://obsidian.md.
- **Never use `sudo` / elevation.** If an installer asks for it, stop and hand that one command to the user.
- **`git` must already exist** (you were opened in a repo). If it somehow doesn't, stop and say so.
- **One thing only the user can do** — a click inside the Obsidian app. Don't block on it; list it in the
  final report whenever you created the vault or installed the app: *Open folder as vault* → `<VAULT-ROOT>`.

`graphify install` is what registers the **`/graphify`** skill and graph-first behaviour — that skill is
**not** one of the shed's skills, so don't look for it in `skills/core/vault/`. Step 1 links only the shed's own
skills — `/graphify` is never one of them.

Substitute throughout:
- `<PROJECT>` — project name (e.g. `finance-ai`) — usually the repo's folder name
- `<REPO>` — absolute path to the code you were opened in
- `<SHED>` — the tool-shed checkout (the folder that holds `docs/vault/`)
- `<VAULT-ROOT>` — the Obsidian vault root (the folder that holds `Projects/`). **Machine-specific — resolve it in Step 0, don't assume.**
- `<VAULT>` — the project's folder inside that root: `<VAULT-ROOT>/Projects/<PROJECT>`

> [!note] Platform / shell
> Command blocks are written for **macOS/Linux (bash)**; a **Windows (PowerShell)** variant follows where the
> syntax differs. Where a step embeds an **absolute path inside code** (the hook's Obsidian export in Step 6),
> substitute the *resolved* `<VAULT>` path for that machine — never a literal `~/Obsidian/...`.

---

## Step 0 — Resolve the vault root (do this first)

`<VAULT-ROOT>` is a **placeholder for a real absolute path** that differs per machine. Resolve it once, here,
and use the result everywhere `<VAULT>` appears.

```bash
shed vault-projects
```

Its first line is `vault: <path>` — that path is `<VAULT-ROOT>`, and the lines after it are the projects
already there. The vault tools find the vault the same way every time: `--vault <path>` on one run, else
`SHED_VAULT_DIR` (from the environment, or from the settings file `~/.config/shed/vault.env`), else
`~/Obsidian/Claude`. A folder is a vault when it holds `Projects/`.

If it stops with *"No vault at `<path>`"*, the vault is somewhere else on this machine, or there is none yet:

1. **Look for an existing vault.** It is a folder that holds `Projects/` with one folder per project, usually
   beside an `.obsidian/` folder. Probe common locations:
   ```bash
   # POSIX — first hit wins
   for d in ~/Obsidian/Claude ~/Desktop/Claude ~/Documents/Claude \
            ~/Documents/Obsidian/Claude "$HOME"/*/Claude; do
     [ -d "$d/Projects" ] && echo "VAULT-ROOT=$d" && break
   done
   ```
   ```powershell
   # Windows PowerShell
   'Obsidian\Claude','Desktop\Claude','Documents\Claude','Documents\Obsidian\Claude' |
     ForEach-Object { Join-Path $HOME $_ } |
     Where-Object { Test-Path (Join-Path $_ 'Projects') } |
     Select-Object -First 1
   ```
   If the probe misses, ask the user whether a vault exists on this machine and where — never guess, and never
   end up with a second vault beside an existing one.
2. **Found one that is not at the default path — record it once**, so every later run finds it (terminal, MCP
   servers and scheduled jobs all read this file):
   ```bash
   mkdir -p ~/.config/shed && echo 'SHED_VAULT_DIR=<VAULT-ROOT>' > ~/.config/shed/vault.env
   ```
   Then run `shed vault-projects` again and check that it prints that path.
3. **No vault on this machine yet — `shed update` creates it** (through `shed vault-setup`), and so does Step 4.
   It is made at the path the tools resolve (`~/Obsidian/Claude` unless you recorded another one in `vault.env`
   first), **even when a vault exists somewhere else**: a machine that keeps its vault elsewhere must have it in
   `vault.env` before `shed update` runs, or it gets an empty second vault at `~/Obsidian/Claude`. Record "vault created" for the
   final report. Never write project notes into a path you haven't resolved this way; a wrong path silently
   populates the wrong place.

Known roots so far (hints, not defaults): macOS `~/Obsidian/Claude`; one Windows box
`C:\Users\vince\Desktop\Claude`. The legacy `$CLAUDE_VAULT` env var is **deprecated** — never read or set it.

---

## Step 1 — Link the shed's vault skills (once per machine)

The shed ships six vault skills in `<SHED>/skills/core/vault/`. **Those files are the source of truth**; each agent
loads them through a link in its own user skill directory, so an edit in tool-shed (or a `git pull`) is live at
once and nothing ever needs syncing. `shed update` already linked them for Claude Code. To link or re-link by
hand:

```bash
shed skills link                      # Claude Code: ~/.claude/skills
shed skills link ~/.agents/skills     # Codex
```

It prints `linked` / `already` per skill and is safe to re-run. `conflict` means something that is not the
shed's link already sits at that path (for example a copied folder left by an older setup) and was left alone:
move it aside and run the command again. (`/graphify` is handled by `graphify install`, not here.)

| Agent | Skill dir | Global instruction file |
|---|---|---|
| Claude Code | `~/.claude/skills/` | `~/.claude/CLAUDE.md` (Win: `%USERPROFILE%\.claude\CLAUDE.md`) |
| Codex | `~/.agents/skills/` | `~/.codex/AGENTS.md` (Win: `%USERPROFILE%\.codex\AGENTS.md`) |

If you are a **different agent**, pass *your own* user-level skill directory —
`shed skills link <path>` — and use your own global instruction file in Step 2. If you have **no skill
mechanism at all**, link nothing in Steps 1–2: tell the user exactly which files to add and where, then
continue with the project wiring from Step 3.

The six vault skills: **`obsidian-setup`** (the `/obsidian-setup` entry point that reruns this runbook —
including the Step 8 codebase scan), **`obsidian-audit`**, **`obsidian-recall`**, **`obsidian-format-update`**,
**`obsidian-migrate-projects`**, **`obsidian-maintenance`** (a weekly/monthly per-project sweep that re-checks
whether the project's notes still match the current code and proposes fixes).

> **Keeping them current.** Edit skills in tool-shed (`skills/core/vault/`), never through a copy. `shed vault-status`
> lists any skill that is not linked for an agent on this machine.

## Step 2 — Ensure the global directives are present (once per machine)

Two behavioural directives live **globally**, not per-project, so they auto-apply to any repo. Check the agent's
global instruction file (table above) and add whichever is missing. **Idempotent — skip any block already present.**
`shed vault-setup` (run by `shed update`) does this for Claude Code and Codex: it appends a missing block, replaces a
Vault Recall block that still names the retired command, leaves every other section as it was, and keeps the
previous file beside it as `<file>.bak`. The two blocks below are the text it writes, so edit them here.

> **Do not add per-skill `/`-trigger blocks here.** The skills linked in Step 1 are auto-discovered
> from each `SKILL.md`'s `description` frontmatter — the agent loads a skill when its trigger is typed *without*
> any block in the global file. Keep the global file to just the two behavioural directives below; per-skill
> trigger blocks are redundant clutter.

**1. Graph-first.** `graphify install` may already have added a graph-first directive; if so, leave it. Otherwise add:

```markdown
# Knowledge Graph (graph-first — only when the repo has one)
If — and only if — the current repo contains a `graphify-out/` directory, it has a Graphify knowledge graph. In that case, **for any task that depends on how the codebase is structured or how its parts relate** — answering architecture/structure questions, locating where something happens, planning or assessing the impact of a change, drawing a diagram / canvas / visualization, explaining a flow, onboarding (this list is illustrative, not exhaustive) — consult the graph first, before reaching for prose, `grep`, or reading files:
- Read `graphify-out/GRAPH_SUMMARY.md` first — lean map: top god nodes, one-liner per community, entry points. Open the full `graphify-out/GRAPH_REPORT.md` only if the summary doesn't answer. If `GRAPH_SUMMARY.md` doesn't exist (older graph), fall back to `GRAPH_REPORT.md`.
- `graphify query "<question>"` — semantic search over the graph.
- `graphify path "A" "B"` / `graphify explain "X"` / `graphify affected "X"` — shortest path between two nodes / a node's neighbors / reverse-impact ("what breaks if I change X").
Read raw source only once the graph has pointed you at the right files. **If there is no `graphify-out/` directory, ignore this section entirely.**
```

**2. Vault recall.** Add the recall directive so the agent checks the vault before re-deriving a decision or debugging from scratch:

```markdown
# Vault Recall (obsidian-recall — before investigating/debugging or re-deriving)
When you are about to investigate or debug an issue, answer why something is failing/erroring, or answer "why did we choose X", "have we seen this bug/error before", or "what's the plan for Y" — **before deriving from scratch**, run `shed vault-recall --query "<keywords>"` from the project's repo. It prints the note hooks that match (or says the project has no vault notes). If a hook matches, `shed vault-open --slug <slug>` that one note first — it may already hold the root cause, resolution, or rationale. If nothing matches, proceed normally. The `obsidian-recall` skill has the full protocol; it also runs on explicit `/obsidian-recall`.
```

The directive names no path on purpose — the shed finds the vault — so the same text is correct on every
machine. **If an older Vault Recall block is already present** (it names a hub path such as
`~/Obsidian/Claude/Projects/<project>/…`, or a command other than `shed vault-recall`), replace it with this
one. `shed vault-status` reports a block that still names the retired command.

---

## Output Locations — what goes where (read before wiring the project)

Graphify produces two kinds of output. They live in **different places on purpose** — do not try to move
everything into Obsidian.

| What | Purpose | Lives in |
|------|---------|----------|
| `graph.json` | Source of truth that `graphify query` reads | **Repo root** `graphify-out/` |
| `cache/`, dated run folders, `memory/` | Incremental-rebuild state (lets the hook skip re-scanning unchanged files) | **Repo root** `graphify-out/` |
| `manifest.json`, `cost.json` | Engine bookkeeping | **Repo root** `graphify-out/` |
| `GRAPH_REPORT.md`, `graph.html` | Human-readable report + interactive viz | Repo root (optionally copied to vault — see below) |
| `graphify-auto/` (one `.md` per code entity) | Browsable graph nodes for Obsidian | **`<VAULT>/graphify-auto/`** |

> [!warning] Do not move `graphify-out/` into the vault
> `graphify query` resolves `graph.json` relative to the repo root, and the hook writes incremental cache there.
> Only `graphify-auto/` (the `.md` export) belongs in Obsidian.

## Step 3 — Gitignore the engine folder + tune the corpus

`graphify-out/` is a regenerated build artifact — keep it out of git, but do **not** move it:

> **macOS / Linux**
```bash
cd <REPO>
grep -qxF 'graphify-out/' .gitignore 2>/dev/null || { echo '' >> .gitignore; echo 'graphify-out/' >> .gitignore; }
```

> **Windows (PowerShell)**
```powershell
if (-not (Select-String -Path .gitignore -Pattern 'graphify-out/' -Quiet 2>$null)) { Add-Content .gitignore "`ngraphify-out/" }
```

Then create a **`.graphifyignore`** at the repo root, **before the first build (Step 5)**, so the graph indexes
signal, not noise. Exclude generated, vendored, and bundled-asset files; **inspect the repo and adjust** — this
is per-project tuning:

```
# .graphifyignore
node_modules/
dist/
build/
public/            # large bundled / single-page UI assets
*.log
graphify-out/
# also list any generated source (e.g. a file written by a codegen/prestart step)
```

Without it, big UI bundles, build output, and downloaded assets dilute community detection and bloat the graph.

## Step 4 — Create the vault hub + folders

```bash
shed vault-init --project <PROJECT> --repo <REPO>
```

On a machine with no vault yet (Step 0, item 3) add `--create-vault`: it first creates `<VAULT-ROOT>/Projects/`
and a starting `Home.md`. Without that flag the tool refuses when there is no vault, so a mistyped path never
creates a second one.

This creates `<VAULT>/` with the seven type folders (`specs` `decisions` `knowledge` `reference` `plans`
`investigations` `preferences`) and the hub `<VAULT>/<PROJECT>.md` from the **Project Hub** template in
`FORMAT.md` — including the `### Preferences` subsection with its `_None yet._` line — stamped with the current
`format_version` and `setup_version` from [[VERSIONS]] (`setup_version` records which setup procedure wired the
project, so a stale value later flags a re-wire). Same command on every OS.

It **never overwrites an existing hub** — on an already-wired project it stops with an error, which is what you
want. Pass `--summary "<one paragraph>"` and `--stack "<tech · tech>"` if you already know them; otherwise the
hub keeps two placeholders that Step 8 fills.

There is no project list to maintain by hand: `shed vault-projects` lists every project in the vault.

## Step 5 — Build the graph

From the repo root:

```bash
cd <REPO>
/graphify
```

This runs detection → AST extraction (free, code) + semantic extraction (LLM subagents, docs) → clustering →
outputs in `graphify-out/` (`graph.json`, `GRAPH_REPORT.md`, `graph.html`).

> [!note] Use the active agent's subagents, not Gemini
> If `GEMINI_API_KEY`/`GOOGLE_API_KEY` is set graphify routes semantic extraction through Gemini. Unset it to
> use Claude Code or Codex subagents instead. The code (AST) pass is always local and 0-token regardless.

## Step 6 — Export to the vault + install & patch the hook

```bash
graphify export obsidian --dir <VAULT>/graphify-auto/
graphify hook install
shed vault-hook --repo <REPO>
```

`graphify hook install` installs **two** hooks: **post-commit** (rebuild on every commit) and **post-checkout**
(rebuild on branch switch) — both 0-token AST rebuilds. **But the stock hooks only rebuild `graph.json` — they do
not re-export to Obsidian.** `shed vault-hook` adds that export to the post-commit hook: it finds the hook
file that carries graphify's block (git's hooks path, `.git/hooks/`, or `.husky/`), inserts the export right
after the `_rebuild_code(...)` call with this machine's resolved vault path, and is idempotent — re-running it
reports the export as already wired, and if the vault has moved it re-points the path. (Neither hook fires on
`git pull` — see *Daily use*.)

Hooks are never version-controlled, so the export is lost on a fresh clone or whenever graphify reinstalls its
hook. `shed vault-status` reports *"post-commit hook does not export to the vault"* when that happens; the repair
is `graphify hook install` (if the hook itself is gone) then `shed vault-hook`.

> [!warning] Husky / a custom `core.hooksPath` (common on JS/TS repos)
> If the repo uses **Husky** (or otherwise sets `git config core.hooksPath`), git does **not** read
> `.git/hooks/` — hooks live in the pointed-at dir (Husky v9 → `.husky/`, shims in `.husky/_`). Consequences:
>
> 1. **`graphify hook install` may error** with *"hooks path from core.hooksPath looks like a Windows path"* —
>    recent graphify rejects a Windows-style `core.hooksPath`. This does **not** mean the hook is missing; check:
>    ```bash
>    git config --get core.hooksPath                 # e.g. .husky/_  → Husky is active
>    grep -l 'graphify-hook-start' .husky/post-commit .git/hooks/post-commit 2>/dev/null
>    ```
>    - If a file already contains `graphify-hook-start`, the hook is installed — skip `graphify hook install`
>      and just run `shed vault-hook`, which patches whichever file carries that marker.
>    - If not, install into the Husky dir manually: create `.husky/post-commit` and `.husky/post-checkout` with
>      graphify's rebuild block (copy from another wired repo, or run `graphify hook install` from a shell where
>      `core.hooksPath` is temporarily unset, then move the generated files into `.husky/`). **Do not** just
>      `git config --unset core.hooksPath` — that silently disables Husky's own hooks (lint-staged, commit-msg).
> 2. Graphify's block **coexists** with Husky's — append it as an extra hook file; don't overwrite
>    `.husky/pre-commit` (lint-staged).
>
> `.husky/` is usually gitignored and hooks are never version-controlled anyway, so re-apply after a fresh clone.

**Manual fallback — what `shed vault-hook` inserts.** If it stops with *"no `_rebuild_code(...)` call to
hook into"*, graphify has changed its hook layout and you patch by hand. Edit the post-commit hook —
`<REPO>/.git/hooks/post-commit`, **or `<REPO>/.husky/post-commit` if the repo uses Husky** (whichever file
actually contains the `graphify-hook-start` marker). Find the embedded `_src` Python block, locate the rebuild
call, and insert the export immediately after it. The block sits inside a shell `"…"` string, so use single
quotes only (the block is marked `text`, not `python`, so that no formatter rewrites its quotes or indent):

```text
    _rebuild_code(_root, changed_paths=changed, force=_force)

    # Export updated graph to Obsidian vault.
    # Hardcode the DISCOVERED absolute vault path for THIS machine here (the <VAULT>/graphify-auto/ you
    # resolved in Step 0) — the hook runs detached and under GUI git clients, so it can't discover or read
    # env vars at run time. expanduser('~') resolves to the user home on every OS, so pick the expanduser
    # form whose tail matches where the vault actually lives:
    import subprocess as _sp
    _obsidian_dir = os.path.expanduser('~/Obsidian/Claude/Projects/<PROJECT>/graphify-auto/')      # macOS default
    # e.g. a Windows box with the vault on the Desktop:
    # _obsidian_dir = os.path.expanduser('~/Desktop/Claude/Projects/<PROJECT>/graphify-auto/')
    _r = _sp.run(
        [sys.executable, '-m', 'graphify', 'export', 'obsidian', '--dir', _obsidian_dir],
        cwd=str(_root), capture_output=True, text=True
    )
    if _r.returncode == 0:
        print(f'[graphify hook] Obsidian vault updated → {_obsidian_dir}')
    else:
        print(f'[graphify hook] Obsidian export warning: {_r.stderr.strip()}')
```

The export runs in the hook's detached background process, so commits still return immediately. Log:
`~/.cache/graphify-rebuild.log`.

> [!tip] Optional — also surface `GRAPH_REPORT.md` inside Obsidian
> The report (god nodes, surprising connections, suggested questions) reads well in Obsidian. To keep a copy in
> the vault on every commit, add this right after the Obsidian export block (use the RESOLVED absolute path):
> ```python
>     import shutil as _sh
>     _sh.copy(str(_root / 'graphify-out' / 'GRAPH_REPORT.md'),
>              os.path.expanduser('~/Obsidian/Claude/Projects/<PROJECT>/graphify-auto/GRAPH_REPORT.md'))
> ```

## Step 7 — Add the hook gotcha note

`shed vault-init` (Step 4) already wrote the hub's `### Graph (graphify-auto/)` section. Add the one knowledge note
every wired project carries, so a future agent knows how the graph stays fresh:

```bash
shed vault-add --type knowledge --slug git-hook-graphify --tag gotcha --tag tooling \
  --hook 'post-commit/checkout hook keeps the graph fresh; git pull needs graphify update; re-wire after a fresh clone' \
  --body "$(cat <<'EOF'
<the note body>
EOF
)"
```

The body records: the post-commit/post-checkout hook keeps the graph + vault fresh on every commit (0-token AST
rebuild + Obsidian export); a `git pull` is **not** a commit, so run `graphify update .` to resync after
pulling; and after a fresh clone (hooks aren't version-controlled) re-register with `graphify hook install`
then `shed vault-hook`.

`shed vault-add` stamps the frontmatter and adds the note's router line to the hub. The body is passed as
`--body` text; on PowerShell (no heredoc), or whenever a file is easier, put the body in a file and pass
`--body-file <file>` instead.

## Step 8 — Populate the vault from the codebase (the initial scan)

Read the codebase and fill the vault with what can be **derived from the code**. This is the one-time initial
population. (Capturing knowledge from a *work session* later is `/obsidian-audit` — a different job; don't
conflate them.)

**Re-scan mode:** if the project is already wired and you were asked only to refresh the derived notes after
the codebase changed a lot, skip Steps 1–7 and run just this step.

**First read** `<SHED>/docs/vault/FORMAT.md` for the note types, the rules (atomic, high-signal hooks, topic
grouping) and note structure. You do not need the version numbers — `shed vault-add` stamps them.

### What to scan

Read in this order:
1. Entry point(s) — `server.js`, `index.js`, `main.py`, `app.py`, or equivalent
2. Route / controller files
3. Service / domain logic files
4. Models and schemas
5. Utilities and middleware
6. Config, constants, and environment variable references (`.env.example`, `CLAUDE.md`)

Use `graphify query "<question>"` to locate files quickly — the graph is already built (Step 5).

### What to fill

| Target | Fill with |
|--------|-----------|
| `specs/` | How the main flow works as built — entry points, key pipelines, data flow. One note per major feature or flow. |
| `knowledge/` | API quirks, non-obvious patterns, gotchas visible in the code. Only if genuinely surprising — not obvious from reading the file. |
| `reference/` | External endpoints, base URLs, third-party service names, env var names for credentials. |
| Hub `<One-paragraph summary.>` | What the system does, derived from the entry point and services. |
| Hub `**Stack:**` | The actual stack found in `package.json`, `requirements.txt`, imports, or equivalent. |
| Hub `## Key Paths` table | Entry point, key services, key models — with their real file paths. |

**Cannot derive from code — skip entirely:** `decisions/` (the "why" behind a choice isn't in code — ask the
human later), `plans/` (future intent — only the human knows), `preferences/` (a convention is a rule the
human sets — a pattern visible in code isn't one — and conventions already in the repo's `CLAUDE.md`/`AGENTS.md`
are loaded from there, not mirrored), `graphify-auto/` (machine-generated).

### Anti-hallucination rules (hard)

- Only write what you actually read in the files — no filling gaps, no "probably", no "likely"
- No reconstructed reasoning — if you see a decision in code but not the reason, don't invent a rationale
- No inferred API behavior — only what was directly observed
- No vague notes — skip anything that doesn't pass the three-test bar
- When uncertain, omit — a missing note is recoverable, a wrong note misleads every future agent

### Three-test bar

A note must pass ALL three before being written:
1. Read from actual files in this scan — not assumed or inferred
2. Would cost real effort to re-derive
3. A future agent would actually need it

### Note format

Each note is a slug (2–4 kebab-case words), a title, a **hook** — one line, under ~30 words, stating what the
note answers — and a body holding one concept. You write only those; the tool writes the rest:

```bash
shed vault-add --type <type> --slug <slug> --hook '<what the note answers>' --title '<Title>' \
  --body "$(cat <<'EOF'
<The knowledge — concise. One concept.>
EOF
)"
```

`<type>` is `specs`, `knowledge` or `reference` here (`knowledge` also needs `--tag gotcha|pattern|api-quirk`).
The tool creates `<VAULT>/<type>/<slug>.md` with its frontmatter (tag, project, date, current `format_version`),
`# Title` and `See also: [[<PROJECT>]]`, and adds `- [[slug]] — hook` under the matching hub subsection.

If one area grows past ~5 related notes, group it under `specs/<topic>/` with an index note (FORMAT.md →
*Topic Grouping*; `decisions/` and `plans/` may nest the same way): add `<topic>-00-index` first with
`--topic <topic>`, then each part with the same `--topic`; parts are routed from the index, so the hub carries
one line for the whole topic.

### Confirm before saving

Before writing any file, present the full proposed list to the user:
- Each candidate note: slug, type folder, one-line summary of what it captures
- The proposed hub fills: exact text for summary, stack, Key Paths
- Anything deliberately skipped, and why

**Wait for explicit user approval before creating or editing any file.** (`shed vault-add … --dry-run` previews a
note without writing it.)

After approval: write each note with `shed vault-add`, then fill the hub's summary paragraph, `**Stack:**` line and
`## Key Paths` table by editing `<VAULT>/<PROJECT>.md` directly — replacing the two placeholders Step 4 left.

## Step 9 — Verify

```bash
shed vault-status --project <PROJECT>   # wiring: versions, graph built, hook exports, export fresh — expect no "!" lines
shed vault-check --project <PROJECT>    # notes: frontmatter, links, hub routing, placeholders — expect 0 errors
```

Then prove the hook end to end — make a trivial commit and read the rebuild log (the hook runs in the
background; give it a few seconds):

> **macOS / Linux**
```bash
tail ~/.cache/graphify-rebuild.log
```

> **Windows (PowerShell)**
```powershell
Get-Content "$HOME\.cache\graphify-rebuild.log" -Tail 10
```

Expect both lines in the log:
```
[graphify hook] N file(s) changed - rebuilding graph...
[graphify hook] Obsidian vault updated -> <VAULT>/graphify-auto/
```

> [!warning] If the log is empty or shows no "Obsidian vault updated" line
> 1. `shed vault-status --project <PROJECT>` — it names the cause: no hook, a hook that does not export, or an export
>    pointing at another vault. `shed vault-hook --repo <REPO>` fixes the last two.
> 2. Check the hook is executable: `ls -l <REPO>/.git/hooks/post-commit` — should show `-rwxr-xr-x`.
> 3. Check graphify is on PATH inside the hook's environment: `which graphify`.
> 4. Manual fallback: `cd <REPO> && graphify update . && graphify export obsidian --dir "<VAULT>/graphify-auto/"`.

Then report back to the user: anything the *Bootstrap* installed or created on this machine (and the
in-app click left for them, if the vault was created or the app installed), each note created (path +
one-line hook), hub fields filled, and anything skipped.

---

## Daily use after setup

- **Code-structure questions** ("what calls X?", "trace flow through Y"): `graphify query "<question>"` — never read `graphify-auto/` notes by hand.
- **Human WHY/decisions/plans**: `shed vault-recall --query "<keywords>"` → `shed vault-open --slug <slug>` (ranked hooks → one note); capture with `/obsidian-audit`, full recall protocol in `/obsidian-recall`.
- **Is the setup healthy?** `shed vault-status` (versions, hooks, graph export, linked skills) and `shed vault-check` (notes: frontmatter, links, hub routing). Both are read-only.
- **After `git pull` (teammate's changes):** run `graphify update .` (0 tokens, AST-only) to resync the graph. The hook only fires on commit/checkout — a fast-forward pull updates code but not the graph, so it (and its vault export) stay behind until your next commit or a manual `update`.
- **After editing docs (`.md`):** run `/graphify` again (code is automatic; doc concepts aren't).
- **Never** edit `graphify-auto/` manually — it's overwritten every commit. Annotate only inside `<!-- @user -->…<!-- /@user -->` sentinels.
- **Adding a new note type / folder to the vault format**: invoke the `obsidian-format-update` skill — it lists every standard doc and file that must change, the version-bumping protocol, and what NOT to touch.
- **Bringing existing projects up to date after a format/setup bump**: type **`/obsidian-migrate-projects`** — it scans every project hub, skips those already current, and applies hub-only bumps for MINOR changes vs full note migration for MAJOR changes, updating both `format_version` + `setup_version` in one pass.
- **Checking whether a project's notes are still true**: type **`/obsidian-maintenance`** in the repo (weekly/monthly) — it re-checks `specs`/`reference`/`knowledge` notes against the current code (graph-first via graphify, source-confirmed) and proposes fixes for anything that has drifted or gone obsolete.

---

## Moving a machine off `ovault` (setups before 2.0.0)

Before 2.0.0 the tooling lived inside the vault: the `ovault` command (`<VAULT-ROOT>/tools/ovault/`), the six
skills copied out of `<VAULT-ROOT>/Templates/skills/`, and these docs at the vault's root. All of it now ships
with tool-shed. On a machine that was set up the old way, do this once, in order:

1. **Update the shed.** In the tool-shed folder: `git pull`, then `uv run shed update`. `shed vault-projects`
   must now print the vault's path; if the vault is not at `~/Obsidian/Claude`, record it first (Step 0, item 2).
2. **Compare once, while both tools exist** (optional, read-only): `shed vault-check --all` and
   `ovault check --all` should report the same findings.
3. **Replace the copied skills with links.** `shed update` reports the six `obsidian-*` skills as `conflict`,
   because the copies `ovault skills sync` made are real folders. Move those six folders out of
   `~/.claude/skills/` (and out of `~/.agents/skills/` for Codex), then run `shed skills link` (and
   `shed skills link ~/.agents/skills`).
4. **Replace the Vault Recall directive** in each global instruction file with the Step 2 text. The old block
   tells the agent to run `ovault recall`.
5. **Remove the old command:** `uv tool uninstall ovault`.
6. **Re-stamp the hubs:** `shed vault-bump --all`, then `shed vault-status --all` — expect no `!` lines.
7. **Clear the tooling out of the vault folder** once nothing reads it: `FORMAT.md`, `VERSIONS.md`, `README.md`,
   `versions/`, `Templates/` and `tools/` at the vault's root. Keep `Projects/`, `Home.md` and `.obsidian/`, and
   replace the old `Home.md` with `<SHED>/docs/vault/Home.md` (or fix its links by hand).

Commit hooks that `ovault hook install` wrote keep working as they are: the hook calls graphify with the
vault's path and never called `ovault`. Only if the vault folder moves, run `shed vault-hook --repo <REPO>` in
each wired repo to re-point the export.
