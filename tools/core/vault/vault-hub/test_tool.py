from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from shed import ToolContext, ToolError
from shed.registry import load_tool, load_tool_module

module = load_tool_module("vault-hub")
TOOL = load_tool("vault-hub")


def ctx(cwd: Path) -> ToolContext:
    return ToolContext(cwd=cwd, log=lambda _: None)


def router(hub: str) -> str:
    return hub[hub.index("## Notes") : hub.index("## Key Paths")]


def test_it_sets_the_summary_stack_and_key_paths_and_leaves_the_router_alone(vault: Any) -> None:
    before = vault.hub()
    result = TOOL.run(
        TOOL.input(
            summary="Does  the\nthings.",
            stack="Python · uv",
            key_path=["src/=the code", "`tools/`=one | per tool"],
        ),
        ctx(vault.repo),
    )
    hub = vault.hub()
    assert result.changed == ["summary", "stack", "key paths"]
    assert "# demo\n\nDoes the things.\n\n**Stack:** Python · uv\n\n## Notes\n" in hub
    assert hub.endswith(
        "## Key Paths\n\n| Path | Purpose |\n|------|---------|\n| `src/` | the code |\n"
        "| `tools/` | one \\| per tool |\n"
    )
    assert router(hub) == router(before)
    assert module.render(result) == f"set summary, stack, key paths in {vault.project / 'demo.md'}"


def test_only_the_fields_given_change_and_unchanged_text_is_reported(vault: Any) -> None:
    result = TOOL.run(TOOL.input(stack="Python"), ctx(vault.repo))
    assert result.changed == []
    assert module.render(result) == f"nothing changed in {vault.project / 'demo.md'}"
    TOOL.run(TOOL.input(summary="New words."), ctx(vault.repo))
    hub = vault.hub()
    assert "New words." in hub and "A demo project." not in hub
    assert "**Stack:** Python\n" in hub and "| `src/` | code |" in hub


def test_a_missing_stack_line_and_key_paths_section_are_added(vault: Any) -> None:
    vault.edit_hub("**Stack:** Python\n\n", "")
    vault.edit_hub("## Key Paths\n\n| Path | Purpose |\n|------|---------|\n| `src/` | code |\n", "")
    TOOL.run(TOOL.input(stack="Go", key_path=["cmd/=entry"]), ctx(vault.repo))
    hub = vault.hub()
    assert "A demo project.\n\n**Stack:** Go\n\n## Notes\n" in hub
    assert hub.endswith(
        "<!-- /@generated -->\n\n## Key Paths\n\n| Path | Purpose |\n|------|---------|\n| `cmd/` | entry |\n"
    )


def test_a_dry_run_names_the_fields_and_writes_nothing(vault: Any) -> None:
    before = vault.snapshot()
    result = TOOL.run(TOOL.input(summary="Other.", dry_run=True), ctx(vault.repo))
    assert vault.snapshot() == before
    assert module.render(result).startswith("would set summary in ")


@pytest.mark.parametrize(
    ("given", "message"),
    [
        ({}, "nothing to set"),
        ({"summary": "  "}, "--summary is empty"),
        ({"key_path": ["no-equals-sign"]}, "is not `path=purpose`"),
        ({"key_path": ["src/="]}, "is not `path=purpose`"),
    ],
)
def test_bad_input_is_refused_before_anything_is_written(
    vault: Any, given: dict[str, Any], message: str
) -> None:
    before = vault.snapshot()
    with pytest.raises(ToolError, match=message):
        TOOL.run(TOOL.input(**given), ctx(vault.repo))
    assert vault.snapshot() == before


def test_a_hub_without_a_title_line_is_refused(vault: Any) -> None:
    vault.edit_hub("# demo\n", "")
    with pytest.raises(ToolError, match="no `# <project>` title line"):
        TOOL.run(TOOL.input(summary="x"), ctx(vault.repo))
