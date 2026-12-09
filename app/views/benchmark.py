import altair as alt
import pandas as pd
import streamlit as st
from core import table
from ui import BLUE, FAIL_BG, ORANGE, PASS_BG, chart, footer

SCENARIOS = {
    "P": "P: random 30% (positive control)",
    "B-mild": "B-mild: mild score-based",
    "B-strong": "B-strong: strong score-based",
    "B-hidden": "B-hidden: strong, a targeting variable hidden",
    "A": "A: top 30% by 90-day spend",
}
METHODS = [
    "naive difference",
    "regression adjustment",
    "propensity matching",
    "inverse-probability weighting",
    "doubly robust (AIPW)",
]

scores = table("benchmark_scores")
experiments = ["X5", "Hillstrom mens", "Hillstrom womens"]
exp = st.segmented_control("Experiment", experiments, default="X5") or "X5"
s = scores[scores["experiment"] == exp]
att = s[(s["scored_against"] == "ATT") & ~s["is_rd"]]
limit = float(s["bias_limit_pp"].iloc[0])
naive = att[att["method"] == "naive difference"]
worst = naive.loc[naive["bias"].abs().idxmax()]

st.title(
    f"Without a control group, the usual report is off by up to {abs(worst['bias']):.1f} points"
)
unit = "purchase" if exp == "X5" else "site-visit"
st.caption(
    f"{exp}: targeting rules were imposed on the randomized experiment, and each method was "
    f"scored on 1,000 resampled draws against the experimental effect among the targeted "
    f"customers. Bias, RMSE and the limit are in {unit}-rate percentage points. "
    f"A method passes when |bias| ≤ {limit:.2f} pp and its 95% CI covers the truth in ≥ 90% "
    "of draws."
)

st.subheader("Bias and coverage, by targeting scenario")
order = [k for k in SCENARIOS if k in set(att["scenario"])]
cells = {}
ok = {}
for _, row in att.iterrows():
    verdict = "pass" if row["acceptable"] else "fail"
    cells[(row["method"], row["scenario"])] = (
        f"{row['bias']:+.2f} pp · {row['coverage']:.0f}% · {verdict}".replace("-", "−")
    )
    ok[(row["method"], row["scenario"])] = bool(row["acceptable"])
grid = pd.DataFrame(
    [[cells.get((m, sc), "") for sc in order] for m in METHODS],
    index=METHODS,
    columns=order,
)
colours = pd.DataFrame(
    [
        [f"background-color: {PASS_BG if ok.get((m, sc)) else FAIL_BG}" for sc in order]
        for m in METHODS
    ],
    index=grid.index,
    columns=grid.columns,
)
st.dataframe(grid.style.apply(lambda _: colours, axis=None), use_container_width=True)
st.caption(
    "Each cell: bias · CI coverage · verdict. Scenarios: "
    + "; ".join(SCENARIOS[sc] for sc in order)
    + ". The positive control P should pass everywhere. "
    "Scenario A gives every customer above the cut-off the message, so there is no overlap and "
    "matching and weighting cannot work there by construction."
)

left, right = st.columns([3, 2], gap="large")
with left:
    st.subheader("Regression discontinuity at the Scenario A cut-off")
    rd = s[(s["scored_against"] == "near cut-off") & s["is_rd"]].copy()
    rd["bandwidth"] = rd["method"].str.extract(r"h = ([\d.]+)")[0].astype(float)
    rd = rd.sort_values(["bandwidth", "method"])
    view = pd.DataFrame(
        {
            "Estimator": rd["method"]
            .str.replace("regression discontinuity", "RD")
            .str.replace(", robust (", " robust (", regex=False),
            "Bias (pp)": rd["bias"].round(2),
            "Bias CI (pp)": [
                f"{lo:.2f} to {hi:.2f}"
                for lo, hi in zip(rd["bias_ci_low"], rd["bias_ci_high"], strict=True)
            ],
            "RMSE (pp)": rd["rmse"].round(2),
            "Coverage %": rd["coverage"].round(1),
        }
    )
    st.dataframe(view, hide_index=True, use_container_width=True)
    covers = bool(((rd["bias_ci_low"] <= 0) & (rd["bias_ci_high"] >= 0)).all())
    st.caption(
        "Scored against the experimental effect near the cut-off, which is what RD estimates. "
        + (
            "Every bias interval includes 0: valid, but the RMSE shows it is too imprecise "
            "to price a campaign."
            if covers
            else "Not every bias interval includes 0."
        )
    )

with right:
    st.subheader("A 'buyers after the send' report credits the SMS with too much")
    a = table("attribution")
    a = a[
        (a["measure"] == "attributed / incremental (buyers)")
        & ((a["dataset"] + " " + a["campaign"]).str.replace("X5 sms", "X5") == exp)
    ]
    for _, row in a.sort_values("n_sent", ascending=False).iterrows():
        st.metric(
            f"{row['list']} ({row['n_sent']:,} sent)",
            f"{row['value']:.1f}× too many buyers",
            help="Every post-send buyer credited to the campaign, divided by the incremental "
            "buyers the experiment shows it caused.",
        )
        st.caption(f"95% CI {row['ci_low']:.1f}× to {row['ci_high']:.1f}×")

st.subheader("How small can the holdout be?")
h = table("holdout")
h = h[(h["dataset"] + " " + h["campaign"]).str.replace("X5 sms", "X5") == exp].copy()
h["share_pct"] = 100 * h["holdout_share"]
lists = sorted(h["list"].unique(), key=lambda x: x != "whole file")
line = (
    alt.Chart(h)
    .mark_line(point=alt.OverlayMarkDef(size=60, filled=True), strokeWidth=2)
    .encode(
        x=alt.X("share_pct:Q", title="Holdout share of the list (%)"),
        y=alt.Y("ci_half_width_pp:Q", title="95% CI half-width (pp)", scale=alt.Scale(zero=True)),
        color=alt.Color(
            "list:N",
            title="List",
            scale=alt.Scale(domain=lists, range=[BLUE, ORANGE][: len(lists)]),
            legend=alt.Legend(orient="top") if len(lists) > 1 else None,
        ),
        tooltip=[
            alt.Tooltip("list:N", title="List"),
            alt.Tooltip("share_pct:Q", title="Holdout (%)", format=".0f"),
            alt.Tooltip("n_holdout:Q", title="Customers held out", format=","),
            alt.Tooltip("ci_half_width_pp:Q", title="CI half-width (pp)", format=".2f"),
            alt.Tooltip(
                "mde_80_pp:Q", title="Smallest effect detectable, 80% power (pp)", format=".2f"
            ),  # fmt: skip
            alt.Tooltip(
                "forgone_incremental_buyers:Q", title="Incremental buyers forgone", format=",.0f"
            ),  # fmt: skip
        ],
    )
)
chart(line, height=300)
x5 = h[(h["list"] == "whole file") & (h["holdout_share"] == 0.05)]
if exp == "X5" and len(x5):
    row = x5.iloc[0]
    st.caption(
        f"Holding out 5% ({row['n_holdout']:,} customers) measures the effect to "
        f"±{row['ci_half_width_pp']:.2f} pp and costs about "
        f"{row['forgone_incremental_buyers']:,.0f} incremental buyers."
    )

with st.expander("Table view"):
    st.dataframe(s.drop(columns=["dataset", "campaign"]).round(3), hide_index=True)

footer()
