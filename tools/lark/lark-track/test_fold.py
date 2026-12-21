"""Private messages that lark-inbox once saved without their flag were tracked as mentions, one per alert;
each run folds them into one private item per person."""

from __future__ import annotations

import importlib
import json
from typing import Any

from shed.registry import load_tool_module

fakes = importlib.import_module(f"{load_tool_module('lark-track').__package__}.fakes")
NOW, MINUTE, HOUR = fakes.NOW, fakes.MINUTE, fakes.HOUR
alerted, begun, records, item, plant = fakes.alerted, fakes.begun, fakes.records, fakes.item, fakes.plant
DM_LINK = fakes.DM_LINK
PRIVATE = {"chat_id": "oc_dm", "group": "Private chat"}
FOLDED = "Folded 3 private-message items tracked as mentions into 1, one per person"


def items() -> dict[str, Any]:
    return records.load().items


def stray(age: int, alert: str, **fields: Any) -> Any:
    """A person's private messages as they were tracked while the flag was lost: a mention by message id."""
    said = {"who": "Colleague", "label": "mentioned you", "link": f"{DM_LINK}&position={age}", **PRIVATE}
    return item("mention", age=age, bot_message=alert, bot_at=NOW - age, **{**said, **fields})


def test_a_private_alert_saved_without_its_flag_is_tracked_as_one_private_item_by_its_chat(
    world: Any,
) -> None:
    begun(world)
    alerted("om_dm", found_at=world.now, alert_id="om_sent_4", **PRIVATE)
    saved = fakes.inbox_records.path()
    raw = json.loads(saved.read_text())
    raw["entries"]["om_dm"]["direct"] = False
    saved.write_text(json.dumps(raw))
    result, _ = world.run(work=True)
    assert (result.tracked, list(items())) == (["oc_dm"], ["oc_dm"])
    assert (items()["oc_dm"].kind, items()["oc_dm"].label) == ("direct", "messaged you")


def test_a_persons_mention_items_fold_into_one_private_item_with_the_newest_alert_and_say_so_once(
    world: Any,
) -> None:
    ops = item("mention", age=HOUR, chat_id="oc_ops", group="Ops", who="Colleague", label="mentioned you")
    plant(
        om_dm1=stray(3 * HOUR, "om_sent_1"),
        om_dm2=stray(
            2 * HOUR, "om_sent_2", state="resolved", resolved_at=NOW - 90 * MINUTE, resolved_by="dashboard"
        ),
        om_dm3=stray(HOUR, "om_sent_3", who="Colleague B"),
        om_ops=ops,
    )
    result, _ = world.run(work=True)
    assert list(items()) == ["om_ops", "oc_dm"]
    assert items()["oc_dm"].model_dump() == {
        "kind": "direct",
        "state": "ongoing",
        "tracked_at": NOW - 3 * HOUR,
        "resolved_at": 0,
        "resolved_by": "",
        "chat_id": "oc_dm",
        "group": "Private chat",
        "who": "Colleague B",
        "at": NOW - HOUR,
        "link": f"{DM_LINK}&position={HOUR}",
        "note": "",
        "label": "messaged you",
        "forwarded": 0,
        "bot_message": "om_sent_3",
        "bot_at": NOW - HOUR,
        "request": "",
    }
    assert items()["om_ops"] == ops
    assert (result.notes, result.direct, result.mentions) == ([FOLDED], 1, 1)
    world.now += MINUTE
    result, _ = world.run(work=True)
    assert (result.notes, list(items())) == ([], ["om_ops", "oc_dm"])


def test_items_that_were_all_resolved_fold_into_one_resolved_as_the_latest_was(world: Any) -> None:
    plant(
        om_dm1=stray(
            3 * HOUR, "om_sent_1", state="resolved", resolved_at=NOW - 30 * MINUTE, resolved_by="dashboard"
        ),
        om_dm2=stray(
            2 * HOUR, "om_sent_2", state="resolved", resolved_at=NOW - 90 * MINUTE, resolved_by="reaction"
        ),
    )
    world.run(work=True)
    folded = items()["oc_dm"]
    assert (folded.state, folded.resolved_at, folded.resolved_by) == (
        "resolved",
        NOW - 30 * MINUTE,
        "dashboard",
    )
    assert (folded.bot_message, folded.tracked_at) == ("om_sent_2", NOW - 3 * HOUR)


def test_the_persons_private_item_joins_the_fold_keeps_its_key_and_moves_on_their_next_alert(
    world: Any,
) -> None:
    kept = {"who": "Colleague", "label": "messaged you", "bot_message": "om_sent_0", "bot_at": NOW - 4 * HOUR}
    plant(oc_dm=item("direct", age=4 * HOUR, **PRIVATE, **kept), om_dm3=stray(HOUR, "om_sent_3"))
    result, _ = world.run(work=True)
    assert list(items()) == ["oc_dm"]
    folded = items()["oc_dm"]
    assert (folded.kind, folded.bot_message, folded.tracked_at) == ("direct", "om_sent_3", NOW - 4 * HOUR)
    assert result.notes == ["Folded 1 private-message items tracked as mentions into 1, one per person"]
    world.now += MINUTE
    alerted("om_dm4", found_at=world.now, alert_id="om_sent_9", **PRIVATE)
    world.run(work=True)
    assert list(items()) == ["oc_dm"]
    assert (items()["oc_dm"].bot_message, items()["oc_dm"].at) == ("om_sent_9", world.now - MINUTE)


def test_the_owners_done_on_the_newest_alert_resolves_the_folded_item_in_the_same_run(world: Any) -> None:
    plant(om_dm1=stray(2 * HOUR, "om_sent_1"), om_dm2=stray(HOUR, "om_sent_2"))
    world.lark.reactions = {"om_sent_2": [("DONE", "ou_owner")]}
    result, _ = world.run(work=True)
    assert result.resolved == ["oc_dm"]
    assert (items()["oc_dm"].state, items()["oc_dm"].resolved_by) == ("resolved", "reaction")


def test_group_mentions_threads_added_items_and_one_with_no_chat_are_never_folded_even_when_search_is_refused(
    world: Any,
) -> None:
    others = {
        "om_ops": item("mention", chat_id="oc_ops", group="Ops", label="mentioned you"),
        "omt_1": item("thread", label="posted after you", **PRIVATE),
        "om_added": item("added", note="call back", **PRIVATE),
        "om_nochat": item("mention", group="Private chat", label="mentioned you"),
    }
    plant(**others, om_dm1=stray(HOUR, "om_sent_1"))
    world.lark.search = fakes.inbox.refusal(99991672, "Access denied")
    result, _ = world.run(work=True)
    assert {key: one for key, one in items().items() if key != "oc_dm"} == others
    assert items()["oc_dm"].kind == "direct"
    assert result.notes[0] == "Folded 1 private-message items tracked as mentions into 1, one per person"
