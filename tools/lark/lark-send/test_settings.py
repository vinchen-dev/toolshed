from __future__ import annotations

import importlib
import tomllib
from pathlib import Path
from typing import Any

import pytest

from shed import ToolError
from shed.registry import load_tool_module

module = load_tool_module("lark-send")
settings = importlib.import_module(f"{module.__package__}.settings")


@pytest.fixture(autouse=True)
def settings_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "config" / "lark.toml"
    monkeypatch.setenv("SHED_LARK_SETTINGS", str(path))
    return path


def test_a_missing_file_is_an_empty_document_with_an_empty_send_list() -> None:
    assert settings.load() == {}
    assert settings.send_list(settings.load()).chats == []


def test_the_file_location_follows_the_environment_override(settings_file: Path) -> None:
    assert settings.settings_path() == settings_file
    settings.save({"send": {"default": "Owner", "chats": [{"name": "Owner", "chat_id": "oc_1"}]}})
    assert settings_file.is_file()


def test_a_saved_document_reads_back_the_same_and_keeps_other_tables(settings_file: Path) -> None:
    document: dict[str, Any] = {
        "note": "kept",
        "send": {
            "default": 'Team "Alpha" \\ ops',
            "chats": [
                {"name": 'Team "Alpha" \\ ops', "chat_id": "oc_alpha"},
                {"name": "紧急问题反馈群", "chat_id": "oc_cjk"},
                {"name": "two\nlines\tand a tab", "chat_id": "oc_lines"},
            ],
        },
        "inbox": {"keywords": ["bdo", "release 4.0"], "days": 7, "enabled": True, "ratio": 0.5, "none": []},
        "odd key!": {"nested": {"deep": "value"}},
    }
    settings.save(document)
    assert tomllib.loads(settings_file.read_text(encoding="utf-8")) == document
    assert settings.load() == document
    names = [chat.name for chat in settings.send_list(settings.load()).chats]
    assert names == ['Team "Alpha" \\ ops', "紧急问题反馈群", "two\nlines\tand a tab"]


@pytest.mark.parametrize(
    "text",
    [
        "send = [not toml",
        '[send]\nchats = "oc_1"\n',
        '[[send.chats]]\nname = "No id"\n',
    ],
)
def test_a_file_that_cannot_be_understood_is_named_and_left_alone(settings_file: Path, text: str) -> None:
    settings_file.parent.mkdir(parents=True)
    settings_file.write_text(text)
    with pytest.raises(ToolError) as caught:
        settings.send_list(settings.load())
    message = str(caught.value)
    assert message.startswith(f"Cannot read the Lark settings in {settings_file} (")
    assert message.endswith("); fix the file or remove it")
    assert settings_file.read_text() == text


def test_a_value_the_writer_cannot_write_back_stops_the_save(settings_file: Path) -> None:
    settings_file.parent.mkdir(parents=True)
    original = '[digest]\nstarted = 2026-12-01\n\n[[send.chats]]\nname = "Owner"\nchat_id = "oc_1"\n'
    settings_file.write_text(original)
    with pytest.raises(ToolError) as caught:
        settings.save(settings.load())
    assert str(caught.value) == (
        f"The Lark settings in {settings_file} hold a value the page cannot write back (digest.started); "
        "edit the file by hand"
    )
    assert settings_file.read_text() == original


def test_a_save_that_cannot_finish_leaves_the_old_file_whole(
    settings_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings.save({"send": {"chats": [{"name": "Owner", "chat_id": "oc_1"}]}})
    before = settings_file.read_bytes()

    def full_disk(*_: Any) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(settings.os, "replace", full_disk)
    with pytest.raises(ToolError) as caught:
        settings.save({"send": {"chats": []}})
    assert str(caught.value) == (
        f"Could not save the Lark settings to {settings_file} (No space left on device)"
    )
    assert settings_file.read_bytes() == before
    assert [path.name for path in settings_file.parent.iterdir()] == ["lark.toml"]


def test_another_tools_settings_are_written_to_their_own_file_under_their_own_name(tmp_path: Path) -> None:
    other = tmp_path / "shed" / "meegle.toml"

    settings.write(other, {"alerts": False, "left_out_spaces": []}, "Meegle settings")

    assert tomllib.loads(other.read_text()) == {"alerts": False, "left_out_spaces": []}
    with pytest.raises(ToolError) as caught:
        settings.write(other, {"when": object()}, "Meegle settings")
    assert str(caught.value).startswith(
        f"The Meegle settings in {other} hold a value the page cannot write back"
    )
