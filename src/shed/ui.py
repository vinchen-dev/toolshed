"""Local dashboard over http.server: job cards, results as tables, run history, run-now, a tool catalog.

Binds to localhost only and has no authentication, so it must never be exposed on another interface.
With `schedule=True` it also runs the due jobs every minute, which is how the launchd agent uses it.
"""

from __future__ import annotations

import html
import ipaddress
import os
import re
import sys
import threading
import time
import webbrowser
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import parse_qs, urlsplit

from shed import ui_app
from shed.cron import (
    AGENT_INTERVAL_S,
    CRON_FILE,
    STATE_DIR,
    Job,
    RunRecord,
    RunStore,
    append_log,
    cron_lock,
    job_summary,
    load_jobs,
    run_due,
    run_summary,
)
from shed.features import off_tools
from shed.lib.errors import ToolError, UsageError
from shed.lib.output import to_json
from shed.registry import (
    TOOLS_DIR,
    load_all_tools,
    load_tool_module,
    load_tool_part,
    tool_dirs,
)
from shed.tunnels import TunnelManager

if TYPE_CHECKING:
    from shed.setup_report import Machine
from shed.version import current as shed_version

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
REFRESH_S = 30
BUSY_REFRESH_S = 3
EVENT_SETTLE_S = (
    2.0  # a burst of events settles into one run; the delay also lets the agent write its records
)
EVENT_MIN_GAP_S = (
    10.0  # runs start no closer than this, so events never cost more than six snapshots a minute
)
FAVICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><path d="M4 14 16 4l12 10v14H4z" fill="#b45309"/>'
    '<path d="M12 28V18h8v10" fill="#fde68a"/><path d="M2 15 16 3l14 12" fill="none" stroke="#78350f" stroke-width="3"/></svg>'
)
FONT_FILE = Path(__file__).parent / "static" / "inter.woff2"
"""Inter (Rasmus Andersson, SIL Open Font License), latin subset of the variable font as served by Google Fonts v20."""


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def when(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else "-"


def ago(value: datetime, now: datetime) -> str:
    seconds = (now - value).total_seconds()
    if seconds < 45:
        return "just now"
    if seconds < 3600:
        return f"{max(1, round(seconds / 60))} min ago"
    if seconds < 36 * 3600:
        return f"{round(seconds / 3600)} h ago"
    return f"{round(seconds / 86400)} d ago"


def took(ms: int) -> str:
    if ms < 1000:
        return f"{ms} ms"
    if ms < 90_000:
        return f"{ms / 1000:.1f} s"
    return f"{ms // 60000} min {round(ms % 60000 / 1000)} s"


def span(seconds: int) -> str:
    """A stretch of time in words: "under a minute", "14 min", "2 h 05 min"."""
    if seconds < 60:
        return "under a minute"
    minutes = round(seconds / 60)
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h {minutes % 60:02d} min"


def pill(kind: str, text: str) -> str:
    return f'<span class="pill {kind}">{esc(text)}</span>'


# --- tool views -----------------------------------------------------------------------------------

ViewFn = Callable[[str, Sequence[RunRecord], datetime, Mapping[str, str]], str]
RecheckFn = Callable[[Any], float | None]  # a tool's `recheck`: seconds until its job should run again


def tool_view(tool: str, tools_dir: Path) -> tuple[str, ViewFn] | None:
    """(title, view function) from tools/<tool>/view.py, which gives that tool's jobs their own page."""
    found = load_tool_part(tool, "view", tools_dir)
    return None if found is None else (str(getattr(found, "TITLE", tool)), cast(ViewFn, found.view))


# --- tool pages -----------------------------------------------------------------------------------

PageFn = Callable[[Mapping[str, str]], str]
SubmitFn = Callable[[Mapping[str, str]], str]
MAX_FORM_BYTES = 64 * 1024
_LOOPBACK_NAMES = ("localhost", "127.0.0.1", "[::1]")
# Headers a proxy or a tunnel adds. A request typed into a browser on this machine carries none of them.
FORWARDED_HEADERS = (
    "forwarded",
    "x-forwarded-for",
    "x-forwarded-host",
    "x-forwarded-proto",
    "x-real-ip",
    "true-client-ip",
    "cf-connecting-ip",
    "cf-ray",
    "cf-visitor",
    "cdn-loop",
)


@dataclass(frozen=True)
class ToolPage:
    """A tool's page.py. With `TAB_OF` it shows as a tab of that tool's page; `TAB` labels the parent's own tab."""

    title: str
    render: PageFn
    submit: SubmitFn
    tab_of: str = ""
    tab: str = ""
    subtitle: str = ""
    badge: Callable[[], str] | None = None

    @property
    def tabbed(self) -> bool:
        """Whether it takes part in tabs, so its h1 is the dashboard's to write."""
        return bool(self.tab_of or self.tab)

    @property
    def label(self) -> str:
        return self.tab or self.title


def tool_page(tool: str, tools_dir: Path) -> ToolPage | None:
    """tools/<tool>/page.py: a page of the tool's own that can save a setting, or a tab of another's page."""
    found = load_tool_part(tool, "page", tools_dir)
    if found is None:
        return None
    return ToolPage(
        title=str(getattr(found, "TITLE", tool)),
        render=cast(PageFn, found.page),
        submit=cast(SubmitFn, found.submit),
        tab_of=str(getattr(found, "TAB_OF", "")),
        tab=str(getattr(found, "TAB", "")),
        subtitle=str(getattr(found, "SUBTITLE", "")),
        badge=cast("Callable[[], str] | None", getattr(found, "badge", None)),
    )


def tab_groups(pages: Mapping[str, ToolPage]) -> dict[str, list[str]]:
    """Parent tool -> its tabs in order: the pages naming it in TAB_OF, by tool name, then its own last.

    Only one level: a page whose parent is itself a tab, or is absent, stands alone.
    """
    groups: dict[str, list[str]] = {}
    for tool, one in sorted(pages.items()):
        parent = pages.get(one.tab_of)
        if parent is not None and one.tab_of != tool and not parent.tab_of:
            groups.setdefault(one.tab_of, []).append(tool)
    return {parent: [*children, parent] for parent, children in groups.items()}


def tab_head(lead: ToolPage, tabs: Sequence[tuple[str, str, str]], here: str) -> str:
    """The h1 of a page that takes part in tabs, then its tabs as (tool, label, badge) when there are any."""
    small = f" <small>{esc(lead.subtitle)}</small>" if lead.subtitle else ""
    head = f"<h1>{esc(lead.title)}{small}</h1>"
    if not tabs:
        return head
    links = "".join(
        f'<a href="/page/{esc(tool)}"{' aria-current="page"' if tool == here else ""}>{esc(label)}'
        f"{f' <span class="badge">{esc(badge)}</span>' if badge else ''}</a>"
        for tool, label, badge in tabs
    )
    return f'{head}\n<div class="tabs" role="navigation" aria-label="{esc(lead.title)}">{links}</div>'


def local_request(headers: Mapping[str, str], peer: str, port: int, *, post: bool) -> bool:
    """Whether a request came from this machine itself, not through a tunnel, a proxy or another site's form.

    No single sign is promised by a tunnel, so the peer, the Host, the forwarding headers and, for a save,
    the Origin must all agree.
    """
    seen = {name.lower(): value.strip().lower() for name, value in headers.items()}
    try:
        if not ipaddress.ip_address(peer).is_loopback:
            return False
    except ValueError:
        return False
    host = seen.get("host", "")
    if host not in {f"{name}:{port}" for name in _LOOPBACK_NAMES}:
        return False
    if any(name in seen for name in FORWARDED_HEADERS):
        return False
    return not post or seen.get("origin") == f"http://{host}"


# --- server ---------------------------------------------------------------------------------------


def _start_timer(delay: float, fire: Callable[[], None]) -> None:
    timer = threading.Timer(delay, fire)
    timer.daemon = True
    timer.start()


class Coalescer:
    """Turns a burst of events for a named job into at most one run per `min_gap`, after a short `settle` delay.

    The first event of a burst schedules a run `settle` seconds out; events that arrive before it fires are
    absorbed. Each run starts no sooner than `min_gap` after the previous one started, so a busy machine
    cannot drive more than one run per gap; an event inside the gap, or while a run is in flight, still earns
    exactly one more run once the gap allows. The clock and the timer are seams the tests replace."""

    def __init__(
        self,
        run: Callable[[str], None],
        *,
        settle: float,
        min_gap: float,
        clock: Callable[[], float] = time.monotonic,
        schedule: Callable[[float, Callable[[], None]], None] = _start_timer,
    ) -> None:
        self._run = run
        self._settle = settle
        self._min_gap = min_gap
        self._clock = clock
        self._schedule = schedule
        self._lock = threading.Lock()
        self._pending: set[str] = set()
        self._last_start: dict[str, float] = {}

    def event(self, name: str) -> None:
        """Ask for a run of `name`, soon. A no-op while one is already scheduled and not yet started."""
        self.later(name, self._settle)

    def later(self, name: str, delay: float) -> None:
        """Ask for a run of `name` in `delay` seconds, or once the gap allows; a no-op while one is scheduled."""
        with self._lock:
            if name in self._pending:
                return
            now = self._clock()
            earliest = self._last_start.get(name, now - self._min_gap) + self._min_gap
            delay = max(delay, earliest - now)
            self._pending.add(name)
        self._schedule(delay, lambda: self._fire(name))

    def _fire(self, name: str) -> None:
        with self._lock:
            self._pending.discard(name)
            self._last_start[name] = self._clock()
        self._run(name)


class UIServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def server_bind(self) -> None:
        """Bind without http.server's reverse-DNS lookup of the address, which can hang behind a VPN."""
        TCPServer.server_bind(self)
        host, port = self.socket.getsockname()[:2]
        self.server_name = str(host)
        self.server_port = int(port)

    def __init__(
        self,
        address: tuple[str, int],
        *,
        cron_file: Path = CRON_FILE,
        state_dir: Path = STATE_DIR,
        tools_dir: Path = TOOLS_DIR,
        schedule: bool = False,
        tunnels: TunnelManager | None = None,
        event_settle: float = EVENT_SETTLE_S,
        event_min_gap: float = EVENT_MIN_GAP_S,
        home: Path | None = None,
    ) -> None:
        super().__init__(address, Handler)
        self.cron_file = cron_file
        self.tools_dir = tools_dir
        self.state_dir = state_dir
        self.home = home  # the setup checks' home folder; None is the real one, read per request
        self.store = RunStore(state_dir / "runs")
        self.tunnels = tunnels or TunnelManager(state_dir / "tunnels.json")
        self.tunnels.resume()  # the tunnels that were on: still running, or started again after a reboot
        self.lock_file = state_dir / "cron.lock"
        self.log_file = state_dir / "cron.log"
        self.schedule = schedule
        self.notices: dict[str, str] = {}
        self.running: set[str] = set()
        self._views: dict[str, tuple[str, ViewFn] | None] = {}
        self._pages: dict[str, ToolPage | None] = {}
        self._rechecks: dict[str, RecheckFn | None] = {}
        self._stop = threading.Event()
        self._scheduler: threading.Thread | None = None
        self.events = Coalescer(self.run_async, settle=event_settle, min_gap=event_min_gap)

    def url(self) -> str:
        host, port = self.server_address[0], self.server_address[1]
        return f"http://{host}:{port}"

    def jobs(self) -> list[Job]:
        return load_jobs(self.cron_file)

    def view_for(self, tool: str) -> tuple[str, ViewFn] | None:
        if tool not in self._views:
            self._views[tool] = tool_view(tool, self.tools_dir)
        return self._views[tool]

    def views(self, jobs: Sequence[Job] | None = None) -> dict[str, str]:
        """Job name -> page label for every job whose tool ships a view; the job name is added on a clash."""
        off = off_tools(self.tools_dir)
        found = {
            job.name: v[0]
            for job in (self.jobs() if jobs is None else jobs)
            if job.tool not in off and (v := self.view_for(job.tool))
        }
        dupes = {title for title, n in Counter(found.values()).items() if n > 1}
        return {job: f"{title} ({job})" if title in dupes else title for job, title in found.items()}

    def page_for(self, tool: str) -> ToolPage | None:
        if tool not in self._pages:
            self._pages[tool] = tool_page(tool, self.tools_dir)
        return self._pages[tool]

    def tool_pages(self) -> dict[str, ToolPage]:
        """Every switched-on tool whose folder holds a page.py, by tool name."""
        off = off_tools(self.tools_dir)
        return {
            tool: found
            for tool, folder in sorted(tool_dirs(self.tools_dir).items())
            if tool not in off and (folder / "page.py").is_file() and (found := self.page_for(tool))
        }

    def pages(self) -> dict[str, str]:
        """Tool name -> nav label: a page's title, or for a page with tabs its title linked to its first tab."""
        found = self.tool_pages()
        groups = tab_groups(found)
        tabs = {tool for group in groups.values() for tool in group[:-1]}
        return {
            (groups[tool][0] if tool in groups else tool): one.title
            for tool, one in found.items()
            if tool not in tabs
        }

    def tab_head(self, tool: str, one: ToolPage) -> tuple[str, str, str]:
        """(h1 and tabs, document title, nav link to mark) of a tool's page; ('', its title, '') without tabs."""
        if not one.tabbed:
            return "", one.title, ""
        found = self.tool_pages()
        groups = tab_groups(found)
        parent = one.tab_of if tool in groups.get(one.tab_of, ()) else tool
        tabs = groups.get(parent, [])
        lead = found[parent] if tabs else one
        shown = [(name, found[name].label, self._badge(found[name])) for name in tabs]
        return tab_head(lead, shown, tool), lead.title, tabs[0] if tabs else ""

    @staticmethod
    def _badge(one: ToolPage) -> str:
        """The count beside a tab's label; one the tool cannot read is left out rather than failing the page."""
        if one.badge is None:
            return ""
        try:
            return one.badge()
        except ToolError:
            return ""

    def run_jobs(self, *, force: bool = False, only: Sequence[str] = ()) -> list[RunRecord]:
        with cron_lock(self.lock_file):
            records = run_due(self.jobs(), self.store, force=force, only=only, tools_dir=self.tools_dir)
        append_log(self.log_file, records)
        self._ask_again(records)
        return records

    def recheck_for(self, tool: str) -> RecheckFn | None:
        """The tool's `recheck`, which reads a result and says how soon to run that job again; None without one."""
        if tool not in self._rechecks:
            try:
                found = getattr(load_tool_module(tool, self.tools_dir), "recheck", None)
            except UsageError:
                found = None
            self._rechecks[tool] = cast(RecheckFn, found) if callable(found) else None
        return self._rechecks[tool]

    def _ask_again(self, records: Sequence[RunRecord]) -> None:
        """Schedule a follow-up run of each job whose tool's `recheck` asks for one after this result."""
        for record in records:
            if not record.ok:
                continue
            try:
                check = self.recheck_for(record.tool)
                delay = check(record.result) if check else None
            except Exception as exc:  # isolation boundary: a faulty hook never stops the runs
                print(f"recheck: {record.tool}: {exc}", file=sys.stderr)
                continue
            if delay:
                self.events.later(record.job, delay)

    def run_async(self, name: str) -> None:
        """Run one job on a thread; the page the browser refreshes shows the result when it lands."""

        def work() -> None:
            try:
                self.run_jobs(force=True, only=[name])
                self.notices.pop(name, None)
            except ToolError as exc:
                self.notices[name] = str(exc)
            finally:
                self.running.discard(name)

        self.running.add(name)
        self.notices.pop(name, None)
        threading.Thread(target=work, daemon=True, name=f"run-{name}").start()

    def on_event(self, tool: str) -> None:
        """An agent event asks for a soon, coalesced run of every enabled job that runs `tool`.

        A tool with no job, or one the cron file does not name, schedules nothing. A cron file that will not
        parse is reported and dropped, so a stray settings mistake never reaches the agent that posted."""
        try:
            jobs = self.jobs()
        except ToolError as exc:
            print(f"events: {exc}", file=sys.stderr)
            return
        if tool in off_tools(self.tools_dir):
            return  # treated like a tool no job runs
        for job in jobs:
            if job.enabled and job.tool == tool:
                self.events.event(job.name)

    def start_scheduler(self) -> None:
        def loop() -> None:
            while True:
                try:
                    self.run_jobs()
                except (ToolError, OSError) as exc:  # keep the loop alive; the next tick retries
                    print(f"cron: {exc}", file=sys.stderr)
                if self._stop.wait(AGENT_INTERVAL_S):
                    return

        self._scheduler = threading.Thread(target=loop, daemon=True, name="shed-cron")
        self._scheduler.start()

    def stop(self) -> None:
        self._stop.set()
        self.tunnels.close()  # tunnels keep running; the next dashboard picks them up
        self.shutdown()
        self.server_close()


_JOB = re.compile(r"^/jobs/([^/]+)$")
_RUN = re.compile(r"^/jobs/([^/]+)/runs/([^/]+)$")
_RUN_NOW = re.compile(r"^/jobs/([^/]+)/run$")
_EVENT = re.compile(r"^/events/([a-z0-9][a-z0-9-]*)$")
_TUNNEL_ACTION = re.compile(r"^/tunnels/([0-9a-f]+)/(start|stop|restart|remove)$")
_VIEW = re.compile(r"^/view/([^/]+)$")
_PAGE = re.compile(r"^/page/([a-z0-9][a-z0-9-]*)$")
_SETTINGS = re.compile(r"^/settings(?:/([a-z0-9][a-z0-9-]*))?$")
_API_LATEST = re.compile(r"^/api/jobs/([^/]+)/latest$")
_API_RUNS = re.compile(r"^/api/jobs/([^/]+)/runs$")
_API_RUN = re.compile(r"^/api/jobs/([^/]+)/runs/([^/]+)$")
_FIXED_PAGES = ("/", "/tools", "/tunnels", "/setup")


def page_address(path: str) -> bool:
    """Whether `path` names one of the dashboard's pages; the app answers any other address with Not found."""
    return path in _FIXED_PAGES or any(p.match(path) for p in (_JOB, _RUN, _VIEW, _PAGE, _SETTINGS))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        if os.environ.get("SHED_DEBUG"):
            super().log_message(format, *args)

    @property
    def ui(self) -> UIServer:
        return cast(UIServer, self.server)

    def _send(
        self,
        body: str,
        content_type: str = "text/html; charset=utf-8",
        status: int = 200,
        *,
        frame: bool = True,
    ) -> None:
        self._send_bytes(body.encode("utf-8"), content_type, status, frame=frame)

    def _send_bytes(
        self,
        data: bytes,
        content_type: str,
        status: int = 200,
        cache: str = "no-store",
        *,
        frame: bool = True,
    ) -> None:
        """Send one response. ``frame=False`` forbids showing it inside another site's frame."""
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        if not frame:
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, payload: object, status: int = 200) -> None:
        self._send(to_json(payload, compact=True), "application/json", status)

    def _not_found(self, what: str) -> None:
        self._json({"error": what}, 404)

    def _job(self, name: str) -> Job | None:
        return next((job for job in self.ui.jobs() if job.name == name), None)

    def _agent_event(self, tool: str) -> None:
        """An agent lifecycle event: drain and discard the body, answer at once, then ask for a snapshot."""
        remaining = int(self.headers.get("Content-Length") or 0)
        while remaining > 0:  # drained so the connection stays clean; never read into a variable or stored
            chunk = self.rfile.read(min(remaining, 65536))
            if not chunk:
                break
            remaining -= len(chunk)
        if not self._event_is_local():
            self.send_response(HTTPStatus.FORBIDDEN)
            self.end_headers()
            return
        self.send_response(HTTPStatus.NO_CONTENT)
        self.end_headers()
        self.ui.on_event(tool)

    def _event_is_local(self) -> bool:
        """An agent's hook posts from this machine with no Origin; a tunnel, a proxy or another site's form fails."""
        headers, peer = dict(self.headers.items()), str(self.client_address[0])
        port = self.ui.server_address[1]
        if not local_request(headers, peer, port, post=False):
            return False
        has_origin = any(name.lower() == "origin" for name in headers)
        return not has_origin or local_request(headers, peer, port, post=True)

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        path = url.path.rstrip("/") or "/"
        query = parse_qs(url.query)
        ui = self.ui
        if path == "/api/ui" or path.startswith("/api/ui/"):
            from shed import ui_api  # local: it imports this module

            return ui_api.get(self, path, query)
        try:
            if path in ("/favicon.svg", "/favicon.ico"):
                self._send(FAVICON, "image/svg+xml")
            elif path == "/static/inter.woff2":
                self._send_bytes(
                    FONT_FILE.read_bytes(), "font/woff2", cache="public, max-age=31536000, immutable"
                )
            elif path.startswith(ui_app.ASSETS_PREFIX):
                found = ui_app.asset(path[len(ui_app.ASSETS_PREFIX) :])
                if found is None:
                    return self._not_found(path)
                self._send_bytes(*found, cache="public, max-age=31536000, immutable")
            elif path == "/health":
                self._json(
                    {
                        "ok": True,
                        "schedule": ui.schedule,
                        "running": sorted(ui.running),
                        "pid": os.getpid(),
                        "version": shed_version(),
                    }
                )
            elif path == "/api/stamp":
                self._json({"stamp": ui.store.stamp()})
            elif path == "/api/tunnels":
                self._json({"cloudflared": ui.tunnels.install_state(), "tunnels": ui.tunnels.statuses()})
            elif path == "/api/jobs":
                off = off_tools(ui.tools_dir)
                self._json([job_summary(job, ui.store, ui.running, off) for job in ui.jobs()])
            elif path == "/api/tools":
                off = off_tools(ui.tools_dir)
                tools = [tool for tool in load_all_tools(ui.tools_dir) if tool.name not in off]
                self._json(
                    [
                        {"name": t.name, "description": t.description, "input": t.input.model_json_schema()}
                        for t in tools
                    ]
                )
            elif m := _API_LATEST.match(path):
                record = ui.store.latest(m.group(1))
                self._json(record, 200) if record else self._json({"error": "no runs"}, 404)
            elif m := _API_RUNS.match(path):
                limit = int(query.get("limit", ["20"])[0])
                self._json(
                    [{"id": stem, **run_summary(r)} for stem, r in ui.store.entries(m.group(1), limit)]
                )
            elif m := _API_RUN.match(path):
                record = ui.store.get(m.group(1), m.group(2))
                self._json(record, 200) if record else self._json({"error": "no such run"}, 404)
            elif path.startswith(("/api/", "/static/", "/events/")):
                self._not_found(path)
            else:
                self._entry(HTTPStatus.OK if page_address(path) else HTTPStatus.NOT_FOUND)
        except ToolError as exc:
            self._json({"error": str(exc)}, 500)

    def _entry(self, status: int) -> None:
        """The app, which draws whichever page the address names; it holds actions, so it is never framed."""
        self._send_bytes(ui_app.entry(), "text/html; charset=utf-8", status, frame=False)

    def _form_values(self) -> dict[str, list[str]]:
        """The posted form, every value of each field."""
        length = int(self.headers.get("Content-Length") or 0)
        return parse_qs(self.rfile.read(length).decode("utf-8", "replace")) if length else {}

    def _machine(self) -> Machine:
        from shed.setup_report import (
            Machine,
        )  # local: setup_report imports shed.update, which imports this module

        return Machine.here(self.ui.tools_dir, self.ui.state_dir, self.ui.cron_file, home=self.ui.home)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path.rstrip("/") or "/"
        if path.startswith("/api/ui/"):
            from shed import ui_actions  # local: it imports this module

            return ui_actions.post(self, path)
        if m := _EVENT.match(path):
            return self._agent_event(m.group(1))
        self._not_found(path)


def serve_ui(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    *,
    schedule: bool = False,
    open_browser: bool = False,
    cron_file: Path = CRON_FILE,
    state_dir: Path = STATE_DIR,
) -> None:
    """Serve the dashboard until interrupted. With `schedule`, also run due jobs every minute."""
    try:
        server = UIServer((host, port), cron_file=cron_file, state_dir=state_dir, schedule=schedule)
    except OSError as exc:
        raise ToolError(
            f"cannot listen on {host}:{port}: {exc.strerror or exc}. If the launchd agent is installed it is "
            f"already serving there; run `shed cron` to check, or pick another --port."
        ) from exc
    if schedule:
        server.start_scheduler()
    print(
        f"shed ui at {server.url()}" + (", running due jobs every minute" if schedule else ""),
        file=sys.stderr,
    )
    if open_browser:
        webbrowser.open(server.url())
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
