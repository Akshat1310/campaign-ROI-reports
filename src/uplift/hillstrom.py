"""Hillstrom MineThatData e-mail experiment: the replication data set (Phase 4b).

64,000 customers who bought in the last 12 months, randomized in thirds to a Mens e-mail, a
Womens e-mail or no e-mail. Each e-mail is scored as its own campaign against the shared
no-e-mail arm (docs/decisions.md D28). Targeting rules are defined on the whole customer
file, as a CRM team would, and then applied to each campaign's two arms.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from uplift.benchmark import Scenario, logistic_targeting, model_matrix

CAMPAIGNS = ("mens", "womens")
OUTCOMES = ("visit", "conversion", "spend")
PRIMARY_OUTCOME = "visit"
SHARE = 0.30
TOP_SHARE_RANK = 70.0
BANDWIDTHS = (2.5, 5.0, 10.0, 20.0)
RD_TRUTH_HALF_WIDTH = 5.0
# Columns hidden from the analyst in B-hidden: the exact values behind the targeting score.
# The 12-month spend band stays visible, as it would in a reporting extract.
HIDDEN_COLUMNS = ["log1p_spend_12m", "recency_months"]
PASS_SHARE_OF_EFFECT = 0.15
PASS_COVERAGE = 0.90


def load_customers() -> pd.DataFrame:
    from uplift.db import pg_connect

    with pg_connect() as conn:
        cur = conn.execute("SELECT * FROM mart.v_hillstrom_customers ORDER BY customer_key")
        return pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])


def covariate_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Every pre-period column the analyst holds: log(1 + 12-month spend), months since the
    last purchase, the spend band, the two merchandise flags, new-customer flag, area and
    purchase channel (dummies with the first level dropped)."""
    out = pd.DataFrame(index=df.index)
    out["log1p_spend_12m"] = np.log1p(df["spend_12m"].astype(float))
    out["recency_months"] = df["recency_months"].astype(float)
    for col in ("bought_mens", "bought_womens", "newbie"):
        out[col] = df[col].astype(float)
    dummies = pd.get_dummies(
        df[["spend_12m_band", "zip_area", "channel"]], drop_first=True, dtype=float
    )
    out = pd.concat([out, dummies], axis=1)
    return out.loc[:, out.std() > 0]


def spend_rank(spend_12m: np.ndarray) -> np.ndarray:
    """Percentile position of 12-month spend on the customer file (0-100). Tied values share
    the lowest position of their group, so a cut-off never splits customers who spent the
    same amount."""
    x = np.asarray(spend_12m, dtype=float)
    return 100 * (pd.Series(x).rank(method="min").to_numpy() - 1) / len(x)


def top_share_cutoff(rank: np.ndarray, rank_cut: float = TOP_SHARE_RANK) -> float:
    """The running-variable value of the customer at ordinal position rank_cut% of the file:
    everyone at or above it is targeted (the top 30%, plus anyone tied with the last one)."""
    ordered = np.sort(rank)
    return float(ordered[int(np.ceil(len(rank) * rank_cut / 100))])


def rfm_score(recency_months: np.ndarray, spend_12m: np.ndarray) -> np.ndarray:
    """Mean of standardized log(1 + 12-month spend) and standardized negative recency (more
    recent = higher), rescaled to mean 0 and SD 1. The Hillstrom analogue of the X5 activity
    score: the file holds spend and recency but no purchase counts."""
    parts = [np.log1p(np.asarray(spend_12m, float)), -np.asarray(recency_months, float)]
    z = sum((p - p.mean()) / p.std() for p in parts) / 2
    return (z - z.mean()) / z.std()


def targeting_rules(df: pd.DataFrame) -> dict[str, tuple[np.ndarray, np.ndarray | None]]:
    """Targeting probability for every customer on the file, per scenario (D29), with the
    running variable for the rule that has a cut-off."""
    n = len(df)
    rank = spend_rank(df["spend_12m"].to_numpy())
    cut = top_share_cutoff(rank)
    score = rfm_score(df["recency_months"].to_numpy(), df["spend_12m"].to_numpy())
    strong = logistic_targeting(score, 3.0, SHARE)
    return {
        "P": (np.full(n, SHARE), None),
        "A": ((rank >= cut).astype(float), rank),
        "B-mild": (logistic_targeting(score, 1.0, SHARE), None),
        "B-strong": (strong, None),
        "B-hidden": (strong, None),
    }


def campaign_rows(df: pd.DataFrame, campaign: str) -> np.ndarray:
    """Rows of the customer file in one campaign comparison: its e-mail arm and the control."""
    return np.flatnonzero(df["arm"].isin([campaign, "control"]).to_numpy())


def build_setups(df: pd.DataFrame, campaign: str) -> tuple[pd.DataFrame, dict]:
    """The campaign's customers and the five scenarios (D29) with the analyst's covariates
    (D30). Rules are computed on the whole file, then restricted to the campaign's rows."""
    from uplift.benchmark_run import Setup

    rules = targeting_rules(df)
    cut = top_share_cutoff(rules["A"][1])
    rows = campaign_rows(df, campaign)
    sub = df.iloc[rows].reset_index(drop=True)
    cov = covariate_matrix(sub)
    x_full = model_matrix(cov)
    x_hidden = model_matrix(cov.drop(columns=HIDDEN_COLUMNS))
    setups = {}
    for name, (prob, running) in rules.items():
        r = running[rows] if running is not None else None
        scenario = Scenario(name, prob[rows], r, cut if r is not None else None)
        setups[name] = Setup(scenario, x_hidden if name == "B-hidden" else x_full)
    return sub, setups


def treatment(sub: pd.DataFrame, campaign: str) -> np.ndarray:
    return (sub["arm"] == campaign).to_numpy()
