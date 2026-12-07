"""Command-line entry point: python -m uplift <step>."""

import argparse
import sys
from datetime import date

X5_DOWNLOADED = date(2026, 12, 5)
HILLSTROM_DOWNLOADED = date(2026, 12, 8)

STEPS = [
    "check-db",
    "snapshot",
    "load-raw",
    "load-hillstrom",
    "build",
    "checks",
    "benchmark",
    "hillstrom",
    "targeting",
    "export-curves",
    "excel",
    "publish",
]


def check_db() -> int:
    from uplift.db import get_engine

    with get_engine("postgres").connect() as conn:
        print(conn.exec_driver_sql("SELECT version()").scalar())
    return 0


def snapshot() -> int:
    from uplift.ingest import verify_hillstrom, verify_x5, write_snapshot

    records, hillstrom = verify_x5(), verify_hillstrom()
    write_snapshot(records, X5_DOWNLOADED, hillstrom, HILLSTROM_DOWNLOADED)
    print(f"verified {len(records) + len(hillstrom)} files; wrote data/SNAPSHOT.md")
    return 0


def load_raw() -> int:
    from uplift.ingest import load_raw as _load

    _load()
    return checks()


def load_hillstrom() -> int:
    from uplift.ingest import load_hillstrom as _load

    _load()
    return checks()


def build() -> int:
    from uplift.build import build as _build

    _build()
    return checks()


def checks() -> int:
    from uplift.checks import run_checks

    return 0 if run_checks() else 1


def benchmark() -> int:
    from uplift.benchmark_run import main as _run

    return _run()


def hillstrom() -> int:
    from uplift.hillstrom_run import main as _run

    return _run()


def targeting() -> int:
    from uplift.targeting_run import main as _run

    return _run()


def export_curves() -> int:
    from uplift.phase6 import export

    return export()


def excel() -> int:
    from uplift.workbook import main as _run

    return _run()


def publish() -> int:
    from uplift.publish import main as _run

    return _run()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="uplift")
    parser.add_argument("step", choices=STEPS)
    args = parser.parse_args(argv)
    step = {
        "check-db": check_db,
        "snapshot": snapshot,
        "load-raw": load_raw,
        "load-hillstrom": load_hillstrom,
        "build": build,
        "checks": checks,
        "benchmark": benchmark,
        "hillstrom": hillstrom,
        "targeting": targeting,
        "export-curves": export_curves,
        "excel": excel,
        "publish": publish,
    }
    return step[args.step]()


if __name__ == "__main__":
    sys.exit(main())
