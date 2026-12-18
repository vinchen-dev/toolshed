"""The dashboard app's private JSON API: `/api/ui` plus a page's address gives that page's data.

The app changes with these answers, so nothing outside the dashboard should read them; agents use the
documented `/api/*` endpoints instead. A page the app does not draw itself yet is an embedded page: its
answer holds the HTML the server built for it (`kind` "html"). Its actions are in `ui_actions`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from shed import cron, ui, ui_app, ui_data, ui_settings
from shed.cron import health
from shed.features import off_message, off_tools
from shed.lib.errors import ToolError
from shed.registry import load_tool_part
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
    job = named_job(handler, m.group(1))
    return _data(srv, job.name, ui_data.job_page(srv, job), busy=job.name in srv.running)


def _view(handler: ui.Handler, m: re.Match[str], query: Mapping[str, str], now: datetime) -> dict[str, Any]:
    srv = handler.ui
    job = named_job(handler, m.group(1))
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


def named_job(handler: ui.Handler, name: str) -> ui.Job:
    """The job the address names, or 404."""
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
