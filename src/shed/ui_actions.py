"""The dashboard app's actions: a form the app posts to `/api/ui` plus the address it posted to.

Each answers JSON (`{}`, a notice, a location to open, or an error with its status) and this machine only.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from shed import setup_button, ui, ui_settings
from shed.features import choice, off_message, off_tools, switch_off, switch_on, unknown_feature
from shed.lib.errors import ShedError, ToolError, UsageError
from shed.registry import SHED_ROOT
from shed.ui_api import PREFIX, Refused, local_only, named_job

Form = dict[str, list[str]]
ActionFn = Callable[["ui.Handler", re.Match[str], Form], dict[str, Any]]
NOTHING_TICKED = "Nothing was ticked, so nothing was removed."


def post(handler: ui.Handler, path: str) -> None:
    """Run one action and answer JSON: `{}`, a notice, a location to open, or an error with its status.

    Every action answers this machine only, and its form is measured before it is read."""
    address = path[len(PREFIX) :] or "/"
    try:
        for pattern, back, what, act in _ACTIONS:
            if m := pattern.match(address):
                local_only(handler, back(m), what, post=True)
                return handler._json(act(handler, m, _read_form(handler)))
        raise Refused(404, address)
    except Refused as exc:
        handler._json(exc.payload, exc.status)
    except ToolError as exc:  # what the action needed could not be read, such as a broken cron file
        handler._json({"error": str(exc)}, 500)


def _read_form(handler: ui.Handler) -> Form:
    """The posted form; a body over the limit, or of no stated length, is refused before it is parsed."""
    raw = handler.headers.get("Content-Length") or "0"
    if not raw.isdigit() or int(raw) > ui.MAX_FORM_BYTES:
        handler.rfile.read(min(int(raw), 16 * ui.MAX_FORM_BYTES) if raw.isdigit() else 0)
        raise Refused(413, "That form is too large.")
    return handler._form_values()


def _first(form: Form) -> dict[str, str]:
    return {name: values[0] for name, values in form.items() if values}


def _run_now(handler: ui.Handler, m: re.Match[str], form: Form) -> dict[str, Any]:
    """Start a job on its own thread. A refusal (its feature is off, or a tick holds the lock) is the job's
    notice, shown on its page."""
    srv = handler.ui
    job = named_job(handler, m.group(1))
    if feature := off_tools(srv.tools_dir).get(job.tool):
        srv.notices[job.name] = off_message(job.tool, feature)
    else:
        srv.run_async(job.name)
    return {}


def _tunnel_work(work: Callable[[], object]) -> dict[str, Any]:
    try:
        work()
    except KeyError as exc:
        raise Refused(400, f"no tunnel {exc}") from None
    except (ValueError, RuntimeError) as exc:
        raise Refused(400, str(exc)) from None
    return {}


def _tunnel_add(handler: ui.Handler, m: re.Match[str], form: Form) -> dict[str, Any]:
    tunnels, one = handler.ui.tunnels, _first(form)

    def add() -> None:
        row = tunnels.add(one.get("target", ""), one.get("label"))
        if one.get("start"):
            tunnels.start(row.id)

    return _tunnel_work(add)


def _tunnel_install(handler: ui.Handler, m: re.Match[str], form: Form) -> dict[str, Any]:
    return _tunnel_work(handler.ui.tunnels.install)


def _tunnel_act(handler: ui.Handler, m: re.Match[str], form: Form) -> dict[str, Any]:
    tunnels, tunnel_id = handler.ui.tunnels, m.group(1)
    act = {"start": tunnels.start, "stop": tunnels.stop, "restart": tunnels.restart, "remove": tunnels.remove}
    return _tunnel_work(lambda: act[m.group(2)](tunnel_id))


def _setup_run(handler: ui.Handler, m: re.Match[str], form: Form) -> dict[str, Any]:
    """The This machine tab's button: open Terminal on the setup script."""
    try:
        return {"notice": setup_button.run_setup(handler.ui.state_dir, SHED_ROOT, sys.platform)}
    except ToolError as exc:
        raise Refused(400, str(exc)) from None


def _setup_feature(handler: ui.Handler, m: re.Match[str], form: Form) -> dict[str, Any]:
    """A feature's switch; switching off one that still has something installed opens the uninstall pop-up."""
    from shed.uninstall import installed  # local: uninstall imports shed.update, which imports shed.ui

    one, tools = _first(form), handler.ui.tools_dir
    name, state = one.get("name", ""), one.get("state", "")
    try:
        if state not in ("on", "off"):
            raise UsageError(f'Unknown state "{state}" (on or off)')
        if state == "on":
            switch_on([name], tools)
        elif (left := switch_off([name], tools).states.get(name)) and installed(
            left.feature, handler._machine()
        ):
            return {"location": f"/settings/features?uninstall={quote(name)}"}
    except ShedError as exc:
        raise Refused(400, str(exc)) from None
    return {}


def _setup_uninstall(handler: ui.Handler, m: re.Match[str], form: Form) -> dict[str, Any]:
    """The pop-up's button: open Terminal on `shed features uninstall` for the ticked kinds of piece."""
    from shed.uninstall import check_pieces  # local: uninstall imports shed.update, which imports shed.ui

    srv = handler.ui
    name, pieces = (form.get("name") or [""])[0], form.get("remove", [])
    try:
        now = choice(srv.tools_dir)
        if name not in now.states:
            raise unknown_feature(name, now)
        check_pieces(pieces)
        if not pieces:
            return {"notice": NOTHING_TICKED}
        return {"notice": setup_button.run_uninstall(srv.state_dir, SHED_ROOT, sys.platform, name, pieces)}
    except ShedError as exc:
        raise Refused(400, str(exc)) from None


def _submit(
    handler: ui.Handler, tool: str, find: Callable[[], ui.SubmitFn | None], missing: str, form: Form
) -> dict[str, Any]:
    """Hand a form to the submit() `find` loads once the tool's feature is known to be on; its answer is the
    notice, its ToolError the error, and nothing found answers 404 with `missing`."""
    if feature := off_tools(handler.ui.tools_dir).get(tool):
        raise Refused(404, off_message(tool, feature))
    submit = find()
    if submit is None:
        raise Refused(404, missing)
    try:
        return {"notice": submit(_first(form))}
    except ToolError as exc:
        raise Refused(400, str(exc)) from None


def _page_save(handler: ui.Handler, m: re.Match[str], form: Form) -> dict[str, Any]:
    """A save on a tool's own page."""
    tool = m.group(1)

    def find() -> ui.SubmitFn | None:
        found = handler.ui.page_for(tool)
        return found.submit if found else None

    return _submit(handler, tool, find, f"{tool} has no page", form)


def _settings_save(handler: ui.Handler, m: re.Match[str], form: Form) -> dict[str, Any]:
    """A save in a card on Settings, by the tool the address names in the feature it names."""
    feature, tool = m.group(1), m.group(2)

    def find() -> ui.SubmitFn | None:
        found = ui_settings.settings_target(handler.ui.tools_dir, feature, tool)
        return found.submit if found else None

    return _submit(handler, tool, find, f"{tool} has no settings in {feature}", form)


def _fixed(address: str) -> Callable[[re.Match[str]], str]:
    return lambda m: address


TUNNELS_WHAT = "This form controls tunnels"
_ACTIONS: tuple[tuple[re.Pattern[str], Callable[[re.Match[str]], str], str, ActionFn], ...] = (
    (ui._RUN_NOW, lambda m: f"/jobs/{m.group(1)}", "This form starts a job", _run_now),
    (re.compile(r"^/tunnels$"), _fixed("/tunnels"), TUNNELS_WHAT, _tunnel_add),
    (re.compile(r"^/tunnels/install$"), _fixed("/tunnels"), TUNNELS_WHAT, _tunnel_install),
    (ui._TUNNEL_ACTION, _fixed("/tunnels"), TUNNELS_WHAT, _tunnel_act),
    (
        re.compile(r"^/setup/run$"),
        _fixed("/settings/machine"),
        "This button sets up this machine",
        _setup_run,
    ),
    (
        re.compile(r"^/setup/feature$"),
        _fixed("/settings/features"),
        "This switch changes what this machine runs",
        _setup_feature,
    ),
    (
        re.compile(r"^/setup/uninstall$"),
        _fixed("/settings/features"),
        "This button uninstalls a feature",
        _setup_uninstall,
    ),
    (ui._PAGE, lambda m: f"/page/{m.group(1)}", "This page changes settings", _page_save),
    (
        re.compile(r"^/settings/([a-z0-9-]+)/([a-z0-9-]+)$"),
        lambda m: f"/settings/{m.group(1)}",
        "This page changes settings",
        _settings_save,
    ),
)
