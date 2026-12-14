"""lark-inbox keeps the id of each mention alert it posts on its own, so lark-track can read a Done reaction
on it; an alert that covers several mentions is kept by none of them."""

from __future__ import annotations

import importlib
from typing import Any

from shed.registry import load_tool_module

module = load_tool_module("lark-inbox")
fakes = importlib.import_module(f"{module.__package__}.fakes")
records = importlib.import_module(f"{module.__package__}.record")
NOW, mention, begun = fakes.NOW, fakes.mention, fakes.begun


def alert_ids() -> dict[str, str]:
    return {key: entry.alert_id for key, entry in records.load().entries.items()}


def test_each_alert_posted_on_its_own_keeps_the_id_of_the_message_that_carries_it(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_a", at=NOW + 10), mention("om_b", at=NOW + 40))
    world.run(notify=True)
    assert alert_ids() == {"om_a": "om_sent_1", "om_b": "om_sent_2"}


def test_a_card_alert_keeps_the_id_of_its_card(world: Any) -> None:
    begun(world)
    world.lark.add(mention("om_a", at=NOW + 10))
    world.run(notify=True, card=True, buzz=True)
    assert alert_ids() == {"om_a": "om_sent_1"}
    assert world.bot.buzzes == [("om_sent_1", ["ou_owner"])]


def test_mentions_announced_together_in_one_combined_alert_keep_no_id(world: Any) -> None:
    begun(world)
    world.lark.add(*(mention(f"om_{n}", f"@_user_1 number {n}", at=NOW + n) for n in range(1, 5)))
    world.run(notify=True)
    assert alert_ids() == {f"om_{n}": "" for n in range(1, 5)}
