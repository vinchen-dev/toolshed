from __future__ import annotations

import importlib
import re
from typing import Any

import pytest

from shed import ToolError
from shed.registry import SHED_ROOT, load_tool, load_tool_module

library = load_tool_module("vault-recall")
kit = library.kit
doctor = library.doctor
frontmatter = library.frontmatter
SHIPPED = kit.KIT_DIR  # the docs in this repo; the `vault` fixture points KIT_DIR elsewhere for one test


def test_the_registry_reads_both_versions(vault: Any) -> None:
    assert kit.registry() == {"format": "2.6.0", "setup": "1.11.0"}


def test_the_registry_falls_back_to_each_docs_own_frontmatter(vault: Any) -> None:
    (vault.kit / "VERSIONS.md").write_text("# nothing useful\n", encoding="utf-8")
    assert kit.registry() == {"format": "2.6.0", "setup": "1.11.0"}


def test_the_registry_fails_loudly_when_a_version_cannot_be_read(vault: Any) -> None:
    (vault.kit / "VERSIONS.md").unlink()
    (vault.kit / "FORMAT.md").write_text("# no frontmatter\n", encoding="utf-8")
    with pytest.raises(ToolError, match="cannot read the current format version"):
        kit.registry()


# ---------------------------------------------------------------- the docs shipped in the shed


def test_the_shipped_docs_register_format_2_10_0_and_setup_2_2_0() -> None:
    assert kit.KIT_DIR == SHIPPED
    assert kit.registry() == {"format": "2.10.0", "setup": "2.2.0"}


def test_the_shipped_docs_and_skills_agree_with_their_own_registry() -> None:
    assert kit.KIT_DIR == SHIPPED
    assert doctor.docs_findings() == []


def _outside_history(text: str) -> str:
    """The text of a doc without its changelog and without the section on moving off the retired command."""
    kept: list[str] = []
    skipping = False
    for line in text.splitlines():
        if line.startswith("## "):
            skipping = line.startswith(("## Changelog", "## Moving a machine off"))
        if not skipping:
            kept.append(line)
    return "\n".join(kept)


def test_no_shipped_doc_names_the_retired_command_outside_its_history() -> None:
    docs = sorted(SHIPPED.glob("*.md"))  # versions/*.md are the histories and may name it
    assert [doc.name for doc in docs] == [
        "FORMAT.md",
        "Home.md",
        "How to Setup.md",
        "README.md",
        "VERSIONS.md",
        "graphify-obsidian-setup.md",
    ]
    for doc in docs:
        assert "ovault" not in _outside_history(doc.read_text(encoding="utf-8")).lower(), doc.name


def test_the_six_vault_skills_ship_with_their_name_a_description_and_no_retired_command() -> None:
    skills = SHED_ROOT / "skills" / "core" / "vault"
    names = sorted(folder.name for folder in skills.iterdir() if folder.is_dir())
    assert names == [
        "obsidian-audit",
        "obsidian-format-update",
        "obsidian-maintenance",
        "obsidian-migrate-projects",
        "obsidian-recall",
        "obsidian-setup",
    ]
    for name in names:
        text = (skills / name / "SKILL.md").read_text(encoding="utf-8")
        meta, _ = frontmatter.meta_of(text)
        assert meta["name"] == name
        assert meta["description"]
        assert "ovault" not in text.lower(), name


_COMMAND = re.compile(r"shed (vault-[a-z]+)([^`\n|;#]*)")
_FLAG = re.compile(r"(?<![\w-])(-{1,2}[A-Za-z][\w-]*)")


def _shipped_texts() -> dict[str, str]:
    paths = [
        *sorted((SHED_ROOT / "skills" / "core" / "vault").glob("*/SKILL.md")),
        *sorted(SHIPPED.glob("*.md")),
    ]
    return {str(path.relative_to(SHED_ROOT)): path.read_text(encoding="utf-8") for path in paths}


def test_every_vault_command_in_the_skills_and_docs_uses_only_flags_the_tool_has() -> None:
    wrong: list[str] = []
    for name, text in _shipped_texts().items():
        for tool, rest in _COMMAND.findall(text):
            fields = set(load_tool(tool).input.model_fields) | {"json", "help"}
            for flag in _FLAG.findall(rest):
                known = flag.startswith("--") and flag[2:].replace("-", "_") in fields
                if not known:
                    wrong.append(f"{name}: shed {tool} {flag}")
    assert wrong == []


def test_the_skills_are_prose_with_no_short_flags_shell_pipelines_or_heredocs() -> None:
    for name, text in _shipped_texts().items():
        if not name.startswith("skills/"):
            continue
        assert not re.search(r"`-[A-Za-z]\b", text), f"{name} names a short flag"
        assert "<<" not in text, f"{name} holds a heredoc"
        assert "| grep" not in text, f"{name} holds a shell pipeline"


def test_no_shipped_doc_or_skill_names_the_old_group_folders() -> None:
    for name, text in _shipped_texts().items():
        assert "tools/vault/" not in text and "skills/vault/" not in text, name


def test_the_shipped_runbook_holds_both_directive_blocks_for_vault_setup() -> None:
    reader = importlib.import_module(f"{load_tool_module('vault-setup').__package__}.directives")
    blocks = reader.directive_blocks((SHIPPED / kit.RUNBOOK).read_text(encoding="utf-8"), doctor.DIRECTIVES)
    assert sorted(blocks) == ["Knowledge Graph", "Vault Recall"]
    assert blocks["Knowledge Graph"].startswith("# Knowledge Graph (graph-first")
    assert "shed vault-recall --query" in blocks["Vault Recall"]
    assert "ovault" not in blocks["Vault Recall"]
