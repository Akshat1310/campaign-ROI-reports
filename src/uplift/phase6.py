"""Export the tables behind the Excel model and Power BI (docs/decisions.md D44).

python -m uplift export-curves  ->  data/results/phase6_*.csv

Profit at depth k is margin x R(k) - cost x n(k), where n(k) is fixed by the depth and R(k), the
incremental revenue-equivalent, is what the bootstrap resamples. For margin > 0 profit is an
increasing affine function of R(k), so its bootstrap percentiles follow exactly from the
percentiles of R(k). Storing those (per client on the list) lets the workbook and Power BI give
intervals for any margin, SMS cost and list size. The resamples are the D43 ones (same seed,
same order), so at the base assumptions the intervals equal the Phase 5 files; `export` checks
that before writing anything.
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd

from uplift import SEED
from uplift.benchmark_run import RESULTS
from uplift.profit import (
    DEPTHS,
    GROSS_MARGIN,
    LIST_SIZE,
    SMS_COST,
    _within_arm,
    decile_table,
    gain_by_depth,
)
from uplift.targeting_run import BASELINES, N_BOOT, SELECTED, UPLIFT_MODELS

SCORES = UPLIFT_MODELS + BASELINES
SPEND = "spend_90d"
ALL_LIST = len(DEPTHS) - 1
D43_SEED = SEED + 43  # targeting_run.decisions
PREREG_SEED = SEED  # targeting_run.evaluate


def revenue_draws(
    y, t, v, scores: dict[str, np.ndarray], n_boot: int, seed: int, adjust: bool
) -> dict[str, np.ndarray]:
    """Bootstrap draws of R(k) (resample x depth) for every score, on the same within-arm
    resamples as `profit.bootstrap` with the same seed."""
    y, t, v = (np.asarray(a) for a in (y, t, v))
    rng = np.random.default_rng(seed)
    out = {name: np.empty((n_boot, len(DEPTHS))) for name in scores}
    for b in range(n_boot):
        idx = _within_arm(t, rng)
        for name, s in scores.items():
            g = gain_by_depth(y[idx], t[idx], v[idx], s[idx], adjust=adjust)
            out[name][b] = g["incremental_revenue"].to_numpy()
    return out


def _pct(a: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    lo, hi = np.percentile(a, [2.5, 97.5], axis=0)
    return lo / LIST_SIZE, hi / LIST_SIZE


def curve_table(
    y, t, v, scores: dict[str, np.ndarray], draws: dict[str, np.ndarray], adjust: bool
) -> pd.DataFrame:
    """One row per score x depth. Point estimates as `gain_by_depth` returns them; intervals
    as percentiles of R per client on the list (multiply by the list size to get roubles)."""
    frames = []
    for name, s in scores.items():
        g = gain_by_depth(y, t, v, s, adjust=adjust)
        targeted = g["targeted"].to_numpy()
        with np.errstate(invalid="ignore", divide="ignore"):
            rev_per_targeted = np.where(
                targeted > 0, g["incremental_revenue"].to_numpy() / targeted, 0.0
            )
        r = draws[name]
        r_lo, r_hi = _pct(r)
        all_lo, all_hi = _pct(r - r[:, [ALL_LIST]])
        row = {
            "score": name,
            "depth_pct": np.round(DEPTHS * 100).astype(int),
            "depth": DEPTHS,
            "effect": g["effect"].to_numpy(),
            "revenue_effect": rev_per_targeted,
            "rev_low": r_lo,
            "rev_high": r_hi,
            "rev_vs_all_low": all_lo,
            "rev_vs_all_high": all_hi,
        }
        if SPEND in draws:
            sp_lo, sp_hi = _pct(r - draws[SPEND])
            row |= {"rev_vs_spend_low": sp_lo, "rev_vs_spend_high": sp_hi}
        frames.append(pd.DataFrame(row))
    out = pd.concat(frames, ignore_index=True)
    out.insert(0, "key", out["score"] + "|" + out["depth_pct"].astype(str))
    return out


def curve_profit(curve: pd.DataFrame, margin: float, cost: float, list_size: int = LIST_SIZE):
    """Profit and its 95% interval from a curve table, with the arithmetic the workbook uses."""
    targeted = curve["depth"].to_numpy() * list_size
    point = margin * (curve["revenue_effect"].to_numpy() * targeted) - cost * targeted
    low = margin * (curve["rev_low"].to_numpy() * list_size) - cost * targeted
    high = margin * (curve["rev_high"].to_numpy() * list_size) - cost * targeted
    return point, low, high


def _check(name: str, got, expected, tol: float = 0.01) -> None:
    gap = float(np.max(np.abs(np.asarray(got, float) - np.asarray(expected, float))))
    if gap > tol:
        raise AssertionError(f"{name}: differs from Phase 5 by up to {gap:,.4f}")
    print(f"[PASS] {name} (max gap {gap:.2e})", flush=True)


def reconcile_with_phase5(curves: pd.DataFrame, prereg: pd.DataFrame) -> None:
    """The exported curves must reproduce every Phase 5 profit figure at the base assumptions."""
    d43 = pd.read_csv(RESULTS / "phase5_d43_crossfit_gain.csv")
    vs_all = pd.read_csv(RESULTS / "phase5_d43_crossfit_vs_send_all.csv")
    for name in SCORES:
        c = curves[curves["score"] == name]
        p, lo, hi = curve_profit(c, GROSS_MARGIN, SMS_COST)
        ref = d43[d43["score"] == name]
        _check(f"D43 profit, {name}", p, ref["profit"])
        _check(
            f"D43 profit interval, {name}",
            np.r_[lo, hi],
            np.r_[ref["profit_low"], ref["profit_high"]],
        )
        targeted = c["depth"].to_numpy() * LIST_SIZE
        cost_gap = SMS_COST * (targeted - LIST_SIZE)
        ref_all = vs_all[vs_all["score"] == name]
        _check(
            f"D43 vs send-all interval, {name}",
            np.r_[
                GROSS_MARGIN * c["rev_vs_all_low"].to_numpy() * LIST_SIZE - cost_gap,
                GROSS_MARGIN * c["rev_vs_all_high"].to_numpy() * LIST_SIZE - cost_gap,
            ],
            np.r_[ref_all["ci_low"], ref_all["ci_high"]],
        )
    key = pd.read_csv(RESULTS / "phase5_d43_crossfit_key_decisions.csv").iloc[0]
    row = curves[(curves["score"] == SELECTED) & (curves["depth_pct"] == 30)].iloc[0]
    _check(
        "D43 key decision interval (top 30% vs spend)",
        [
            GROSS_MARGIN * row["rev_vs_spend_low"] * LIST_SIZE,
            GROSS_MARGIN * row["rev_vs_spend_high"] * LIST_SIZE,
        ],
        [key["ci_low"], key["ci_high"]],
    )
    ref = pd.read_csv(RESULTS / "phase5_gain.csv")
    ref = ref[ref["score"] == SELECTED]
    p, lo, hi = curve_profit(prereg, GROSS_MARGIN, SMS_COST)
    _check("Pre-registered profit, t_learner", p, ref["profit"])
    _check(
        "Pre-registered profit interval, t_learner",
        np.r_[lo, hi],
        np.r_[ref["profit_low"], ref["profit_high"]],
    )


def load_clients() -> pd.DataFrame:
    from uplift.db import get_engine

    sql = """
        SELECT client_key, split, treatment_flg, target, avg_receipt_value
        FROM mart.v_experiment_clients
        ORDER BY client_key
    """
    return pd.read_sql(sql, get_engine())


def export(n_boot: int = N_BOOT) -> int:
    start = time.perf_counter()
    df = load_clients()
    cf = pd.read_csv(RESULTS / "phase5_crossfit_scores.csv")
    assert (cf["client_key"].to_numpy() == df["client_key"].to_numpy()).all()
    y, t = df["target"].to_numpy(), df["treatment_flg"].to_numpy()
    v = df["avg_receipt_value"].to_numpy(float)
    scores = {n: cf[n].to_numpy() for n in SCORES}

    draws = revenue_draws(y, t, v, scores, n_boot, D43_SEED, adjust=True)
    curves = curve_table(y, t, v, scores, draws, adjust=True)
    print(f"cross-fitted curves: {time.perf_counter() - start:,.0f}s", flush=True)

    test = df[df["split"] == "test"].reset_index(drop=True)
    saved = pd.read_csv(RESULTS / "phase5_scores.csv")
    assert (saved["client_key"].to_numpy() == test["client_key"].to_numpy()).all()
    yt, tt = test["target"].to_numpy(), test["treatment_flg"].to_numpy()
    vt = test["avg_receipt_value"].to_numpy(float)
    s_pre = {SELECTED: saved[SELECTED].to_numpy()}
    d_pre = revenue_draws(yt, tt, vt, s_pre, n_boot, PREREG_SEED, adjust=False)
    prereg = curve_table(yt, tt, vt, s_pre, d_pre, adjust=False)

    reconcile_with_phase5(curves, prereg)

    deciles = pd.concat(
        [decile_table(y, t, v, s).assign(score=n) for n, s in scores.items()], ignore_index=True
    )
    deciles.insert(0, "key", deciles["score"] + "|" + deciles["decile"].astype(str))
    constants = pd.DataFrame(
        [
            {"name": "list_size_estimated", "value": len(df)},
            {"name": "mean_receipt_value_all", "value": v.mean()},
            {"name": "mean_receipt_value_test", "value": vt.mean()},
            {"name": "gross_margin_base", "value": GROSS_MARGIN},
            {"name": "sms_cost_base", "value": SMS_COST},
            {"name": "n_boot", "value": n_boot},
        ]
    )
    curves.to_csv(RESULTS / "phase6_curves.csv", index=False)
    prereg.to_csv(RESULTS / "phase6_prereg_curve.csv", index=False)
    deciles.to_csv(RESULTS / "phase6_deciles.csv", index=False)
    constants.to_csv(RESULTS / "phase6_constants.csv", index=False)
    print(f"export done in {time.perf_counter() - start:,.0f}s")
    return 0
