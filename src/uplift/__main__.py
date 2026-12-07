"""Command-line entry point: python -m uplift <step>."""

import argparse
import sys
from datetime import date

STEPS = ["check-db", "snapshot", "load-raw", "build", "checks", "benchmark"]


def check_db() -> int:
    from uplift.db import get_engine

    with get_engine("postgres").connect() as conn:
        print(conn.exec_driver_sql("SELECT version()").scalar())
    return 0


def snapshot() -> int:
    from uplift.ingest import verify_x5, write_snapshot

    records = verify_x5()
    write_snapshot(records, date.today())
    print(f"verified {len(records)} files; wrote data/SNAPSHOT.md")
    return 0


def load_raw() -> int:
    from uplift.ingest import load_raw as _load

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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="uplift")
    parser.add_argument("step", choices=STEPS)
    args = parser.parse_args(argv)
    step = {
        "check-db": check_db,
        "snapshot": snapshot,
        "load-raw": load_raw,
        "build": build,
        "checks": checks,
        "benchmark": benchmark,
    }
    return step[args.step]()


if __name__ == "__main__":
    sys.exit(main())
