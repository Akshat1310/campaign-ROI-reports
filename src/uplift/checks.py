"""Run every SQL check in sql/04_checks. A check passes only if all its rows have ok = true."""

from __future__ import annotations

from uplift.db import pg_connect
from uplift.ingest import REPO_ROOT

CHECK_DIR = REPO_ROOT / "sql" / "04_checks"


def run_checks(pattern: str = "*.sql") -> bool:
    """Run the check files matching `pattern`. A load step passes only its own layer's checks:
    on a fresh database the later layers do not exist yet."""
    all_ok = True
    with pg_connect() as conn:
        for path in sorted(CHECK_DIR.glob(pattern)):
            cur = conn.execute(path.read_text(encoding="utf-8"))
            cols = [d.name for d in cur.description]
            rows = cur.fetchall()
            failed = [r for r in rows if not r[cols.index("ok")]]
            status = "PASS" if not failed else "FAIL"
            print(f"[{status}] {path.name} ({len(rows)} rows checked)")
            for r in failed:
                print("   ", dict(zip(cols, r, strict=True)))
            all_ok &= not failed
    return all_ok
