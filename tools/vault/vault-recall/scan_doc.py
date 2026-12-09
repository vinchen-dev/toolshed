"""The scan document's format: its template, reading its Map, Skipped and Findings, and rewriting it.

The agent writes Overview, Map, Skipped and Findings; a rewrite changes only the frontmatter, the checkboxes
and the sections the tool owns.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import frontmatter
from .model import SLUG, TYPES

MAX_CHUNKS = 3

_SECTION = re.compile(r"^##\s+(.+?)\s*$")
_HEADING = re.compile(r"^(#{3,6})\s+(.+?)\s*$")
_CHECK = re.compile(r"^(\s*-\s+\[)([ xX])(\]\s+)(\S+)(.*)$")
_TICKS = re.compile(r"`([^`]+)`")
_PATHS_ONLY = re.compile(r"^(?:[\s,]*`[^`]+`)+[\s,]*$")
_DASHES = chr(0x2014) + chr(0x2013) + "-"  # em dash, en dash and hyphen: what people type between parts
_SKIP = re.compile(r"^\s*-\s+(?P<paths>(?:`[^`]+`[\s,]*)+)(?:[" + _DASHES + r"]\s*(?P<reason>.*))?$")
_PATHS_AFTER = " · "  # the middle dot that separates a unit's hook from its paths
COMPLETE_LINE = "- Complete: {}"  # written into Coverage by each check, with "yes" or "no"

TEMPLATE = """---
project: {project}
repo: {repo}
commit: {commit}
started: {started}
checked: {checked}
---

# Scan: {project}

Working document of the codebase scan (setup runbook, Step 8). Read it first and continue from the first \
unchecked unit; `shed vault-scan` checks it against the code and rewrites Inventory and Coverage.

## Overview

<!-- What the whole codebase is and does. Write this before the Map. -->

## Map

<!-- "### <chunk> — what it is" for 1-3 chunks, then ####, ##### and ###### for the smaller chunks.
A unit line: - [ ] <chunk>-NN-<unit> — <hook of its note> · `path/file.py` `path/folder/` -->

## Skipped

<!-- A line per file or folder that gets no note: - `path` — why -->

## Findings

<!-- A line per note to write outside the Map: - [ ] knowledge/<slug> — <hook> -->

## Inventory

## Coverage
"""


@dataclass
class Unit:
    slug: str
    hook: str
    paths: list[str]
    chunk: str
    section: str | None  # the deepest smaller-chunk heading above it, as the index note names it
    line: int


@dataclass
class Finding:
    type: str
    slug: str
    line: int


@dataclass
class Doc:
    lines: list[str]
    meta: dict[str, object]
    sections: dict[str, tuple[int, int]]  # name -> (heading line, one past its last line)
    chunks: list[str] = field(default_factory=list)
    units: list[Unit] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    overview: bool = False  # the Overview holds text beyond the template's comment


def _content(lines: list[str], start: int, end: int) -> list[tuple[int, str]]:
    """(index, line) for the lines of a section outside HTML comments."""
    kept: list[tuple[int, str]] = []
    hidden = False
    for i in range(start, end):
        line = lines[i]
        if hidden or line.lstrip().startswith("<!--"):
            hidden = "-->" not in line
            continue
        kept.append((i, line))
    return kept


def _unit_parts(rest: str) -> tuple[str, list[str]]:
    at = rest.rfind(_PATHS_AFTER)
    tail = rest[at + len(_PATHS_AFTER) :]
    if at >= 0 and _PATHS_ONLY.match(tail):
        hook, paths = rest[:at], _TICKS.findall(tail)
    else:
        hook, paths = rest, []
    return hook.strip().lstrip(_DASHES).strip(), paths


def _parse_map(doc: Doc, start: int, end: int) -> None:
    chunk: str | None = None
    stack: list[tuple[int, str]] = []  # (level, text) of the smaller-chunk headings above the line
    seen: set[str] = set()
    for i, line in _content(doc.lines, start, end):
        heading = _HEADING.match(line)
        if heading:
            level, text = len(heading.group(1)), heading.group(2)
            if level == 3:
                name = text.split()[0]
                chunk, stack = name, []
                doc.chunks.append(name)
                if not SLUG.match(name):
                    doc.problems.append(f"chunk `{name}`: its first word names a topic folder, so kebab-case")
            else:
                stack = [(lvl, txt) for lvl, txt in stack if lvl < level] + [(level, text)]
            continue
        found = _CHECK.match(line)
        if not found:
            continue
        slug = found.group(4)
        hook, paths = _unit_parts(found.group(5))
        if chunk is None:
            doc.problems.append(f"unit `{slug}` sits outside a chunk (a `###` heading)")
            continue
        if not SLUG.match(slug):
            doc.problems.append(f"unit `{slug}`: a note slug is kebab-case")
        if slug in seen:
            doc.problems.append(f"unit `{slug}` is listed twice")
        if not paths:
            doc.problems.append(f"unit `{slug}` lists no files (end its line with{_PATHS_AFTER}`path`)")
        seen.add(slug)
        doc.units.append(Unit(slug, hook, paths, chunk, stack[-1][1] if stack else None, i))
    if len(doc.chunks) > MAX_CHUNKS:
        doc.problems.append(f"{len(doc.chunks)} top-level chunks; slice the repo into 1-{MAX_CHUNKS} first")


def _parse_skipped(doc: Doc, start: int, end: int) -> None:
    for _, line in _content(doc.lines, start, end):
        found = _SKIP.match(line)
        if found:
            doc.skipped += _TICKS.findall(found.group("paths"))
            if not (found.group("reason") or "").strip():
                doc.problems.append(f"skipped {found.group('paths').strip()} has no reason")
        elif line.lstrip().startswith("- "):
            doc.problems.append(f"Skipped line `{line.strip()}` names no backticked path")


def _parse_findings(doc: Doc, start: int, end: int) -> None:
    for i, line in _content(doc.lines, start, end):
        found = _CHECK.match(line)
        if not found or "/" not in found.group(4):
            continue
        kind, _, slug = found.group(4).partition("/")
        if kind in TYPES and SLUG.match(slug):
            doc.findings.append(Finding(kind, slug, i))
        else:
            doc.problems.append(
                f"finding `{found.group(4)}` is not <type>/<slug> (types: {', '.join(TYPES)})"
            )


def parse(text: str) -> Doc:
    lines = text.splitlines()
    fm_lines, _ = frontmatter.split_frontmatter(text)
    body = len(fm_lines) + 2 if fm_lines is not None else 0
    heads = [(i, m.group(1)) for i in range(body, len(lines)) if (m := _SECTION.match(lines[i]))]
    sections = {
        name: (at, heads[n + 1][0] if n + 1 < len(heads) else len(lines))
        for n, (at, name) in enumerate(heads)
    }
    doc = Doc(lines, frontmatter.parse_frontmatter(fm_lines) or {}, sections)
    readers = {"Overview": None, "Map": _parse_map, "Skipped": _parse_skipped, "Findings": _parse_findings}
    for name, reader in readers.items():
        if name not in sections:
            doc.problems.append(f"the document has no `## {name}` section")
        elif reader is not None:
            reader(doc, sections[name][0] + 1, sections[name][1])
    if "Overview" in sections:
        start, end = sections["Overview"]
        doc.overview = any(line.strip() for _, line in _content(lines, start + 1, end))
    return doc


def recorded_complete(doc: Doc) -> bool:
    """Whether the Coverage section the last check wrote says the scan is complete."""
    start, end = doc.sections.get("Coverage", (0, 0))
    return any(line.strip() == COMPLETE_LINE.format("yes") for line in doc.lines[start:end])


def rewrite(doc: Doc, done: set[int], owned: dict[str, list[str]], meta: dict[str, str]) -> str:
    """The document with checkboxes set from `done` (line indexes), `owned` sections replaced, `meta` set."""
    lines = list(doc.lines)
    for i in [u.line for u in doc.units] + [f.line for f in doc.findings]:
        found = _CHECK.match(lines[i])
        if found:
            mark = "x" if i in done else " "
            lines[i] = found.group(1) + mark + found.group(3) + found.group(4) + found.group(5)
    placed = sorted(((doc.sections[name], name) for name in owned if name in doc.sections), reverse=True)
    for (start, end), name in placed:
        lines[start + 1 : end] = ["", *owned[name], ""]
    for name in owned:
        if name not in doc.sections:
            while lines and not lines[-1].strip():
                lines.pop()
            lines += ["", f"## {name}", "", *owned[name]]
    while lines and not lines[-1].strip():
        lines.pop()
    return frontmatter.set_frontmatter("\n".join(lines) + "\n", meta)
