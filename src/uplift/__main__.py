"""Command-line entry point: python -m uplift <step>."""

import argparse
import subprocess
import sys
from datetime import date
from pathlib import Path

X5_DOWNLOADED = date(2026, 12, 5)
HILLSTROM_DOWNLOADED = date(2026, 12, 8)

NOTEBOOKS = [
    "01_audit.ipynb",
    "02_experiment.ipynb",
    "03_benchmark.ipynb",
    "03b_hillstrom_replication.ipynb",
    "04_heterogeneity.ipynb",
    "05_targeting.ipynb",
]

STEPS = [
    "check-db",
    "download",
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
    "export-app",
    "notebooks",
    "reproduce",
]


def check_db() -> int:
    from uplift.db import get_engine

    with get_engine("postgres").connect() as conn:
        print(conn.exec_driver_sql("SELECT version()").scalar())
    return 0


def download() -> int:
    from uplift.ingest import download_all

    download_all()
    return 0


def snapshot() -> int:
    from uplift.ingest import verify_hillstrom, verify_x5, write_snapshot

    records, hillstrom = verify_x5(), verify_hillstrom()
    write_snapshot(records, X5_DOWNLOADED, hillstrom, HILLSTROM_DOWNLOADED)
    print(f"verified {len(records) + len(hillstrom)} files; wrote data/SNAPSHOT.md")
    return 0


def load_raw() -> int:
    from uplift.checks import run_checks
    from uplift.ingest import load_raw as _load

    _load()
    return 0 if run_checks("01_*.sql") else 1


def load_hillstrom() -> int:
    from uplift.checks import run_checks
    from uplift.ingest import load_hillstrom as _load

    _load()
    return 0 if run_checks("03_*.sql") else 1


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


def export_app() -> int:
    from uplift.app_export import main as _run

    return _run()


def notebooks() -> int:
    """Re-execute every notebook in place, which also redraws the charts in docs/img."""
    folder = Path(__file__).resolve().parents[2] / "notebooks"
    for name in NOTEBOOKS:
        print(f"executing notebooks/{name}", flush=True)
        cmd = [sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook", "--execute"]
        cmd += ["--inplace", "--ExecutePreprocessor.timeout=-1", str(folder / name)]
        if subprocess.run(cmd).returncode != 0:
            return 1
    return 0


def excel_if_available() -> int:
    from uplift.excel_calc import excel_available

    if not excel_available():
        print("desktop Excel not found: keeping the committed workbook (tests still check it)")
        return 0
    return excel()


def reproduce() -> int:
    """Every step from the raw files to the published results, in order. About 2 hours."""
    pipeline = [
        ("download", download),
        ("load-raw", load_raw),
        ("load-hillstrom", load_hillstrom),
        ("build", build),
        ("benchmark", benchmark),
        ("hillstrom", hillstrom),
        ("targeting", targeting),
        ("export-curves", export_curves),
        ("excel", excel_if_available),
        ("publish", publish),
        ("export-app", export_app),
        ("notebooks", notebooks),
    ]
    for name, step in pipeline:
        print(f"=== {name}", flush=True)
        if step() != 0:
            print(f"stopped: step {name} failed")
            return 1
    print("reproduce: all steps passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="uplift")
    parser.add_argument("step", choices=STEPS)
    args = parser.parse_args(argv)
    step = {
        "check-db": check_db,
        "download": download,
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
        "export-app": export_app,
        "notebooks": notebooks,
        "reproduce": reproduce,
    }
    return step[args.step]()


if __name__ == "__main__":
    sys.exit(main())
