"""Lint a project's hub and notes against FORMAT.md's rules. Read-only."""

from __future__ import annotations

import datetime
import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from . import kit, model
from .model import (
    GENERATED,
    INDEX_SUFFIX,
    KEEP_WHEN_EMPTY,
    NESTABLE,
    NONE_YET,
    SLUG,
    TAGS,
    TITLES,
    TYPES,
    Note,
)
from .write import HOOK_WORDS, STATES

# A word count is only a proxy for "one concept per note": these flag notes long enough to check by eye.
NOTE_WORDS = {"plans": 2000, "investigations": 2000}  # other types: 900
NOTE_WORDS_DEFAULT = 900
REQUIRED_SECTIONS = {  # body headings a note of that type must carry -> the finding's code
    "investigations": ("investigation-sections", ("symptom", "root cause", "resolution")),
    "preferences": ("preference-sections", ("rule",)),
}
PLACEHOLDERS = ("<One-paragraph summary.>", "<tech · tech · tech>")
LEVELS = ("error", "warn", "info")
_FENCE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.S | re.M)
_INLINE = re.compile(r"`[^`\n]*`")
_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.M)
_SEE_ALSO = re.compile(r"^See also:(.*)$", re.M | re.I)


@dataclass
class Finding:
    level: str
    code: str
    project: str
    where: str
    message: str


@dataclass
class Stats:
    project: str
    has_hub: bool
    notes: dict[str, int] = field(default_factory=dict)
    words: dict[str, int] = field(default_factory=dict)
    hub_words: int = 0
    hub_entries: int = 0
    hook_median: float = 0
    format_versions: dict[str, int] = field(default_factory=dict)


@dataclass
class Report:
    registry: dict[str, str]
    projects: list[Stats] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)

    def count(self, level: str) -> int:
        return sum(1 for f in self.findings if f.level == level)


def strip_code(text: str) -> str:
    return _INLINE.sub("", _FENCE.sub("", text))


def version_gap(have: str | None, want: str) -> str | None:
    """None when equal, else "patch" or "behind" (a MAJOR/MINOR difference, which may need migrating)."""
    if have == want:
        return None
    if have and have.split(".")[:2] == want.split(".")[:2]:
        return "patch"
    return "behind"


class _Linter:
    def __init__(self, root: Path, project: str, registry: dict[str, str], vault_names: set[str]) -> None:
        self.root, self.project, self.registry = root, project, registry
        self.base = model.project_dir(root, project)
        self.vault_names = vault_names
        self.findings: list[Finding] = []
        self.stats = Stats(project, has_hub=False)

    def add(self, level: str, code: str, where: str, message: str) -> None:
        self.findings.append(Finding(level, code, self.project, where, message))

    # ---------------------------------------------------------------- layout

    def layout(self) -> None:
        if not self.base.is_dir():
            return
        for entry in sorted(self.base.iterdir()):
            if model.is_junk(entry.name) or entry.name in (
                *TYPES,
                GENERATED,
                f"{self.project}.md",
                model.SCAN_FILE,
            ):
                continue
            self.add(
                "warn",
                "stray-entry",
                entry.name,
                f"not part of the project layout (hub, {model.SCAN_FILE}, type folders, graphify-auto/)",
            )
        for kind in TYPES:
            folder = self.base / kind
            if not folder.is_dir():
                self.add("warn", "missing-folder", f"{kind}/", "standard type folder is missing")
                continue
            for path in sorted(folder.rglob("*")):
                rel = path.relative_to(self.base)
                if model.is_junk(path.name):
                    continue
                if path.is_dir():
                    depth = len(rel.parts) - 1
                    if kind not in NESTABLE:
                        allowed = ", ".join(f"{name}/" for name in NESTABLE)
                        self.add(
                            "error",
                            "bad-nesting",
                            f"{rel.as_posix()}/",
                            f"{kind}/ stays flat; only {allowed} may hold a topic folder",
                        )
                    elif depth > 1:
                        self.add("error", "bad-nesting", f"{rel.as_posix()}/", "topics nest one level only")
                    elif not any(path.glob(f"*{INDEX_SUFFIX}.md")):
                        self.add(
                            "warn",
                            "topic-no-index",
                            f"{rel.as_posix()}/",
                            f"topic folder has no `…{INDEX_SUFFIX}` note to route its parts",
                        )
                elif path.suffix != ".md":
                    self.add("warn", "stray-entry", rel.as_posix(), "not a Markdown note")

    # ---------------------------------------------------------------- hub

    def hub(self, notes: dict[str, list[Note]]) -> model.Hub | None:
        hub = model.load_hub(self.root, self.project)
        if hub is None:
            self.add(
                "error",
                "no-hub",
                f"{self.project}.md",
                "project has no hub, so nothing in it can be recalled",
            )
            return None
        self.stats.has_hub = True
        meta = hub.meta
        if meta is None:
            self.add("error", "no-frontmatter", "hub", "hub has no frontmatter block")
            meta = {}
        if meta.get("project") != self.project:
            self.add(
                "warn", "hub-field", "hub", f"`project: {meta.get('project')}` does not match the folder name"
            )
        if meta.get("status") not in ("active", "paused", "archived"):
            self.add(
                "warn",
                "hub-field",
                "hub",
                f"`status: {meta.get('status')}` is not active, paused or archived",
            )
        if "project" not in (meta.get("tags") or []):
            self.add("warn", "hub-field", "hub", "tags do not include `project`")
        repo = meta.get("repo")
        if not repo:
            self.add("warn", "hub-field", "hub", "`repo:` is empty")
        else:
            if not Path(str(repo)).is_absolute():
                self.add("warn", "hub-field", "hub", f"`repo: {repo}` is not an absolute path")
            if not Path(str(repo)).expanduser().is_dir():
                self.add("warn", "repo-missing", "hub", f"`repo: {repo}` does not exist on this machine")
        for key, name in (("format_version", "format"), ("setup_version", "setup")):
            gap = version_gap(meta.get(key), self.registry[name])
            if gap:
                self.add(
                    "info" if gap == "patch" else "warn",
                    "version-behind",
                    "hub",
                    f"`{key}: {meta.get(key)}` — the registry is at {self.registry[name]}",
                )
        body = hub.body
        for placeholder in PLACEHOLDERS:
            if placeholder in body:
                self.add(
                    "warn",
                    "hub-placeholder",
                    "hub",
                    f"template placeholder `{placeholder}` was never filled in",
                )
        if hub.notes_start is None:
            self.add("error", "hub-no-notes", "hub", "hub has no `## Notes` router section")
        if "## key paths" not in body.lower():
            self.add("info", "hub-no-key-paths", "hub", "hub has no `## Key Paths` table")

        hooks = [model.words(e.hook) for e in hub.entries]
        self.stats.hub_words = model.words(body)
        self.stats.hub_entries = len(hub.entries)
        self.stats.hook_median = statistics.median(hooks) if hooks else 0
        for kind in KEEP_WHEN_EMPTY:
            heading = f"### {TITLES[kind]} (`{kind}/`)"
            section = next((s for s in hub.sections if s.folder == kind), None)
            if section is None:
                if hub.notes_start is not None:
                    self.add(
                        "warn",
                        "preferences-placeholder",
                        "hub",
                        f"no `{heading}` subsection; it stays in the hub, holding `{NONE_YET}`, "
                        "even while empty",
                    )
                continue
            listed = any(e.type == kind for e in hub.entries)
            marked = any(hub.lines[i].strip() == NONE_YET for i in range(section.start + 1, section.end))
            if listed and marked:
                self.add(
                    "warn",
                    "preferences-placeholder",
                    "hub",
                    f"`{heading}` still shows `{NONE_YET}` beside its entries",
                )
            elif not listed and not marked:
                self.add(
                    "warn",
                    "preferences-placeholder",
                    "hub",
                    f"`{heading}` is empty but lacks its `{NONE_YET}` line",
                )
        for section in hub.sections:
            if section.folder == GENERATED:
                continue
            for i in range(section.start + 1, section.end):
                line = hub.lines[i].strip()
                if not line or line.startswith(("#", "<!--")) or model.ENTRY.match(hub.lines[i].rstrip()):
                    continue
                if line == NONE_YET and section.folder in KEEP_WHEN_EMPTY:
                    continue
                self.add(
                    "warn",
                    "hub-prose",
                    f"hub:{i + 1}",
                    f"content in the router, which holds hooks only: {line[:70]}",
                )
        seen: set[str] = set()
        for entry in hub.entries:
            slug = entry.slug.rsplit("/", 1)[-1]
            if slug in seen:
                self.add("warn", "hub-duplicate", "hub", f"[[{slug}]] is listed more than once")
            seen.add(slug)
            targets = notes.get(slug)
            if not targets:
                self.add(
                    "error", "hub-target-missing", "hub", f"[[{slug}]] is routed but no such note exists"
                )
                continue
            if entry.type and all(n.type != entry.type for n in targets):
                self.add(
                    "warn",
                    "hub-wrong-section",
                    "hub",
                    f"[[{slug}]] is listed under {entry.type}/ but lives in {targets[0].rel}",
                )
            hook = model.MARKER.sub("", entry.hook)
            if not hook:
                self.add("warn", "hook-missing", "hub", f"[[{slug}]] has no hook, so recall cannot choose it")
            elif model.words(hook) > HOOK_WORDS:
                self.add(
                    "warn",
                    "hook-long",
                    "hub",
                    f"[[{slug}]] hook is {model.words(hook)} words (keep under ~{HOOK_WORDS})",
                )
        return hub

    # ---------------------------------------------------------------- notes

    def resolves(self, target: str) -> bool:
        if target in self.vault_names:
            return True
        return (self.base / GENERATED / f"{target}.md").is_file()

    def note(self, note: Note, hub_markers: dict[str, str | None], in_hub: set[str]) -> None:
        rel = note.rel
        meta = note.meta
        if meta is None:
            self.add("error", "no-frontmatter", rel, "note has no frontmatter block")
            meta = {}
        if not SLUG.match(note.slug):
            self.add("warn", "slug", rel, "file name is not kebab-case")
        tags = meta.get("tags") or []
        tags = [tags] if isinstance(tags, str) else tags
        if not set(tags) & set(TAGS[note.type]):
            self.add(
                "warn",
                "tag",
                rel,
                f"tags {tags or '[]'} hold none of {note.type}/'s tags ({', '.join(TAGS[note.type])})",
            )
        if meta.get("project") != self.project:
            self.add(
                "warn",
                "project-field",
                rel,
                f"`project: {meta.get('project')}` does not match {self.project}",
            )
        try:
            datetime.date.fromisoformat(str(meta.get("date")))
        except ValueError:
            self.add("warn", "date", rel, f"`date: {meta.get('date')}` is not YYYY-MM-DD")
        version = meta.get("format_version")
        if version is None:
            self.add("warn", "no-format-version", rel, "note carries no `format_version`")
        self.stats.format_versions[str(version)] = self.stats.format_versions.get(str(version), 0) + 1

        body = note.body
        prose = strip_code(body)
        if not re.search(r"^#\s+\S", prose, re.M):
            self.add("warn", "no-title", rel, "note has no `# Title` heading")
        see_also = " ".join(_SEE_ALSO.findall(prose))
        linked = set(model.links_in(see_also))
        index = (
            next((p.stem for p in note.path.parent.glob(f"*{INDEX_SUFFIX}.md")), None) if note.topic else None
        )
        if self.project not in linked and not (index and index in linked):
            self.add("warn", "no-see-also", rel, f"no `See also: [[{self.project}]]` line back to the hub")
        for target in dict.fromkeys(model.links_in(prose)):
            if "." in target and not target.endswith(".md"):
                continue  # an attachment or canvas embed
            if not self.resolves(target[:-3] if target.endswith(".md") else target):
                self.add("error", "broken-link", rel, f"[[{target}]] resolves to no note")

        count = model.words(body)
        self.stats.notes[note.type] = self.stats.notes.get(note.type, 0) + 1
        self.stats.words[note.type] = self.stats.words.get(note.type, 0) + count
        limit = NOTE_WORDS.get(note.type, NOTE_WORDS_DEFAULT)
        # An index note is a router like the hub: recall returns only its matching lines, so length is free.
        if count > limit and not note.is_index:
            self.add(
                "warn",
                "oversize",
                rel,
                f"{count} words (over ~{limit}); one concept per note — "
                "split it or move detail behind an index",
            )

        allowed = STATES.get(note.type)
        if allowed:
            status = meta.get("status")
            closed, date_key = allowed[1], "completed" if note.type == "plans" else "resolved"
            if status not in allowed:
                self.add("warn", "status", rel, f"`status: {status}` is not {' or '.join(allowed)}")
            elif status == closed and not meta.get(date_key):
                self.add("warn", "status", rel, f"`status: {closed}` without a `{date_key}:` date")
            if note.slug in in_hub and status in allowed:
                marker = hub_markers.get(note.slug)
                wanted = "open" if status == "open" else "done" if status == "done" else None
                if marker != wanted:
                    have = f"({marker})" if marker else "no marker"
                    want = f"({wanted})" if wanted else "no marker"
                    self.add(
                        "warn",
                        "marker",
                        rel,
                        f"note is `{status}` but its hub entry has {have}; expected {want}",
                    )
        if note.type in REQUIRED_SECTIONS:
            code, wanted = REQUIRED_SECTIONS[note.type]
            headings = {h.lower() for h in _HEADING.findall(prose)}
            missing = [s for s in wanted if s not in headings]
            if missing:
                self.add("warn", code, rel, f"missing section(s): {', '.join(missing)}")

    # ---------------------------------------------------------------- run

    def run(self) -> tuple[Stats, list[Finding]]:
        self.layout()
        notes = [model.load(n) for n in model.note_files(self.root, self.project)]
        by_slug: dict[str, list[Note]] = {}
        for note in notes:
            by_slug.setdefault(note.slug, []).append(note)
        for slug, group in by_slug.items():
            if len(group) > 1:
                self.add(
                    "error",
                    "duplicate-slug",
                    group[0].rel,
                    f"[[{slug}]] is ambiguous: also {', '.join(n.rel for n in group[1:])}",
                )
        hub = self.hub(by_slug)
        in_hub = {e.slug.rsplit("/", 1)[-1] for e in hub.entries} if hub else set()
        markers = {e.slug.rsplit("/", 1)[-1]: e.marker for e in hub.entries} if hub else {}
        reachable = set(in_hub)
        queue = [s for s in in_hub if s.endswith(INDEX_SUFFIX)]
        while queue:
            for index in by_slug.get(queue.pop(), []):
                for target in model.links_in(strip_code(index.body)):
                    if target in by_slug and target not in reachable:
                        reachable.add(target)
                        if target.endswith(INDEX_SUFFIX):
                            queue.append(target)
        for note in notes:
            if len(note.parts) <= 3:  # deeper nesting is already reported by layout()
                self.note(note, markers, in_hub)
            if hub is not None and note.slug not in reachable:
                self.add(
                    "error",
                    "orphan",
                    note.rel,
                    "not routed from the hub or from a routed index note, so recall never finds it",
                )
        return self.stats, self.findings


def vault_names(root: Path, projects: list[str]) -> set[str]:
    """Names a wikilink may resolve to: notes and hubs of all projects, vault-root pages, standard docs."""
    names = set(projects) | kit.doc_names()
    for project in projects:
        names.update(note.slug for note in model.note_files(root, project))
    names.update(p.stem for p in root.glob("*.md") if not model.is_junk(p.name))
    return names


def check(root: Path, projects: list[str]) -> Report:
    registry = kit.registry()
    names = vault_names(root, model.project_names(root))
    report = Report(registry)
    for project in projects:
        stats, findings = _Linter(root, project, registry, names).run()
        report.projects.append(stats)
        report.findings.extend(findings)
    return report
