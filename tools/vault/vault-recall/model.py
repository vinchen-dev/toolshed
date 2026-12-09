"""The vault as data: where it is, and what a project, hub and note look like (FORMAT.md in code)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from shed import ToolError
from shed.lib.env import load_env_file

from .frontmatter import Meta, meta_of, parse_frontmatter, split_frontmatter

# Mirrors FORMAT.md -> "Note Types & Folders"; `shed vault-status` reports any drift between the two.
TYPES = ("specs", "decisions", "knowledge", "reference", "plans", "investigations", "preferences")
TITLES = {
    "specs": "Specs",
    "decisions": "Decisions",
    "knowledge": "Knowledge",
    "reference": "Reference",
    "plans": "Plans",
    "investigations": "Investigations",
    "preferences": "Preferences",
}
TAGS = {
    "specs": ("spec",),
    "decisions": ("decision",),
    "knowledge": ("gotcha", "pattern", "api-quirk", "bug"),
    "reference": ("reference",),
    "plans": ("plan",),
    "investigations": ("investigation",),
    "preferences": ("preference",),
}
NESTABLE = ("specs", "decisions", "plans")
KEEP_WHEN_EMPTY = ("preferences",)  # hub subsections that stay, holding NONE_YET, while they have no notes
NONE_YET = "_None yet._"
GENERATED = "graphify-auto"
INDEX_SUFFIX = "-00-index"
SCAN_FILE = "scan.md"  # the project's codebase-scan working document, beside the hub
JUNK = (".DS_Store", "Thumbs.db")
VAULT_ENV = Path.home() / ".config" / "shed" / "vault.env"  # may hold SHED_VAULT_DIR=<path>
NO_VAULT = (
    "No vault at {path}: it has no Projects/ folder. Set SHED_VAULT_DIR in ~/.config/shed/vault.env "
    "or pass --vault; to start one there, run shed vault-init with --create-vault."
)

SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
LINK = re.compile(r"\[\[([^\]|#^]+)(?:[#^][^\]|]*)?(?:\\?\|[^\]]*)?\]\]")
SECTION = re.compile(r"^###\s+(?P<title>.+?)\s*(?:\(`(?P<folder>[^`]+?)/?`\))?\s*$")
ENTRY = re.compile(
    r"^-\s*\[\[(?P<slug>[^\]|#]+)(?:[|#][^\]]*)?\]\]\s*(?:(?:\u2014|\u2013|-)\s*(?P<hook>.*))?$"
)
MARKER = re.compile(r"\s*\((open|done)\)(\.?)\s*$")  # real hooks also end "(open)."


class VaultError(ToolError):
    """An expected failure: the tool stops with this message."""


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")


def write(path: Path, text: str) -> None:
    """Write through a temp file so an interrupted run never leaves a half-written note."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".vault-tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as handle:  # newline="": never turn \n into \r\n
        handle.write(text)
    os.replace(tmp, path)


def is_junk(name: str) -> bool:
    return name in JUNK or name.startswith("_Index_of_")


def is_vault(path: Path) -> bool:
    """A vault is a folder that holds Projects/; it needs no tooling file inside it."""
    return (path / "Projects").is_dir()


def vault_path(explicit: str | None, cwd: Path) -> Path:
    """Where the vault is meant to be, whether or not it exists yet.

    The flag (against cwd), else SHED_VAULT_DIR (environment, then VAULT_ENV), else the default.
    """
    if explicit:
        return (cwd / Path(explicit).expanduser()).resolve()
    env = dict(os.environ)  # a copy, so reading the settings file never changes the process environment
    load_env_file(VAULT_ENV, env)
    configured = env.get("SHED_VAULT_DIR", "").strip()
    return (Path(configured).expanduser() if configured else Path.home() / "Obsidian" / "Claude").resolve()


def find_root(explicit: str | None, cwd: Path) -> Path:
    """The vault at `vault_path`. Raises VaultError when that folder holds no Projects/."""
    root = vault_path(explicit, cwd)
    if not is_vault(root):
        raise VaultError(NO_VAULT.format(path=root))
    return root


def words(text: str) -> int:
    return len(text.split())


# ---------------------------------------------------------------- projects


def project_names(root: Path) -> list[str]:
    base = root / "Projects"
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith("."))


def project_dir(root: Path, project: str) -> Path:
    return root / "Projects" / project


def hub_path(root: Path, project: str) -> Path:
    return project_dir(root, project) / f"{project}.md"


def hub_meta(root: Path, project: str) -> Meta:
    path = hub_path(root, project)
    if not path.is_file():
        return {}
    meta, _ = meta_of(read(path))
    return meta or {}


def repo_of(root: Path, project: str) -> Path | None:
    repo = hub_meta(root, project).get("repo")
    return Path(str(repo)).expanduser() if repo else None


def resolve_project(root: Path, name: str | None = None, cwd: Path | None = None) -> str:
    """The project a tool is about: the name given, else the one cwd maps to by folder, hub repo or name."""
    names = project_names(root)
    if name:
        wanted = name.strip().strip("/")
        for candidate in names:
            if candidate == wanted:
                return candidate
        folded = [c for c in names if c.lower() == wanted.lower()]
        if len(folded) == 1:
            return folded[0]
        raise VaultError(f"no project {name!r} in the vault (known: {', '.join(names) or 'none'})")
    here = (cwd or Path.cwd()).resolve()
    try:
        inside = here.relative_to((root / "Projects").resolve())
        if inside.parts and inside.parts[0] in names:
            return inside.parts[0]
    except ValueError:
        pass
    for candidate in names:
        repo = repo_of(root, candidate)
        if repo is None:
            continue
        try:
            resolved = repo.resolve()
        except OSError:
            continue
        if here == resolved or resolved in here.parents:
            return candidate
    for folder in (here, *here.parents):
        if folder.name in names:
            return folder.name
    raise VaultError(
        f"{here} does not map to a vault project; pass --project (known: {', '.join(names) or 'none'})"
    )


def scope(root: Path, name: str | None, everything: bool, cwd: Path) -> list[str]:
    """The projects a tool covers: all when asked, the named one, the one cwd maps to, else all of them."""
    if everything:
        return project_names(root)
    if name:
        return [resolve_project(root, name, cwd)]
    try:
        return [resolve_project(root, cwd=cwd)]
    except VaultError:
        return project_names(root)


# ---------------------------------------------------------------- notes


@dataclass
class Note:
    project: str
    type: str
    slug: str
    path: Path
    parts: tuple[str, ...]  # path below the project folder, e.g. ("specs", "deposit", "deposit-01-x.md")
    meta: Meta | None = None
    body: str = ""

    @property
    def rel(self) -> str:
        return "/".join(self.parts)

    @property
    def topic(self) -> str | None:
        return self.parts[1] if len(self.parts) > 2 else None

    @property
    def is_index(self) -> bool:
        return self.slug.endswith(INDEX_SUFFIX)


def note_files(root: Path, project: str) -> list[Note]:
    """Every human note of a project (paths only; nothing is read). graphify-auto/ is never included."""
    base = project_dir(root, project)
    notes: list[Note] = []
    for kind in TYPES:
        folder = base / kind
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*.md")):
            if is_junk(path.name):
                continue
            notes.append(Note(project, kind, path.stem, path, path.relative_to(base).parts))
    return notes


def load(note: Note) -> Note:
    note.meta, note.body = meta_of(read(note.path))
    return note


def links_in(text: str) -> list[str]:
    """Wikilink targets as basenames (Obsidian resolves [[name]] by file name across the vault)."""
    return [target.strip().rstrip("\\").rsplit("/", 1)[-1] for target in LINK.findall(text)]


# ---------------------------------------------------------------- hub


@dataclass
class Section:
    title: str
    folder: str | None
    start: int  # line index of the ### heading
    end: int  # line index one past the section's last line


@dataclass
class Entry:
    type: str | None  # folder named by the hub section; None for sections without one
    slug: str
    hook: str
    line: int = -1  # line index in the hub; -1 for entries routed through an index note
    via: str | None = None  # the index note that routes this entry, when it is not in the hub itself

    @property
    def marker(self) -> str | None:
        found = MARKER.search(self.hook)
        return found.group(1) if found else None


@dataclass
class Hub:
    project: str
    path: Path
    lines: list[str]
    meta: Meta | None
    body_start: int  # line index where the body begins
    notes_start: int | None  # line index of "## Notes"
    notes_end: int
    sections: list[Section] = field(default_factory=list)
    entries: list[Entry] = field(default_factory=list)

    @property
    def body(self) -> str:
        return "\n".join(self.lines[self.body_start :])


def parse_hub(project: str, path: Path, text: str) -> Hub:
    lines = text.splitlines()
    fm_lines, _ = split_frontmatter(text)
    body_start = len(fm_lines) + 2 if fm_lines is not None else 0
    notes_start = next(
        (i for i in range(body_start, len(lines)) if lines[i].strip().lower() == "## notes"), None
    )
    notes_end = len(lines)
    if notes_start is not None:
        notes_end = next(
            (i for i in range(notes_start + 1, len(lines)) if lines[i].startswith("## ")), len(lines)
        )
    hub = Hub(project, path, lines, parse_frontmatter(fm_lines), body_start, notes_start, notes_end)
    if notes_start is None:
        return hub
    starts = [i for i in range(notes_start + 1, notes_end) if lines[i].startswith("### ")]
    for n, start in enumerate(starts):
        found = SECTION.match(lines[start].rstrip())
        end = starts[n + 1] if n + 1 < len(starts) else notes_end
        title = found.group("title") if found else lines[start][4:].strip()
        section = Section(title, found.group("folder") if found else None, start, end)
        hub.sections.append(section)
        if section.folder == GENERATED:
            continue
        for i in range(start + 1, end):
            entry = ENTRY.match(lines[i].rstrip())
            if entry:
                hub.entries.append(
                    Entry(section.folder, entry.group("slug").strip(), (entry.group("hook") or "").strip(), i)
                )
    return hub


def load_hub(root: Path, project: str) -> Hub | None:
    path = hub_path(root, project)
    return parse_hub(project, path, read(path)) if path.is_file() else None


def index_entries(text: str) -> list[tuple[str, str]]:
    """(slug, hook) for every note an index note routes: its `- [[x]] — hook` bullets and its table rows."""
    _, body = split_frontmatter(text)
    found: list[tuple[str, str]] = []
    for raw in body.splitlines():
        line = raw.rstrip()
        entry = ENTRY.match(line)
        if entry:
            found.append(
                (entry.group("slug").strip().rsplit("/", 1)[-1], (entry.group("hook") or "").strip())
            )
            continue
        if line.lstrip().startswith("|") and "[[" in line:
            cells = [c.strip() for c in line.replace("\\|", "\x00").strip().strip("|").split("|")]
            text_cells = [LINK.sub("", c).replace("\x00", "|").strip(" ·,") for c in cells]
            hook = " · ".join(c for c in text_cells if c and not set(c) <= set("-: "))
            for slug in links_in(line.replace("\x00", "\\|")):
                found.append((slug, hook))
    return found
