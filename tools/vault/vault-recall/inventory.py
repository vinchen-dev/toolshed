"""What a codebase scan must account for: the repo's files, their sizes, and which listed paths own them."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from pathlib import Path

from shed import ToolError, sh

from .model import VaultError

MAX_FILES = 20_000  # past this the list is mostly vendored or generated code .graphifyignore should drop
GIT_TIMEOUT = 60
BINARY_PROBE = 8192
IGNORE_FILE = ".graphifyignore"
_GLOB = frozenset("*?[")
_TEST_FOLDERS = frozenset(("tests", "test", "__tests__"))


@dataclass(frozen=True)
class Source:
    path: str  # repo-relative, with forward slashes
    lines: int
    binary: bool
    test: bool = False  # a test file: owned by a unit, but not part of what its note describes


def is_test(path: str) -> bool:
    """A test file by the common conventions: test_*, *_test.*, *.test.*, *.spec.*, conftest.py, tests/."""
    *folders, name = path.split("/")
    stem = name.split(".")[0]
    return (
        name == "conftest.py"
        or stem.startswith("test_")
        or stem.endswith("_test")
        or any(f".{kind}." in name for kind in ("test", "spec"))
        or any(folder in _TEST_FOLDERS for folder in folders)
    )


@dataclass(frozen=True)
class Claim:
    owner: str  # a unit's slug, or the Skipped marker
    pattern: str  # a file, a folder ending in /, or a glob whose * may cross folders


def _git(repo: Path, args: list[str]) -> tuple[int, str, str]:
    try:
        done = sh("git", ["-C", str(repo), *args], allow_failure=True, timeout=GIT_TIMEOUT)
    except ToolError as exc:
        raise VaultError(f"git could not read {repo}: {exc}") from exc
    return done.code, done.stdout, done.stderr.strip()


def _names(repo: Path, args: list[str]) -> list[str]:
    code, out, err = _git(repo, args)
    if code != 0:
        raise VaultError(f"git {args[0]} failed in {repo}: {err or f'exit {code}'}")
    return list(dict.fromkeys(name for name in out.split("\0") if name))


def head(repo: Path) -> str | None:
    """The short commit HEAD points at, or None in a repo with no commit yet."""
    code, out, _ = _git(repo, ["rev-parse", "--short", "HEAD"])
    return out.strip() if code == 0 else None


def changed_since(repo: Path, commit: str) -> list[str] | None:
    """Files changed by the commits after `commit` up to HEAD; None when `commit` is not in the history."""
    code, out, _ = _git(repo, ["diff", "--name-only", "-z", commit, "HEAD", "--"])
    return [name for name in out.split("\0") if name] if code == 0 else None


def list_files(repo: Path) -> list[str]:
    """Tracked files and the untracked ones git does not ignore, minus what .graphifyignore excludes."""
    code, out, err = _git(repo, ["rev-parse", "--is-inside-work-tree"])
    if code != 0 or out.strip() != "true":
        raise VaultError(f"{repo} is not a git repository, so there is no file list to scan ({err})")
    candidates = _names(repo, ["ls-files", "-z", "-c", "-o", "--exclude-standard"])
    ignore = repo / IGNORE_FILE
    ignored: list[str] = []
    if ignore.is_file():
        ignored = _names(
            repo, ["ls-files", "-z", "-c", "-o", "-i", "--directory", f"--exclude-from={ignore}"]
        )
    folders = tuple(name for name in ignored if name.endswith("/"))
    dropped = set(ignored)
    files = sorted(
        name
        for name in candidates
        if name not in dropped and not name.startswith(folders) and (repo / name).is_file()
    )
    if len(files) > MAX_FILES:
        raise VaultError(
            f"{repo} has {len(files)} files to scan (limit {MAX_FILES}); list vendored, generated and "
            f"bundled folders in {IGNORE_FILE} and run again"
        )
    return files


def measure(repo: Path, path: str) -> Source:
    """Line count of one file; a NUL byte near its start marks it binary, with no lines."""
    lines, last, test = 0, b"", is_test(path)
    try:
        with open(repo / path, "rb") as handle:
            first = True
            while chunk := handle.read(65536):
                if first and b"\0" in chunk[:BINARY_PROBE]:
                    return Source(path, 0, True, test)
                first = False
                lines += chunk.count(b"\n")
                last = chunk[-1:]
    except OSError:
        return Source(path, 0, False, test)  # unreadable: still listed, so it is still accounted for
    return Source(path, lines + (1 if last and last != b"\n" else 0), False, test)


def normalize(pattern: str) -> str:
    pattern = pattern.strip().replace("\\", "/")
    while pattern.startswith("./"):
        pattern = pattern[2:]
    pattern = pattern.lstrip("/")
    return pattern if pattern not in ("", ".") else "*"


def assign(files: list[str], claims: list[Claim]) -> tuple[dict[str, list[str]], list[Claim]]:
    """Each file's owners (in claim order, each owner once) and the claims that matched no file."""
    patterns = [normalize(claim.pattern) for claim in claims]
    exact: dict[str, list[int]] = {}
    folders: dict[str, list[int]] = {}
    globs: list[int] = []
    for n, pattern in enumerate(patterns):
        if _GLOB & set(pattern):
            globs.append(n)
        elif pattern.endswith("/"):
            folders.setdefault(pattern, []).append(n)
        else:
            exact.setdefault(pattern, []).append(n)
            folders.setdefault(pattern + "/", []).append(n)  # a folder written without its trailing /
    hits = [0] * len(claims)
    owners: dict[str, list[str]] = {}
    for name in files:
        found = list(exact.get(name, ()))
        parts = name.split("/")
        for depth in range(1, len(parts)):
            found += folders.get("/".join(parts[:depth]) + "/", ())
        found += [n for n in globs if fnmatch.fnmatchcase(name, patterns[n])]
        found.sort()
        for n in found:
            hits[n] += 1
        owners[name] = list(dict.fromkeys(claims[n].owner for n in found))
    return owners, [claim for claim, count in zip(claims, hits, strict=True) if count == 0]
