"""Load the result tables into PostgreSQL for Power BI (docs/decisions.md D45).

python -m uplift publish  ->  schema `report`: result tables, then the `v_pbi_*` views in
sql/05_views/pbi/, then checks that the views reproduce the Python results.
"""

from __future__ import annotations

import io
import time

import numpy as np
import pandas as pd

from uplift.benchmark import score
from uplift.benchmark_run import RESULTS
from uplift.db import get_engine, pg_connect
from uplift.ingest import REPO_ROOT

VIEWS = REPO_ROOT / "sql" / "05_views" / "pbi"
ANALYSIS = REPO_ROOT / "sql" / "06_analysis"
# Phase 3 queries Power BI shows as they are: wrapped as views, so there is one definition.
WRAPPED = {
    "v_pbi_readout": "03_srm_and_readout.sql",
    "v_pbi_balance": "02_balance_smd.sql",
}
X5 = {"dataset": "X5", "campaign": "sms"}


def _x5(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.assign(**X5)


def _hill(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.assign(dataset="Hillstrom")


def tables(results=RESULTS) -> dict[str, pd.DataFrame]:
    def r(name):
        return pd.read_csv(results / f"{name}.csv")

    draw_cols = ["dataset", "campaign", "scenario", "draw", "method", "estimate", "se",
                 "ci_low", "ci_high"]  # fmt: skip
    truth_cols = ["dataset", "campaign", "scenario", "truth", "estimate", "se", "ci_low",
                  "ci_high"]  # fmt: skip
    hill_readout = r("hillstrom_readout")
    qini = pd.concat(
        [
            r("phase5_qini")[["score", "qini", "ci_low", "ci_high"]].assign(
                evaluation="test split (pre-registered)"
            ),
            r("phase5_d43_crossfit_qini").assign(evaluation="cross-fitted, all clients"),
        ],
        ignore_index=True,
    )
    return {
        "benchmark_draws": pd.concat(
            [
                _x5(r("benchmark_draws"))[draw_cols],
                _hill(r("hillstrom_draws"))[draw_cols],
            ],
            ignore_index=True,
        ),
        "benchmark_draw_truths": pd.concat(
            [_x5(r("benchmark_draw_truths")), _hill(r("hillstrom_draw_truths"))],
            ignore_index=True,
        ),
        "benchmark_truth": pd.concat(
            [_x5(r("benchmark_truth"))[truth_cols], _hill(r("hillstrom_truth"))[truth_cols]],
            ignore_index=True,
        ),
        "hillstrom_readout": hill_readout,
        "attribution": pd.concat(
            [
                _x5(r("attribution_gap")).rename(columns={"campaign": "list"}).assign(**X5),
                _hill(r("hillstrom_attribution")),
            ],
            ignore_index=True,
        ),
        "holdout": pd.concat(
            [
                _x5(r("holdout_precision")).assign(list="whole file"),
                _hill(r("hillstrom_holdout")),
            ],
            ignore_index=True,
        ),
        "segments": r("phase5_segments"),
        "heterogeneity": r("phase5_heterogeneity"),
        "qini": qini,
        "profit_curves": r("phase6_curves"),
        "deciles": r("phase6_deciles"),
        "model_constants": r("phase6_constants"),
    }


def drop_report_views(conn) -> None:
    views = conn.execute("SELECT viewname FROM pg_views WHERE schemaname = 'report'").fetchall()
    for (name,) in views:
        conn.execute(f'DROP VIEW IF EXISTS report."{name}" CASCADE')
    conn.commit()


def load(frames: dict[str, pd.DataFrame]) -> None:
    with pg_connect() as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS report")
        conn.commit()
        drop_report_views(conn)
    engine = get_engine()
    for name, frame in frames.items():
        # Empty table with pandas' column types, then the rows by COPY.
        frame.head(0).to_sql(name, engine, schema="report", if_exists="replace", index=False)
        buf = io.StringIO()
        frame.to_csv(buf, index=False, header=False)
        cols = ", ".join(f'"{c}"' for c in frame.columns)
        with pg_connect() as conn:
            with conn.cursor().copy(
                f"COPY report.{name} ({cols}) FROM STDIN WITH (FORMAT csv)"
            ) as copy:
                copy.write(buf.getvalue())
            conn.commit()
        print(f"report.{name}: {len(frame):,} rows", flush=True)
    engine.dispose()


def create_views() -> None:
    with pg_connect() as conn:
        for view, file in WRAPPED.items():
            query = (ANALYSIS / file).read_text(encoding="utf-8").strip().rstrip(";")
            conn.execute(f"CREATE OR REPLACE VIEW report.{view} AS\n{query}")
            conn.commit()
            print(f"report.{view} <- sql/06_analysis/{file}", flush=True)
        for path in sorted(VIEWS.glob("*.sql")):
            conn.execute(path.read_text(encoding="utf-8"))
            conn.commit()
            print(f"{path.relative_to(REPO_ROOT).as_posix()}", flush=True)


def _check(name: str, got, expected, tol: float) -> None:
    gap = float(np.nanmax(np.abs(np.asarray(got, float) - np.asarray(expected, float))))
    if not gap <= tol:
        raise AssertionError(f"{name}: view differs from Python by up to {gap:.3g}")
    print(f"[PASS] {name} (max gap {gap:.1e})", flush=True)


def python_scores(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Bias, RMSE and coverage with `uplift.benchmark.score`, as the notebooks compute them."""
    out = []
    draws = frames["benchmark_draws"].merge(
        frames["benchmark_draw_truths"], on=["dataset", "campaign", "scenario", "draw"]
    )
    truth = frames["benchmark_truth"]
    for (ds, camp), d in draws.groupby(["dataset", "campaign"]):
        t = truth[(truth["dataset"] == ds) & (truth["campaign"] == camp)]
        att = t[t["truth"] == "ATT"].set_index("scenario")["estimate"].to_dict()
        band = t[t["truth"] == "near cut-off"].set_index("scenario")["estimate"].to_dict()
        is_rd = d["method"].str.startswith("regression discontinuity")
        out.append(score(d.assign(truth_draw=d["truth_att"]), att).assign(scored_against="ATT"))
        rd = d[is_rd]
        out.append(
            score(rd.assign(truth_draw=rd["truth_band"]), band).assign(
                scored_against="near cut-off"
            )
        )
        out[-1]["dataset"] = out[-2]["dataset"] = ds
        out[-1]["campaign"] = out[-2]["campaign"] = camp
    return pd.concat(out, ignore_index=True)


def verify(frames: dict[str, pd.DataFrame]) -> None:
    engine = get_engine()
    keys = ["dataset", "campaign", "scenario", "method", "scored_against"]
    view = pd.read_sql("SELECT * FROM report.v_pbi_benchmark_scores", engine)
    py = python_scores(frames).merge(view, on=keys, suffixes=("_py", "_sql"))
    assert len(py) == len(view), "benchmark scores: rows do not match"
    for col in ["bias", "rmse", "coverage", "bias_ci_low", "bias_ci_high"]:
        _check(f"benchmark {col}", py[f"{col}_sql"], py[f"{col}_py"] * 100, 1e-9)

    readout = pd.read_sql("SELECT * FROM report.v_pbi_readout", engine).iloc[0]
    _check("readout effect = +3.32 pp", readout["ate_pp"], 3.32, 0.005)
    balance = pd.read_sql("SELECT * FROM report.v_pbi_balance", engine)
    assert len(balance) == 32 and balance["ok"].all(), "balance: expected 32 covariates, all OK"
    print(f"[PASS] balance: 32 covariates, max |SMD| {balance['smd'].abs().max():.4f}")

    curve = pd.read_sql("SELECT * FROM report.v_pbi_profit_curve ORDER BY score, depth_pct", engine)
    ref = frames["profit_curves"].sort_values(["score", "depth_pct"])
    _check("profit curve revenue effect", curve["revenue_effect"], ref["revenue_effect"], 1e-9)
    engine.dispose()


def main() -> int:
    start = time.perf_counter()
    frames = tables()
    load(frames)
    create_views()
    verify(frames)
    print(f"publish done in {time.perf_counter() - start:,.0f}s")
    return 0
