"""Write side: create a note with its hub hook, and flip a plan's or investigation's status."""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from pathlib import Path

from shed.lib.manila import now_manila

from . import frontmatter, kit, model
from .model import (
    ENTRY,
    GENERATED,
    INDEX_SUFFIX,
    MARKER,
    NESTABLE,
    NONE_YET,
    SLUG,
    TAGS,
    TITLES,
    TYPES,
    VaultError,
)
from .recall import find_note

HOOK_WORDS = 30  # a longer hook stops being a one-line router entry
INVESTIGATION_BODY = (
    "## Symptom\n\n## Context\n\n## Ruled out\n\n## Root cause\n\n## Resolution\n\n## Links\n"
)
STATES = {"plans": ("active", "done"), "investigations": ("open", "resolved")}
_H1 = re.compile(r"^#\s+(.+?)\s*$")
_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*$")
EM_DASH = chr(0x2014)
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass
class Added:
    project: str
    type: str
    slug: str
    path: str
    routed_in: str  # the hub or index note that now lists the note
    entry: str  # the router line
    content: str
    dry_run: bool
    notes: list[str] = field(default_factory=list)


@dataclass
class Marked:
    project: str
    slug: str
    path: str
    state: str
    hub_entry: str | None
    dry_run: bool
    notes: list[str] = field(default_factory=list)


def today() -> str:
    return now_manila().date().isoformat()


def _date(value: str | None) -> str:
    if value is None:
        return today()
    if not _DATE.match(value):
        raise VaultError(f"date must be YYYY-MM-DD, got {value!r}")
    try:
        datetime.date.fromisoformat(value)
    except ValueError as exc:
        raise VaultError(f"date {value!r} is not a real date") from exc
    return value


def one_line(text: str) -> str:
    return " ".join(text.split())


# ---------------------------------------------------------------- hub / index edits


def insert_hub_entry(text: str, kind: str, entry_line: str) -> str:
    """Add a router line under the hub's section for `kind`, creating that section in template order."""
    hub = model.parse_hub("", Path(), text)
    if hub.notes_start is None:
        raise VaultError("the hub has no `## Notes` section to route the note from")
    lines = list(hub.lines)
    target = next((s for s in hub.sections if s.folder == kind), None)
    placeholder = (
        next((i for i in range(target.start + 1, target.end) if lines[i].strip() == NONE_YET), None)
        if target is not None
        else None
    )
    if placeholder is not None:
        lines[placeholder] = entry_line  # the first entry takes the place of "_None yet._"
    elif target is not None:
        first_group = next(
            (i for i in range(target.start + 1, target.end) if lines[i].startswith("#### ")), target.end
        )
        entries = [i for i in range(target.start + 1, first_group) if ENTRY.match(lines[i].rstrip())]
        lines.insert(entries[-1] + 1 if entries else target.start + 1, entry_line)
    else:
        order = TYPES.index(kind)
        later = next(
            (s for s in hub.sections if s.folder in TYPES and TYPES.index(s.folder) > order), None
        ) or next((s for s in hub.sections if s.folder is None or s.folder == GENERATED), None)
        block = [f"### {TITLES[kind]} (`{kind}/`)", entry_line, ""]
        if later is not None:
            lines[later.start : later.start] = block
        else:
            at = hub.notes_end
            while at > hub.notes_start + 1 and not lines[at - 1].strip():
                at -= 1
            lines[at:at] = ["", *block[:2]]
            after = at + 3
            if after < len(lines) and lines[after].strip():
                lines.insert(after, "")
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


def insert_index_entry(text: str, entry_line: str) -> str | None:
    """Add a part to an index note's bullet list; None when the index routes by table (edit it by hand)."""
    lines = text.splitlines()
    fm, _ = frontmatter.split_frontmatter(text)
    start = len(fm) + 2 if fm is not None else 0
    bullets = [i for i in range(start, len(lines)) if ENTRY.match(lines[i].rstrip())]
    if bullets:
        last = bullets[0]
        for i in bullets[1:]:
            if i != last + 1:
                break
            last = i
        lines.insert(last + 1, entry_line)
    elif any(line.lstrip().startswith("|") and "[[" in line for line in lines[start:]):
        return None
    else:
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", "## Parts", entry_line]
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


def _heading_matches(heading: str, wanted: str) -> bool:
    name = heading.strip().lower()
    return wanted in (name, name.split(f" {EM_DASH} ")[0].strip())


def insert_under_heading(text: str, entry_line: str, section: str) -> str:
    """Add a part under the index heading named `section` (its full text, or the text before a dash)."""
    lines = text.splitlines()
    fm, _ = frontmatter.split_frontmatter(text)
    start = len(fm) + 2 if fm is not None else 0
    headings = [(i, found.group(1)) for i in range(start, len(lines)) if (found := _HEADING.match(lines[i]))]
    wanted = one_line(section).lower()
    at = next((i for i, name in headings if _heading_matches(name, wanted)), None)
    if at is None:
        names = ", ".join(repr(name) for _, name in headings) or "none"
        raise VaultError(f"the index note has no heading {section!r} (its headings: {names})")
    end = next((i for i, _ in headings if i > at), len(lines))
    bullets = [i for i in range(at + 1, end) if ENTRY.match(lines[i].rstrip())]
    if bullets:
        lines.insert(bullets[-1] + 1, entry_line)
    else:
        last = end
        while last > at + 1 and not lines[last - 1].strip():
            last -= 1
        lines.insert(last, entry_line)
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


def set_marker(line: str, marker: str | None) -> str:
    """Replace a hub entry's (open)/(done) marker, keeping the hook's closing full stop where it was."""
    bare = MARKER.sub(lambda found: found.group(2), line.rstrip())
    if not marker:
        return bare
    return f"{bare[:-1]} ({marker})." if bare.endswith(".") else f"{bare} ({marker})"


# ---------------------------------------------------------------- add


def build_note(
    project: str,
    kind: str,
    tags: list[str],
    title: str,
    body: str,
    date: str,
    version: str,
    see_also: list[str],
    scope: str | None = None,
) -> str:
    head = ["---", "tags:", *[f"  - {tag}" for tag in tags], f"project: {project}", f"date: {date}"]
    if scope:
        head.append(f"scope: {scope}")
    if kind == "plans":
        head += ["status: active", "completed:"]
    if kind == "investigations":
        head += ["status: open", "resolved:"]
    head += [f'format_version: "{version}"', "---", "", f"# {title}", ""]
    head += ["See also: " + " · ".join(f"[[{target}]]" for target in see_also), "", ""]
    return "\n".join(head) + body.strip("\n") + "\n"


def add_note(
    root: Path,
    project: str,
    kind: str,
    slug: str,
    hook: str,
    body: str = "",
    tags: list[str] | None = None,
    title: str | None = None,
    topic: str | None = None,
    date: str | None = None,
    dry_run: bool = False,
    scope: str | None = None,
    section: str | None = None,
) -> Added:
    if kind not in TYPES:
        raise VaultError(f"unknown note type {kind!r} (one of: {', '.join(TYPES)})")
    if not SLUG.match(slug):
        raise VaultError(f"slug {slug!r} must be kebab-case (lowercase words joined by hyphens)")
    hub_file = model.hub_path(root, project)
    if not hub_file.is_file():
        raise VaultError(
            f"{project} has no hub at {hub_file}; "
            f"create it with `shed vault-init --project {project} --repo <path>`"
        )
    clash = [n.rel for n in model.note_files(root, project) if n.slug == slug]
    if clash:
        raise VaultError(
            f"{project} already has a note {slug!r} ({', '.join(clash)}); "
            "extend that file instead of adding a twin"
        )
    hook = one_line(hook)
    if not hook:
        raise VaultError("a hook is required: one line stating what the note answers")
    warnings: list[str] = []
    if model.words(hook) > HOOK_WORDS:
        warnings.append(f"hook is {model.words(hook)} words; keep router lines under ~{HOOK_WORDS}")
    if topic is not None:
        if kind not in NESTABLE:
            raise VaultError(f"only {', '.join(NESTABLE)} may nest a topic folder; {kind}/ stays flat")
        if not SLUG.match(topic):
            raise VaultError(f"topic {topic!r} must be kebab-case")
    scope = one_line(scope) if scope else None
    if scope and kind != "preferences":
        raise VaultError(f"--scope names the repo path a preference governs; {kind}/ notes do not carry one")
    tags = list(dict.fromkeys(tags or []))
    if not tags:
        if len(TAGS[kind]) > 1:
            raise VaultError(f"{kind}/ notes need --tag (one of: {', '.join(TAGS[kind])})")
        tags = [TAGS[kind][0]]
    if not set(tags) & set(TAGS[kind]):
        raise VaultError(
            f"a {kind}/ note needs one of these tags: {', '.join(TAGS[kind])} (got {', '.join(tags)})"
        )

    body_lines = body.strip("\n").splitlines()
    while body_lines and not body_lines[0].strip():
        body_lines.pop(0)
    if body_lines and _H1.match(body_lines[0]):
        heading = _H1.match(body_lines.pop(0))
        title = title or (heading.group(1) if heading else None)
    while body_lines and not body_lines[0].strip():
        body_lines.pop(0)
    if body_lines and body_lines[0].lower().startswith("see also:"):
        body_lines.pop(0)  # the tool writes this line itself
    text = "\n".join(body_lines).strip("\n")
    if not text:
        if kind != "investigations":
            raise VaultError("the note body is empty; pass it with --body or --body-file")
        text = INVESTIGATION_BODY
    title = one_line(title or slug.replace("-", " ").capitalize())

    is_part = topic is not None and not slug.endswith(INDEX_SUFFIX)
    if section is not None and not is_part:
        raise VaultError(
            "--section places a part under a heading of its topic's index note; "
            "pass --topic, and leave it off the index note itself"
        )
    folder = model.project_dir(root, project) / kind / (topic or "")
    path = folder / f"{slug}.md"
    see_also = [project]
    index_file: Path | None = None
    if is_part:
        index_file = next(iter(sorted(folder.glob(f"*{INDEX_SUFFIX}.md"))), None)
        if index_file is None:
            raise VaultError(
                f"{kind}/{topic}/ has no index note yet; add `{topic}{INDEX_SUFFIX}` first (same --topic)"
            )
        see_also.append(index_file.stem)
    version = kit.registry()["format"]
    content = build_note(project, kind, tags, title, text, _date(date), version, see_also, scope)
    marker = " (open)" if kind == "investigations" else ""
    entry = f"- [[{slug}]] — {hook}{marker}"

    router = index_file or hub_file
    if section is not None:
        new_router: str | None = insert_under_heading(model.read(router), entry, section)
    elif is_part:
        new_router = insert_index_entry(model.read(router), entry)
    else:
        new_router = insert_hub_entry(model.read(router), kind, entry)
    if new_router is None:
        warnings.append(f"{router.name} routes its parts in a table; add the row for [[{slug}]] by hand")
    if not dry_run:
        model.write(path, content)
        if new_router is not None:
            try:
                model.write(router, new_router)
            except OSError as exc:
                path.unlink()  # no orphan: a note is kept only together with its router line
                raise VaultError(
                    f"could not write {router.name} ({exc.strerror or exc}); the new note was removed again"
                ) from exc
    return Added(project, kind, slug, str(path), str(router), entry, content, dry_run, warnings)


# ---------------------------------------------------------------- mark


def mark(
    root: Path, project: str, raw_slug: str, state: str, date: str | None = None, dry_run: bool = False
) -> Marked:
    note = find_note(root, project, raw_slug)
    allowed = STATES.get(note.type)
    if allowed is None:
        raise VaultError(f"only plans and investigations carry a status; {note.rel} is a {note.type} note")
    if state not in allowed:
        raise VaultError(f"a {note.type} note is {' or '.join(allowed)}, not {state!r}")
    closing = state in ("done", "resolved")
    date_key = "completed" if note.type == "plans" else "resolved"
    updates = {"status": state, date_key: _date(date) if closing else ""}
    text = frontmatter.set_frontmatter(model.read(note.path), updates)
    marker = "done" if state == "done" else "open" if state == "open" else None

    hub_file = model.hub_path(root, project)
    hub_entry: str | None = None
    hub_text: str | None = None
    notes: list[str] = []
    hub = model.load_hub(root, project)
    line_no = (
        next((e.line for e in hub.entries if e.slug.rsplit("/", 1)[-1] == note.slug), None) if hub else None
    )
    if hub is None or line_no is None:
        notes.append(f"[[{note.slug}]] has no hub entry to mark; route it from the hub")
    else:
        lines = list(hub.lines)
        lines[line_no] = hub_entry = set_marker(lines[line_no], marker)
        original = model.read(hub_file)
        hub_text = "\n".join(lines) + ("\n" if original.endswith("\n") else "")
    if not dry_run:
        model.write(note.path, text)
        if hub_text is not None:
            model.write(hub_file, hub_text)
    return Marked(project, note.slug, str(note.path), state, hub_entry, dry_run, notes)
