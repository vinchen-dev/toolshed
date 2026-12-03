"""Shared by every vault tool's tests: a throwaway vault and a throwaway docs folder under tmp_path.

Nothing here reads the real vault, the real home folder or the docs shipped in the shed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import pytest

from shed import sh
from shed.registry import load_tool_module

HUB = """---
tags:
  - project
project: demo
status: active
repo: {repo}
format_version: "2.6.0"
setup_version: "1.11.0"
---

# demo

A demo project.

**Stack:** Python

## Notes

### Specs (`specs/`)
- [[deposit-pipeline]] — how deposits are polled, encrypted and posted
- [[audit-00-index]] — audit report: sections, risk floor and modes

### Decisions (`decisions/`)
- [[dropped-scrapling]] — why the Scrapling backend was dropped

### Knowledge (`knowledge/`)
- [[otp-ttl-split]] — forwarded OTPs persist, UI OTPs expire through a TTL index

### Plans (`plans/`)
- [[stale-grid-requery]] — plan to requery a stale grid

### Investigations (`investigations/`)
- [[late-deposit]] — deposit saved six minutes late (open)

### Preferences (`preferences/`)
_None yet._

### Graph (`graphify-auto/`)
<!-- @generated — rebuilt by graphify post-commit hook -->
Auto-generated code graph.
<!-- /@generated -->

## Key Paths

| Path | Purpose |
|------|---------|
| `src/` | code |
"""

INDEX_BODY = """Overview of the audit report.

## Parts
- [[audit-01-risk]] — RISK line: LOW / MEDIUM / HIGH and its floor
- [[audit-02-action]] — Action line rules

| # | Section | Rules |
|---|---------|-------|
| 3 | Tamper | [[audit-03-tamper]] |
"""

INVESTIGATION_BODY = """## Symptom
Deposit saved late.

## Context
Prod.

## Ruled out
- Network — logs clean

## Root cause
Unknown yet.

## Resolution
Pending.
"""

FORMAT = """---
tags:
  - meta
format_version: "2.6.0"
updated: 2026-08-02
---

# Project Format — v2.6.0

| Folder | Holds | Tag | Ask |
|--------|-------|-----|-----|
| `specs/` | behavior as built | `spec` | "How does X work?" |
| `decisions/` | rulings | `decision` | "Why?" |
| `knowledge/` | lessons | `gotcha` `pattern` `api-quirk` `bug` | "What's the trap?" |
| `reference/` | lookup facts | `reference` | "What's the URL?" |
| `plans/` | plans | `plan` | "What's the plan?" |
| `investigations/` | issue trails | `investigation` | "Seen before?" |
| `preferences/` | repo conventions | `preference` | "Where does X go?" |
"""

VERSIONS = """# Vault Document Versions

| Document | Version | Updated | Purpose |
|----------|---------|---------|---------|
| [[FORMAT]] | 2.6.0 | 2026-08-02 | structure |
| [[graphify-obsidian-setup]] | 1.11.0 | 2026-11-19 | setup |
"""

STOCK_HOOK = """#!/bin/sh
# graphify-hook-start
"$GRAPHIFY_PYTHON" -c "import os, subprocess, sys
_src = '''
try:
    _root = Path('.')
    _rebuild_code(_root, changed_paths=changed, force=_force)
except Exception as exc:
    print(f'[graphify hook] Rebuild failed: {exc}')
'''
"
# graphify-hook-end
"""
COMMITTED_AT = 1_800_000_000  # the time `Vault.commit` gives its commit, so export ages are exact

TODAY = "2026-07-15"  # what the write side takes as today's date in every test
TYPE_FOLDERS = ("specs", "decisions", "knowledge", "reference", "plans", "investigations", "preferences")


def note(tag: str, title: str, body: str = "Body text.", extra: str = "", see: str = "[[demo]]") -> str:
    return (
        f"---\ntags:\n  - {tag}\nproject: demo\ndate: 2026-07-01\n{extra}"
        f'format_version: "2.6.0"\n---\n\n# {title}\n\nSee also: {see}\n\n{body}\n'
    )


NOTES = {
    "specs/deposit-pipeline.md": note("spec", "Deposit pipeline"),
    "specs/audit-report/audit-00-index.md": note("spec", "Audit report index", INDEX_BODY),
    "specs/audit-report/audit-01-risk.md": note("spec", "Risk", see="[[demo]] · [[audit-00-index]]"),
    "specs/audit-report/audit-02-action.md": note("spec", "Action", see="[[audit-00-index]]"),
    "specs/audit-report/audit-03-tamper.md": note("spec", "Tamper", see="[[audit-00-index]]"),
    "decisions/dropped-scrapling.md": note("decision", "Dropped Scrapling"),
    "knowledge/otp-ttl-split.md": note("gotcha", "OTP TTL split", "See [[deposit-pipeline]]."),
    "plans/stale-grid-requery.md": note("plan", "Stale grid requery", extra="status: active\ncompleted:\n"),
    "investigations/late-deposit.md": note(
        "investigation", "Deposit saved late", INVESTIGATION_BODY, extra="status: open\nresolved:\n"
    ),
}


def build_vault(root: Path, repo: Path) -> Path:
    """One project, `demo`: a hub, nine notes (three behind an index note) and a generated graph node."""
    project = root / "Projects" / "demo"
    for kind in TYPE_FOLDERS:
        (project / kind).mkdir(parents=True)
    (project / "demo.md").write_text(HUB.format(repo=repo), encoding="utf-8")
    for rel, text in NOTES.items():
        path = project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (project / "graphify-auto").mkdir()
    (project / "graphify-auto" / "createDeposit.md").write_text("# createDeposit\n", encoding="utf-8")
    return root


KNOWLEDGE_GRAPH = "# Knowledge Graph (graph-first)\nConsult the graph first."
VAULT_RECALL = '# Vault Recall (obsidian-recall)\nRun `shed vault-recall --query "<keywords>"` first.'
RUNBOOK_STEP_2 = (
    "## Step 2 — Ensure the global directives are present\n\n"
    f"```markdown\n{KNOWLEDGE_GRAPH}\n```\n\n```markdown\n{VAULT_RECALL}\n```\n\n## Step 3 — Next\n"
)
SKILL = "---\nname: {name}\ndescription: Use when testing.\n---\n\n# {name}\n"


def build_skills(skills: Path) -> Path:
    """Two vault skills and one of another group, as the shed lays them out."""
    for group, name in (
        ("core/vault", "obsidian-audit"),
        ("core/vault", "obsidian-recall"),
        ("core", "agent-status"),
    ):
        (skills / group / name).mkdir(parents=True)
        (skills / group / name / "SKILL.md").write_text(SKILL.format(name=name), encoding="utf-8")
    return skills


def build_kit(kit: Path) -> Path:
    """The standard docs as the shed ships them, cut down to the versions and the type table."""
    (kit / "versions").mkdir(parents=True)
    (kit / "FORMAT.md").write_text(FORMAT, encoding="utf-8")
    (kit / "VERSIONS.md").write_text(VERSIONS, encoding="utf-8")
    (kit / "Home.md").write_text("# Home\n\nThe page a new vault starts with.\n", encoding="utf-8")
    (kit / "graphify-obsidian-setup.md").write_text(
        '---\ndoc_version: "1.11.0"\naligns_with_format: "2.6.0"\n---\n\n# Runbook\n\n' + RUNBOOK_STEP_2,
        encoding="utf-8",
    )
    (kit / "How to Setup.md").write_text('---\nmirrors_setup: "1.11.0"\n---\n\n# How\n', encoding="utf-8")
    (kit / "versions" / "format.md").write_text("# log\n\n### 2.6.0 — 2026-08-02\n- x\n", encoding="utf-8")
    (kit / "versions" / "setup.md").write_text("# log\n\n### 1.11.0 — 2026-11-19\n- x\n", encoding="utf-8")
    return kit


@dataclass
class Vault:
    """A fresh vault at `root` with the project `demo`, whose hub names `repo`.

    `kit` is the docs folder, `skills` the shed's skills folder and `home` an empty home folder.
    """

    tmp: Path
    root: Path
    repo: Path
    kit: Path
    skills: Path
    home: Path
    stock_hook: str = STOCK_HOOK
    committed_at: int = COMMITTED_AT

    @property
    def project(self) -> Path:
        return self.root / "Projects" / "demo"

    def hub(self) -> str:
        return (self.project / "demo.md").read_text(encoding="utf-8")

    def write_note(self, rel: str, text: str) -> Path:
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def edit_hub(self, old: str, new: str) -> None:
        text = self.hub()
        assert old in text, old
        (self.project / "demo.md").write_text(text.replace(old, new), encoding="utf-8")

    @property
    def hook(self) -> Path:
        return self.repo / ".git" / "hooks" / "post-commit"

    @property
    def export(self) -> str:
        return (self.project / "graphify-auto").resolve().as_posix() + "/"

    def wire(self) -> None:
        """Make the project's repo a git repo that holds graphify's stock post-commit hook."""
        sh("git", ["-C", str(self.repo), "init", "-q"])
        self.hook.parent.mkdir(parents=True, exist_ok=True)
        self.hook.write_text(STOCK_HOOK, encoding="utf-8")
        self.hook.chmod(0o755)

    def commit(self) -> None:
        """An empty commit in the repo, dated COMMITTED_AT."""
        when = f"{COMMITTED_AT} +0000"
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        sh(
            "git",
            ["-C", str(self.repo), *identity, "commit", "-q", "--allow-empty", "-m", "x", "--no-verify"],
            env={**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when},
        )

    def exported_at(self, when: float) -> None:
        """Set the time of the project's one exported graph node."""
        os.utime(self.project / "graphify-auto" / "createDeposit.md", (when, when))

    def snapshot(self) -> dict[str, bytes]:
        """Every file under the vault with its bytes, to show that a dry run wrote nothing."""
        return {
            str(p.relative_to(self.root)): p.read_bytes() for p in sorted(self.root.rglob("*")) if p.is_file()
        }

    @staticmethod
    def note(tag: str, title: str, body: str = "Body text.", extra: str = "", see: str = "[[demo]]") -> str:
        return note(tag, title, body, extra, see)


@pytest.fixture
def vault(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Vault:
    library = load_tool_module("vault-recall")
    tmp = tmp_path.resolve()
    repo = tmp / "code" / "demo"
    repo.mkdir(parents=True)
    root = build_vault(tmp / "vault", repo)
    kit = build_kit(tmp / "kit")
    skills = build_skills(tmp / "skills")
    home = tmp / "home"
    home.mkdir()
    monkeypatch.setenv("SHED_VAULT_DIR", str(root))
    monkeypatch.setattr(library.model, "VAULT_ENV", tmp / "vault.env")
    monkeypatch.setattr(library.kit, "KIT_DIR", kit)
    monkeypatch.setattr(library.write, "today", lambda: TODAY)
    monkeypatch.setattr(library.doctor, "skills_dir", lambda: skills)
    monkeypatch.setattr(library.doctor, "home", lambda: home)
    return Vault(tmp, root, repo, kit, skills, home)
