from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import httpx
import pytest

from shed.registry import load_tool_module

module = load_tool_module("lark-requests")
fakes = importlib.import_module(f"{module.__package__}.fakes")
session, login = fakes.session, fakes.login
ask, message = fakes.ask, fakes.message
begun, investigating, failed, sign_in = fakes.begun, fakes.investigating, fakes.failed, fakes.sign_in
MINUTE, DAY = fakes.MINUTE, fakes.DAY
WORKING = "Investigating your 13:48 request"
FOUND = "Findings: why is this failing?"


def titles(world: Any) -> list[str]:
    return [title for _, title, _ in world.bot.sent()]


def test_findings_that_could_not_be_posted_are_posted_by_the_next_run_without_a_second_session(
    world: Any,
) -> None:
    investigating(world)
    world.runner.finish("The answer.")
    world.bot.failure = httpx.ConnectError("down")
    assert failed(world, work=True) == (
        "Cannot reach Lark to send the message (ConnectError); it may or may not have been delivered"
    )
    world.bot.failure = None
    world.work()
    world.work()
    assert (titles(world), len(world.runner.started)) == ([WORKING, FOUND], 1)


def test_a_waiting_message_that_could_not_be_sent_is_dropped_once_nothing_is_ahead_any_more(
    world: Any,
) -> None:
    investigating(world)
    world.lark.add(ask("om_two", "second", at=world.now + 30))
    world.bot.failure = httpx.ConnectError("down")
    failed(world, work=True)
    world.bot.failure = None
    world.runner.finish("The first answer.")
    world.work()
    assert titles(world) == [WORKING, FOUND, "Investigating your 13:49 request"]


def test_a_missing_or_ended_sign_in_is_said_once_and_findings_still_go_out(world: Any) -> None:
    investigating(world)
    world.runner.finish("The answer.")
    session.session_path().unlink()
    for _ in range(2):
        assert failed(world, work=True) == "No Lark sign-in yet; run `shed lark-login`"
        world.now += MINUTE
    assert titles(world) == [WORKING, FOUND, "Requests have stopped"]
    assert world.bot.sent()[2][2] == "No Lark sign-in yet; run `shed lark-login`"
    sign_in()
    world.work()
    sign_in(access_expires_at=1000, refresh_expires_at=2000)
    assert failed(world, work=True) == "Lark sign-in ended; run `shed lark-login`"
    assert world.bot.sent()[3:] == [
        ("oc_private", "Requests have stopped", "Lark sign-in ended; run `shed lark-login`")
    ]


def test_lark_unreachable_fails_the_run_after_the_findings_went_out_and_loses_no_request(
    world: Any,
) -> None:
    investigating(world)
    world.runner.finish("The answer.")
    world.lark.add(ask("om_two", "and this?", at=world.now + 10))
    world.lark.failure = httpx.ConnectError("down")
    assert failed(world, work=True) == (
        "Cannot reach Lark to read the default chat (ConnectError); the next run tries again"
    )
    assert titles(world) == [WORKING, FOUND]
    world.lark.failure = None
    world.work()
    assert len(world.runner.started) == 2


def test_a_refused_read_says_how_to_see_what_the_sign_in_can_read(world: Any) -> None:
    world.lark.failure = fakes.refusal(99991679, "Unauthorized")
    assert failed(world, work=True) == (
        "Lark refused the read of the default chat (Unauthorized); "
        "`shed lark-app-access --user` shows what the sign-in can read"
    )
    assert world.bot.posts == []


def test_with_no_default_chat_nothing_is_read_or_started(world: Any) -> None:
    (world.folder / "lark.toml").write_text("", encoding="utf-8")
    assert failed(world, work=True) == (
        "Nothing is configured to send to, so Lark is read-only. "
        'Allow a chat on the dashboard\'s "Lark messages" page'
    )
    assert (world.lark.calls, world.runner.started, world.state_files()) == ([], [], {})


def test_the_personal_bot_not_saying_who_it_is_fails_the_run_and_the_next_takes_the_request(
    world: Any,
) -> None:
    begun(world)
    world.lark.add(ask("om_ask", "look into this", at=world.now + 10))
    world.bot.silent = httpx.ConnectError("down")
    assert failed(world, work=True) == (
        "Cannot ask Lark for the personal bot's id (ConnectError); the next run tries again"
    )
    world.bot.silent = None
    world.work()
    assert len(world.runner.started) == 1


def test_no_message_text_reaches_the_result_the_output_the_log_or_the_record(world: Any) -> None:
    begun(world)
    world.lark.add(
        message("om_fwd", "PRIVATE-MATERIAL from a colleague", at=world.now + 10),
        ask("om_ask", "PRIVATE-WORDS please", at=world.now + 20),
    )
    seen = [world.work()]
    world.runner.finish("PRIVATE-ANSWER is the cause")
    seen.append(world.work(later=3))
    assert world.bot.sent()[1][1:] == (
        "Findings: PRIVATE-WORDS please",
        "PRIVATE-ANSWER is the cause\n\n"
        f"Took 3 min. To continue: cd {world.project} && claude --resume {seen[1][0].requests[0].session_id}",
    )
    kept = [file for file in (world.folder / "state").rglob("*") if file.is_file()]
    assert sorted(file.name for file in kept) == ["record.json", "record.lock"]
    assert all(file.stat().st_mode & 0o077 == 0 for file in kept)
    places = [result.model_dump_json() + text for result, text in seen]
    places += ["\n".join(world.logs), *(file.read_text() for file in kept)]
    assert not any("PRIVATE" in place for place in places)
    assert seen[1][1].splitlines()[0] == "1 request in 7 days: 0 waiting, 0 investigating, 1 done, 0 failed"


def test_a_line_of_the_findings_that_mentions_credentials_is_withheld_or_cut(world: Any) -> None:
    investigating(world)
    world.runner.finish(
        "The cause is clear.\n"
        "config holds password=hunter2 for the gateway\n"
        "The gateway rejects the request because the token: abc123 has expired\n"
        "So the login fails."
    )
    world.work()
    text = world.bot.sent()[1][2]
    assert text.splitlines()[:4] == [
        "The cause is clear.",
        "(line withheld: it mentions credentials)",
        "The gateway rejects the request because the …(rest withheld: it mentions credentials)",
        "So the login fails.",
    ]
    assert "hunter2" not in text and "abc123" not in text


def test_a_failed_sessions_own_words_and_a_credential_in_its_error_stay_out_of_the_post_and_the_record(
    world: Any,
) -> None:
    investigating(world)
    world.runner.fail(said="PRIVATE-QUOTE from the material, then it gave up")
    world.work()
    again = "To try again, make the request again: forward the message here and mention me."
    assert (
        world.bot.sent()[1][2] == f"The session gave no findings: Claude Code ended it (error_run). {again}"
    )
    world.lark.add(ask("om_two", "once more", at=world.now + 10))
    world.work()
    world.runner.fail("the gateway refused the request: token=abc123 is not valid")
    world.work()
    assert world.bot.sent()[3][2] == (
        "The session gave no findings: the gateway refused the request: "
        f"…(rest withheld: it mentions credentials). {again}"
    )
    record = (world.folder / "state" / "lark-requests" / "record.json").read_text()
    assert "PRIVATE" not in record and "abc123" not in record


def test_findings_longer_than_one_message_are_cut_and_the_way_to_continue_is_kept(world: Any) -> None:
    started = investigating(world)
    world.runner.finish("word " * 1200)
    world.work()
    text = world.bot.sent()[1][2]
    assert len(text) <= 4000
    # In a card's body lark-send shows square brackets as round ones.
    assert text.count("(cut: ") == 1
    assert "the whole answer is in the session)" in text
    assert text.endswith(f"claude --resume {started.flag('--session-id')[0]}")


def test_an_explicit_env_file_is_used_for_reading_and_for_sending(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    begun(world)
    monkeypatch.setattr(login, "ENV_FILE", world.folder / "absent.env")
    assert failed(world, work=True).startswith("Missing LARK_APP_ID or LARK_APP_SECRET in ")
    world.lark.add(ask("om_ask", "look into this", at=world.now + 10))
    world.work(env_file=str(world.folder / "lark-personal.env"))
    assert (len(world.runner.started), len(world.bot.posts)) == (1, 1)


def test_a_failed_requests_files_are_kept_and_leave_with_it_seven_days_on(world: Any) -> None:
    started = investigating(world)
    home = Path(started.flag("--add-dir")[0])
    world.runner.fail("Reached maximum budget ($10)")
    world.work()
    world.now += 6 * DAY
    result, _ = world.work()
    assert (result.known, home.exists()) == (1, True)
    world.now += 2 * DAY
    result, _ = world.work()
    assert (result.known, home.exists(), len(world.bot.posts)) == (0, False, 2)
    record = world.folder / "state" / "lark-requests" / "record.json"
    assert "om_ask" not in record.read_text()


def test_a_record_that_cannot_be_read_says_how_to_begin_afresh(world: Any) -> None:
    begun(world)
    record = world.folder / "state" / "lark-requests" / "record.json"
    record.write_bytes(b"{not a record")
    for flags in ({"work": True}, {}):
        said = failed(world, **flags)
        assert said.startswith(f"Cannot read the request record in {record} (")
        assert said.endswith(
            "remove the file and requests begin afresh, starting nothing that is already there"
        )
    assert world.bot.posts == []


def test_a_project_folder_that_cannot_be_read_fails_the_run_before_anything_else(world: Any) -> None:
    world.project.chmod(0o000)
    try:
        said = failed(world, work=True)
    finally:
        world.project.chmod(0o700)
    assert (
        said == f"The project folder {world.project.resolve()} cannot be read from here (Permission denied)"
    )
    assert (world.lark.calls, world.runner.started) == ([], [])
