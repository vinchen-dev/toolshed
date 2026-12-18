"""The data of the pages the dashboard app draws itself, built from what each page used to render."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from shed.args import describe_flags
from shed.cron import CRON_FILE, Job, RunRecord, job_summary, next_due, run_summary
from shed.define import SetupSection
from shed.features import off_tools
from shed.lib.output import to_json
from shed.lib.setup_rows import counted
from shed.registry import list_groups, load_all_tools
from shed.ui import span, when

if TYPE_CHECKING:
    from datetime import datetime

    from shed.setup_report import FeatureRow, Machine
    from shed.tunnels import TunnelManager, TunnelStatus
    from shed.ui import UIServer
    from shed.uninstall import Piece

HISTORY = 50
RECENT = 24  # runs per job in the Jobs table's run strip
_FENCE = re.compile(r"^```.*$", re.MULTILINE)
_ISO = re.compile(r"^(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)(?:\.\d+)?(?:[+-]\d\d:\d\d|Z)?$")

SAMPLE_CONFIG = """[jobs.repo-status]
tool = "git-context"
every = "10m"
args = { commits = 5 }
cwd = "~/Desktop/Projects/tool-shed"
keep = 300"""


def jobs_page(srv: UIServer) -> dict[str, Any]:
    """Each job's state with its view's label and its last runs, the runs kept for jobs no longer configured,
    and with no jobs yet, the cron file and a sample to add one."""
    jobs = srv.jobs()
    off = off_tools(srv.tools_dir)
    views = srv.views(jobs)
    page: dict[str, Any] = {
        "jobs": [
            {
                **job_summary(job, srv.store, srv.running, off),
                "view": views.get(job.name),
                "recent": recent(srv, job),
            }
            for job in jobs
        ],
        "orphans": sorted(set(srv.store.jobs()) - {job.name for job in jobs}),
        "cron_file": str(srv.cron_file),
    }
    if not jobs:
        page["sample_config"] = SAMPLE_CONFIG
    return page


def recent(srv: UIServer, job: Job) -> list[dict[str, Any]]:
    """The job's last RECENT runs, oldest first, as the Jobs table's run strip draws them."""
    return [{"started": r.started, "ok": r.ok} for _, r in reversed(srv.store.entries(job.name, RECENT))]


def plain(text: str) -> str:
    """Drop the Markdown fences and bold markers tools put in terminal output; they read badly in a <pre>."""
    return _FENCE.sub("", text).replace("**", "").strip("\n")


def record(run: RunRecord) -> dict[str, Any]:
    """A run as its page shows it: the record, its CLI text without Markdown, and its result as JSON."""
    return {
        **run.model_dump(mode="json"),
        "text": plain(run.rendered),
        "json": to_json(run.result, compact=False),
    }


def job_page(srv: UIServer, job: Job) -> dict[str, Any]:
    """A job's settings, its latest result, its history and the notice a refused run-now left."""
    latest = srv.store.latest(job.name)
    settings = {
        "tool": job.tool,
        "every": job.every,
        "keep": job.keep,
        "cwd": job.cwd or "~",
        "enabled": job.enabled,
    }
    return {
        "job": {"name": job.name, **settings, "args": job.args},
        "running": job.name in srv.running,
        "notice": srv.notices.get(job.name),
        "view": srv.views([job]).get(job.name),
        "off_feature": off_tools(srv.tools_dir).get(job.tool),
        "latest": record(latest) if latest else None,
        "next_due": next_due(job, latest),
        "runs": srv.store.count(job.name),
        "history": [{"id": stem, **run_summary(r)} for stem, r in srv.store.entries(job.name, HISTORY)],
        "cron_file": str(CRON_FILE),  # as the server-built page named it
    }


def fmt_scalar(value: object) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, str):
        m = _ISO.match(value)
        return f"{m.group(1)} {m.group(2)}" if m else value
    return str(value)


def first_sentence(text: str) -> str:
    return re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0]


def tools_page(tools_dir: Path) -> dict[str, Any]:
    """Every switched-on tool by feature with its MCP server, then each tool's flags and examples."""
    from shed.update import server_names  # local: update imports the job tools, which import shed.ui

    off = off_tools(tools_dir)
    switched_off = sorted(set(off.values()))
    tools = {tool.name: tool for tool in load_all_tools(tools_dir) if tool.name not in off}
    groups = {folder: names for folder, names in list_groups(tools_dir).items() if folder not in switched_off}
    servers = server_names(list(groups))
    features = [
        {
            "name": folder,
            "server": servers[folder],
            "tools": [
                {
                    "name": name,
                    "summary": first_sentence(tools[name].description),
                    "example": tools[name].examples[0] if tools[name].examples else None,
                }
                for name in sorted(groups[folder])
            ],
        }
        for folder in sorted(groups)
    ]
    details = [
        {
            "name": tool.name,
            "description": tool.description,
            "examples": list(tool.examples),
            "flags": [
                {
                    "option": flag.option,
                    "kind": flag.kind,
                    "default": "required"
                    if flag.required
                    else ("" if flag.default in (None, [], ()) else fmt_scalar(flag.default)),
                    "description": flag.description,
                    "choices": list(flag.choices) if flag.choices else None,
                }
                for flag in describe_flags(tool.input)
            ],
        }
        for tool in sorted(tools.values(), key=lambda t: t.name)
    ]
    return {"count": len(tools), "switched_off": switched_off, "features": features, "tools": details}


def tunnel_row(t: TunnelStatus, dashboard_port: int) -> dict[str, Any]:
    """One tunnel with its times said as the page says them; `self` flags a tunnel to this dashboard."""
    slept = None
    if t.slept_from and t.slept_until and t.asleep_s is not None:
        slept = {"for": span(t.asleep_s), "from": f"{t.slept_from:%H:%M}", "until": f"{t.slept_until:%H:%M}"}
    return {
        "id": t.id,
        "target": t.target,
        "label": t.label,
        "state": t.state,
        "public_url": t.public_url,
        "since": when(t.since),
        "health_unknown": t.connections is None,
        "error": t.error,
        "last_error": t.last_error,
        "slept": slept,
        "self": urlsplit(t.target).port == dashboard_port,
    }


def tunnels_page(manager: TunnelManager, dashboard_port: int) -> dict[str, Any]:
    """Whether cloudflared is installed, and each tunnel with its public URL and state."""
    return {
        "install": manager.install_state(),
        "install_error": manager.install_error(),
        "tunnels": [tunnel_row(t, dashboard_port) for t in manager.statuses()],
    }


def setup_strip(sections: list[SetupSection], now: datetime) -> dict[str, Any]:
    """The setup strip in the Settings page's status box: what is missing or needs attention, then how many
    checks pass."""
    rows = [r for s in sections for r in s.rows]
    missing = sum(r.state == "missing" for r in rows)
    attention = sum(r.state == "attention" for r in rows)
    if missing:
        state, headline = "fail", counted(missing, "thing is missing", "things are missing")
    elif attention:
        state, headline = "warn", counted(attention, "thing needs attention", "things need attention")
    else:
        state, headline = "ok", "Everything is set up"
    stats = [counted(attention, "needs attention", "need attention")] if missing and attention else []
    stats += [f"{len(rows) - missing - attention} of {len(rows)} checks pass", f"checked {now:%H:%M:%S}"]
    return {"state": state, "headline": headline, "stats": stats}


def _feature(row: FeatureRow) -> dict[str, Any]:
    from shed.uninstall import summary  # local: uninstall imports shed.update, which imports shed.ui

    hints = [f"needed by {', '.join(row.needed_by)}"] if row.locked else []
    if row.unregistered:
        hints.append("Claude Code and Codex get it at Set up this machine")
    if not row.on and row.installed:
        hints.append(f"still installed: {summary(row.installed)} · `shed features uninstall {row.name}`")
    return {
        "name": row.name,
        "description": row.description,
        "tools": row.tools,
        "needs": list(row.needs),
        "on": row.on,
        "locked": row.locked,
        "hints": hints,
        "fix": "" if row.on else f"shed features on {row.name}",
    }


def _box(kind: str, pieces: list[Piece]) -> dict[str, Any]:
    """One box for each kind of piece; the skills and jobs boxes name every one they cover."""
    if len(pieces) == 1:
        label, detail = pieces[0].label, pieces[0].detail
    else:
        plural = {"skills": "Skills", "jobs": "Scheduled jobs"}.get(kind, pieces[0].label)
        label = f"{plural} {', '.join(piece.name for piece in pieces)}"
        detail = pieces[0].detail.replace("its link", "their links").replace("its entry", "their entries")
        detail = detail.replace("its run history stays", "their run history stays")
    return {"kind": kind, "label": label, "detail": detail, "checked": kind != "jobs"}


def setup_page(machine: Machine, uninstall: str, now: datetime) -> tuple[dict[str, Any], dict[str, Any]]:
    """(data, strip) of the setup on Settings: each section, the feature switches, and the uninstall pop-up
    while the feature `uninstall` names is off and still installed."""
    from shed import setup_report  # local: setup_report imports shed.update, which imports shed.ui
    from shed.uninstall import PIECES

    sections = setup_report.setup_sections(machine)
    report = setup_report.feature_rows(machine)
    row = next((r for r in report.rows if r.name == uninstall and not r.on and r.installed), None)
    popup = None
    if row:
        boxes = [
            _box(kind, found) for kind in PIECES if (found := [p for p in row.installed if p.kind == kind])
        ]
        popup = {"name": row.name, "boxes": boxes}
    data = {
        "features": {
            "on": sum(r.on for r in report.rows),
            "rows": [_feature(r) for r in report.rows],
            "problems": [
                {"name": p.name, "label": p.label, "detail": p.cells["detail"]} for p in report.problems
            ],
        },
        "sections": [
            {
                "title": s.title,
                "note": s.note,
                "empty": s.empty,
                "name_title": s.name_title,
                "state_title": s.state_title,
                "columns": list(s.columns),
                "rows": [
                    {"name": r.name, "state": r.state, "label": r.label, "cells": r.cells, "fix": r.fix}
                    for r in s.rows
                ],
            }
            for s in sections
        ],
        "popup": popup,
    }
    checks = [*sections, SetupSection("Features", "", (), report.checks())]
    return data, setup_strip(checks, now)
