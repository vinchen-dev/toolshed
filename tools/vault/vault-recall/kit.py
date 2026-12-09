"""The standard docs that ship with the shed: the format, the version registry and the runbook."""

from __future__ import annotations

import re

from shed.registry import SHED_ROOT

from . import frontmatter, model
from .model import VaultError

KIT_DIR = SHED_ROOT / "docs" / "vault"
RUNBOOK = "graphify-obsidian-setup.md"
_ROW = re.compile(r"^\|\s*\[\[([^\]|]+)(?:\|[^\]]*)?\]\]\s*\|\s*(\d+\.\d+\.\d+)\s*\|", re.M)


def registry() -> dict[str, str]:
    """Current FORMAT and setup-runbook versions, from VERSIONS.md, else from each doc's own frontmatter."""
    found: dict[str, str] = {}
    versions = KIT_DIR / "VERSIONS.md"
    if versions.is_file():
        found = {doc.strip(): version for doc, version in _ROW.findall(model.read(versions))}
    result: dict[str, str | None] = {"format": found.get("FORMAT"), "setup": found.get(RUNBOOK[:-3])}
    fallbacks = {
        "format": (KIT_DIR / "FORMAT.md", "format_version"),
        "setup": (KIT_DIR / RUNBOOK, "doc_version"),
    }
    for name, (path, key) in fallbacks.items():
        if not result[name] and path.is_file():
            meta, _ = frontmatter.meta_of(model.read(path))
            result[name] = (meta or {}).get(key)
    missing = [name for name, version in result.items() if not version]
    if missing:
        raise VaultError(f"cannot read the current {' and '.join(missing)} version from {versions}")
    return {name: str(version) for name, version in result.items()}


def doc_names() -> set[str]:
    """The names of the standard docs, which a note may link to although they live outside the vault."""
    found: set[str] = set()
    for folder in (KIT_DIR, KIT_DIR / "versions"):
        if folder.is_dir():
            found.update(p.stem for p in folder.glob("*.md") if not model.is_junk(p.name))
    return found
