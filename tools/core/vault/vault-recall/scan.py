"""The codebase scan: check a project's scan document against its repo's files, and record progress in it.

`Projects/<project>/scan.md` is written first and kept current, so an agent that loses its context, a
subagent or a later session continues the scan from it (format: `scan_doc`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from shed.lib.manila import now_manila

from . import frontmatter, inventory, model, scan_doc, write
from .inventory import Claim, Source
from .model import INDEX_SUFFIX, SCAN_FILE, VaultError
from .scan_doc import Doc

DEFAULT_MAX_LINES = 1000
DEFAULT_LIMIT = 50
INVENTORY_DEPTH = 3
SKIPPED = "(skipped)"  # owner of the Skipped paths; never a valid unit slug


def stamp() -> str:
    return now_manila().strftime("%Y-%m-%d %H:%M")


@dataclass
class ChunkState:
    slug: str
    units: int
    done: int
    index: bool  # the chunk's `<chunk>-00-index` note exists


@dataclass
class Overlap:
    path: str
    owners: list[str]


@dataclass
class Unmatched:
    owner: str
    path: str


@dataclass
class Oversized:
    unit: str
    lines: int


@dataclass
class Changed:
    unit: str
    files: list[str]


@dataclass
class Scan:
    project: str
    document: str
    repo: str
    action: str  # started | checked | finished
    dry_run: bool
    commit: str | None = None  # the commit the notes describe
    head: str | None = None
    files: int = 0
    covered: int = 0
    skipped: int = 0
    units: int = 0
    units_done: int = 0
    next_unit: str | None = None
    complete: bool = False
    chunks: list[ChunkState] = field(default_factory=list)
    uncovered: list[str] = field(default_factory=list)
    uncovered_count: int = 0
    overlaps: list[Overlap] = field(default_factory=list)
    unmatched: list[Unmatched] = field(default_factory=list)
    oversized: list[Oversized] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    findings_open: list[str] = field(default_factory=list)
    changed: list[Changed] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _cap(items: list[str], limit: int) -> list[str]:
    return items if limit == 0 else items[:limit]


def _evaluate(
    scan: Scan, doc: Doc, sources: list[Source], slugs: set[tuple[str, str]], max_lines: int, limit: int
) -> None:
    """Fill `scan` with the document's coverage of `sources` and its progress against the notes in `slugs`."""
    names = {slug for _, slug in slugs}
    claims = [Claim(u.slug, p) for u in doc.units for p in u.paths] + [Claim(SKIPPED, p) for p in doc.skipped]
    owners, unmatched = inventory.assign([s.path for s in sources], claims)
    size = {s.path: 0 if s.test else s.lines for s in sources}  # a note describes the code, not its tests
    per_unit: dict[str, int] = {}
    for path, who in owners.items():
        for owner in who:
            per_unit[owner] = per_unit.get(owner, 0) + size[path]
    uncovered = [path for path, who in owners.items() if not who]
    done = [u for u in doc.units if u.slug in names]
    scan.files, scan.covered = len(sources), len(sources) - len(uncovered)
    scan.skipped = sum(1 for who in owners.values() if SKIPPED in who)
    scan.units, scan.units_done = len(doc.units), len(done)
    scan.next_unit = next((u.slug for u in doc.units if u.slug not in names), None)
    scan.chunks = [
        ChunkState(
            chunk,
            sum(1 for u in doc.units if u.chunk == chunk),
            sum(1 for u in done if u.chunk == chunk),
            f"{chunk}{INDEX_SUFFIX}" in names,
        )
        for chunk in doc.chunks
    ]
    scan.uncovered, scan.uncovered_count = _cap(uncovered, limit), len(uncovered)
    overlaps = [Overlap(path, who) for path, who in owners.items() if len(who) > 1]
    scan.overlaps = overlaps[: limit or None]
    scan.unmatched = [Unmatched(c.owner, c.pattern) for c in unmatched]
    scan.oversized = [
        Oversized(u.slug, per_unit[u.slug]) for u in doc.units if per_unit.get(u.slug, 0) > max_lines
    ]
    scan.problems = list(doc.problems)
    if not doc.overview:
        scan.problems.insert(0, "the Overview is empty; write what the whole codebase is before the Map")
    if not doc.units:
        scan.problems.append("the Map has no unit yet")
    scan.findings_open = [f"{f.type}/{f.slug}" for f in doc.findings if (f.type, f.slug) not in slugs]
    scan.complete = not (
        uncovered
        or overlaps
        or scan.unmatched
        or scan.problems
        or scan.findings_open
        or scan.next_unit
        or any(not c.index for c in scan.chunks)
    )


def _changed(
    doc: Doc, repo: Path, commit: str | None, head: str | None, limit: int
) -> tuple[list[Changed], list[str]]:
    """The units whose files changed in the commits since `commit`, and a note when that cannot be told."""
    if not commit:
        return [], ["the repo had no commit when the scan started; `--finish` records one"]
    if commit == head:
        return [], []
    files = inventory.changed_since(repo, commit)
    if files is None:
        return [], [f"scan commit {commit} is not in this repo's history, so changes since it are unknown"]
    owners, _ = inventory.assign(files, [Claim(u.slug, p) for u in doc.units for p in u.paths])
    by_unit: dict[str, list[str]] = {}
    for path, who in owners.items():
        for owner in who:
            by_unit.setdefault(owner, []).append(path)
    return [Changed(slug, _cap(paths, limit)) for slug, paths in by_unit.items()], []


def _inventory_lines(sources: list[Source]) -> list[str]:
    folders: dict[str, list[int]] = {}
    for source in sources:
        parts = source.path.split("/")[:-1][:INVENTORY_DEPTH]
        totals = folders.setdefault("/".join(parts) + "/" if parts else "./", [0, 0])
        totals[0] += 1
        totals[1] += source.lines
    rows = [f"| `{key}` | {n} | {lines:,} |" for key, (n, lines) in sorted(folders.items())]
    total = f"| **all** | {len(sources)} | {sum(s.lines for s in sources):,} |"
    return ["| Folder | Files | Lines |", "|--------|-------|-------|", *rows, total]


def _next_step(scan: Scan) -> str:
    if scan.next_unit:
        return f"- Continue with: `{scan.next_unit}`"
    return (
        "- Every unit has its note" if scan.units else "- No unit yet: write the Overview, then slice the Map"
    )


def _coverage_lines(scan: Scan, checked: str, max_lines: int) -> list[str]:
    lines = [
        f"Checked {checked} at commit {scan.head or 'none'}; "
        f"the notes describe commit {scan.commit or 'none'}.",
        "",
        f"- Units with their note: {scan.units_done} of {scan.units}",
        f"- Files accounted for: {scan.covered} of {scan.files} ({scan.skipped} skipped)",
        _next_step(scan),
        scan_doc.COMPLETE_LINE.format("yes" if scan.complete else "no"),
    ]

    def block(title: str, items: list[str], count: int | None = None) -> None:
        total = count if count is not None else len(items)
        if total:
            lines.extend(["", f"### {title} ({total})", *items])
            if total > len(items):
                lines.append(f"- … and {total - len(items)} more")

    block("Problems", [f"- {p}" for p in scan.problems])
    block("Not covered", [f"- `{p}`" for p in scan.uncovered], scan.uncovered_count)
    block("In two places", [f"- `{o.path}` — {', '.join(o.owners)}" for o in scan.overlaps])
    block("Paths that match nothing", [f"- {u.owner}: `{u.path}`" for u in scan.unmatched])
    block(
        "Chunks without an index note",
        [f"- {c.slug}: add `{c.slug}{INDEX_SUFFIX}` (--topic {c.slug})" for c in scan.chunks if not c.index],
    )
    block("Findings to write", [f"- {f}" for f in scan.findings_open])
    block(
        f"Too large for one note (over {max_lines:,} lines, tests aside)",
        [f"- {o.unit} — {o.lines:,} lines" for o in scan.oversized],
    )
    block(
        "Changed since the scan commit",
        [f"- {c.unit} — {', '.join(f'`{p}`' for p in c.files)}" for c in scan.changed],
    )
    block("Notes", [f"- {n}" for n in scan.notes])
    return lines


def _repo(root: Path, project: str) -> Path:
    repo = model.repo_of(root, project)
    if repo is None:
        raise VaultError(f"the {project} hub has no `repo:`; set it to the project's code folder")
    if not repo.is_dir():
        raise VaultError(f"the {project} hub's repo {repo} does not exist on this machine; fix its `repo:`")
    return repo


def _document(path: Path, project: str, repo: Path, head: str | None, start: bool, checked: str) -> str:
    if start:
        if path.exists():
            raise VaultError(
                f"{project} already has a scan document at {path}; run `shed vault-scan` to check it"
            )
        return scan_doc.TEMPLATE.format(
            project=project, repo=repo, commit=head or "", started=write.today(), checked=checked
        )
    if not path.is_file():
        raise VaultError(f"{project} has no scan document yet; start one with `shed vault-scan --start`")
    text = model.read(path)
    if frontmatter.split_frontmatter(text)[0] is None:
        raise VaultError(f"{path} lost its frontmatter block (project, repo, commit); restore it")
    return text


def run_scan(
    root: Path,
    project: str,
    start: bool = False,
    finish: bool = False,
    max_lines: int = DEFAULT_MAX_LINES,
    limit: int = DEFAULT_LIMIT,
    dry_run: bool = False,
) -> Scan:
    if start and finish:
        raise VaultError("--start begins a scan and --finish ends one; pass one of them")
    if not model.hub_path(root, project).is_file():
        raise VaultError(
            f"{project} has no hub; create it with `shed vault-init --project {project} --repo <path>`"
        )
    path = model.project_dir(root, project) / SCAN_FILE
    repo = _repo(root, project)
    head = inventory.head(repo)
    checked = stamp()
    doc = scan_doc.parse(_document(path, project, repo, head, start, checked))
    sources = [inventory.measure(repo, name) for name in inventory.list_files(repo)]
    slugs = {(note.type, note.slug) for note in model.note_files(root, project)}
    action = "started" if start else "finished" if finish else "checked"
    scan = Scan(project, str(path), str(repo), action, dry_run, head=head)
    _evaluate(scan, doc, sources, slugs, max_lines, limit)
    scan.commit = str(doc.meta.get("commit") or "") or None
    scan.changed, scan.notes = _changed(doc, repo, scan.commit, head, limit)
    if finish:
        if not scan.complete:
            raise VaultError(
                f"the {project} scan is not complete yet ({scan.units_done} of {scan.units} units have their "
                f"note, {scan.uncovered_count} files uncovered); run `shed vault-scan` to see what is left"
            )
        if head is None:
            raise VaultError(f"{repo} has no commit yet to record as the one the notes describe")
        scan.commit, scan.changed, scan.notes = head, [], []
    names = {slug for _, slug in slugs}
    done = {u.line for u in doc.units if u.slug in names} | {
        f.line for f in doc.findings if (f.type, f.slug) in slugs
    }
    owned = {"Inventory": _inventory_lines(sources), "Coverage": _coverage_lines(scan, checked, max_lines)}
    meta = {"checked": checked} | ({"commit": scan.commit or ""} if finish else {})
    if not dry_run:
        model.write(path, scan_doc.rewrite(doc, done, owned, meta))
    return scan
