"""Read side of the recall protocol: rank the hub's hooks against a question, then open one note."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import model
from .model import Entry, Hub, Note, VaultError

_WORD = re.compile(r"[a-z0-9]+")
_STOP_WORDS = (
    "a an and are as at be but by did do does for from has have how if in is it its of on or our that the "
    "their this to was we what when where which who why will with"
)
_STOP = frozenset(_STOP_WORDS.split())


@dataclass
class Match:
    project: str
    type: str
    slug: str
    hook: str
    score: int
    path: str
    via: str | None = None


@dataclass
class Recall:
    project: str
    hub: str
    has_hub: bool
    query: str
    total: int
    matches: list[Match] = field(default_factory=list)


@dataclass
class Opened:
    project: str
    type: str
    slug: str
    path: str
    content: str


def routed(root: Path, project: str, hub: Hub | None = None) -> tuple[list[Entry], dict[str, list[Note]]]:
    """Every note the hub routes, in hub order: its own entries, then the parts its index notes list."""
    hub = hub or model.load_hub(root, project)
    by_slug: dict[str, list[Note]] = {}
    for note in model.note_files(root, project):
        by_slug.setdefault(note.slug, []).append(note)
    if hub is None:
        return [], by_slug
    entries: list[Entry] = []
    seen: set[str] = set()
    for entry in hub.entries:
        slug = entry.slug.rsplit("/", 1)[-1]
        if slug not in seen:
            seen.add(slug)
            entries.append(Entry(entry.type, slug, entry.hook, entry.line))
    queue = [e.slug for e in entries if e.slug.endswith(model.INDEX_SUFFIX)]
    visited = set(queue)
    deferred: list[tuple[str, str, str]] = []
    while queue:
        index_slug = queue.pop(0)
        for index in by_slug.get(index_slug, []):
            for slug, hook in model.index_entries(model.read(index.path)):
                targets = by_slug.get(slug)
                if not targets or slug in seen:
                    continue
                if targets[0].topic != index.topic:
                    deferred.append((slug, hook, index_slug))  # a cross-link; its own index routes it better
                    continue
                seen.add(slug)
                entries.append(Entry(targets[0].type, slug, hook, via=index_slug))
                if slug.endswith(model.INDEX_SUFFIX) and slug not in visited:
                    visited.add(slug)
                    queue.append(slug)
    for slug, hook, index_slug in deferred:
        if slug not in seen:
            seen.add(slug)
            entries.append(Entry(by_slug[slug][0].type, slug, hook, via=index_slug))
    return entries, by_slug


def keywords(query: str) -> list[str]:
    found = [w for w in _WORD.findall(query.lower()) if len(w) >= 2 and w not in _STOP]
    return list(dict.fromkeys(found))


def score(entry: Entry, wanted: list[str]) -> tuple[int, int]:
    """(keywords matched, points): 3 points per keyword in the slug, 1 per keyword in the hook only.

    A plural keyword also matches its singular.
    """
    slug, hook = entry.slug.lower(), entry.hook.lower()
    matched = points = 0
    for word in wanted:
        forms = {word, word[:-1]} if len(word) > 4 and word.endswith("s") else {word}
        if any(form in slug for form in forms):
            matched, points = matched + 1, points + 3
        elif any(form in hook for form in forms):
            matched, points = matched + 1, points + 1
    return matched, points


def recall(root: Path, project: str, query: str = "", kind: str | None = None, limit: int = 8) -> Recall:
    hub = model.load_hub(root, project)
    hub_file = model.hub_path(root, project)
    if hub is None:
        return Recall(project, str(hub_file), False, query, 0)
    entries, by_slug = routed(root, project, hub)
    candidates = [e for e in entries if kind is None or (e.type or _folder(by_slug, e.slug)) == kind]
    wanted = keywords(query)
    ranked = [(*(score(e, wanted) if wanted else (0, 0)), n, e) for n, e in enumerate(candidates)]
    if wanted:
        # Keep entries that match nearly as many keywords as the best one; a lone common word is noise.
        best = max((r[0] for r in ranked), default=0)
        ranked = sorted((r for r in ranked if r[0] and r[0] >= best - 1), key=lambda r: (-r[0], -r[1], r[2]))
    if limit > 0:
        ranked = ranked[:limit]
    matches: list[Match] = []
    for _, points, _, entry in ranked:
        notes = by_slug.get(entry.slug, [])
        kind_name = entry.type or _folder(by_slug, entry.slug) or "?"
        path = notes[0].path if notes else model.project_dir(root, project) / kind_name / f"{entry.slug}.md"
        matches.append(Match(project, kind_name, entry.slug, entry.hook, points, str(path), entry.via))
    return Recall(project, str(hub_file), True, query, len(entries), matches)


def _folder(by_slug: dict[str, list[Note]], slug: str) -> str | None:
    notes = by_slug.get(slug)
    return notes[0].type if notes else None


def clean_slug(raw: str) -> str:
    slug = raw.strip().strip("[]").split("|")[0].split("#")[0].strip()
    if slug.endswith(".md"):
        slug = slug[:-3]
    return slug.replace("\\", "/")


def find_note(root: Path, project: str, raw: str) -> Note:
    """The one note a slug names; `type/slug` narrows it when two folders hold the same slug.

    Only the project's own notes are candidates, so path parts in the slug never reach another file.
    """
    wanted = clean_slug(raw)
    if not wanted:
        raise VaultError("no note slug given")
    folder, _, slug = wanted.rpartition("/")
    if model.GENERATED in wanted.split("/"):
        raise VaultError(
            "graphify-auto/ holds generated graph nodes; use `graphify query` for code structure"
        )
    notes = model.note_files(root, project)
    found = [n for n in notes if n.slug == slug and (not folder or "/".join(n.parts[:-1]).endswith(folder))]
    if len(found) == 1:
        return found[0]
    if len(found) > 1:
        options = ", ".join(n.rel for n in found)
        raise VaultError(f"{slug!r} names {len(found)} notes in {project} ({options}); open it as type/slug")
    close = difflib.get_close_matches(slug, sorted({n.slug for n in notes}), n=5, cutoff=0.5)
    hint = f"; closest: {', '.join(close)}" if close else ""
    raise VaultError(f"no note {slug!r} in {project}{hint} (list hooks with `shed vault-recall`)")


def open_note(root: Path, project: str, raw: str) -> Opened:
    note = find_note(root, project, raw)
    return Opened(project, note.type, note.slug, str(note.path), model.read(note.path))
