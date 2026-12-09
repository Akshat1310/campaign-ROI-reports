import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
from core import pp, table
from ui import BLUE, GREY, chart, footer

r = table("readout").iloc[0]
balance = table("balance")
max_smd = balance["smd"].abs().max()
passed = bool(r["srm_ok"]) and bool(balance["ok"].all())

st.title(f"The SMS raised the purchase rate by {r['ate_pp']:.2f} points")
st.caption(
    "X5 RetailHero: 200,039 customers randomly split into an SMS arm and a control arm. "
    "Because the split is random, the difference in purchase rates is the SMS effect."
)

c1, c2, c3 = st.columns(3)
c1.metric(
    "SMS effect on purchase rate",
    pp(r["ate_pp"]),
    help="Difference in purchase rates, SMS minus control, with a 95% Wald interval.",
)
c1.caption(f"95% CI {r['ci_low_pp']:.2f} to {r['ci_high_pp']:.2f} pp")
c2.metric("Purchase rate, SMS arm", f"{r['rate_sms_pct']:.2f}%")
c2.caption(f"Control arm {r['rate_control_pct']:.2f}%")
c3.metric("Randomization check", "Passed" if passed else "Failed")
c3.caption(
    f"Sample-ratio test p = {r['srm_p_value']:.2f} ({r['sms_share_pct']:.2f}% in the SMS arm); "
    f"largest |SMD| {max_smd:.4f} across {len(balance)} covariates (limit 0.1)"
)

left, right = st.columns(2)
with left:
    st.subheader("Purchase rate by arm")
    arms = pd.DataFrame(
        {
            "arm": ["Control", "SMS"],
            "n": [r["n_control"], r["n_sms"]],
            "buyers": [r["buyers_control"], r["buyers_sms"]],
        }
    )
    p = arms["buyers"] / arms["n"]
    half = 1.959963984540054 * np.sqrt(p * (1 - p) / arms["n"])
    arms["rate"], arms["low"], arms["high"] = 100 * p, 100 * (p - half), 100 * (p + half)
    base = alt.Chart(arms).encode(
        x=alt.X("arm:N", title=None, sort=["Control", "SMS"], axis=alt.Axis(labelAngle=0))
    )
    bars = base.mark_bar(width=70, cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        y=alt.Y("rate:Q", title="Bought after the send (%)", scale=alt.Scale(domain=[0, 70])),
        color=alt.Color(
            "arm:N", scale=alt.Scale(domain=["Control", "SMS"], range=[GREY, BLUE]), legend=None
        ),
        tooltip=[
            alt.Tooltip("arm:N", title="Arm"),
            alt.Tooltip("n:Q", title="Customers", format=","),
            alt.Tooltip("buyers:Q", title="Buyers", format=","),
            alt.Tooltip("rate:Q", title="Purchase rate (%)", format=".2f"),
            alt.Tooltip("low:Q", title="95% CI low", format=".2f"),
            alt.Tooltip("high:Q", title="95% CI high", format=".2f"),
        ],
    )
    whiskers = base.mark_rule(color="#191919").encode(y="low:Q", y2="high:Q")
    labels = base.mark_text(dy=-14, color="#191919").encode(
        y="high:Q", text=alt.Text("rate:Q", format=".2f")
    )
    chart(bars + whiskers + labels)
    st.caption("Bars start at 0; whiskers are 95% intervals (too narrow to see at this scale).")

with right:
    st.subheader("Both arms look alike before the send")
    b = balance.sort_values("smd")
    bal = (
        alt.Chart(b)
        .mark_bar(color=BLUE, cornerRadius=2)
        .encode(
            x=alt.X(
                "smd:Q",
                title="Standardized mean difference (SMS − control)",
                scale=alt.Scale(domain=[-0.1, 0.1]),
            ),
            y=alt.Y(
                "covariate:N", sort=list(b["covariate"]), title=None, axis=alt.Axis(labelLimit=260)
            ),
            tooltip=[
                alt.Tooltip("covariate:N", title="Covariate"),
                alt.Tooltip("mean_sms:Q", title="Mean, SMS", format=",.3f"),
                alt.Tooltip("mean_control:Q", title="Mean, control", format=",.3f"),
                alt.Tooltip("smd:Q", title="SMD", format=".4f"),
            ],
        )
    )
    chart(bal, height=520)
    st.caption("Axis ends are the ±0.1 balance threshold; every covariate is far inside it.")

with st.expander("Table view"):
    st.dataframe(arms.round(3), hide_index=True)
    st.dataframe(balance.round(4), hide_index=True)

footer()
