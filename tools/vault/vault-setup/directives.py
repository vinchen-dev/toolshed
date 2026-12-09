"""The two global directives (Knowledge Graph, Vault Recall) in each agent's instruction file.

The text comes from the runbook's Step 2, so there is one copy of it. A missing directive is appended, a Vault
Recall that still names the retired command is replaced in place, and every other line stays as it was."""

from __future__ import annotations

import os
import re
from pathlib import Path
from types import ModuleType

from .pieces import Piece

_STEP_2 = re.compile(r"^## Step 2\b.*?(?=^## |\Z)", re.M | re.S)
_FENCE = re.compile(r"^```markdown\n(.*?)\n```", re.M | re.S)


def directive_blocks(runbook: str, headings: tuple[str, ...]) -> dict[str, str]:
    """Heading -> directive text, for the fenced markdown blocks under the runbook's Step 2."""
    step = _STEP_2.search(runbook)
    found: dict[str, str] = {}
    for block in _FENCE.findall(step.group(0) if step else ""):
        first = block.splitlines()[0] if block else ""
        for heading in headings:
            if re.match(rf"#\s+{heading}\b", first):
                found[heading] = block.rstrip("\n")
    return found


def merge(text: str, blocks: dict[str, str], doctor: ModuleType) -> tuple[str, list[str], list[str]]:
    """(new text, headings added, headings replaced); only a Vault Recall naming `ovault` is replaced."""
    added: list[str] = []
    replaced: list[str] = []
    for heading in doctor.DIRECTIVES:
        span = doctor.section_span(text, heading)
        if span is None:
            base = text if not text or text.endswith("\n\n") else text.rstrip("\n") + "\n\n"
            text = base + blocks[heading] + "\n"
            added.append(heading)
        elif heading == "Vault Recall" and doctor.RETIRED.search(text[span[0] : span[2]]):
            tail = "\n\n" if span[2] < len(text) else "\n"
            text = text[: span[0]] + blocks[heading] + tail + text[span[2] :]
            replaced.append(heading)
    return text, added, replaced


def _summary(added: list[str], replaced: list[str], dry_run: bool) -> str:
    add, replace = ("would add", "would replace") if dry_run else ("added", "replaced")
    parts = [f"{add} {' and '.join(added)}"] if added else []
    parts += [f"{replace} {' and '.join(replaced)}"] if replaced else []
    return ", ".join(parts)


def _write(path: Path, text: str, previous: str | None) -> None:
    """Write through a temp file, keeping the previous content beside it as a one-deep backup."""
    if previous is not None:
        path.with_name(path.name + ".bak").write_text(previous, encoding="utf-8")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def directive_pieces(vault: ModuleType, agents: list[str], dry_run: bool) -> list[Piece]:
    doctor, kit = vault.doctor, vault.kit
    runbook = kit.KIT_DIR / kit.RUNBOOK
    blocks = (
        directive_blocks(runbook.read_text(encoding="utf-8"), doctor.DIRECTIVES) if runbook.is_file() else {}
    )
    found: list[Piece] = []
    for agent in agents:
        name = f"directives ({agent})"
        relative = doctor.AGENTS[agent]["instructions"]
        missing = [h for h in doctor.DIRECTIVES if h not in blocks]
        if missing:
            found.append(
                Piece(
                    name,
                    "failed",
                    f"cannot read the {missing[0]} directive from docs/vault/{kit.RUNBOOK} (Step 2)",
                )
            )
            continue
        path = doctor.home() / relative
        try:
            previous = path.read_text(encoding="utf-8") if path.is_file() else None
            text, added, replaced = merge(previous or "", blocks, doctor)
            if not added and not replaced:
                found.append(Piece(name, "already", f"both directives present in ~/{relative}"))
                continue
            if not dry_run:
                _write(path, text, previous)
        except OSError as exc:
            found.append(Piece(name, "failed", f"~/{relative}: {exc.strerror or exc}"))
            continue
        found.append(
            Piece(
                name, "would" if dry_run else "done", f"{_summary(added, replaced, dry_run)} in ~/{relative}"
            )
        )
    return found
