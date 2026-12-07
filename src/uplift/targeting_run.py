"""Run pre-registered Phase 5 (docs/decisions.md D37-D41) and save every table.

python -m uplift targeting  ->  data/results/phase5_*.csv, phase5_model_params.json
"""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from uplift import SEED, models
from uplift.benchmark import model_matrix
from uplift.benchmark_run import RESULTS
from uplift.experiment import covariate_matrix
from uplift.profit import (
    DEPTHS,
    GROSS_MARGIN,
    SMS_COST,
    bootstrap,
    break_even_uplift,
    decile_table,
    gain_by_depth,
    optimum,
    paired_interval,
    profit,
    qini,
    recommended_depth,
    sensitivity_grid,
    uplift_at,
)
from uplift.segments import FAMILIES, heterogeneity_tests, segment_effects

N_BOOT = 1000
UPLIFT_MODELS = ["t_learner", "class_transformation", "causal_forest"]
BASELINES = ["purchase_probability", "spend_90d", "random"]
# Segment families that are already columns of v_experiment_clients.
SHARED = {"age_band", "gender"}


def load() -> pd.DataFrame:
    from uplift.db import get_engine

    sql = f"""
        SELECT c.*, {", ".join("s." + f for f in FAMILIES if f not in SHARED)}
        FROM mart.v_experiment_clients AS c
        INNER JOIN mart.v_experiment_segments AS s ON c.client_key = s.client_key
        ORDER BY c.client_key
    """
    return pd.read_sql(sql, get_engine())


def fit_scores(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Fit every model on train and score the test clients (D39)."""
    x = model_matrix(covariate_matrix(df))
    train = (df["split"] == "train").to_numpy()
    test = ~train
    y, t = df["target"].to_numpy(), df["treatment_flg"].to_numpy()
    xtr, ytr, ttr, xte = x[train], y[train], t[train], x[test]
    scores = pd.DataFrame({"client_key": df.loc[test, "client_key"].to_numpy()})
    params = {}
    for name, fit in [
        ("t_learner", models.t_learner),
        ("class_transformation", models.class_transformation),
        ("causal_forest", models.causal_forest),
    ]:
        start = time.perf_counter()
        scores[name], params[name] = fit(xtr, ytr, ttr, xte)
        print(f"{name}: {time.perf_counter() - start:,.0f}s", flush=True)
    scores["purchase_probability"], params["purchase_probability"] = models.purchase_probability(
        xtr, ytr, xte
    )
    scores["spend_90d"] = df.loc[test, "monetary_90d"].to_numpy(float)
    scores["random"] = np.random.default_rng(SEED).random(test.sum())
    return scores, params


def evaluate(
    test: pd.DataFrame, scores: pd.DataFrame, n_boot: int = N_BOOT
) -> dict[str, pd.DataFrame]:
    """Qini, uplift at k, deciles, profit curves and their bootstrap uncertainty (D40-D41)."""
    y, t = test["target"].to_numpy(), test["treatment_flg"].to_numpy()
    v = test["avg_receipt_value"].to_numpy(float)
    names = UPLIFT_MODELS + BASELINES
    s = {n: scores[n].to_numpy() for n in names}
    boot = bootstrap(y, t, v, s, n_boot=n_boot)

    q_rows, deciles, gains, uplift_rows, opt_rows, grids = [], [], [], [], [], []
    for n in names:
        q = boot.qini[n]
        diff = q - boot.qini["spend_90d"]
        q_rows.append(
            {
                "score": n,
                "qini": qini(y, t, s[n]),
                "ci_low": q.quantile(0.025),
                "ci_high": q.quantile(0.975),
                "diff_vs_spend_low": diff.quantile(0.025),
                "diff_vs_spend_high": diff.quantile(0.975),
            }
        )
        deciles.append(decile_table(y, t, v, s[n]).assign(score=n))
        uplift_rows.append(uplift_at(y, t, s[n]).assign(score=n))
        g = gain_by_depth(y, t, v, s[n])
        bp = boot.profit[n]
        lo, hi = np.percentile(bp, [2.5, 97.5], axis=0)
        gains.append(g.assign(score=n, profit=profit(g), profit_low=lo, profit_high=hi))
        opt = optimum(g)
        boot_best = DEPTHS[np.argmax(bp, axis=1)]
        opt_rows.append(
            {
                "score": n,
                "optimal_depth": opt.depth,
                "max_profit": opt.profit,
                "optimal_depth_low": np.percentile(boot_best, 2.5),
                "optimal_depth_high": np.percentile(boot_best, 97.5),
                "recommended_depth": recommended_depth(g, bp),
                "profit_all_list": profit(g)[-1],
            }
        )
        grids.append(sensitivity_grid(g, mean_value=v.mean()).assign(score=n))

    # Paired comparison of model Qinis, best model against each other uplift model.
    qini_table = pd.DataFrame(q_rows)
    best = qini_table[qini_table["score"].isin(UPLIFT_MODELS)].sort_values("qini").iloc[-1]["score"]
    pairs = []
    for n in UPLIFT_MODELS:
        if n != best:
            d = boot.qini[best] - boot.qini[n]
            pairs.append(
                {
                    "best": best,
                    "other": n,
                    "diff": qini(y, t, s[best]) - qini(y, t, s[n]),
                    "ci_low": d.quantile(0.025),
                    "ci_high": d.quantile(0.975),
                }
            )
    return {
        "qini": qini_table,
        "qini_pairs": pd.DataFrame(pairs),
        "deciles": pd.concat(deciles, ignore_index=True),
        "uplift_at": pd.concat(uplift_rows, ignore_index=True),
        "gain": pd.concat(gains, ignore_index=True),
        "optimum": pd.DataFrame(opt_rows),
        "sensitivity": pd.concat(grids, ignore_index=True),
        "qini_boot": boot.qini,
        "assumptions": pd.DataFrame(
            [
                {
                    "gross_margin": GROSS_MARGIN,
                    "sms_cost": SMS_COST,
                    "list_size": 200_039,
                    "mean_receipt_value_test": v.mean(),
                    "break_even_uplift": break_even_uplift(v.mean()),
                }
            ]
        ),
    }


SELECTED = "t_learner"  # chosen by the D40 rule on the test split


def decisions(
    frame: pd.DataFrame, scores: dict[str, np.ndarray], n_boot: int = N_BOOT, label: str = ""
) -> dict[str, pd.DataFrame]:
    """D43: CUPED-adjusted profit curves with paired comparisons of the decisions a marketing
    team faces, and the D41 depth rule with random ranking as its positive control."""
    y, t = frame["target"].to_numpy(), frame["treatment_flg"].to_numpy()
    v = frame["avg_receipt_value"].to_numpy(float)
    boot = bootstrap(y, t, v, scores, n_boot=n_boot, seed=SEED + 43, adjust=True)
    all_list = len(DEPTHS) - 1
    gains, opt_rows, vs_all = [], [], []
    for n, s in scores.items():
        g = gain_by_depth(y, t, v, s, adjust=True)
        bp = boot.profit[n]
        lo, hi = np.percentile(bp, [2.5, 97.5], axis=0)
        gains.append(g.assign(score=n, profit=profit(g), profit_low=lo, profit_high=hi))
        opt = optimum(g)
        boot_best = DEPTHS[np.argmax(bp, axis=1)]
        opt_rows.append(
            {
                "score": n,
                "optimal_depth": opt.depth,
                "max_profit": opt.profit,
                "optimal_depth_low": np.percentile(boot_best, 2.5),
                "optimal_depth_high": np.percentile(boot_best, 97.5),
                "recommended_depth": recommended_depth(g, bp),
            }
        )
        diff = bp - bp[:, [all_list]]
        dlo, dhi = np.percentile(diff, [2.5, 97.5], axis=0)
        vs_all.append(
            pd.DataFrame(
                {
                    "score": n,
                    "depth": DEPTHS,
                    "diff_vs_send_all": profit(g) - profit(g)[all_list],
                    "ci_low": dlo,
                    "ci_high": dhi,
                }
            )
        )
    i30 = int(np.flatnonzero(DEPTHS == 0.30)[0])
    best_customers = boot.profit[SELECTED][:, i30] - boot.profit["spend_90d"][:, i30]
    g_sel = gains[list(scores).index(SELECTED)]
    g_spend = gains[list(scores).index("spend_90d")]
    send_all = boot.profit[SELECTED][:, all_list]
    key = pd.DataFrame(
        [
            {
                "comparison": f"{SELECTED} top 30% minus 90-day spend top 30%",
                "estimate": g_sel["profit"].iloc[i30] - g_spend["profit"].iloc[i30],
                **dict(zip(("ci_low", "ci_high"), paired_interval(best_customers), strict=True)),
            },
            {
                "comparison": "send to everyone minus send to nobody",
                "estimate": g_sel["profit"].iloc[all_list],
                **dict(zip(("ci_low", "ci_high"), paired_interval(send_all), strict=True)),
            },
        ]
    )
    q = pd.DataFrame(
        [
            {
                "score": n,
                "qini": qini(y, t, s),
                "ci_low": boot.qini[n].quantile(0.025),
                "ci_high": boot.qini[n].quantile(0.975),
            }
            for n, s in scores.items()
        ]
    )
    return {
        f"d43{label}_gain": pd.concat(gains, ignore_index=True),
        f"d43{label}_optimum": pd.DataFrame(opt_rows),
        f"d43{label}_vs_send_all": pd.concat(vs_all, ignore_index=True),
        f"d43{label}_key_decisions": key,
        f"d43{label}_qini": q,
    }


def main_d43(n_boot: int = N_BOOT, df: pd.DataFrame | None = None) -> int:
    """D43 on (a) the test split and (b) cross-fitted scores for all clients."""
    start = time.perf_counter()
    df = load() if df is None else df
    names = UPLIFT_MODELS + BASELINES
    test = df[df["split"] == "test"].reset_index(drop=True)
    saved = pd.read_csv(RESULTS / "phase5_scores.csv")
    assert (saved["client_key"].to_numpy() == test["client_key"].to_numpy()).all()
    tables = decisions(test, {n: saved[n].to_numpy() for n in names}, n_boot, "_test")

    x = model_matrix(covariate_matrix(df))
    y, t = df["target"].to_numpy(), df["treatment_flg"].to_numpy()
    cf = models.cross_fit(x, y, t)
    cf["spend_90d"] = df["monetary_90d"].to_numpy(float)
    cf["random"] = np.random.default_rng(SEED).random(len(df))
    pd.DataFrame({"client_key": df["client_key"], **cf}).to_csv(
        RESULTS / "phase5_crossfit_scores.csv", index=False
    )
    print(f"cross-fitting: {time.perf_counter() - start:,.0f}s", flush=True)
    tables |= decisions(df, {n: cf[n] for n in names}, n_boot, "_crossfit")
    for name, table in tables.items():
        table.to_csv(RESULTS / f"phase5_{name}.csv", index=False)
    print(f"D43 done in {time.perf_counter() - start:,.0f}s")
    return 0


def main(n_boot: int = N_BOOT) -> int:
    start = time.perf_counter()
    RESULTS.mkdir(parents=True, exist_ok=True)
    df = load()
    print(f"loaded {len(df):,} clients", flush=True)

    seg = segment_effects(df)
    seg.to_csv(RESULTS / "phase5_segments.csv", index=False)
    heterogeneity_tests(seg).to_csv(RESULTS / "phase5_heterogeneity.csv", index=False)

    scores, params = fit_scores(df)
    scores.to_csv(RESULTS / "phase5_scores.csv", index=False)
    (RESULTS / "phase5_model_params.json").write_text(json.dumps(params, indent=2, default=str))

    test = df[df["split"] == "test"].reset_index(drop=True)
    assert (test["client_key"].to_numpy() == scores["client_key"].to_numpy()).all()
    for name, table in evaluate(test, scores, n_boot).items():
        table.to_csv(RESULTS / f"phase5_{name}.csv", index=False)
    print(f"pre-registered part done in {time.perf_counter() - start:,.0f}s", flush=True)
    return main_d43(n_boot, df)
