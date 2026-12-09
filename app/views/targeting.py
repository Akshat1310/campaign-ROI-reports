import altair as alt
import pandas as pd
import streamlit as st
from core import (
    BASE_COST_KOPECKS,
    BASE_DEPTH_PCT,
    BASE_MARGIN_PER_MILLE,
    BASE_RANKING,
    rankings,
    rub,
    table,
    targeting,
)
from ui import BLUE, GREY, LIGHT_BLUE, ORANGE, chart, footer

ranks = rankings()
labels = dict(zip(ranks["score"], ranks["ranking"], strict=True))
notes = dict(zip(ranks["score"], ranks["note"], strict=True))

with st.container(border=True):
    c1, c2, c3, c4 = st.columns(4)
    score = c1.selectbox(
        "Rank the list by",
        list(labels),
        index=list(labels).index(BASE_RANKING),
        format_func=labels.get,
        help="Uplift models rank by predicted SMS effect; the baselines rank as marketing "
        "usually does.",
    )
    margin_pct = c2.slider(
        "Gross margin (%)", 10.0, 40.0, BASE_MARGIN_PER_MILLE / 10, 0.1, format="%.1f"
    )
    cost_rub = c3.slider(
        "SMS cost (₽ per message)", 0.5, 8.0, BASE_COST_KOPECKS / 100, 0.1, format="%.2f"
    )
    depth = c4.slider("Evaluate depth (% of list)", 0, 100, BASE_DEPTH_PCT, 1)
    st.caption(
        f"{labels[score]}: {notes[score]}. Base case: causal forest, margin 24.6%, SMS 3.00 ₽, "
        "depth 70%, list of 200,039 customers."
    )

# Slider floats are rounded back to the Power BI parameter grid, so the base case is exact.
margin = round(margin_pct * 10) / 1000
cost = round(cost_rub * 100) / 100
t = targeting(score, margin, cost, depth)

if t.best_depth == 0:
    headline = "Send no SMS: at these assumptions every depth loses money"
elif t.best_depth == 1:
    headline = f"Message everyone: profit {rub(t.best_profit)}"
else:
    headline = (
        f"Message the top {t.best_depth:.0%} by {labels[score].lower()}: "
        f"profit {rub(t.best_profit)}"
    )
st.title(headline)
st.caption(
    "Profit = gross margin × incremental revenue-equivalent − SMS cost × messages sent. An "
    "incremental purchase is valued at the customer's pre-period average receipt. The best depth "
    "is the peak of a noisy curve and has no interval; judge a depth by its gain over sending to "
    "everyone, whose interval is paired."
)

m1, m2, m3 = st.columns(3)
m1.metric(f"Profit at {depth}% depth", rub(t.eval_profit))
m1.caption(f"95% CI {rub(t.eval_low)} to {rub(t.eval_high)}")
gain_is_real = t.gain_vs_all_low > 0 or t.gain_vs_all_high < 0
m2.metric(f"Gain vs sending to everyone, at {depth}%", rub(t.gain_vs_all))
m2.caption(
    f"95% CI {rub(t.gain_vs_all_low)} to {rub(t.gain_vs_all_high)}"
    + ("" if gain_is_real else " (includes 0: not distinguishable)")
)
m3.metric("Profit if everyone gets the SMS", rub(t.all_profit))
m3.caption(f"95% CI {rub(t.all_low)} to {rub(t.all_high)}")
n1, n2, n3 = st.columns(3)
n1.metric("Best depth", f"{t.best_depth:.0%}", help="Depth with the highest point profit.")
n1.caption(f"Profit there {rub(t.best_profit)}")
n2.metric("Break-even SMS cost, sending to everyone", f"{t.break_even_cost_all:.2f} ₽")
n2.caption("Above this price, messaging the whole list loses money")
n3.metric("Break-even uplift", f"{t.break_even_uplift:.2%}")
n3.caption("Effect on purchase probability one SMS needs to pay for itself")

curve = t.curve
markers = pd.DataFrame(
    {
        "depth_pct": [round(t.best_depth * 100), depth],
        "what": ["best depth", "evaluated depth"],
    }
)


def depth_chart(point: str, low: str, high: str, title: str) -> alt.LayerChart:
    base = alt.Chart(curve).encode(x=alt.X("depth_pct:Q", title="Share of the list messaged (%)"))
    band = base.mark_area(color=LIGHT_BLUE, opacity=0.35).encode(
        y=alt.Y(f"{low}:Q", title=title), y2=f"{high}:Q"
    )
    line = base.mark_line(color=BLUE, strokeWidth=2).encode(y=f"{point}:Q")
    zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=GREY).encode(y="y:Q")
    rules = (
        alt.Chart(markers)
        .mark_rule(strokeDash=[4, 4], strokeWidth=1.5)
        .encode(
            x="depth_pct:Q",
            color=alt.Color(
                "what:N",
                title=None,
                scale=alt.Scale(domain=["best depth", "evaluated depth"], range=[ORANGE, GREY]),
                legend=alt.Legend(orient="top"),
            ),
        )
    )
    hover = alt.selection_point(fields=["depth_pct"], nearest=True, on="pointerover", empty=False)
    dots = (
        base.mark_point(size=70, filled=True, color=BLUE)
        .encode(
            y=f"{point}:Q",
            opacity=alt.condition(hover, alt.value(1), alt.value(0)),
            tooltip=[
                alt.Tooltip("depth_pct:Q", title="Depth (%)"),
                alt.Tooltip(f"{point}:Q", title="Point (₽)", format=",.0f"),
                alt.Tooltip(f"{low}:Q", title="95% CI low (₽)", format=",.0f"),
                alt.Tooltip(f"{high}:Q", title="95% CI high (₽)", format=",.0f"),
            ],
        )
        .add_params(hover)
    )
    return band + zero + line + rules + dots


left, right = st.columns(2)
with left:
    st.subheader("Profit by depth")
    chart(depth_chart("profit", "profit_low", "profit_high", "Profit (₽)"))
    st.caption("Line: point estimate. Band: 95% bootstrap interval (1,000 resamples).")
with right:
    st.subheader("Gain over sending to everyone")
    chart(depth_chart("gain_vs_all", "gain_vs_all_low", "gain_vs_all_high", "Gain vs everyone (₽)"))
    st.caption("Paired interval: where the band is above 0, targeting beats a blanket send.")

left, right = st.columns(2)
with left:
    st.subheader(f"Measured SMS effect by decile of {labels[score].lower()}")
    d = table("deciles")
    d = d[d["score"] == score]
    base = alt.Chart(d).encode(
        x=alt.X("decile:O", title="Decile (1 = ranked highest)", axis=alt.Axis(labelAngle=0))
    )
    bars = base.mark_bar(color=BLUE, cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        y=alt.Y("effect_pp:Q", title="Effect on purchase rate (pp)"),
        tooltip=[
            alt.Tooltip("decile:O", title="Decile"),
            alt.Tooltip("clients:Q", title="Customers", format=","),
            alt.Tooltip("effect_pp:Q", title="Effect (pp)", format=".2f"),
            alt.Tooltip("ci_low_pp:Q", title="95% CI low", format=".2f"),
            alt.Tooltip("ci_high_pp:Q", title="95% CI high", format=".2f"),
            alt.Tooltip("mean_receipt_value:Q", title="Average receipt (₽)", format=",.0f"),
        ],
    )
    whiskers = base.mark_rule(color="#191919").encode(y="ci_low_pp:Q", y2="ci_high_pp:Q")
    chart(bars + whiskers, height=300)
    st.caption("Experimental effect within each decile, with 95% intervals.")

with right:
    st.subheader("Effect by pre-registered segment")
    seg = table("segments")
    families = sorted(seg["family"].unique())
    family = st.selectbox(
        "Segment family",
        families,
        index=families.index("spend_90d_quintile"),
        format_func=lambda f: f.replace("_", " "),
    )
    sf = seg[seg["family"] == family].copy()
    base = alt.Chart(sf).encode(y=alt.Y("level:N", title=None, sort=list(sf["level"])))
    bars = base.mark_bar(color=BLUE, cornerRadius=2).encode(
        x=alt.X("effect_pp:Q", title="Effect on purchase rate (pp)"),
        tooltip=[
            alt.Tooltip("level:N", title="Segment"),
            alt.Tooltip("clients:Q", title="Customers", format=","),
            alt.Tooltip("effect_pp:Q", title="Effect (pp)", format=".2f"),
            alt.Tooltip("ci_low_pp:Q", title="95% CI low", format=".2f"),
            alt.Tooltip("ci_high_pp:Q", title="95% CI high", format=".2f"),
            alt.Tooltip("p_holm:Q", title="Holm-adjusted p", format=".2g"),
        ],
    )
    whiskers = base.mark_rule(color="#191919").encode(x="ci_low_pp:Q", x2="ci_high_pp:Q")
    chart(bars + whiskers, height=240)
    het = sf.iloc[0]
    st.caption(
        f"Effect differs across this family: {'yes' if het['family_heterogeneous'] else 'no'} "
        f"(Holm-adjusted p = {het['family_p_holm']:.2g}). No segment is put off by the SMS "
        "(no negative effect with Holm-adjusted p < 0.05)."
        if not sf["put_off"].any()
        else f"Holm-adjusted p = {het['family_p_holm']:.2g}. Put off: "
        + ", ".join(sf.loc[sf["put_off"], "level"])
    )

with st.expander("Table view"):
    st.dataframe(curve.round(0), hide_index=True)
    st.dataframe(table("qini"), hide_index=True)

st.info(
    "Limitations: the outcome is a purchase (yes/no), not revenue, so profit rests on valuing an "
    "incremental purchase at one average receipt, and on the stated margin and SMS cost. The data "
    "is Russian grocery data from 2019: the method transfers, the numbers do not."
)
footer()
