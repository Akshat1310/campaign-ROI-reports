"""Build the clean and mart layers and the views by running the numbered SQL files in order."""

from __future__ import annotations

import time
from pathlib import Path

from uplift.db import pg_connect
from uplift.ingest import REPO_ROOT

LAYERS = ["02_clean", "03_mart", "05_views"]

# Session-only settings for the big GROUP BYs and index builds; the server config is untouched.
SESSION_SETTINGS = {
    "work_mem": "1GB",
    "maintenance_work_mem": "1GB",
    "max_parallel_workers_per_gather": "4",
}


def build_files(sql_dir: Path = REPO_ROOT / "sql") -> list[Path]:
    return [p for layer in LAYERS for p in sorted((sql_dir / layer).glob("*.sql"))]


def drop_mart_views(conn) -> None:
    """Drop every mart view so the tables beneath them can be rebuilt; 05_views recreates them."""
    views = conn.execute("SELECT viewname FROM pg_views WHERE schemaname = 'mart'").fetchall()
    for (name,) in views:
        conn.execute(f'DROP VIEW IF EXISTS mart."{name}" CASCADE')
    conn.commit()


def build() -> None:
    with pg_connect() as conn:
        for name, value in SESSION_SETTINGS.items():
            conn.execute(f"SET {name} = '{value}'")
        drop_mart_views(conn)
        for path in build_files():
            start = time.perf_counter()
            conn.execute(path.read_text(encoding="utf-8"))
            conn.commit()
            rel = path.relative_to(REPO_ROOT).as_posix()
            print(f"{rel}: {time.perf_counter() - start:,.0f}s", flush=True)
        # Refresh planner statistics on the new tables.
        conn.autocommit = True
        conn.execute("ANALYZE")
