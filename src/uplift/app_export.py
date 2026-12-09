"""Export the tables behind the decision app (docs/decisions.md D46).

python -m uplift export-app  ->  app/data/*.parquet

The app shows what Power BI shows, so it reads the same `report.v_pbi_*` views (D45). Run
`python -m uplift publish` first. The files hold aggregates only (no client rows), are
committed, and let the deployed app run without PostgreSQL or `data/`.
"""

from __future__ import annotations

import pandas as pd

from uplift.ingest import REPO_ROOT

APP_DATA = REPO_ROOT / "app" / "data"
VIEWS = [
    "readout",
    "balance",
    "benchmark_scores",
    "attribution",
    "holdout",
    "segments",
    "rankings",
    "profit_curve",
    "deciles",
    "qini",
    "model_constants",
]
ORDER = {
    "benchmark_scores": ["experiment", "scenario", "method", "scored_against"],
    "attribution": ["dataset", "campaign", "list", "measure"],
    "holdout": ["dataset", "campaign", "list", "holdout_share"],
    "segments": ["family", "level"],
    "rankings": ["sort_order"],
    "profit_curve": ["score", "depth_pct"],
    "deciles": ["score", "decile"],
    "qini": ["score", "evaluation"],
    "balance": ["covariate"],
}


def tables() -> dict[str, pd.DataFrame]:
    from uplift.db import read_sql

    out = {}
    for name in VIEWS:
        frame = read_sql(f"SELECT * FROM report.v_pbi_{name}")
        if name in ORDER:
            frame = frame.sort_values(ORDER[name], ignore_index=True)
        out[name] = frame
    return out


def check(frames: dict[str, pd.DataFrame]) -> None:
    readout = frames["readout"].iloc[0]
    if abs(readout["ate_pp"] - 3.32) > 0.005:
        raise AssertionError(f"readout effect is {readout['ate_pp']:.3f} pp, expected +3.32")
    expected = {"balance": 32, "rankings": 6, "profit_curve": 606, "deciles": 60}
    for name, rows in expected.items():
        if len(frames[name]) != rows:
            raise AssertionError(f"{name}: {len(frames[name])} rows, expected {rows}")


def main() -> int:
    frames = tables()
    check(frames)
    APP_DATA.mkdir(parents=True, exist_ok=True)
    for name, frame in frames.items():
        path = APP_DATA / f"{name}.parquet"
        frame.to_parquet(path, index=False)
        print(f"app/data/{name}.parquet: {len(frame):,} rows, {path.stat().st_size:,} bytes")
    return 0
