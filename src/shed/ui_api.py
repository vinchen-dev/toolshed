"""The dashboard app's private JSON API: `/api/ui` plus a page's address gives that page's data.

The app changes with these answers, so nothing outside the dashboard should read them; agents use the
documented `/api/*` endpoints instead. A page the app does not draw itself yet is an embedded page: its
answer holds the HTML the server built for it (`kind` "html").
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any
from urllib.parse import quote

from shed import cron, setup_button, ui, ui_app, ui_data, ui_settings
from shed.cron import health
from shed.features import choice, off_message, off_tools, switch_off, switch_on, unknown_feature
from shed.lib.errors import ShedError, ToolError, UsageError
from shed.registry import SHED_ROOT, load_tool_part
from shed.version import current as shed_version

PREFIX = "/api/ui"


class Refused(Exception):
    """A request answered with an error instead of data."""

    def __init__(self, status: int, error: str, **more: str) -> None:
        super().__init__(error)
        self.status = status
        self.payload = {"error": error, **more}


def get(handler: ui.Handler, path: str, query: Mapping[str, list[str]]) -> None:
    """Answer one GET under the prefix with JSON."""
    address = path[len(PREFIX) :] or "/"
    try:
        if address == "/shell":
            return handler._json(shell(handler.ui))
        handler._json(page(handler, address, {k: v[0] for k, v in query.items() if v}))
    except Refused as exc:
        handler._json(exc.payload, exc.status)
    except ToolError as exc:
        handler._json({"error": str(exc)}, 500)


def shell(srv: ui.UIServer) -> dict[str, Any]:
    """What every page's frame shows: the version, the scheduler, the nav links, the health strip and stamp.

    An unreadable cron file leaves out the view links and the strip rather than failing every page."""
    jobs: list[cron.Job] = []
    views: dict[str, str] = {}
    strip: dict[str, Any] | None = None
    try:
        jobs = srv.jobs()
    except ToolError:
        pass
    else:
        views, strip = srv.views(jobs), health(jobs, srv.store, srv.running, srv.tools_dir)
    pages = srv.pages()
    return {
        "version": shed_version(),
        "scheduler": srv.schedule,
        "views": views,
        "pages": pages,
        "icons": _icons(srv, jobs, views, pages),
        "strip": strip,
        "stamp": srv.store.stamp(),
        "build": ui_app.build_id(),
    }


def _icons(
    srv: ui.UIServer, jobs: list[cron.Job], views: Mapping[str, str], pages: Mapping[str, str]
) -> dict[str, str]:
    """Nav link address -> the `ICON` its view or page declares; a tab group's link takes its lead page's."""
    tool_of = {job.name: job.tool for job in jobs}
    lead = {group[0]: parent for parent, group in ui.tab_groups(srv.tool_pages()).items()}
    found = {f"/view/{job}": _icon(srv, tool_of[job], "view") for job in views}
    found |= {f"/page/{key}": _icon(srv, lead.get(key, key), "page") for key in pages}
    return {address: name for address, name in found.items() if name}


def _icon(srv: ui.UIServer, tool: str, part: str) -> str:
    """The `ICON` of tools/<tool>/<part>.py, or "" when it declares none or not as a string."""
    name = getattr(load_tool_part(tool, part, srv.tools_dir), "ICON", "")
    return name if isinstance(name, str) else ""


PageFn = Callable[["ui.Handler", re.Match[str], Mapping[str, str], datetime], dict[str, Any]]


def page(handler: ui.Handler, address: str, query: Mapping[str, str]) -> dict[str, Any]:
    """The answer for one page address; an address that names no page is refused with 404."""
    now = cron.local_now()
    for pattern, build in _PAGES:
        if m := pattern.match(address):
            return build(handler, m, query, now)
    raise Refused(404, address)


def _answer(srv: ui.UIServer, title: str, html: str, *, busy: bool = False, **more: str) -> dict[str, Any]:
    """An embedded page: the HTML the server builds for it."""
    return {**_page_head(srv, title, busy), "kind": "html", "html": html, **more}


def _data(srv: ui.UIServer, title: str, data: dict[str, Any], *, busy: bool = False) -> dict[str, Any]:
    """A page the app draws itself from `data`."""
    return {**_page_head(srv, title, busy), "kind": "data", "data": data}


def _page_head(srv: ui.UIServer, title: str, busy: bool) -> dict[str, Any]:
    refresh = ui.BUSY_REFRESH_S if busy else ui.REFRESH_S
    return {"title": title, "refresh_s": refresh, "stamp": srv.store.stamp()}


def _jobs(handler: ui.Handler, m: re.Match[str], query: Mapping[str, str], now: datetime) -> dict[str, Any]:
    srv = handler.ui
    return _data(srv, "jobs", ui_data.jobs_page(srv), busy=bool(srv.running))


def _tools(handler: ui.Handler, m: re.Match[str], query: Mapping[str, str], now: datetime) -> dict[str, Any]:
    return _data(handler.ui, "tools", ui_data.tools_page(handler.ui.tools_dir))


def _tunnels(
    handler: ui.Handler, m: re.Match[str], query: Mapping[str, str], now: datetime
) -> dict[str, Any]:
    tunnels = handler.ui.tunnels
    busy = tunnels.install_state() == "installing" or any(
        t.state in ("starting", "unreachable") for t in tunnels.statuses()
    )
    page = ui_data.tunnels_page(tunnels, handler.ui.server_address[1])
    return _data(handler.ui, "tunnels", page, busy=busy)


def _settings(
    handler: ui.Handler, m: re.Match[str], query: Mapping[str, str], now: datetime
) -> dict[str, Any]:
    """One tab of the Settings page, This machine when the address names none, with the setup strip."""
    tab = m.group(1) or "machine"
    local_only(handler, f"/settings/{tab}", "This page shows how this machine is set up")
    found = ui_settings.settings_page(handler.ui, handler._machine(), tab, dict(query), now)
    if found is None:
        raise Refused(404, f"settings tab {tab}")
    data, strip = found
    return {**_data(handler.ui, "settings", data), "strip": strip}


def _job(handler: ui.Handler, m: re.Match[str], query: Mapping[str, str], now: datetime) -> dict[str, Any]:
    srv = handler.ui
    job = _named_job(handler, m.group(1))
    return _data(srv, job.name, ui_data.job_page(srv, job), busy=job.name in srv.running)


def _view(handler: ui.Handler, m: re.Match[str], query: Mapping[str, str], now: datetime) -> dict[str, Any]:
    srv = handler.ui
    job = _named_job(handler, m.group(1))
    if feature := off_tools(srv.tools_dir).get(job.tool):
        raise Refused(404, off_message(job.tool, feature))
    found = srv.view_for(job.tool)
    if found is None:
        raise Refused(404, f"{job.tool} has no dashboard page")
    title, view = found
    runs = [record for _, record in srv.store.entries(job.name, job.keep)]
    return _answer(srv, title, view(job.name, runs, now, query))


def _tool_page(
    handler: ui.Handler, m: re.Match[str], query: Mapping[str, str], now: datetime
) -> dict[str, Any]:
    srv, tool = handler.ui, m.group(1)
    local_only(handler, f"/page/{tool}", "This page changes settings")
    if feature := off_tools(srv.tools_dir).get(tool):
        raise Refused(404, off_message(tool, feature))
    found = srv.page_for(tool)
    if found is None:
        raise Refused(404, f"{tool} has no page")
    head, title, current = srv.tab_head(tool, found)
    return _answer(srv, title, found.render(query), head=head, current=current)


def _run(handler: ui.Handler, m: re.Match[str], query: Mapping[str, str], now: datetime) -> dict[str, Any]:
    job, stem = m.group(1), m.group(2)
    found = handler.ui.store.get(job, stem)
    if found is None:
        raise Refused(404, f"run {stem} of {job}")
    return _data(handler.ui, f"{job} {stem}", {"job": job, "id": stem, "record": ui_data.record(found)})


def local_only(handler: ui.Handler, back: str, what: str, *, post: bool = False) -> None:
    """Refuse with 403 anything but a request from this machine; ``back`` is the address to open locally."""
    port = handler.ui.server_address[1]
    if ui.local_request(dict(handler.headers.items()), str(handler.client_address[0]), port, post=post):
        return
    where = f"http://localhost:{port}{back}"
    raise Refused(403, f"{what}, so it only answers this machine. Open it at {where}.", local_url=where)


def _named_job(handler: ui.Handler, name: str) -> ui.Job:
    job = handler._job(name)
    if job is None:
        raise Refused(404, f"job {name}")
    return job


_PAGES: tuple[tuple[re.Pattern[str], PageFn], ...] = (
    (re.compile(r"^/$"), _jobs),
    (re.compile(r"^/tools$"), _tools),
    (re.compile(r"^/tunnels$"), _tunnels),
    (ui._SETTINGS, _settings),
    (ui._JOB, _job),
    (ui._VIEW, _view),
    (ui._PAGE, _tool_page),
    (ui._RUN, _run),
)


# --- actions: POST `/api/ui` + the address a form posted to ------------------------------------------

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
    job = _named_job(handler, m.group(1))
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
