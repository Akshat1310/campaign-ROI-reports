"""Command-line entry point: python -m uplift <step>."""

import argparse
import sys

STEPS = ["check-db"]


def check_db() -> int:
    from uplift.db import get_engine

    with get_engine().connect() as conn:
        version = conn.exec_driver_sql("select version()").scalar()
    print(version)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="uplift")
    parser.add_argument("step", choices=STEPS)
    args = parser.parse_args(argv)
    if args.step == "check-db":
        return check_db()
    return 1


if __name__ == "__main__":
    sys.exit(main())
