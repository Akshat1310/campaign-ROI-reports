"""Run the pre-registered Phase 4 benchmark (docs/decisions.md D17-D26) and save every draw.

python -m uplift benchmark  ->  data/results/benchmark_*.csv
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from uplift import SEED
from uplift.benchmark import (
    Scenario,
    activity_score,
    attribution_gap,
    band_effect,
    draw_truths,
    holdout_precision,
    holdout_subsample,
    logistic_targeting,
    model_matrix,
    percentile_rank,
    run_scenario,
    targeted_effect,
)
from uplift.experiment import covariate_matrix

RESULTS = Path("data/results")
SHARE = 0.30
CUTOFF = 70.0
BANDWIDTHS = (2.5, 5.0, 10.0)
RD_TRUTH_HALF_WIDTH = 5.0
N_DRAWS = 1000
HIDDEN_COLUMNS = [
    "log1p_frequency_30d",
    "log1p_frequency_90d",
    "log1p_monetary_30d",
    "log1p_monetary_90d",
]
HOLDOUT_SHARES = [0.01, 0.02, 0.05, 0.10, 0.15, 0.20]


@dataclass(frozen=True)
class Setup:
    scenario: Scenario
    covariates: np.ndarray


def load_clients() -> pd.DataFrame:
    from uplift.db import get_engine

    sql = "SELECT * FROM mart.v_experiment_clients ORDER BY client_key"
    return pd.read_sql(sql, get_engine())


def build_setups(df: pd.DataFrame) -> dict[str, Setup]:
    """The five pre-registered scenarios (D18) with the covariates the analyst sees (D19)."""
    cov = covariate_matrix(df)
    x_full = model_matrix(cov)
    x_hidden = model_matrix(cov.drop(columns=HIDDEN_COLUMNS))
    n = len(df)
    rank = percentile_rank(df["monetary_90d"].to_numpy())
    score = activity_score(df["frequency_90d"].to_numpy(), df["monetary_90d"].to_numpy())
    strong = logistic_targeting(score, 3.0, SHARE)
    return {
        "P": Setup(Scenario("P", np.full(n, SHARE)), x_full),
        "A": Setup(Scenario("A", (rank >= CUTOFF).astype(float), rank, CUTOFF), x_full),
        "B-mild": Setup(Scenario("B-mild", logistic_targeting(score, 1.0, SHARE)), x_full),
        "B-strong": Setup(Scenario("B-strong", strong), x_full),
        "B-hidden": Setup(Scenario("B-hidden", strong), x_hidden),
    }


def truths(
    y: np.ndarray,
    t: np.ndarray,
    setups: dict[str, Setup],
    rd_half_width: float = RD_TRUTH_HALF_WIDTH,
) -> pd.DataFrame:
    """Experimental truth per scenario: the ATT and, for a rule with a cut-off, the effect
    within rd_half_width of it."""
    y, t = np.asarray(y, float), np.asarray(t).astype(bool)
    rows = []
    for name, s in setups.items():
        e = targeted_effect(y, t, s.scenario.prob)
        rows.append({"scenario": name, "truth": "ATT", **e.__dict__})
        if s.scenario.running is not None:
            b = band_effect(y, t, s.scenario.running, s.scenario.cutoff, rd_half_width)
            rows.append({"scenario": name, "truth": "near cut-off", **b.__dict__})
    return pd.DataFrame(rows)


@dataclass(frozen=True)
class StudyResults:
    truth: pd.DataFrame
    draws: pd.DataFrame
    draw_truths: pd.DataFrame
    hidden_paired: pd.DataFrame


def run_study(
    y: np.ndarray,
    t: np.ndarray,
    setups: dict[str, Setup],
    n_draws: int = N_DRAWS,
    seed: int = SEED,
    bandwidths: tuple[float, ...] = BANDWIDTHS,
    rd_half_width: float = RD_TRUTH_HALF_WIDTH,
    n_jobs: int = 1,
    log: bool = True,
) -> StudyResults:
    """The whole benchmark on one experiment: truths, every scenario's draws, the truth inside
    each resample (D27) and B-hidden's models on B-strong's resamples and rule draws (same
    scenario name, so the same seeds). Paired with the B-strong draws, the difference between
    the two estimates of a method isolates what hiding the targeting variables costs."""
    y, t = np.asarray(y, float), np.asarray(t).astype(bool)
    parts = []
    for name, s in setups.items():
        start = time.time()
        bw = bandwidths if s.scenario.running is not None else ()
        parts.append(run_scenario(y, t, s.covariates, s.scenario, n_draws, seed, bw, n_jobs))
        if log:
            print(f"{name}: {n_draws} draws in {time.time() - start:.0f} s", flush=True)
    dtruths = pd.concat(
        draw_truths(y, t, s.scenario, n_draws, seed, rd_half_width) for s in setups.values()
    )
    strong = setups["B-strong"].scenario
    paired = run_scenario(y, t, setups["B-hidden"].covariates, strong, n_draws, seed, (), n_jobs)
    return StudyResults(truths(y, t, setups, rd_half_width), pd.concat(parts), dtruths, paired)


def main(n_draws: int = N_DRAWS, n_jobs: int | None = None) -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
    n_jobs = n_jobs or max(1, (os.cpu_count() or 2) - 2)
    df = load_clients()
    y, t = df["target"].to_numpy(float), df["treatment_flg"].to_numpy().astype(bool)
    setups = build_setups(df)

    res = run_study(y, t, setups, n_draws, SEED, BANDWIDTHS, RD_TRUTH_HALF_WIDTH, n_jobs)
    res.truth.to_csv(RESULTS / "benchmark_truth.csv", index=False)
    res.draws.to_csv(RESULTS / "benchmark_draws.csv", index=False)
    res.draw_truths.to_csv(RESULTS / "benchmark_draw_truths.csv", index=False)
    res.hidden_paired.to_csv(RESULTS / "benchmark_hidden_paired.csv", index=False)

    value = df["avg_receipt_value"].to_numpy(float)
    campaigns = {
        "actual send": np.ones(len(df), bool),
        "A: top 30%": setups["A"].scenario.prob == 1,
    }
    pd.concat(
        attribution_gap(y, t, value, c).assign(campaign=k) for k, c in campaigns.items()
    ).to_csv(RESULTS / "attribution_gap.csv", index=False)

    ate = y[t].mean() - y[~t].mean()
    holdout_precision(y[t].mean(), y[~t].mean(), len(df), HOLDOUT_SHARES, ate).to_csv(
        RESULTS / "holdout_precision.csv", index=False
    )
    holdout_subsample(y, t, len(df), HOLDOUT_SHARES, ate, n_draws, SEED).to_csv(
        RESULTS / "holdout_subsample.csv", index=False
    )
    print(f"saved results to {RESULTS}")
    return 0
