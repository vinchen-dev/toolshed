"""Which features are switched on for this machine.

A feature is a top-level tools/ folder with a feature.toml (title, description, starter, needs). Each
machine's chosen features live in ~/.config/shed/features.toml; while none is saved, the starter set is on.
"""

from __future__ import annotations

import json
import os
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, TypeGuard

from shed.lib.errors import ShedError, ToolError, UsageError
from shed.registry import MANIFEST, TOOLS_DIR, feature_names, list_groups

LIST_HEADER = (
    "# Features switched on for this machine; written by `shed features` and the dashboard's Settings page.\n"
)
NOT_A_LIST = "its `on` is not a list of feature names"

type Reason = Literal["chosen", "starter", "needed"]


def features_file() -> Path:
    """This machine's list: $SHED_FEATURES_FILE, else ~/.config/shed/features.toml; read when called."""
    return Path(os.environ.get("SHED_FEATURES_FILE") or Path.home() / ".config" / "shed" / "features.toml")


@dataclass(frozen=True, slots=True)
class Feature:
    name: str
    title: str
    description: str
    starter: bool
    needs: tuple[str, ...]
    tools: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FeatureState:
    feature: Feature
    on: bool
    reason: Reason | None
    """Chosen in the list, in the starter set while no list is saved, or needed by one that is on."""
    needed_by: tuple[str, ...]
    """The switched-on features that need this one."""


@dataclass(frozen=True, slots=True)
class Choice:
    states: dict[str, FeatureState]
    saved: bool
    """Whether this machine has a readable list; without one the starter set is on."""
    listed: tuple[str, ...]
    """The names the list holds, unknown ones included, or the starter set when none is saved."""
    problems: list[str]
    broken: str | None
    """Why the list can't be read, or None."""

    def on(self) -> list[str]:
        return [name for name, state in self.states.items() if state.on]


def _is_names(value: object) -> TypeGuard[list[str]]:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _feature(name: str, data: Mapping[str, Any], tools: Sequence[str]) -> Feature:
    title, description, starter, needs = (
        data.get(key) for key in ("title", "description", "starter", "needs")
    )
    complete = isinstance(title, str) and isinstance(description, str) and isinstance(starter, bool)
    if not complete or not _is_names(needs):
        raise ShedError(
            f"tools/{name}/{MANIFEST} needs a title and a description (text), starter (true or false) "
            "and needs (a list of feature names)"
        )
    return Feature(name, str(title), str(description), bool(starter), tuple(needs), tuple(tools))


def manifests(tools_dir: Path = TOOLS_DIR) -> dict[str, Feature]:
    """Every feature in the tree, in name order, from its manifest; a malformed manifest is an error."""
    tools = list_groups(tools_dir)
    found: dict[str, Feature] = {}
    for name in feature_names(tools_dir):
        try:
            data = tomllib.loads((tools_dir / name / MANIFEST).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:  # ValueError covers bad TOML and text that is not UTF-8
            raise ShedError(f"tools/{name}/{MANIFEST} can't be read: {exc}") from exc
        found[name] = _feature(name, data, tools.get(name, []))
    for feature in found.values():
        for need in feature.needs:
            if need not in found:
                raise ShedError(f"tools/{feature.name}/{MANIFEST} needs {need}, which is not a feature")
    return found


def _read_list(path: Path) -> tuple[list[str] | None, str | None]:
    """(the names listed, None), (None, None) when there is no list, or (None, why it can't be read)."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, None
    except UnicodeDecodeError:
        return None, "it is not UTF-8 text"
    except OSError as exc:
        return None, f"it can't be read ({exc.strerror or exc})"
    try:
        listed = tomllib.loads(text).get("on")
    except tomllib.TOMLDecodeError as exc:
        return None, f"it is not valid TOML ({exc})"
    return (listed, None) if _is_names(listed) else (None, NOT_A_LIST)


def _with_needs(names: Iterable[str], features: Mapping[str, Feature]) -> set[str]:
    """The names plus every feature they need, directly or through another."""
    on: set[str] = set()
    pending = list(names)
    while pending:
        name = pending.pop()
        if name not in on:
            on.add(name)
            pending += features[name].needs
    return on


def choice(tools_dir: Path = TOOLS_DIR, path: Path | None = None) -> Choice:
    """Which features are on for this machine, why, and what is wrong with its list."""
    features = manifests(tools_dir)
    path = path or features_file()
    listed, broken = _read_list(path)
    saved = listed is not None
    if listed is None:
        listed = [name for name, feature in features.items() if feature.starter]
    problems = (
        [f"the features list `{path}` can't be read: {broken}; the starter set is on until it is fixed"]
        if broken
        else []
    )
    problems += [
        f"the features list names {name}, which is not a feature; `shed features off {name}` removes it"
        for name in listed
        if name not in features
    ]
    chosen = [name for name in listed if name in features]
    on = _with_needs(chosen, features)
    states: dict[str, FeatureState] = {}
    for name, feature in features.items():
        needed_by = tuple(sorted(other for other in on if name in features[other].needs))
        reason: Reason | None = None
        if name in chosen:
            reason = "chosen" if saved else "starter"
        elif name in on:
            reason = "needed"
        states[name] = FeatureState(feature, name in on, reason, needed_by)
    return Choice(states, saved, tuple(listed), problems, broken)


def _and(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _needed(name: str, needers: Sequence[str]) -> str:
    one = len(needers) == 1
    return (
        f"{name} is needed by {_and(needers)}, which {'is' if one else 'are'} on. Switch {_and(needers)} off "
        f"first, or {'both' if one else 'all'} at once: `shed features off {' '.join([*needers, name])}`."
    )


def readable_choice(tools_dir: Path = TOOLS_DIR, path: Path | None = None) -> Choice:
    """The current choice, refusing when the list can't be read, so nothing acts on a guess."""
    path = path or features_file()
    now = choice(tools_dir, path)
    if now.broken:
        raise ToolError(f"Can't read the features list {path}: {now.broken}. Fix or delete it, then rerun.")
    return now


def unknown_feature(name: str, now: Choice) -> UsageError:
    return UsageError(f'Unknown feature "{name}" (features: {", ".join(now.states)})')


def _write(path: Path, names: Iterable[str]) -> None:
    """Write the list in one step, so a reader never sees half of it."""
    listed = ", ".join(json.dumps(name) for name in sorted(set(names)))
    tmp = path.with_name(f"{path.name}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(f"{LIST_HEADER}on = [{listed}]\n", encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:
        raise ToolError(f"Could not write the features list {path}: {exc.strerror or exc}") from exc


def switch_on(names: Sequence[str], tools_dir: Path = TOOLS_DIR, path: Path | None = None) -> Choice:
    """Add the names to this machine's list; what they need comes on with them."""
    path = path or features_file()
    now = readable_choice(tools_dir, path)
    for name in names:
        if name not in now.states:
            raise unknown_feature(name, now)
    _write(path, [*now.listed, *names])
    return choice(tools_dir, path)


def switch_off(names: Sequence[str], tools_dir: Path = TOOLS_DIR, path: Path | None = None) -> Choice:
    """Remove the names from this machine's list, refusing while a feature that stays on needs one of them."""
    path = path or features_file()
    now = readable_choice(tools_dir, path)
    for name in names:
        if name not in now.states and name not in now.listed:
            raise unknown_feature(name, now)
    features = {name: state.feature for name, state in now.states.items()}
    remaining = [name for name in now.listed if name not in names]
    still_on = _with_needs([name for name in remaining if name in features], features)
    for name in sorted(set(names) & still_on):
        needers = sorted(other for other in still_on if name in features[other].needs and other not in names)
        raise UsageError(_needed(name, needers))
    _write(path, remaining)
    return choice(tools_dir, path)


def off_tools(tools_dir: Path = TOOLS_DIR, path: Path | None = None) -> dict[str, str]:
    """Each tool in a switched-off feature, to that feature; a tool missing here is on (or unknown)."""
    now = choice(tools_dir, path)
    return {tool: name for name, state in now.states.items() if not state.on for tool in state.feature.tools}


def off_message(tool: str, feature: str) -> str:
    return (
        f"{tool} is in the {feature} feature, which is off on this machine. "
        f"Switch it on with `shed features on {feature}`."
    )


def require_tool_on(tool: str, tools_dir: Path = TOOLS_DIR, path: Path | None = None) -> None:
    """Refuse a tool whose feature is switched off, saying how to switch it back on."""
    feature = off_tools(tools_dir, path).get(tool)
    if feature:
        raise UsageError(off_message(tool, feature))
