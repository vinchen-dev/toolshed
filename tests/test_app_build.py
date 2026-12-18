"""The dashboard app's committed build: fresh against its source, tracked by git, served by the dashboard."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

from shed.ui import UIServer
from shed.ui_app import APP_DIR

REPO = Path(__file__).resolve().parents[1]
# The files `pnpm build` reads; vite.config.ts hashes the same ones by the same rule.
ROOT_FILES = (
    "package.json",
    "pnpm-lock.yaml",
    "tsconfig.json",
    "vite.config.ts",
    "biome.json",
    "components.json",
)
STALE = "The committed dashboard build does not match web/: run `pnpm build` and stage src/shed/static/app/"


def _skipped(path: Path) -> bool:
    return any(part.startswith(".") or part == "node_modules" for part in path.parts)


def source_hash(root: Path = REPO) -> str:
    """sha256 over `path + "\\n" + sha256(bytes) + "\\n"` for each input file, sorted by POSIX path."""
    files = [p for p in (root / "web").rglob("*") if p.is_file()]
    files += [root / name for name in ROOT_FILES]
    files += [p for p in (root / "tools").rglob("*.ts*") if p.suffix in (".ts", ".tsx") and p.is_file()]
    named = sorted((p.relative_to(root).as_posix(), p) for p in files if not _skipped(p.relative_to(root)))
    digest = hashlib.sha256()
    for name, path in named:
        digest.update(f"{name}\n{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode())
    return digest.hexdigest()


def test_the_committed_build_matches_the_app_source() -> None:
    built = json.loads((APP_DIR / "build.json").read_text())

    assert built["source_hash"] == source_hash(), STALE
    assert built["build"] == built["source_hash"][:12]


def test_the_build_is_tracked_so_shed_update_needs_no_node() -> None:
    listed = subprocess.run(
        ["git", "ls-files", "--", "src/shed/static/app/index.html", "src/shed/static/app/build.json"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()

    assert listed == ["src/shed/static/app/build.json", "src/shed/static/app/index.html"]


@pytest.fixture
def server(tmp_path: Path) -> Iterator[UIServer]:
    (tmp_path / "tools").mkdir()
    srv = UIServer(
        ("127.0.0.1", 0),
        cron_file=tmp_path / "cron.toml",
        state_dir=tmp_path / "state",
        tools_dir=tmp_path / "tools",
    )
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.stop()


def head(url: str) -> tuple[int, dict[str, str], bytes]:
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def test_the_apps_hashed_files_are_served_for_a_year_and_nothing_else_under_them(server: UIServer) -> None:
    base = server.url()
    (script,) = (APP_DIR / "assets").glob("*.js")
    (style,) = (APP_DIR / "assets").glob("*.css")

    for path, kind in ((script, "text/javascript"), (style, "text/css")):
        status, headers, body = head(f"{base}/static/app/assets/{path.name}")
        assert status == 200 and body == path.read_bytes()
        assert headers["Content-Type"].startswith(kind)
        assert headers["Cache-Control"] == "public, max-age=31536000, immutable"
    assert head(f"{base}/static/app/assets/missing.js")[0] == 404
    assert head(f"{base}/static/app/assets/..%2Fbuild.json")[0] == 404
    assert head(f"{base}/static/app/build.json")[0] == 404
    status, headers, body = head(f"{base}/static/inter.woff2")
    assert status == 200 and headers["Content-Type"] == "font/woff2" and body[:4] == b"wOF2"


PAGES = (
    "/",
    "/tools",
    "/tunnels",
    "/setup",
    "/settings",
    "/settings/machine",
    "/jobs/echo",
    "/jobs/echo/runs/20261217-093000",
    "/view/echo",
)


def test_every_page_address_is_the_app_and_it_can_never_be_framed(server: UIServer) -> None:
    entry = (APP_DIR / "index.html").read_bytes()

    for address in (*PAGES, "/page/lark-send", "/view/bdo-session?hours=24", "/no/such/page"):
        status, headers, body = head(f"{server.url()}{address}")
        assert status == (404 if address == "/no/such/page" else 200), address
        assert body == entry and headers["Content-Type"] == "text/html; charset=utf-8", address
        assert headers["Cache-Control"] == "no-store", address
        assert headers["X-Frame-Options"] == "DENY", address
        assert headers["Content-Security-Policy"] == "frame-ancestors 'none'", address


def test_the_entry_sets_the_saved_theme_before_its_stylesheet_and_loads_nothing_from_elsewhere() -> None:
    text = (APP_DIR / "index.html").read_text()

    assert text.index("localStorage.getItem('shed-theme')") < text.index('rel="stylesheet"')
    # Every file the entry and the stylesheet load sits on the dashboard; the browser tests fail any request
    # that leaves the machine.
    loaded = re.findall(r'(?:src|href)="([^"]*)"', text)
    for css in (APP_DIR / "assets").glob("*.css"):
        loaded += re.findall(r"url\(\s*['\"]?([^'\")]+)", css.read_text())
    inline_or_here = [p for p in loaded if p.startswith(("data:", "/")) and not p.startswith("//")]
    assert loaded and inline_or_here == loaded, loaded


def test_the_old_form_addresses_are_gone(server: UIServer) -> None:
    for address in ("/page/lark-send", "/setup/run", "/setup/feature", "/tunnels", "/jobs/echo/run"):
        req = urllib.request.Request(f"{server.url()}{address}", data=b"", method="POST")
        req.add_header("Origin", server.url())
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                status = resp.status
        except urllib.error.HTTPError as exc:
            status = exc.code
        assert status == 404, address
